# Agent Verse

Personal multi-agent systems project built from the AgentVerse framework.

This repository is my sandbox for building, running, and inspecting LLM agent
systems: role-based agents, task-solving teams, simulated economies, local model
backends, and lightweight interfaces for watching agents act in a shared world.

The project started from the open-source AgentVerse research framework and has
been adapted into a personal agentic engineering portfolio. The emphasis here is
not a polished package release; it is a working codebase that shows how I design
agent behavior, orchestrate multi-agent loops, wire model backends, and expose
agent state through APIs and UIs.

## What This Demonstrates

- Multi-agent orchestration with configurable roles, memories, prompts, output
  parsers, and environment rules.
- Agentic task solving through manager, solver, critic, executor, evaluator,
  and role-assignment agents.
- Simulation design for shared worlds where agents move, trade, talk, remember,
  and react to state changes.
- Tool and action interfaces that constrain model output into executable JSON
  actions.
- Local and remote LLM integration through OpenAI-compatible APIs, vLLM, and
  FSChat-style local model servers.
- Backend engineering with FastAPI endpoints for simulation control, world
  state, user actions, and background runner status.
- Lightweight game/UI work through a browser UI and a Pyxel client for inspecting
  live agent behavior.
- Practical prompt engineering for structured action selection, role adherence,
  and long-running simulation loops.

## Project Highlights

### Village Economy Simulation

The custom `pokemon` simulation has been repurposed into a village farming
economy. Agents can farm, buy and sell supplies, negotiate with merchants, take
loans, decorate homes, form relationships, vote in mayoral elections, and respond
to events in a changing world state.

Relevant files:

- `agentverse/environments/simulation_env/pokemon.py`
- `agentverse/tasks/simulation/pokemon/config.yaml`
- `pokemon_server.py`
- `pyxel_ui/app.py`

### Agentic Task Solving

Task-solving configurations assemble specialized agents into collaborative
systems for brainstorming, code-style workflows, benchmark tasks, tool use, and
reasoning problems.

Relevant files:

- `agentverse/tasksolving.py`
- `agentverse/agents/tasksolving_agent/`
- `agentverse/tasks/tasksolving/`
- `scripts/start_agentverse_devstral.sh`

### Configurable Simulation Framework

The simulation layer separates agent behavior from environment rules. Tasks are
defined through YAML configs that specify agents, prompts, memories, parsers,
visibility, ordering, selection, updating, and describing rules.

Relevant files:

- `agentverse/simulation.py`
- `agentverse/environments/`
- `agentverse/agents/simulation_agent/`
- `agentverse/output_parser/`
- `agentverse/tasks/simulation/`

## Architecture

```text
agentverse/
  agents/                 Role-based simulation and task-solving agents
  environments/           Shared-world and task-solving environments
  llms/                   OpenAI-compatible, vLLM, and local model adapters
  memory/                 Chat history, summaries, vector memory, SDE memory
  memory_manipulator/     Planning and reflection memory transforms
  output_parser/          Structured parser registry for model outputs
  tasks/                  YAML task definitions and scenario configs

agentverse_command/       CLI entrypoints
dataloader/               Benchmark data loaders
scripts/                  Local run and evaluation helpers
ui/                       Browser-based UI assets
pyxel_ui/                 Pixel UI client
pokemon_server.py         FastAPI simulation server
```

## Quick Start

Use Python 3.9 or newer. Python 3.11 is a practical default for local work.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

Set one of the supported model backends:

```bash
export OPENAI_API_KEY="your_api_key"
```

For an OpenAI-compatible local server:

```bash
export OPENAI_BASE_URL="http://127.0.0.1:8000/v1"
export OPENAI_API_KEY="EMPTY"
```

For vLLM discovery:

```bash
export VLLM_BASE_URL="http://127.0.0.1:8000"
export VLLM_API_KEY="EMPTY"
```

## Run Examples

Run a task-solving workflow:

```bash
agentverse-tasksolving --task tasksolving/brainstorming
```

Run the Devstral-oriented task-solving helper:

```bash
scripts/start_agentverse_devstral.sh
```

Run a simulation from the CLI:

```bash
agentverse-simulation --task simulation/prisoner_dilemma
```

Run the village economy API:

```bash
uvicorn pokemon_server:app --host 127.0.0.1 --port 10002
```

Useful API endpoints:

- `GET /world_state`
- `GET /runner_status`
- `POST /runner/start`
- `POST /runner/stop`
- `POST /chat`
- `POST /agent_action`

Run the Pyxel inspection UI:

```bash
python pyxel_ui/app.py
```

Note: `pyxel_ui/app.py` contains a local asset root. If the project is checked
out somewhere else, update `ROOT` in that file to point at this repository before
launching the Pyxel client.

## Configuration Model

Most behavior is driven by YAML task configs. A task typically defines:

- `environment`: environment type, max turns, locations, and rule components.
- `agents`: names, roles, memory type, prompt template, parser, and model config.
- `prompts`: reusable prompt templates with strict output formats.
- `rule`: ordering, visibility, selector, updater, and describer behavior.

This makes it easy to test changes in agent behavior without rewriting the
runtime loop.

## Development Notes

- The repo is intentionally experimental and may contain local paths or
  work-in-progress scripts.
- Prefer adding new scenarios under `agentverse/tasks/` and registering custom
  behavior through the existing registries.
- Keep model outputs constrained with parsers when actions mutate world state.
- Use FastAPI endpoints for interactive clients instead of coupling UI code
  directly to environment internals.

## Original Project Attribution

This project is based on AgentVerse by OpenBMB:

- Repository: https://github.com/OpenBMB/AgentVerse
- Paper: https://arxiv.org/abs/2308.10848

The upstream project provides the core multi-agent framework this personal
project builds on. See `LICENSE` for licensing details.
