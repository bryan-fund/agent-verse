import asyncio
import datetime
import random
import re
from typing import Any, Dict, List, Optional, Set

from agentverse.agents.simulation_agent.conversation import BaseAgent
from agentverse.logging import logger
from agentverse.environments.simulation_env.rules.base import SimulationRule as Rule
from agentverse.message import Message

from .. import env_registry as EnvironmentRegistry
from ..base import BaseEnvironment


SEED_CROP_NAMES = [
    "turnip", "bean", "pumpkin", "corn", "tomato",
    "carrot", "potato", "cabbage", "onion", "garlic",
    "pepper", "cucumber", "lettuce", "spinach", "radish",
    "beet", "pea", "soybean", "wheat", "barley",
    "oat", "rice", "sunflower", "melon", "watermelon",
    "strawberry", "blueberry", "cranberry", "grape", "apple",
    "pear", "peach", "plum", "cherry", "orange",
    "lemon", "lime", "fig", "olive", "herb",
    "basil", "mint", "rosemary", "thyme", "lavender",
    "tea_leaf", "cocoa_pod", "coffee_berry", "chili", "eggplant",
]

DECORATION_NAMES = [
    "chair", "table", "rug", "lamp", "plant_pot",
    "bookshelf", "statue", "wardrobe", "cabinet", "mirror",
    "clock", "bench", "sofa", "stool", "vase",
    "banner", "painting", "candle", "screen", "dresser",
    "nightstand", "tea_set", "planter_box", "birdcage", "fireplace",
    "record_player", "chandelier", "trunk", "book_cart", "writing_desk",
    "hanging_fern", "window_box", "coat_rack", "wash_basin", "loom",
    "tapestry", "sideboard", "flower_stand", "globe", "lantern",
    "pedestal", "bench_cushion", "storage_crate", "pottery_set", "wall_shelf",
    "ottoman", "garden_seat", "incense_burner", "picnic_basket", "parlor_divider",
]

DECORATION_CODES = "acefghijklmnopqrsuvyz0123456789!@#$%^&*()-=+[]{}<>"


def _build_seed_catalog() -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for index, crop in enumerate(SEED_CROP_NAMES):
        tier = index % 5
        seed_price = 2 + tier + (index // 15)
        growth_turns = 2 + (index % 4)
        crop_yield = 2 + ((index + 1) % 4)
        catalog[f"{crop}_seed"] = {
            "crop": crop,
            "growth_turns": growth_turns,
            "yield": crop_yield,
            "base_price": seed_price,
        }
    return catalog


def _build_decoration_catalog() -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for index, name in enumerate(DECORATION_NAMES):
        catalog[name] = {
            "code": DECORATION_CODES[index],
            "base_price": 6 + (index % 9) + (index // 10),
        }
    return catalog


def _build_crop_catalog(seed_catalog: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for index, crop in enumerate(SEED_CROP_NAMES):
        seed_meta = seed_catalog[f"{crop}_seed"]
        catalog[crop] = {
            "base_wholesale_price": (
                seed_meta["base_price"] + 4 + (index % 5) + max(0, seed_meta["yield"] - 2)
            )
        }
    return catalog


@EnvironmentRegistry.register("pokemon")
class PokemonEnvironment(BaseEnvironment):
    """
    A village economy simulation built on top of the original Pokemon demo.
    """

    agents: List[BaseAgent]
    locations_to_agents: Dict[str, Set[str]]
    time: datetime.datetime = datetime.datetime(2021, 1, 1, 8, 0, 0)
    rule: Rule
    max_turns: int = 10
    cnt_turn: int = 0
    last_messages: List[Message] = []
    rule_params: Dict = {}

    farmer_names: List[str] = []
    merchant_names: List[str] = []
    agent_roles: Dict[str, str] = {}
    balances: Dict[str, int] = {}
    inventories: Dict[str, Dict[str, int]] = {}
    farm_plots: Dict[str, Dict[str, Any]] = {}
    house_data: Dict[str, Dict[str, Any]] = {}
    trust_scores: Dict[str, Dict[str, int]] = {}
    supply_prices: Dict[str, int] = {}
    crop_wholesale_prices: Dict[str, int] = {}
    merchant_cost_basis: Dict[str, Dict[str, float]] = {}
    bank_accounts: Dict[str, Dict[str, Any]] = {}
    pending_events: Dict[str, List[str]] = {}
    day_key: str = ""
    daily_reports: List[Dict[str, Any]] = []
    actions_per_day: int = 30
    actions_remaining: Dict[str, int] = {}
    world_layout: Dict[str, Any] = {}
    simulation_day_limit: int = 30
    current_day_number: int = 1
    agent_profiles: Dict[str, Dict[str, Any]] = {}
    relationship_status: Dict[str, Dict[str, Any]] = {}
    introductions: Dict[str, Set[str]] = {}
    pending_conversations: Dict[str, List[Dict[str, Any]]] = {}
    conversation_logs: List[Dict[str, Any]] = []
    action_logs: List[Dict[str, Any]] = []
    agent_action_history: Dict[str, List[Dict[str, Any]]] = {}
    mayor: str = ""
    election_state: Dict[str, Any] = {}

    seed_catalog: Dict[str, Dict[str, Any]] = _build_seed_catalog()
    decoration_catalog: Dict[str, Dict[str, Any]] = _build_decoration_catalog()
    crop_catalog: Dict[str, Dict[str, Any]] = _build_crop_catalog(seed_catalog)

    def __init__(self, rule, locations, **kwargs):
        rule_config = rule
        order_config = rule_config.get("order", {"type": "sequential"})
        visibility_config = rule_config.get("visibility", {"type": "all"})
        selector_config = rule_config.get("selector", {"type": "basic"})
        updater_config = rule_config.get("updater", {"type": "basic"})
        describer_config = rule_config.get("describer", {"type": "basic"})
        rule = Rule(
            order_config,
            visibility_config,
            selector_config,
            updater_config,
            describer_config,
        )

        locations_to_agents = {}
        for loc in locations:
            locations_to_agents[loc["name"]] = set(loc["init_agents"])

        super().__init__(rule=rule, locations_to_agents=locations_to_agents, **kwargs)
        self.initialize_simulation_state()

    def initialize_simulation_state(self) -> None:
        self.time = datetime.datetime(2021, 1, 1, 8, 0, 0)
        self.farmer_names = [agent.name for agent in self.agents if agent.name.startswith("Farmer")]
        self.merchant_names = [agent.name for agent in self.agents if agent.name.startswith("Merchant")]
        self.agent_roles = {
            agent.name: (
                "merchant"
                if agent.name in self.merchant_names
                else "farmer"
                if agent.name in self.farmer_names
                else "resident"
            )
            for agent in self.agents
        }
        self.balances = {}
        self.inventories = {}
        self.farm_plots = {}
        self.house_data = {}
        self.trust_scores = {}
        self.supply_prices = {}
        self.crop_wholesale_prices = {}
        self.merchant_cost_basis = {name: {} for name in self.merchant_names}
        self.bank_accounts = {}
        self.pending_events = {}
        self.day_key = ""
        self.daily_reports = []
        self.actions_remaining = {}
        self.world_layout = {}
        self.current_day_number = 1
        self.agent_profiles = {}
        self.relationship_status = {}
        self.introductions = {}
        self.pending_conversations = {}
        self.conversation_logs = []
        self.action_logs = []
        self.agent_action_history = {}
        self.mayor = ""
        self.election_state = {
            "active": False,
            "day": None,
            "votes": {},
            "history": [],
            "winner": "",
        }

        for agent in self.agents:
            if self.agent_roles[agent.name] == "merchant":
                self.balances[agent.name] = 1000
            elif self.agent_roles[agent.name] == "farmer":
                self.balances[agent.name] = 10
            else:
                self.balances[agent.name] = 25
            self.inventories[agent.name] = {}
            self.pending_events[agent.name] = []
            self.actions_remaining[agent.name] = self.actions_per_day
            self.introductions[agent.name] = set()
            self.pending_conversations[agent.name] = []
            self.agent_action_history[agent.name] = []
            self.bank_accounts[agent.name] = {
                "principal": 0,
                "history": [],
            }
            self.agent_profiles[agent.name] = self._generate_agent_profile(agent.name)

        all_names = [agent.name for agent in self.agents]
        for agent_name in all_names:
            self.trust_scores[agent_name] = {}
            for other_name in all_names:
                if agent_name == other_name:
                    continue
                self.trust_scores[agent_name][other_name] = 50
                pair_rng = random.Random(self._pair_key(agent_name, other_name))
                self.relationship_status[self._pair_key(agent_name, other_name)] = {
                    "agents": sorted([agent_name, other_name]),
                    "status": "single",
                    "affection": pair_rng.randint(10, 35),
                    "flirtation": pair_rng.randint(0, 12),
                    "history": [],
                    "last_interaction": "",
                }

        for index, farmer in enumerate(self.farmer_names):
            self._initialize_house_and_plots(farmer, index)

        self.world_layout = self.generate_world_layout()
        self.refresh_supply_prices(force=True)
        self._seed_agent_memories()

    def generate_world_layout(self) -> Dict[str, Any]:
        world_width = 3200
        world_height = 2200
        market_center_x = 1610
        market_center_y = 990
        locations: Dict[str, Dict[str, Any]] = {
            "Market": {
                "x": 1450,
                "y": 880,
                "width": 320,
                "height": 220,
                "type": "market",
            },
            "Park": {
                "x": 1920,
                "y": 780,
                "width": 360,
                "height": 280,
                "type": "park",
            },
            "Bank": {
                "x": 2120,
                "y": 1080,
                "width": 260,
                "height": 180,
                "type": "bank",
            },
            "Plaza": {
                "x": 980,
                "y": 880,
                "width": 260,
                "height": 220,
                "type": "plaza",
            },
        }
        home_connectors = []
        for index, farmer in enumerate(self.farmer_names):
            row = index // 5
            col = index % 5
            x = 360 + col * 520
            y = 220 + row * 440
            locations[f"{farmer} Home"] = {
                "x": x,
                "y": y,
                "width": 220,
                "height": 180,
                "type": "home",
                "owner": farmer,
            }
            home_connectors.append(
                {
                    "from": f"{farmer} Home",
                    "points": [
                        {"x": x + 110, "y": y + 180},
                        {"x": x + 110, "y": market_center_y},
                    ],
                }
            )
        merchant_stalls = {}
        for index, merchant in enumerate(self.merchant_names):
            merchant_stalls[merchant] = {
                "x": 1490 + index * 72,
                "y": 930,
                "width": 56,
                "height": 56,
                "type": "stall",
                "owner": merchant,
            }
        biomes = [
            {
                "name": "North Lake",
                "x": 70,
                "y": 60,
                "width": 470,
                "height": 380,
                "type": "water",
                "color": 0x6AA8D8,
                "shape": "rounded_rect",
                "blocked": True,
            },
            {
                "name": "East Grove",
                "x": 2470,
                "y": 120,
                "width": 540,
                "height": 430,
                "type": "forest",
                "color": 0x688F4E,
                "shape": "ellipse",
                "blocked": True,
            },
            {
                "name": "South Ridge",
                "x": 2300,
                "y": 1360,
                "width": 650,
                "height": 540,
                "type": "mountain",
                "color": 0x8E8A7D,
                "shape": "rounded_rect",
                "blocked": True,
            },
            {
                "name": "West Orchard",
                "x": 110,
                "y": 1520,
                "width": 560,
                "height": 450,
                "type": "forest",
                "color": 0x5C8545,
                "shape": "ellipse",
                "blocked": True,
            },
            {
                "name": "Central Meadow",
                "x": 1240,
                "y": 520,
                "width": 760,
                "height": 220,
                "type": "meadow",
                "color": 0xD5D49C,
                "shape": "rounded_rect",
                "blocked": False,
            },
        ]
        roads = [
            {
                "name": "main_cross",
                "kind": "road",
                "width": 28,
                "points": [
                    {"x": 300, "y": market_center_y},
                    {"x": 2920, "y": market_center_y},
                ],
            },
            {
                "name": "civic_spine",
                "kind": "road",
                "width": 24,
                "points": [
                    {"x": 1110, "y": 520},
                    {"x": 1110, "y": 1450},
                ],
            },
            {
                "name": "market_to_park",
                "kind": "road",
                "width": 24,
                "points": [
                    {"x": 1770, "y": 990},
                    {"x": 1920, "y": 990},
                    {"x": 1920, "y": 920},
                ],
            },
            {
                "name": "market_to_bank",
                "kind": "road",
                "width": 24,
                "points": [
                    {"x": 1770, "y": 990},
                    {"x": 2250, "y": 990},
                    {"x": 2250, "y": 1170},
                ],
            },
            {
                "name": "plaza_to_market",
                "kind": "road",
                "width": 24,
                "points": [
                    {"x": 1240, "y": 990},
                    {"x": 1450, "y": 990},
                ],
            },
        ]
        for connector in home_connectors:
            roads.append(
                {
                    "name": connector["from"].lower().replace(" ", "_"),
                    "kind": "path",
                    "width": 18,
                    "points": connector["points"],
                }
            )
        road_nodes = {
            "market_center": {"x": market_center_x, "y": market_center_y},
            "plaza_gate": {"x": 1240, "y": 990},
            "park_gate": {"x": 1920, "y": 920},
            "bank_gate": {"x": 2250, "y": 1170},
        }
        for farmer in self.farmer_names:
            location = locations[f"{farmer} Home"]
            road_nodes[f"{farmer}_gate"] = {
                "x": location["x"] + location["width"] // 2,
                "y": market_center_y,
            }
        return {
            "width": world_width,
            "height": world_height,
            "locations": locations,
            "merchant_stalls": merchant_stalls,
            "biomes": biomes,
            "roads": roads,
            "road_nodes": road_nodes,
        }

    def _trait_value(self, rng: random.Random) -> int:
        return rng.randint(1, 20)

    def _generate_agent_profile(self, agent_name: str) -> Dict[str, Any]:
        rng = random.Random(f"profile:{agent_name}")
        role = self.agent_roles.get(agent_name, "resident")
        aesthetic_pool = [
            "cozy cottage",
            "minimal rustic",
            "scholarly clutter",
            "sunlit market chic",
            "ornate antique",
            "practical farmhouse",
        ]
        partner_types = [
            "gentle and attentive",
            "ambitious and witty",
            "steady and dependable",
            "artistic and emotionally expressive",
            "clever and playful",
            "calm but secretly daring",
        ]
        interests_pool = [
            "seed breeding",
            "festival cooking",
            "poetry nights",
            "house styling",
            "gossip gathering",
            "birdwatching",
            "furniture carving",
            "market arbitrage",
            "music in the plaza",
            "garden walks",
        ]
        traits = {
            "happiness": self._trait_value(rng),
            "flirtation": self._trait_value(rng),
            "evil": self._trait_value(rng),
            "age": self._trait_value(rng),
            "charisma": self._trait_value(rng),
            "wisdom": self._trait_value(rng),
            "intelligence": self._trait_value(rng),
            "strength": self._trait_value(rng),
            "determination": self._trait_value(rng),
            "creepy": self._trait_value(rng),
        }
        portrait_options = [
            "Boy",
            "Boy2",
            "Detective",
            "FarmerBoy",
            "Girl",
            "Girl2",
            "Glasses",
            "Goblin",
            "Kid1",
            "Kid2",
            "Knight",
            "Lady",
            "Lady2",
            "Luimberjack",
            "Punk",
            "Viking",
            "Wizard1",
            "Wizard2",
            "old_man",
            "old_man2",
        ]
        adult_years = 18 + traits["age"] * 2
        interests = rng.sample(interests_pool, k=3)
        aesthetic = aesthetic_pool[rng.randrange(len(aesthetic_pool))]
        partner_type = partner_types[rng.randrange(len(partner_types))]
        sprite_frame = (
            traits["age"] * 3
            + traits["charisma"] * 5
            + traits["evil"] * 7
            + traits["creepy"] * 11
            + traits["strength"] * 13
            + (17 if role == "merchant" else 0)
        ) % 100
        portrait_index = (
            traits["wisdom"] * 2
            + traits["intelligence"] * 3
            + traits["creepy"] * 5
            + traits["flirtation"] * 7
        ) % len(portrait_options)
        backstory = (
            f"{agent_name} is a {adult_years}-year-old {role} who grew up around the village and "
            f"learned to value {interests[0]}, {interests[1]}, and {interests[2]}. "
            f"They are known for a {aesthetic} look at home and usually search for a partner who is "
            f"{partner_type}. Their personality is shaped by happiness {traits['happiness']}/20, "
            f"charisma {traits['charisma']}/20, wisdom {traits['wisdom']}/20, intelligence {traits['intelligence']}/20, "
            f"determination {traits['determination']}/20, flirtation {traits['flirtation']}/20, evil {traits['evil']}/20, "
            f"strength {traits['strength']}/20, and creepy presence {traits['creepy']}/20."
        )
        return {
            "traits": traits,
            "adult_years": adult_years,
            "interests": interests,
            "partner_type": partner_type,
            "decoration_preference": aesthetic,
            "aesthetic_preference": aesthetic,
            "backstory": backstory,
            "sprite_frame": sprite_frame,
            "portrait_key": portrait_options[portrait_index],
        }

    def _pair_key(self, name_a: str, name_b: str) -> str:
        return "|".join(sorted([name_a, name_b]))

    def get_relationship(self, name_a: str, name_b: str) -> Dict[str, Any]:
        return self.relationship_status[self._pair_key(name_a, name_b)]

    def relationship_summary(self, viewer: str, other: str) -> str:
        if viewer == other:
            return "self"
        relation = self.get_relationship(viewer, other)
        return (
            f"status={relation['status']}, affection={relation['affection']}, "
            f"flirtation={relation['flirtation']}, trust={self.trust_scores[viewer].get(other, 50)}, "
            f"last={relation['last_interaction'] or 'none'}"
        )

    def get_current_partner(self, agent_name: str) -> str:
        for relation in self.relationship_status.values():
            if relation["status"] != "dating":
                continue
            if agent_name not in relation["agents"]:
                continue
            return relation["agents"][0] if relation["agents"][1] == agent_name else relation["agents"][1]
        return ""

    def relationship_compatibility(self, name_a: str, name_b: str) -> int:
        profile_a = self.agent_profiles.get(name_a, {})
        profile_b = self.agent_profiles.get(name_b, {})
        traits_a = profile_a.get("traits", {})
        traits_b = profile_b.get("traits", {})
        score = 40
        score += max(0, 10 - abs(traits_a.get("charisma", 10) - traits_b.get("charisma", 10)))
        score += max(0, 10 - abs(traits_a.get("creepy", 10) - traits_b.get("wisdom", 10)))
        score += max(0, 12 - abs(traits_a.get("flirtation", 10) - traits_b.get("flirtation", 10)))
        score += max(0, 10 - abs(traits_a.get("evil", 10) - traits_b.get("happiness", 10)))
        if profile_a.get("aesthetic_preference") == profile_b.get("aesthetic_preference"):
            score += 8
        if set(profile_a.get("interests", [])) & set(profile_b.get("interests", [])):
            score += 6
        if self.house_data.get(name_a, {}).get("tier") == "mansion":
            score += 10
        if self.house_data.get(name_b, {}).get("tier") == "mansion":
            score += 10
        return max(0, min(100, score))

    def update_relationship(
        self,
        name_a: str,
        name_b: str,
        *,
        status: Optional[str] = None,
        affection_delta: int = 0,
        flirtation_delta: int = 0,
        interaction: str = "",
    ) -> Dict[str, Any]:
        relation = self.get_relationship(name_a, name_b)
        relation["affection"] = max(0, min(100, relation["affection"] + affection_delta))
        relation["flirtation"] = max(0, min(100, relation["flirtation"] + flirtation_delta))
        if status is not None:
            relation["status"] = status
        if interaction:
            relation["last_interaction"] = interaction
            relation["history"].append(
                {"day": self.current_day_number, "interaction": interaction}
            )
            relation["history"] = relation["history"][-10:]
        return relation

    def get_house_beauty_score(self, farmer: str) -> int:
        house = self.house_data[farmer]
        profile = self.agent_profiles.get(farmer, {})
        decoration_score = len(house["decorations"]) * 6
        variety_score = len({entry["item"] for entry in house["decorations"]}) * 3
        critique_penalty = min(12, len(house["pending_critiques"]) * 2)
        aesthetic_bonus = 6 if profile.get("aesthetic_preference") in house["style_preference"] else 0
        mansion_bonus = 36 if house.get("tier") == "mansion" else 0
        return decoration_score + variety_score + aesthetic_bonus + mansion_bonus - critique_penalty

    def _seed_agent_memories(self) -> None:
        for agent in self.agents:
            profile = self.agent_profiles.get(agent.name, {})
            memory_lines = [
                "[Identity] " + profile.get("backstory", ""),
                "[Goals] Stay consistent with your interests, relationships, aesthetics, and long-term strategy.",
            ]
            agent.add_message_to_memory(
                [
                    Message(
                        content="\n".join(memory_lines),
                        sender="system",
                        receiver={agent.name},
                    )
                ]
            )

    def _initialize_house_and_plots(self, farmer: str, index: int) -> None:
        house_location = f"{farmer} Home"
        profile = self.agent_profiles.get(farmer, {})
        starter_decoration = [
            "plant_pot",
            "lamp",
            "bookshelf",
            "rug",
            "chair",
        ][index % 5]
        layout = [
            list("D...W"),
            list(".B..."),
            list("..T.."),
            list("....."),
            list("....X"),
        ]
        self._place_code(layout, self.decoration_catalog[starter_decoration]["code"], index % 5, 3)
        decoration_entry = {
            "item": starter_decoration,
            "x": index % 5,
            "y": 3,
        }
        self.house_data[farmer] = {
            "owner": farmer,
            "location": house_location,
            "width": 5,
            "height": 5,
            "tier": "house",
            "style_preference": profile.get("aesthetic_preference", "practical rustic storage"),
            "decorations": [decoration_entry],
            "layout": ["".join(row) for row in layout],
            "pending_critiques": [],
        }
        plot_number = 1
        for grid_y in range(8):
            for grid_x in range(8):
                plot_id = f"{farmer.lower()}_plot_{plot_number}"
                self.farm_plots[plot_id] = self._create_farm_plot(
                    plot_id,
                    farmer,
                    house_location,
                    grid_x=grid_x,
                    grid_y=grid_y,
                )
                plot_number += 1

    def _create_farm_plot(
        self,
        plot_id: str,
        owner: str,
        location: str,
        *,
        grid_x: int = 0,
        grid_y: int = 0,
    ) -> Dict[str, Any]:
        return {
            "id": plot_id,
            "owner": owner,
            "location": location,
            "grid_x": grid_x,
            "grid_y": grid_y,
            "status": "empty",
            "crop": "",
            "seed": "",
            "growth_stage": 0,
            "watered": False,
            "last_tended_by": "",
        }

    def _place_code(self, layout: List[List[str]], code: str, x: int, y: int) -> None:
        if 0 <= y < len(layout) and 0 <= x < len(layout[y]):
            if layout[y][x] == ".":
                layout[y][x] = code

    def _serialize_house(self, farmer: str) -> Dict[str, Any]:
        house = self.house_data[farmer]
        return {
            "owner": farmer,
            "location": house["location"],
            "width": house["width"],
            "height": house["height"],
            "tier": house.get("tier", "house"),
            "style_preference": house["style_preference"],
            "decorations": list(house["decorations"]),
            "layout_code": " / ".join(house["layout"]),
            "pending_critiques": list(house["pending_critiques"]),
        }

    def get_world_state(self) -> Dict[str, Any]:
        return {
            "time": self.time.isoformat(),
            "day": self.time.date().isoformat(),
            "agent_order": [agent.name for agent in self.agents],
            "agent_roles": self.agent_roles,
            "locations": self.get_agent_to_location(),
            "balances": self.balances,
            "inventories": self.inventories,
            "merchant_profit": {
                merchant: self.get_estimated_profit(merchant) for merchant in self.merchant_names
            },
            "bank_accounts": self.bank_accounts,
            "farm_plots": self.farm_plots,
            "houses": {
                farmer: self._serialize_house(farmer) for farmer in self.farmer_names
            },
            "supply_prices": self.supply_prices,
            "crop_wholesale_prices": self.crop_wholesale_prices,
            "catalog": {
                "seed_count": len(self.seed_catalog),
                "decoration_count": len(self.decoration_catalog),
                "seeds": self.seed_catalog,
                "decorations": self.decoration_catalog,
                "crops": self.crop_catalog,
            },
            "daily_reports": list(self.daily_reports),
            "latest_daily_report": self.daily_reports[-1] if self.daily_reports else None,
            "daily_action_limit": self.actions_per_day,
            "actions_remaining": self.actions_remaining,
            "world_layout": self.world_layout,
            "day_number": self.current_day_number,
            "day_limit": self.simulation_day_limit,
            "mayor": self.mayor,
            "election_state": self.election_state,
            "agent_profiles": self.agent_profiles,
            "relationship_status": self.relationship_status,
            "introductions": {
                agent: sorted(list(known_people))
                for agent, known_people in self.introductions.items()
            },
            "pending_conversations": self.pending_conversations,
            "conversation_logs": list(self.conversation_logs),
            "action_logs": list(self.action_logs),
            "agent_action_history": {
                agent: list(entries)
                for agent, entries in self.agent_action_history.items()
            },
            "agent_conversation_history": {
                agent.name: [
                    entry
                    for entry in self.conversation_logs
                    if entry.get("from") == agent.name or entry.get("to") == agent.name
                ]
                for agent in self.agents
            },
        }

    def refresh_supply_prices(self, force: bool = False) -> None:
        current_day = self.time.date().isoformat()
        if not force and current_day == self.day_key:
            return
        self.day_key = current_day
        self.supply_prices = {
            item: meta["base_price"] for item, meta in self.seed_catalog.items()
        }
        self.supply_prices.update(
            {item: meta["base_price"] for item, meta in self.decoration_catalog.items()}
        )
        self.crop_wholesale_prices = {
            crop: meta["base_wholesale_price"] for crop, meta in self.crop_catalog.items()
        }

    def get_estimated_profit(self, merchant: str) -> int:
        baseline = 1000
        inventory_value = 0
        for item, quantity in self.inventories.get(merchant, {}).items():
            if item in self.crop_wholesale_prices:
                inventory_value += self.crop_wholesale_prices[item] * quantity
            else:
                inventory_value += self.supply_prices.get(item, 0) * quantity
        return self.balances.get(merchant, 0) + inventory_value - baseline

    def get_outstanding_loan(self, agent_name: str) -> int:
        return int(self.bank_accounts.get(agent_name, {}).get("principal", 0))

    def record_bank_entry(self, agent_name: str, event: str, amount: int, *, debt_after: int) -> None:
        account = self.bank_accounts.setdefault(agent_name, {"principal": 0, "history": []})
        account["history"].append(
            {
                "day": self.current_day_number,
                "time": self.time.isoformat(),
                "event": event,
                "amount": amount,
                "debt_after": debt_after,
            }
        )

    def compound_loans(self) -> None:
        for agent_name, account in self.bank_accounts.items():
            principal = int(account.get("principal", 0))
            if principal <= 0:
                continue
            grown = (principal * 105 + 99) // 100
            account["principal"] = grown
            self.record_bank_entry(
                agent_name,
                "interest",
                grown - principal,
                debt_after=grown,
            )
            self.pending_events.setdefault(agent_name, []).append(
                f"Your bank debt compounded by 5% overnight and is now {grown} coins."
            )

    def generate_daily_report(self) -> Dict[str, Any]:
        merchant_rankings = sorted(
            [
                {
                    "merchant": merchant,
                    "profit": self.get_estimated_profit(merchant),
                    "balance": self.balances.get(merchant, 0),
                    "inventory": dict(self.inventories.get(merchant, {})),
                }
                for merchant in self.merchant_names
            ],
            key=lambda item: item["profit"],
            reverse=True,
        )
        farmer_rankings = sorted(
            [
                {
                    "farmer": farmer,
                    "balance": self.balances.get(farmer, 0),
                    "inventory": dict(self.inventories.get(farmer, {})),
                }
                for farmer in self.farmer_names
            ],
            key=lambda item: item["balance"],
            reverse=True,
        )
        return {
            "day": self.time.date().isoformat(),
            "day_number": self.current_day_number,
            "merchant_rankings": merchant_rankings,
            "farmer_rankings": farmer_rankings[:5],
            "mayor": self.mayor,
            "seed_prices": {
                item: self.supply_prices[item]
                for item in sorted(self.seed_catalog.keys())
            },
            "decoration_prices": {
                item: self.supply_prices[item]
                for item in sorted(self.decoration_catalog.keys())
            },
            "crop_prices": {
                item: self.crop_wholesale_prices[item]
                for item in sorted(self.crop_catalog.keys())
            },
        }

    def get_agent_to_location(self) -> Dict[str, str]:
        ret = {}
        for location, agent_names in self.locations_to_agents.items():
            for agent in agent_names:
                ret[agent] = location
        return ret

    def get_agents_in_location(self, location: str) -> List[str]:
        return sorted(self.locations_to_agents.get(location, set()))

    def spend_action(self, agent_name: str, amount: int = 1) -> bool:
        remaining = self.actions_remaining.get(agent_name, self.actions_per_day)
        if remaining < amount:
            return False
        self.actions_remaining[agent_name] = remaining - amount
        return True

    def is_action_limited(self, agent_name: str, action_name: str) -> bool:
        if self.agent_roles.get(agent_name) == "merchant":
            return False
        if action_name == "MoveTo":
            return False
        return True

    def can_take_action(self, agent_name: str, action_name: str) -> bool:
        if not self.is_action_limited(agent_name, action_name):
            return True
        return self.actions_remaining.get(agent_name, self.actions_per_day) > 0

    def spend_action_for(self, agent_name: str, action_name: str) -> bool:
        if not self.is_action_limited(agent_name, action_name):
            return True
        return self.spend_action(agent_name, 1)

    def day_complete(self) -> bool:
        tracked_agents = [
            agent.name
            for agent in self.agents
            if self.agent_roles.get(agent.name) != "merchant"
        ]
        return tracked_agents != [] and all(
            self.actions_remaining.get(agent_name, self.actions_per_day) <= 0
            for agent_name in tracked_agents
        )

    def get_location_size(self, location: str) -> int:
        if location.endswith(" Home"):
            return 25
        if location == "Market":
            return 64
        if location == "Park":
            return 100
        if location == "Plaza":
            return 81
        return 49

    def get_house_owner(self, location: str) -> Optional[str]:
        for farmer, house in self.house_data.items():
            if house["location"] == location:
                return farmer
        return None

    def normalize_agent_reference(self, value: str, *, role: str = "") -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        if raw in self.agent_roles:
            if role and self.agent_roles.get(raw) != role:
                return ""
            return raw
        compact = re.sub(r"[^a-z0-9]+", "", raw.lower())
        for agent_name, agent_role in self.agent_roles.items():
            if role and agent_role != role:
                continue
            candidate = re.sub(r"[^a-z0-9]+", "", agent_name.lower())
            if compact == candidate:
                return agent_name
        match = re.search(r"(farmer|merchant)\s*0*([0-9]{1,2})", raw.lower())
        if match:
            candidate = f"{match.group(1).capitalize()}{int(match.group(2)):02d}"
            if candidate in self.agent_roles and (not role or self.agent_roles.get(candidate) == role):
                return candidate
        return ""

    def normalize_location(self, value: str, *, sender: str = "") -> str:
        raw = str(value or "").strip().strip("\"'`.,!?;:")
        if not raw:
            return ""
        if raw in self.locations_to_agents:
            return raw
        lowered = raw.lower()
        aliases = {
            "market": "Market",
            "the market": "Market",
            "bank": "Bank",
            "the bank": "Bank",
            "plaza": "Plaza",
            "the plaza": "Plaza",
            "park": "Park",
            "the park": "Park",
            "my home": f"{sender} Home" if sender else "",
            "my house": f"{sender} Home" if sender else "",
            "home": f"{sender} Home" if sender else "",
        }
        alias = aliases.get(lowered, "")
        if alias in self.locations_to_agents:
            return alias
        agent_name = self.normalize_agent_reference(raw)
        if agent_name and f"{agent_name} Home" in self.locations_to_agents:
            return f"{agent_name} Home"
        match = re.search(r"(farmer)\s*0*([0-9]{1,2}).*home", lowered)
        if match:
            candidate = f"Farmer{int(match.group(2)):02d} Home"
            if candidate in self.locations_to_agents:
                return candidate
        return ""

    def normalize_plot_reference(self, value: str) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        if raw in self.farm_plots:
            return raw
        compact = re.sub(r"[^a-z0-9]+", "", raw.lower())
        for plot_id in self.farm_plots:
            if compact == re.sub(r"[^a-z0-9]+", "", plot_id.lower()):
                return plot_id
        match = re.search(r"farmer\s*0*([0-9]{1,2}).*plot\s*([0-9]{1,2})", raw.lower())
        if match:
            candidate = f"farmer{int(match.group(1)):02d}_plot_{match.group(2)}"
            if candidate in self.farm_plots:
                return candidate
        return ""

    def normalize_plot_references(self, values: List[str]) -> List[str]:
        normalized: List[str] = []
        seen = set()
        for value in values:
            plot_id = self.normalize_plot_reference(value)
            if plot_id and plot_id not in seen:
                normalized.append(plot_id)
                seen.add(plot_id)
        return normalized

    def normalize_seed(self, value: str) -> str:
        value = value.strip().lower().replace(" ", "_")
        if value in self.seed_catalog:
            return value
        seed_candidate = f"{value}_seed"
        if seed_candidate in self.seed_catalog:
            return seed_candidate
        return value

    def get_seed_names(self) -> List[str]:
        return sorted(self.seed_catalog.keys())

    def get_decoration_names(self) -> List[str]:
        return sorted(self.decoration_catalog.keys())

    def get_crop_names(self) -> List[str]:
        return sorted(self.crop_catalog.keys())

    def can_use_busy_merchant_trade(self, farmer: str, merchant: str) -> bool:
        if self.agent_roles.get(farmer) != "farmer" or self.agent_roles.get(merchant) != "merchant":
            return False
        return self.has_introduced(farmer, merchant)

    def get_owned_plots(self, farmer: str) -> List[Dict[str, Any]]:
        return [
            plot
            for plot in self.farm_plots.values()
            if plot["owner"] == farmer
        ]

    def choose_plot_for_action(self, farmer: str, action: str) -> str:
        owned = self.get_owned_plots(farmer)
        if not owned:
            return ""
        preferred_statuses = {
            "ToilSoil": {"empty"},
            "Plant": {"tilled"},
            "Water": {"planted", "sprout"},
            "Harvest": {"mature"},
        }
        statuses = preferred_statuses.get(action, set())
        for plot in owned:
            if plot["status"] in statuses:
                return str(plot["id"])
        return str(owned[0]["id"])

    def choose_plots_for_action(self, farmer: str, action: str, limit: int = 4) -> List[str]:
        owned = self.get_owned_plots(farmer)
        if not owned:
            return []
        preferred_statuses = {
            "ToilSoil": {"empty"},
            "Plant": {"tilled"},
            "Water": {"planted", "sprout"},
            "Harvest": {"mature"},
        }
        statuses = preferred_statuses.get(action, set())
        chosen = [
            str(plot["id"])
            for plot in owned
            if not statuses or plot["status"] in statuses
        ][:limit]
        if chosen:
            return chosen
        return [str(plot["id"]) for plot in owned[:limit]]

    def choose_seed_for_farmer(self, farmer: str) -> str:
        inventory = self.inventories.get(farmer, {})
        available = [
            item for item, quantity in inventory.items()
            if quantity > 0 and item in self.seed_catalog
        ]
        if not available:
            return ""
        available.sort(key=lambda item: (self.seed_catalog[item]["base_price"], item))
        return available[0]

    def get_merchant_offer_summary(self, merchant: str, limit: int = 6) -> str:
        inventory = self.inventories.get(merchant, {})
        offerable = []
        for item, quantity in inventory.items():
            if quantity <= 0:
                continue
            cost_basis = self.merchant_cost_basis.get(merchant, {}).get(
                item,
                float(self.supply_prices.get(item, 0)),
            )
            minimum_price = max(1, int(cost_basis) + 1)
            offerable.append((item, quantity, minimum_price))
        offerable.sort(key=lambda entry: (entry[2], entry[0]))
        return ", ".join(
            f"{item} x{quantity} (offer >= {minimum_price})"
            for item, quantity, minimum_price in offerable[:limit]
        ) or "no visible stock"

    def catalog_preview(self, catalog_type: str, limit: int = 8) -> str:
        if catalog_type == "seed":
            items = sorted(
                self.seed_catalog.items(),
                key=lambda item: (item[1]["base_price"], item[0]),
            )[:limit]
            return ", ".join(f"{name}:{meta['base_price']}" for name, meta in items)
        if catalog_type == "decoration":
            items = sorted(
                self.decoration_catalog.items(),
                key=lambda item: (item[1]["base_price"], item[0]),
            )[:limit]
            return ", ".join(f"{name}:{meta['base_price']}" for name, meta in items)
        items = sorted(
            self.crop_catalog.items(),
            key=lambda item: (item[1]["base_wholesale_price"], item[0]),
        )[:limit]
        return ", ".join(f"{name}:{meta['base_wholesale_price']}" for name, meta in items)

    def get_plot_owner(self, plot_id: str) -> str:
        return self.farm_plots[plot_id]["owner"]

    def inventory_count(self, agent_name: str, item: str) -> int:
        return self.inventories.get(agent_name, {}).get(item, 0)

    def add_inventory(self, agent_name: str, item: str, quantity: int) -> None:
        if quantity <= 0:
            return
        inventory = self.inventories.setdefault(agent_name, {})
        inventory[item] = inventory.get(item, 0) + quantity

    def remove_inventory(self, agent_name: str, item: str, quantity: int) -> bool:
        if quantity <= 0:
            return False
        inventory = self.inventories.setdefault(agent_name, {})
        if inventory.get(item, 0) < quantity:
            return False
        inventory[item] -= quantity
        if inventory[item] == 0:
            del inventory[item]
        return True

    def sanitize_agent_resources(self, agent_name: str) -> None:
        self.balances[agent_name] = max(0, int(self.balances.get(agent_name, 0)))
        inventory = self.inventories.setdefault(agent_name, {})
        invalid_items = [item for item, qty in inventory.items() if int(qty) <= 0]
        for item in invalid_items:
            del inventory[item]

    def sanitize_all_resources(self) -> None:
        for agent_name in list(self.balances.keys()):
            self.sanitize_agent_resources(agent_name)

    def record_event(self, agent_names: Set[str], text: str) -> None:
        for agent_name in agent_names:
            self.pending_events.setdefault(agent_name, []).append(text)

    def get_pending_events(self, agent_name: str) -> List[str]:
        return list(self.pending_events.get(agent_name, []))

    def note_introduction(self, name_a: str, name_b: str) -> None:
        if name_a == name_b:
            return
        self.introductions.setdefault(name_a, set()).add(name_b)
        self.introductions.setdefault(name_b, set()).add(name_a)

    def has_introduced(self, name_a: str, name_b: str) -> bool:
        return name_b in self.introductions.get(name_a, set())

    def get_known_contacts(self, agent_name: str) -> List[str]:
        return sorted(list(self.introductions.get(agent_name, set())))

    def get_known_contact_locations(self, agent_name: str) -> Dict[str, str]:
        agent_to_location = self.get_agent_to_location()
        return {
            other: agent_to_location.get(other, "unknown")
            for other in self.get_known_contacts(agent_name)
        }

    def get_pair_conversation_history(self, name_a: str, name_b: str, limit: int = 4) -> List[Dict[str, Any]]:
        pair_key = self._pair_key(name_a, name_b)
        return [
            entry for entry in self.conversation_logs
            if entry.get("pair") == pair_key
        ][-limit:]

    def get_pending_conversations(self, agent_name: str) -> List[Dict[str, Any]]:
        return list(self.pending_conversations.get(agent_name, []))

    def _remove_pending_conversation(self, receiver: str, sender: str) -> None:
        entries = self.pending_conversations.setdefault(receiver, [])
        self.pending_conversations[receiver] = [
            entry for entry in entries if entry.get("from") != sender
        ]

    def register_conversation_turn(
        self,
        sender: str,
        receiver: str,
        text: str,
        *,
        location: str,
    ) -> None:
        clean_text = text.strip()
        if not clean_text:
            return
        self.note_introduction(sender, receiver)
        self._remove_pending_conversation(sender, receiver)
        self.pending_conversations.setdefault(receiver, []).append(
            {
                "from": sender,
                "text": clean_text,
                "location": location,
                "day": self.current_day_number,
                "time": self.time.isoformat(),
            }
        )
        self.pending_conversations[receiver] = self.pending_conversations[receiver][-6:]
        self.conversation_logs.append(
            {
                "day": self.current_day_number,
                "time": self.time.isoformat(),
                "location": location,
                "from": sender,
                "to": receiver,
                "text": clean_text,
                "pair": self._pair_key(sender, receiver),
            }
        )

    def record_action_log(
        self,
        sender: str,
        action: str,
        summary: str,
        *,
        location: str = "",
        status: str = "applied",
    ) -> None:
        entry = {
            "day": self.current_day_number,
            "time": self.time.isoformat(),
            "sender": sender,
            "agent": sender,
            "action": action,
            "summary": summary,
            "details": summary,
            "location": location or self.get_agent_to_location().get(sender, ""),
            "status": status,
        }
        self.action_logs.append(entry)
        self.agent_action_history.setdefault(sender, []).append(entry)

    def update_trust(self, target: str, subject: str, delta: int) -> int:
        if target == subject:
            return 100
        current = self.trust_scores[target].get(subject, 50)
        current = max(0, min(100, current + delta))
        self.trust_scores[target][subject] = current
        return current

    def get_house_summary(self, farmer: str) -> str:
        house = self.house_data[farmer]
        decorations = ", ".join(
            f"{entry['item']}@({entry['x']},{entry['y']})" for entry in house["decorations"]
        )
        if decorations == "":
            decorations = "none"
        tier = house.get("tier", "house")
        return (
            f"{farmer}'s {tier} is {house['width']}x{house['height']} with style "
            f"{house['style_preference']}. Layout code: {' / '.join(house['layout'])}. "
            f"Decorations: {decorations}. Farm grid: 8x8."
        )

    def upgrade_house_to_mansion(self, farmer: str) -> bool:
        house = self.house_data.get(farmer)
        if not house or house.get("tier") == "mansion":
            return False
        house["tier"] = "mansion"
        house["style_preference"] = f"mansion {house['style_preference']}"
        for other in self.farmer_names:
            if other == farmer:
                continue
            self.update_trust(other, farmer, -6)
            self.pending_events.setdefault(other, []).append(
                f"{farmer} upgraded to a mansion. It looks impressive, but it may invite resentment and sabotage."
            )
        self.pending_events.setdefault(farmer, []).append(
            "Your home is now a mansion. You are more attractive and more likely to be mayor, but neighbors may resent you and target your farm."
        )
        return True

    def find_empty_house_slot(self, farmer: str) -> Optional[tuple]:
        house = self.house_data[farmer]
        reserved_codes = {"D", "W", "B", "T", "X"}
        for y, row in enumerate(house["layout"]):
            for x, cell in enumerate(row):
                if cell == ".":
                    return (x, y)
                if cell not in reserved_codes:
                    continue
        return None

    def place_decoration(self, farmer: str, item: str, x: Optional[int], y: Optional[int]) -> bool:
        house = self.house_data[farmer]
        layout = [list(row) for row in house["layout"]]
        code = self.decoration_catalog[item]["code"]
        target = (x, y) if x is not None and y is not None else self.find_empty_house_slot(farmer)
        if target is None:
            return False
        tx, ty = target
        if ty < 0 or ty >= len(layout) or tx < 0 or tx >= len(layout[ty]):
            return False
        if layout[ty][tx] != ".":
            return False
        layout[ty][tx] = code
        house["layout"] = ["".join(row) for row in layout]
        house["decorations"].append({"item": item, "x": tx, "y": ty})
        return True

    def is_theft_detected(self, thief: str, victim: str, location: str) -> bool:
        witnesses = [agent for agent in self.get_agents_in_location(location) if agent != thief]
        if not witnesses:
            return False
        density = len(witnesses) / max(1, self.get_location_size(location))
        return victim in witnesses and density >= 0.04

    def advance_farming(self) -> None:
        for plot in self.farm_plots.values():
            if plot["status"] not in {"planted", "sprout"}:
                continue
            if not plot["watered"]:
                continue
            seed_meta = self.seed_catalog.get(plot["seed"])
            if seed_meta is None:
                continue
            plot["growth_stage"] += 1
            plot["watered"] = False
            if plot["growth_stage"] >= seed_meta["growth_turns"]:
                plot["status"] = "mature"
            elif plot["growth_stage"] >= 1:
                plot["status"] = "sprout"

    def should_sleep(self) -> bool:
        return self.day_complete() or self.time.time() >= datetime.time(22, 0, 0)

    def maybe_start_election(self) -> None:
        if self.current_day_number % 5 != 0:
            return
        self.election_state = {
            "active": True,
            "day": self.current_day_number,
            "votes": {},
            "history": self.election_state.get("history", []),
            "winner": "",
        }
        self.record_event(
            {agent.name for agent in self.agents},
            "A mayoral election has begun. Consider who deserves the role based on the most impressive home.",
        )

    def maybe_finalize_election(self, *, force_plurality: bool = False) -> None:
        if not self.election_state.get("active"):
            return
        votes = self.election_state.get("votes", {})
        if not votes:
            return
        tally: Dict[str, int] = {}
        for candidate in votes.values():
            tally[candidate] = tally.get(candidate, 0) + 1
        majority = len(self.agents) // 2 + 1
        winner, count = max(tally.items(), key=lambda item: item[1])
        if count < majority and not force_plurality:
            return
        self.mayor = winner
        self.election_state["active"] = False
        self.election_state["winner"] = winner
        self.election_state["history"].append(
            {"day": self.current_day_number, "winner": winner, "votes": dict(votes)}
        )
        self.election_state["history"] = self.election_state["history"][-6:]
        result_text = (
            f"{winner} won the mayoral election with the most votes after the election timed out."
            if count < majority
            else f"{winner} won the mayoral election with a majority vote."
        )
        self.record_event(
            {agent.name for agent in self.agents},
            result_text,
        )

    def sleep_until_next_day(self) -> None:
        election_day = self.election_state.get("day")
        if (
            self.election_state.get("active")
            and election_day is not None
            and self.current_day_number > int(election_day)
        ):
            self.maybe_finalize_election(force_plurality=True)
        self.daily_reports.append(self.generate_daily_report())
        self.current_day_number += 1
        next_date = self.time.date() + datetime.timedelta(days=1)
        self.time = datetime.datetime.combine(next_date, datetime.time(8, 0, 0))
        self.refresh_supply_prices(force=True)
        self.compound_loans()
        for events in self.pending_events.values():
            events.clear()
        for agent_name in self.actions_remaining:
            unused_actions = self.actions_remaining.get(agent_name, self.actions_per_day)
            self.actions_remaining[agent_name] = self.actions_per_day
            self.pending_events.setdefault(agent_name, []).append(
                f"You slept, reflected on the day, and woke up ready for a new schedule. {unused_actions} unused actions were lost overnight."
            )
        self.maybe_start_election()

    def advance_daily_systems(self) -> None:
        self.refresh_supply_prices()

    async def step(
        self,
        is_player: bool = False,
        player_content: str = None,
        receiver: str = None,
        receiver_id: Optional[int] = None,
        agent_ids: Optional[List[int]] = None,
    ) -> List[Message]:
        if is_player:
            return await self._respond_to_player(player_content, receiver, receiver_id)
        return await self._routine_step(agent_ids)

    async def _routine_step(self, agent_ids) -> List[Message]:
        self.rule.update_visible_agents(self)
        env_descriptions = self.rule.get_env_description(self)
        messages = await asyncio.gather(
            *[self.agents[i].astep(env_descriptions[i]) for i in agent_ids]
        )
        selected_messages = self.rule.select_message(self, messages)
        self.last_messages = selected_messages
        self.rule.update_memory(self)
        self.print_messages(selected_messages)

        self.cnt_turn += 1
        self.advance_farming()
        if self.should_sleep():
            self.sleep_until_next_day()
        else:
            self.time += datetime.timedelta(minutes=5)
            self.advance_daily_systems()
        return selected_messages

    async def _respond_to_player(
        self,
        player_content: str = None,
        receiver: str = None,
        receiver_id: Optional[int] = None,
    ) -> List[Message]:
        if receiver_id is None:
            for agent in self.agents:
                if agent.name == receiver:
                    receiver_id = agent.agent_id
                    break
        agent_ids = [receiver_id]
        agent_name = receiver
        player_message = Message(
            sender="Brenden", content=player_content, receiver=[agent_name]
        )

        self.rule.update_visible_agents(self)
        env_descriptions = self.rule.get_env_description(self, player_content)
        messages = await asyncio.gather(
            *[self.agents[i].astep(env_descriptions[i]) for i in agent_ids]
        )

        self.last_messages = [player_message, *messages]
        self.rule.update_memory(self)
        self.print_messages(messages)

        self.cnt_turn += 1
        self.advance_farming()
        if self.should_sleep():
            self.sleep_until_next_day()
        else:
            self.time += datetime.timedelta(minutes=5)
            self.advance_daily_systems()
        return messages

    def update_state(self, agent_location: Dict[str, str]):
        current_locations = self.get_agent_to_location()
        for agent_name, location in agent_location.items():
            original_location = current_locations.get(agent_name)
            if original_location and agent_name in self.locations_to_agents[original_location]:
                self.locations_to_agents[original_location].remove(agent_name)
            if location in self.locations_to_agents:
                self.locations_to_agents[location].add(agent_name)

    def print_messages(self, messages: List[Message]) -> None:
        for message in messages:
            if message is not None:
                logger.info(f"{message.sender}: {message.content}")

    def reset(self) -> None:
        self.cnt_turn = 0
        self.rule.reset()
        self.initialize_simulation_state()
        for agent in self.agents:
            agent.reset()

    def is_done(self) -> bool:
        return self.cnt_turn >= self.max_turns or self.current_day_number > self.simulation_day_limit
