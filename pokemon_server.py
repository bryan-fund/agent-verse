from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Set, List, Dict, Any
import json
import os
import threading
import time
from copy import deepcopy
import uvicorn
from agentverse.simulation import Simulation
from agentverse.message import Message


class UserRequest(BaseModel):
    content: str = Field(default="")
    sender: str = Field(default="Brendan")
    receiver: str
    receiver_id: int


class RoutineRequest(BaseModel):
    agent_ids: List[int]


class UpdateRequest(BaseModel):
    agent_locations: Dict[str, str]


class AgentActionRequest(BaseModel):
    sender: str
    action: Dict[str, Any]


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TASKS_DIR = os.path.join(os.path.dirname(__file__), "agentverse", "tasks", "simulation")
agent_verse = Simulation.from_task("pokemon", TASKS_DIR)
simulation_lock = threading.RLock()
runner_stop_event = threading.Event()
runner_thread: threading.Thread | None = None
runner_interval_seconds = 6.0
runner_batch_size = 10
runner_enabled = True
cached_world_state: Dict[str, Any] | None = None
farmer_runner_cursor = 0
merchant_runner_cursor = 0
runner_cycle_count = 0
user_turn_ready = False
user_turn_round = 0
agents_seen_this_round: Set[int] = set()
runner_stats: Dict[str, Any] = {
    "last_started_at": None,
    "last_completed_at": None,
    "last_error": "",
    "last_batch_size": 0,
    "last_duration_seconds": None,
}


def refresh_cached_world_state():
    global cached_world_state
    cached_world_state = deepcopy(agent_verse.environment.get_world_state())


def all_agent_ids() -> Set[int]:
    with simulation_lock:
        return set(range(len(agent_verse.environment.agents)))


def mark_agents_completed(agent_ids: List[int]) -> None:
    global user_turn_ready, user_turn_round
    if not agent_ids:
        return
    agents_seen_this_round.update(agent_ids)
    total_agents = all_agent_ids()
    if total_agents and agents_seen_this_round >= total_agents:
        user_turn_ready = True
        user_turn_round += 1


def clear_user_turn() -> None:
    global user_turn_ready
    agents_seen_this_round.clear()
    user_turn_ready = False


def current_user_turn_state() -> Dict[str, Any]:
    total_agents = len(all_agent_ids())
    return {
        "ready": user_turn_ready,
        "round": user_turn_round,
        "completed_agents": len(agents_seen_this_round),
        "total_agents": total_agents,
    }


def run_simulation_step(agent_ids: List[int]):
    with simulation_lock:
        response = agent_verse.next(is_player=False, agent_ids=agent_ids)
        refresh_cached_world_state()
    mark_agents_completed(agent_ids)
    return response


def get_all_agent_ids() -> List[int]:
    with simulation_lock:
        return list(range(len(agent_verse.environment.agents)))


def _rotating_slice(agent_ids: List[int], cursor: int, limit: int) -> tuple[List[int], int]:
    if not agent_ids or limit <= 0:
        return [], cursor
    start = cursor % len(agent_ids)
    end = start + min(limit, len(agent_ids))
    if end <= len(agent_ids):
        batch = agent_ids[start:end]
    else:
        batch = agent_ids[start:] + agent_ids[: end - len(agent_ids)]
    return batch, (start + len(batch)) % len(agent_ids)


def _merchant_attention_ids() -> List[int]:
    environment = agent_verse.environment
    agent_id_by_name = {agent.name: index for index, agent in enumerate(environment.agents)}
    farmer_market_count = sum(
        1
        for name in environment.get_agents_in_location("Market")
        if environment.agent_roles.get(name) == "farmer"
    )
    ordered = []
    for merchant in environment.merchant_names:
        inventory_size = sum(environment.inventories.get(merchant, {}).values())
        pending_replies = len(environment.pending_conversations.get(merchant, []))
        pending_notices = len(environment.pending_events.get(merchant, []))
        low_stock = 1 if inventory_size < 12 else 0
        score = (pending_replies * 100) + (pending_notices * 5) + (farmer_market_count * 3) + low_stock
        ordered.append((score, merchant))
    ordered.sort(key=lambda item: (-item[0], item[1]))
    return [agent_id_by_name[name] for _, name in ordered if name in agent_id_by_name]


def get_next_agent_batch() -> List[int]:
    global farmer_runner_cursor, merchant_runner_cursor, runner_cycle_count
    environment = agent_verse.environment
    agent_id_by_name = {agent.name: index for index, agent in enumerate(environment.agents)}
    farmer_ids = [agent_id_by_name[name] for name in environment.farmer_names if name in agent_id_by_name]
    if not farmer_ids:
        return []

    runner_cycle_count += 1
    merchant_ids = _merchant_attention_ids()
    merchant_cycle = bool(merchant_ids) and (
        any(
            environment.pending_conversations.get(environment.agents[agent_id].name, [])
            for agent_id in merchant_ids
        )
        or runner_cycle_count % 3 == 0
    )

    merchant_budget = min(2, len(merchant_ids)) if merchant_cycle else 0
    farmer_budget = max(1, runner_batch_size - merchant_budget)
    farmer_batch, farmer_runner_cursor = _rotating_slice(
        farmer_ids,
        farmer_runner_cursor,
        farmer_budget,
    )

    merchant_batch: List[int] = []
    if merchant_budget:
        rotated, merchant_runner_cursor = _rotating_slice(
            merchant_ids,
            merchant_runner_cursor,
            len(merchant_ids),
        )
        merchant_batch = rotated[:merchant_budget]

    batch = farmer_batch + merchant_batch
    if len(batch) < runner_batch_size:
        seen = set(batch)
        extras, farmer_runner_cursor = _rotating_slice(
            farmer_ids,
            farmer_runner_cursor,
            runner_batch_size - len(batch),
        )
        for agent_id in extras:
            if agent_id not in seen:
                batch.append(agent_id)
                seen.add(agent_id)
    return batch[:runner_batch_size]


def simulation_loop():
    while not runner_stop_event.wait(runner_interval_seconds):
        if not runner_enabled:
            continue
        if user_turn_ready:
            continue
        agent_ids = get_next_agent_batch()
        if not agent_ids:
            continue
        started = time.time()
        runner_stats["last_started_at"] = started
        runner_stats["last_batch_size"] = len(agent_ids)
        try:
            run_simulation_step(agent_ids)
            runner_stats["last_completed_at"] = time.time()
            runner_stats["last_duration_seconds"] = (
                runner_stats["last_completed_at"] - started
            )
            runner_stats["last_error"] = ""
        except Exception as exc:
            runner_stats["last_error"] = repr(exc)
            continue


@app.on_event("startup")
def start_simulation_runner():
    global runner_thread
    runner_stop_event.clear()
    with simulation_lock:
        refresh_cached_world_state()
    if runner_thread is not None and runner_thread.is_alive():
        return
    runner_thread = threading.Thread(
        target=simulation_loop,
        name="pokemon-sim-runner",
        daemon=True,
    )
    runner_thread.start()


@app.on_event("shutdown")
def stop_simulation_runner():
    runner_stop_event.set()


@app.get("/")
def health_check():
    return {"status": "ok"}


@app.get("/runner_status")
def runner_status():
    return {
        "enabled": runner_enabled,
        "paused_for_user_turn": user_turn_ready,
        "interval_seconds": runner_interval_seconds,
        "batch_size": runner_batch_size,
        "farmer_cursor": farmer_runner_cursor,
        "merchant_cursor": merchant_runner_cursor,
        "cycle_count": runner_cycle_count,
        "user_turn": current_user_turn_state(),
        **runner_stats,
    }


@app.post("/runner/start")
def runner_start():
    global runner_enabled
    runner_enabled = True
    return {"ok": True, "enabled": runner_enabled}


@app.post("/runner/stop")
def runner_stop():
    global runner_enabled
    runner_enabled = False
    return {"ok": True, "enabled": runner_enabled}


@app.post("/chat")
def chat(message: UserRequest):
    content = message.content
    receiver = message.receiver
    receiver_id = message.receiver_id
    with simulation_lock:
        response = agent_verse.next(
            is_player=True,
            player_content=content,
            receiver=receiver,
            receiver_id=receiver_id,
        )
        clear_user_turn()
        refresh_cached_world_state()
    return response[0].dict()


@app.post("/make_decision")
def update(message: RoutineRequest):
    response = run_simulation_step(message.agent_ids)
    return [r.dict() for r in response]
    # import json

    # return [
    #     # {
    #     #     "content": json.dumps(
    #     #         {
    #     #             "to": "Maxie",
    #     #             "action": "Speak",
    #     #             "text": "Hello Hello Hello Hello Hello Hello",
    #     #         }
    #     #     )
    #     # }
    #     {"content": json.dumps({"to": "Pokémon Center", "action": "MoveTo"})}
    # ]


@app.post("/update_location")
def update_location(message: UpdateRequest):
    with simulation_lock:
        agent_verse.update_state(message.agent_locations)
        refresh_cached_world_state()


@app.get("/world_state")
def world_state():
    def build_state() -> Dict[str, Any]:
        state = deepcopy(cached_world_state) if cached_world_state is not None else {}
        state["user_turn"] = current_user_turn_state()
        return state

    if cached_world_state is not None:
        return build_state()
    with simulation_lock:
        refresh_cached_world_state()
        return build_state()


@app.get("/economy_report")
def economy_report():
    state = world_state()
    return {
        "day": state["day"],
        "latest_daily_report": state["latest_daily_report"],
        "daily_reports": state["daily_reports"],
        "merchant_profit": state["merchant_profit"],
    }


@app.post("/agent_action")
def agent_action(message: AgentActionRequest):
    payload = dict(message.action)
    if "action" not in payload:
        return {"ok": False, "error": "missing action field"}

    action_message = Message(
        content=json.dumps(payload),
        sender=message.sender,
        receiver={message.sender},
    )
    with simulation_lock:
        selected = agent_verse.environment.rule.select_message(
            agent_verse.environment, [action_message]
        )
        if not selected or selected[0].content == "":
            return {"ok": False, "error": "action rejected by selector"}

        agent_verse.environment.last_messages = selected
        agent_verse.environment.rule.update_memory(agent_verse.environment)
        clear_user_turn()
        refresh_cached_world_state()
        return {
            "ok": True,
            "message": selected[0].dict(),
            "world_state": deepcopy(cached_world_state),
        }


if __name__ == "__main__":
    uvicorn.run("pokemon_server:app", host="127.0.0.1", port=10002, reload=False)
