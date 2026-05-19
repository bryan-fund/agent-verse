from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, List

from . import describer_registry as DescriberRegistry
from .base import BaseDescriber

if TYPE_CHECKING:
    from agentverse.environments.pokemon import PokemonEnvironment


@DescriberRegistry.register("pokemon")
class PokemonDescriber(BaseDescriber):
    def _format_inventory(self, inventory) -> str:
        if not inventory:
            return "empty"
        items = sorted(inventory.items())
        visible = ", ".join(f"{item} x{qty}" for item, qty in items[:6])
        if len(items) > 6:
            visible += f", +{len(items) - 6} more"
        return visible

    def _format_plots(self, environment: "PokemonEnvironment", owner: str) -> str:
        counts = {"empty": 0, "tilled": 0, "planted": 0, "sprout": 0, "mature": 0}
        crop_samples = []
        for plot in environment.farm_plots.values():
            if plot["owner"] != owner:
                continue
            status = plot.get("status", "empty")
            counts[status] = counts.get(status, 0) + 1
            if plot.get("crop") and len(crop_samples) < 3:
                watered_text = " watered" if plot.get("watered") else ""
                crop_samples.append(f"{plot['id']}={plot['crop']}:{status}{watered_text}")
        summary = ", ".join(f"{status}:{count}" for status, count in counts.items() if count > 0)
        if crop_samples:
            summary += ". Active tiles: " + "; ".join(crop_samples)
        return summary or "no plots"

    def _format_trust(self, environment: "PokemonEnvironment", agent_name: str, nearby_agents: List[str]) -> str:
        if not nearby_agents:
            return "none"
        return ", ".join(
            f"{other}:{environment.trust_scores[agent_name].get(other, 50)}"
            for other in nearby_agents
        )

    def _format_relationships(
        self, environment: "PokemonEnvironment", agent_name: str, nearby_agents: List[str]
    ) -> str:
        if not nearby_agents:
            return "none nearby"
        return " | ".join(
            f"{other}: {environment.relationship_summary(agent_name, other)}"
            for other in nearby_agents[:3]
        )

    def _format_pending_conversations(
        self, environment: "PokemonEnvironment", agent_name: str
    ) -> str:
        pending = environment.get_pending_conversations(agent_name)
        if not pending:
            return ""
        return " | ".join(
            f"{entry['from']} at {entry['location']}: {entry['text']}"
            for entry in pending[-2:]
        )

    def _format_known_contacts(
        self, environment: "PokemonEnvironment", agent_name: str, location: str
    ) -> str:
        contacts = environment.get_known_contact_locations(agent_name)
        if not contacts:
            return ""
        visible = [
            f"{name} at {other_location}"
            for name, other_location in contacts.items()
            if other_location and other_location != location
        ]
        return ", ".join(visible[:4])

    def _format_recent_conversations(
        self, environment: "PokemonEnvironment", agent_name: str, nearby_agents: List[str]
    ) -> str:
        if not nearby_agents:
            return ""
        snippets = []
        for other in nearby_agents[:2]:
            history = environment.get_pair_conversation_history(agent_name, other, limit=1)
            if not history:
                continue
            snippets.append(f"{other}: {history[-1]['text']}")
        return " | ".join(snippets)

    def _format_recent_actions(self, environment: "PokemonEnvironment", agent_name: str) -> str:
        history = environment.agent_action_history.get(agent_name, [])
        if not history:
            return ""
        return " | ".join(
            f"{entry['action']} ({entry.get('status', 'applied')}): {entry['summary']}"
            for entry in history[-2:]
        )

    def _format_visible_merchant_stock(
        self, environment: "PokemonEnvironment", location: str
    ) -> str:
        merchants = [
            agent_name
            for agent_name in environment.get_agents_in_location(location)
            if environment.agent_roles.get(agent_name) == "merchant"
        ]
        if not merchants:
            return ""
        return " | ".join(
            f"{merchant}: {environment.get_merchant_offer_summary(merchant)}"
            for merchant in merchants[:3]
        )

    def get_env_description(
        self,
        environment: "PokemonEnvironment",
        player_content: str = "",
    ) -> List[str]:
        time = environment.time
        if player_content != "":
            description = ""
            description += f"It is now {time}. Brendan is talking to you.\n"
            description += f"[Brendan]: {player_content}\n"
            return [description for _ in range(len(environment.agents))]

        agent_to_location = environment.get_agent_to_location()
        descriptions = []
        for agent in environment.agents:
            if agent.name not in agent_to_location:
                descriptions.append("")
                continue

            location = agent_to_location[agent.name]
            role = environment.agent_roles.get(agent.name, "resident")
            others = deepcopy(environment.locations_to_agents[location])
            others.discard(agent.name)
            others = sorted(list(others))
            profile = environment.agent_profiles.get(agent.name, {})

            description = f"It is now {time}. You are {agent.name}, a {role}, at {location}."
            if others:
                description += f" Others here: {', '.join(others)}."
            else:
                description += " You are alone here."

            description += (
                f" Balance: {environment.balances.get(agent.name, 0)}."
                f" Debt: {environment.get_outstanding_loan(agent.name)}."
                f" Inventory: {self._format_inventory(environment.inventories.get(agent.name, {}))}."
                f" Trust here: {self._format_trust(environment, agent.name, others)}."
                f" Relationships here: {self._format_relationships(environment, agent.name, others)}."
            )
            if role == "merchant":
                description += (
                    " Action budget: exempt."
                    " Stay at Market, maintain stock, and handle many customers in parallel."
                )
            else:
                description += (
                    f" Actions left today: {environment.actions_remaining.get(agent.name, environment.actions_per_day)}/{environment.actions_per_day}."
                )
            description += (
                f" Day {environment.current_day_number}/{environment.simulation_day_limit}."
                f" Interests: {', '.join(profile.get('interests', []))}."
                f" Preferred partner type: {profile.get('partner_type', 'unknown')}."
                f" Decoration and aesthetic preference: {profile.get('aesthetic_preference', 'unknown')}."
            )
            current_partner = environment.get_current_partner(agent.name)
            if current_partner:
                description += f" You are currently dating {current_partner}."

            pending_events = environment.get_pending_events(agent.name)
            if pending_events:
                description += " Recent notices: " + " | ".join(pending_events[-2:]) + "."

            pending_conversations = self._format_pending_conversations(environment, agent.name)
            if pending_conversations:
                description += (
                    " Pending replies: "
                    + pending_conversations
                    + "."
                )

            known_contacts = self._format_known_contacts(environment, agent.name, location)
            if known_contacts:
                description += (
                    " Known contacts elsewhere: "
                    + known_contacts
                    + "."
                )

            recent_conversations = self._format_recent_conversations(environment, agent.name, others)
            if recent_conversations:
                description += " Recent nearby dialogue: " + recent_conversations + "."

            recent_actions = self._format_recent_actions(environment, agent.name)
            if recent_actions:
                description += " Recent actions: " + recent_actions + "."

            if role == "merchant":
                description += (
                    f" Your estimated profit is {environment.get_estimated_profit(agent.name)} coins."
                    f" Seed floor: {environment.catalog_preview('seed')}."
                    f" Decor floor: {environment.catalog_preview('decoration')}."
                    f" Crop wholesale sample: {environment.catalog_preview('crop')}."
                )
            elif role == "farmer":
                description += (
                    f" Your home plots: {self._format_plots(environment, agent.name)}."
                    " Crop actions may target up to 4 tiles at once with a plots list."
                    " Actions: Wait, MoveTo, ToilSoil, Plant, Water, Harvest, BuyFromMerchant, "
                    "SellToMerchant, Trade, TakeLoan, RepayLoan, UpgradeHouse, DecorateHome, InspectHome, CritiqueHome, StealCrop."
                )
                if location == f"{agent.name} Home":
                    description += " This is your house. " + environment.get_house_summary(agent.name)
                else:
                    owner = environment.get_house_owner(location)
                    if owner is not None:
                        description += (
                            f" You are visiting {owner}'s house. "
                            + environment.get_house_summary(owner)
                        )

                pending_critiques = environment.house_data.get(agent.name, {}).get(
                    "pending_critiques", []
                )
                if pending_critiques:
                    description += " Pending critiques on your house: " + " | ".join(
                        f"{entry['from']}({entry['trust']}): {entry['text']}"
                        for entry in pending_critiques[-3:]
                    ) + "."
                if environment.house_data.get(agent.name, {}).get("tier") == "mansion":
                    description += (
                        " Your mansion raises attractiveness and mayor odds, but also resentment and sabotage risk."
                    )
                if location == "Market":
                    stock = self._format_visible_merchant_stock(environment, location)
                    if stock:
                        description += " Visible merchant stock: " + stock + "."

            if environment.election_state.get("active"):
                description += (
                    " Election active."
                    " Vote from scratch on the best-looking house."
                    " If you vote, use VoteForMayor with exactly one candidate."
                    f" Current mayor is {environment.mayor or 'none'}."
                )
            elif environment.mayor:
                description += f" The current mayor is {environment.mayor}."

            description += (
                " Move only to exact canonical locations: Market, Bank, Park, Plaza, or FarmerXX Home."
                " Movement is free; non-merchants have 30 counted actions from 08:00 to 22:00 and unused actions are lost overnight."
                " Farmers harvest only their own mature crops directly, but may attempt theft."
                " The economy uses fixed seed, decoration, and crop prices; crop resale profit splits 80% to the farmer and 20% to the merchant."
                " Bank loans compound daily at 5%; farmers at Bank may spend 100 coins to upgrade to a mansion."
                " If you already have seeds, go home and farm; if you already know merchant stock or pricing, prefer BuyFromMerchant or Trade over repeating questions."
                " Speak only when co-located; move first if needed. Non-merchants can only handle one conversation or transaction at a time. Merchants can handle unlimited customer interactions in parallel."
            )
            descriptions.append(description)
        return descriptions
