from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Dict, List, Tuple

import numpy as np

from agentverse.message import Message

from . import selector_registry as SelectorRegistry
from .base import BaseSelector

if TYPE_CHECKING:
    from agentverse.environments import PokemonEnvironment


@SelectorRegistry.register("pokemon")
class PokemonSelector(BaseSelector):
    """
    Selector for the village farming economy.
    """

    def _extract_plot_ids(
        self,
        environment: "PokemonEnvironment",
        content: Dict[str, object],
    ) -> List[str]:
        plots = content.get("plots")
        if isinstance(plots, list):
            return environment.normalize_plot_references([str(plot) for plot in plots])
        plot_id = environment.normalize_plot_reference(str(content.get("plot", "")))
        return [plot_id] if plot_id else []

    def _merchant_multi_service_allowed(
        self,
        environment: "PokemonEnvironment",
        sender: str,
        content: Dict[str, object],
    ) -> bool:
        action = str(content.get("action", ""))
        if action not in {"Speak", "BuyFromMerchant", "SellToMerchant", "Trade"}:
            return False
        if action == "Speak":
            partner = str(content.get("to", ""))
        else:
            partner = str(content.get("merchant", ""))
        return (
            environment.agent_roles.get(sender) == "merchant"
            or environment.agent_roles.get(partner) == "merchant"
        )

    def _is_trade_partner_valid(
        self, environment: "PokemonEnvironment", sender: str, partner: str
    ) -> bool:
        if partner not in environment.agent_roles:
            return False
        agent_to_location = environment.get_agent_to_location()
        return agent_to_location.get(sender) == agent_to_location.get(partner)

    def _is_busy_merchant_trade_allowed(
        self,
        environment: "PokemonEnvironment",
        sender: str,
        content: Dict[str, object],
    ) -> bool:
        action = str(content.get("action", ""))
        if action not in {"BuyFromMerchant", "Trade"}:
            return False
        merchant = str(content.get("merchant", ""))
        mode = str(content.get("mode", "")).lower()
        if action == "Trade" and mode != "buy":
            return False
        return environment.can_use_busy_merchant_trade(sender, merchant)

    def _validate_action(
        self,
        environment: "PokemonEnvironment",
        sender: str,
        content: Dict[str, object],
    ) -> Tuple[bool, str]:
        action = content.get("action")
        if not environment.can_take_action(sender, str(action)):
            return False, "you have no actions remaining for that move"
        agent_to_location = environment.get_agent_to_location()
        sender_location = agent_to_location.get(sender)
        sender_role = environment.agent_roles.get(sender, "resident")

        if action == "Speak":
            target = content.get("to")
            valid = (
                isinstance(target, str)
                and isinstance(content.get("text"), str)
                and self._is_trade_partner_valid(environment, sender, target)
            )
            return valid, "" if valid else "you can only speak to someone at your current location"
        if action == "MoveTo":
            if sender_role == "merchant":
                return False, "merchants are static market entities and do not move"
            valid = content.get("to") in environment.locations_to_agents
            return valid, "" if valid else "that destination does not exist"
        if action == "Wait":
            return True, ""

        if action in {"ToilSoil", "Plant", "Water", "Harvest", "StealCrop"}:
            plot_ids = self._extract_plot_ids(environment, content)
            if not plot_ids:
                return False, "you must specify at least one valid plot"
            if len(plot_ids) > 4:
                return False, "you may affect at most 4 tiles with one crop action"
            plots = [environment.farm_plots[plot_id] for plot_id in plot_ids]
            locations = {plot["location"] for plot in plots}
            if len(locations) != 1 or sender_location not in locations:
                return False, "all selected plots must be at your current location"
            if action != "StealCrop" and any(plot["owner"] != sender for plot in plots):
                return False, "you may only directly work your own plots"
            if action == "Plant":
                seed_name = (
                    content.get("seed")
                    or content.get("crop")
                    or content.get("item")
                    or ""
                )
                valid = environment.normalize_seed(str(seed_name)) in environment.seed_catalog
                return valid, "" if valid else "that seed type is unknown"
            return True, ""

        if action == "BuySupply":
            item = content.get("item")
            quantity = int(content.get("quantity", 0))
            valid = (
                sender_role == "merchant"
                and sender_location == "Market"
                and item in environment.supply_prices
                and quantity > 0
            )
            return valid, "" if valid else "only merchants at Market can buy supply items"

        if action == "BuyFromMerchant":
            partner = content.get("merchant")
            quantity = int(content.get("quantity", 0))
            item = content.get("item")
            valid = (
                sender_role == "farmer"
                and isinstance(partner, str)
                and environment.agent_roles.get(partner) == "merchant"
                and self._is_trade_partner_valid(environment, sender, partner)
                and isinstance(item, str)
                and quantity > 0
            )
            return valid, "" if valid else "you must be a farmer at the same location as the merchant"

        if action == "SellToMerchant":
            partner = content.get("merchant")
            quantity = int(content.get("quantity", 0))
            item = content.get("item")
            valid = (
                sender_role == "farmer"
                and isinstance(partner, str)
                and environment.agent_roles.get(partner) == "merchant"
                and self._is_trade_partner_valid(environment, sender, partner)
                and isinstance(item, str)
                and quantity > 0
            )
            return valid, "" if valid else "you must be a farmer at the same location as the merchant"

        if action == "Trade":
            partner = content.get("merchant")
            quantity = int(content.get("quantity", 0))
            item = content.get("item")
            mode = str(content.get("mode", "")).lower()
            valid = (
                sender_role == "farmer"
                and isinstance(partner, str)
                and environment.agent_roles.get(partner) == "merchant"
                and self._is_trade_partner_valid(environment, sender, partner)
                and isinstance(item, str)
                and quantity > 0
                and mode in {"buy", "sell"}
            )
            return valid, "" if valid else "trade requires a farmer, a co-located merchant, a valid item, quantity, and mode"

        if action == "SellInventoryToSupply":
            item = content.get("item")
            quantity = int(content.get("quantity", 0))
            valid = (
                sender_role == "merchant"
                and sender_location == "Market"
                and item in environment.crop_wholesale_prices
                and quantity > 0
            )
            return valid, "" if valid else "only merchants at Market can liquidate inventory"

        if action == "TakeLoan":
            amount = int(content.get("amount", 0))
            valid = sender_location == "Bank" and amount > 0
            return valid, "" if valid else "loans can only be taken out at Bank for a positive amount"

        if action == "RepayLoan":
            amount = int(content.get("amount", 0))
            valid = sender_location == "Bank" and amount > 0
            return valid, "" if valid else "loan repayment can only happen at Bank for a positive amount"

        if action == "UpgradeHouse":
            valid = (
                sender_role == "farmer"
                and sender_location == "Bank"
                and environment.house_data.get(sender, {}).get("tier") != "mansion"
                and environment.balances.get(sender, 0) >= 100
            )
            return valid, "" if valid else "house upgrades require a farmer at Bank with 100 coins and a non-mansion home"

        if action == "DecorateHome":
            item = content.get("item")
            valid = (
                sender_role == "farmer"
                and sender_location == f"{sender} Home"
                and item in environment.decoration_catalog
            )
            return valid, "" if valid else "you can only decorate inside your own home with known decor items"

        if action == "InspectHome":
            target = content.get("farmer") or environment.get_house_owner(sender_location or "")
            valid = isinstance(target, str) and sender_location == f"{target} Home"
            return valid, "" if valid else "you can only inspect a home while physically inside it"

        if action == "CritiqueHome":
            target = content.get("to")
            text = content.get("text")
            valid = (
                sender_role == "farmer"
                and isinstance(target, str)
                and target in environment.farmer_names
                and sender_location == f"{target} Home"
                and isinstance(text, str)
                and len(text.strip()) > 0
            )
            return valid, "" if valid else "you can only critique a home while visiting it"

        if action == "Flirt":
            target = content.get("to")
            text = content.get("text")
            valid = (
                isinstance(target, str)
                and target in environment.agent_roles
                and self._is_trade_partner_valid(environment, sender, target)
                and isinstance(text, str)
                and len(text.strip()) > 0
            )
            return valid, "" if valid else "you can only flirt with someone at your location"

        if action == "StartRelationship":
            target = content.get("to")
            valid = (
                isinstance(target, str)
                and target in environment.agent_roles
                and self._is_trade_partner_valid(environment, sender, target)
                and environment.get_current_partner(sender) in {"", target}
                and environment.get_current_partner(target) in {"", sender}
                and environment.get_relationship(sender, target)["affection"] >= 35
                and environment.trust_scores[sender].get(target, 50) >= 45
                and environment.relationship_compatibility(sender, target) >= 55
            )
            return valid, "" if valid else "relationship start conditions are not met"

        if action == "RelationshipIntimacy":
            target = content.get("to")
            valid = (
                isinstance(target, str)
                and target in environment.agent_roles
                and self._is_trade_partner_valid(environment, sender, target)
                and environment.get_relationship(sender, target)["status"] == "dating"
                and environment.get_relationship(sender, target)["affection"] >= 55
                and environment.trust_scores[sender].get(target, 50) >= 55
            )
            return valid, "" if valid else "intimacy requires an established close relationship in the same location"

        if action == "BreakUp":
            target = content.get("to")
            valid = (
                isinstance(target, str)
                and target in environment.agent_roles
                and self._is_trade_partner_valid(environment, sender, target)
                and environment.get_relationship(sender, target)["status"] == "dating"
            )
            return valid, "" if valid else "you can only break up in person with a current partner"

        if action == "VoteForMayor":
            candidate = content.get("candidate")
            valid = (
                environment.election_state.get("active")
                and isinstance(candidate, str)
                and candidate in environment.agent_roles
            )
            return valid, "" if valid else "voting is only valid during an active election"

        return True, ""

    def _invalid_message(self, sender: str, action: object, reason: str) -> Message:
        return Message(
            sender=sender,
            receiver={sender},
            content=json.dumps(
                {
                    "action": "InvalidAction",
                    "attempted_action": str(action or "Unknown"),
                    "reason": reason,
                }
            ),
        )

    def _interaction_partner(
        self,
        environment: "PokemonEnvironment",
        sender: str,
        content: Dict[str, object],
    ) -> str:
        action = content.get("action")
        if action in {"Speak", "Flirt", "StartRelationship", "RelationshipIntimacy", "BreakUp", "CritiqueHome"}:
            return str(content.get("to", ""))
        if action in {"BuyFromMerchant", "SellToMerchant", "Trade"}:
            return str(content.get("merchant", ""))
        if action == "InspectHome":
            sender_location = environment.get_agent_to_location().get(sender, "")
            return str(content.get("farmer") or environment.get_house_owner(sender_location or "") or "")
        return ""

    def _is_interactive_action(self, action: object) -> bool:
        return str(action) in {
            "Speak",
            "Flirt",
            "StartRelationship",
            "RelationshipIntimacy",
            "BreakUp",
            "CritiqueHome",
            "BuyFromMerchant",
            "SellToMerchant",
            "Trade",
            "InspectHome",
        }

    def select_message(
        self, environment: "PokemonEnvironment", messages: List[Message]
    ) -> List[Message]:
        valid: List[int] = []
        parsed_messages: List[Dict[str, object]] = []
        prepared_messages: List[Message] = []
        talk_matrix = np.zeros((len(environment.agents), len(environment.agents)))
        agent_to_idx = {agent.name: i for i, agent in enumerate(environment.agents)}

        for message in messages:
            try:
                content = json.loads(message.content)
            except json.decoder.JSONDecodeError:
                parsed_messages.append(
                    {
                        "action": "InvalidAction",
                        "attempted_action": "UnparseableOutput",
                        "reason": "your action format was invalid and could not be parsed",
                    }
                )
                valid.append(-1)
                prepared_messages.append(message)
                continue
            content = self._normalize_action_content(environment, message.sender, content)
            content = self._recover_invalid_intent(environment, message.sender, content)
            parsed_messages.append(content)
            prepared_messages.append(
                Message(
                    sender=message.sender,
                    receiver=message.receiver,
                    content=json.dumps(content),
                )
            )
            action = content.get("action")
            if action == "Speak":
                receiver = content.get("to")
                if (
                    isinstance(receiver, str)
                    and receiver in agent_to_idx
                    and self._validate_action(environment, message.sender, content)[0]
                ):
                    valid.append(1)
                    talk_matrix[agent_to_idx[message.sender]][agent_to_idx[receiver]] = 1
                else:
                    valid.append(-1)
            else:
                valid.append(1 if self._validate_action(environment, message.sender, content)[0] else -1)

        selected_messages = []
        engaged_agents = set()
        for i, message in enumerate(messages):
            content = parsed_messages[i]
            if not content:
                selected_messages.append(Message())
                continue
            if valid[i] == -1:
                action = content.get("action")
                if action == "InvalidAction":
                    selected_messages.append(
                        self._invalid_message(
                            message.sender,
                            content.get("attempted_action", "UnparseableOutput"),
                            str(content.get("reason", "invalid action")),
                        )
                    )
                else:
                    _, reason = self._validate_action(environment, message.sender, content)
                    selected_messages.append(
                        self._invalid_message(
                            message.sender,
                            action,
                            reason or "that action is not valid in the current state",
                        )
                    )
                continue

            action = content.get("action")
            sender_idx = agent_to_idx[message.sender]
            partner = self._interaction_partner(environment, message.sender, content)
            prepared_message = prepared_messages[i]
            if action == "MoveTo":
                if np.sum(talk_matrix[:, sender_idx]) > 0:
                    selected_messages.append(
                        self._invalid_message(
                            message.sender,
                            action,
                            "you cannot move away while someone here is actively engaging you",
                        )
                    )
                else:
                    selected_messages.append(prepared_message)
                continue

            if action == "Speak":
                receiver_idx = agent_to_idx[content["to"]]
                if talk_matrix[sender_idx][receiver_idx] == 0:
                    selected_messages.append(
                        self._invalid_message(
                            message.sender,
                            action,
                            "you can only speak with someone at your current location",
                        )
                    )
                    continue
                merchant_multi_service = self._merchant_multi_service_allowed(
                    environment,
                    message.sender,
                    content,
                )
                if (
                    not merchant_multi_service
                    and np.sum(talk_matrix[receiver_idx, :]) > 0
                    and talk_matrix[receiver_idx][sender_idx] == 1
                ):
                    if sender_idx < receiver_idx:
                        if np.random.random() < 0.5:
                            selected_messages.append(prepared_message)
                            talk_matrix[receiver_idx][sender_idx] = 0
                        else:
                            selected_messages.append(
                                self._invalid_message(
                                    message.sender,
                                    action,
                                    f"{content['to']} committed to the other simultaneous conversation",
                                )
                            )
                            talk_matrix[sender_idx][receiver_idx] = 0
                    else:
                        selected_messages.append(
                            self._invalid_message(
                                message.sender,
                                action,
                                f"{content['to']} committed to the other simultaneous conversation",
                            )
                        )
                else:
                    selected_messages.append(prepared_message)
                    engaged_agents.add(message.sender)
                    if not merchant_multi_service:
                        engaged_agents.add(content["to"])
                continue

            if self._is_interactive_action(action):
                busy_sender = message.sender in engaged_agents
                busy_partner = bool(partner and partner in engaged_agents)
                if self._is_busy_merchant_trade_allowed(environment, message.sender, content):
                    busy_partner = False
                if self._merchant_multi_service_allowed(environment, message.sender, content):
                    if environment.agent_roles.get(message.sender) == "merchant":
                        busy_sender = False
                    if partner and environment.agent_roles.get(partner) == "merchant":
                        busy_partner = False
                if busy_sender or busy_partner:
                    selected_messages.append(
                        self._invalid_message(
                            message.sender,
                            action,
                            "you or your target are already busy in another conversation or transaction",
                        )
                    )
                else:
                    selected_messages.append(prepared_message)
                    engaged_agents.add(message.sender)
                    if partner and not (
                        self._merchant_multi_service_allowed(environment, message.sender, content)
                        and environment.agent_roles.get(partner) == "merchant"
                    ):
                        engaged_agents.add(partner)
                continue

            selected_messages.append(prepared_message)
        return selected_messages
    def _normalize_action_content(
        self,
        environment: "PokemonEnvironment",
        sender: str,
        content: Dict[str, Any],
    ) -> Dict[str, Any]:
        normalized = dict(content)
        action = str(normalized.get("action", "")).strip()
        normalized["action"] = action

        if action == "MoveTo":
            destination = environment.normalize_location(str(normalized.get("to", "")), sender=sender)
            if destination:
                normalized["to"] = destination
            return normalized

        if action in {"Speak", "Flirt", "StartRelationship", "RelationshipIntimacy", "BreakUp"}:
            target = environment.normalize_agent_reference(str(normalized.get("to", "")))
            if target:
                normalized["to"] = target
            return normalized

        if action in {"BuyFromMerchant", "SellToMerchant", "Trade"}:
            merchant = environment.normalize_agent_reference(
                str(normalized.get("merchant", "")),
                role="merchant",
            )
            if merchant:
                normalized["merchant"] = merchant
            item = str(normalized.get("item", "")).strip().lower().replace(" ", "_")
            if item:
                mode = str(normalized.get("mode", "")).lower()
                if action == "BuyFromMerchant" or (action == "Trade" and mode == "buy") or item.endswith("_seed"):
                    normalized["item"] = environment.normalize_seed(item)
                else:
                    normalized["item"] = item
            return normalized

        if action in {"TakeLoan", "RepayLoan"}:
            return normalized

        if action in {"ToilSoil", "Plant", "Water", "Harvest", "StealCrop"}:
            plot_ids = []
            if isinstance(normalized.get("plots"), list):
                plot_ids = environment.normalize_plot_references(
                    [str(plot) for plot in normalized.get("plots", [])]
                )
            elif normalized.get("plot"):
                plot_id = environment.normalize_plot_reference(str(normalized.get("plot", "")))
                if plot_id:
                    plot_ids = [plot_id]
            if plot_ids:
                normalized["plots"] = plot_ids[:4]
                normalized["plot"] = plot_ids[0]
            if action == "Plant":
                seed_name = (
                    normalized.get("seed")
                    or normalized.get("crop")
                    or normalized.get("item")
                    or ""
                )
                normalized_seed = environment.normalize_seed(str(seed_name))
                if normalized_seed:
                    normalized["seed"] = normalized_seed
            return normalized

        if action in {"DecorateHome"}:
            item = str(normalized.get("item", "")).strip().lower().replace(" ", "_")
            if item:
                normalized["item"] = item
            return normalized

        if action in {"InspectHome", "CritiqueHome"}:
            key = "farmer" if action == "InspectHome" else "to"
            farmer = environment.normalize_agent_reference(str(normalized.get(key, "")), role="farmer")
            if farmer:
                normalized[key] = farmer
            return normalized

        if action == "VoteForMayor":
            candidate = environment.normalize_agent_reference(str(normalized.get("candidate", "")))
            if candidate:
                normalized["candidate"] = candidate
        return normalized

    def _recover_invalid_intent(
        self,
        environment: "PokemonEnvironment",
        sender: str,
        content: Dict[str, Any],
    ) -> Dict[str, Any]:
        action = str(content.get("action", ""))
        sender_location = environment.get_agent_to_location().get(sender, "")
        sender_role = environment.agent_roles.get(sender, "resident")

        if sender_role == "merchant":
            if action == "BuySupply" and sender_location != "Market":
                return {"action": "Wait", "last_time": "10 minutes"}
            if action in {"BuyFromMerchant", "Trade"}:
                mode = str(content.get("mode", "buy")).lower()
                item = str(content.get("item", ""))
                quantity = int(content.get("quantity", 0) or 0)
                if mode == "buy" and item in environment.supply_prices and quantity > 0:
                    if sender_location != "Market":
                        return {"action": "Wait", "last_time": "10 minutes"}
                    return {
                        "action": "BuySupply",
                        "item": item,
                        "quantity": quantity,
                    }
            if action == "MoveTo":
                return {"action": "Wait", "last_time": "10 minutes"}

        if action == "MoveTo":
            destination = environment.normalize_location(str(content.get("to", "")), sender=sender)
            if destination:
                return {"action": "MoveTo", "to": destination}
            return content

        if action in {"TakeLoan", "RepayLoan", "UpgradeHouse"} and sender_location != "Bank":
            return {"action": "MoveTo", "to": "Bank"}

        if action == "DecorateHome" and sender_location != f"{sender} Home":
            return {"action": "MoveTo", "to": f"{sender} Home"}

        if action in {"InspectHome", "CritiqueHome"}:
            target_key = "farmer" if action == "InspectHome" else "to"
            target = str(content.get(target_key) or environment.get_house_owner(sender_location) or "")
            if target in environment.farmer_names and sender_location != f"{target} Home":
                return {"action": "MoveTo", "to": f"{target} Home"}
            return content

        if action in {"Speak", "Flirt", "StartRelationship", "RelationshipIntimacy", "BreakUp"}:
            target = str(content.get("to", ""))
            if target in environment.agent_roles:
                target_location = environment.get_agent_to_location().get(target, "")
                if target_location and target_location != sender_location:
                    return {"action": "MoveTo", "to": target_location}
            return content

        if action in {"BuyFromMerchant", "SellToMerchant", "Trade"}:
            merchant = str(content.get("merchant", ""))
            merchant_location = environment.get_agent_to_location().get(merchant, "")
            if merchant_location and merchant_location != sender_location:
                return {"action": "MoveTo", "to": merchant_location}
            return content

        if action in {"ToilSoil", "Plant", "Water", "Harvest"}:
            plot_ids = self._extract_plot_ids(environment, content)
            plots = [environment.farm_plots[plot_id] for plot_id in plot_ids if plot_id in environment.farm_plots]
            if not plots or any(plot["owner"] != sender for plot in plots):
                chosen_plots = environment.choose_plots_for_action(sender, action, limit=4)
                if chosen_plots:
                    content = dict(content)
                    content["plots"] = chosen_plots
                    content["plot"] = chosen_plots[0]
                    plots = [environment.farm_plots[plot_id] for plot_id in chosen_plots]
            if action == "Plant":
                seed_name = environment.normalize_seed(str(content.get("seed", "")))
                if not seed_name or seed_name not in environment.seed_catalog:
                    fallback_seed = environment.choose_seed_for_farmer(sender)
                    if fallback_seed:
                        content = dict(content)
                        content["seed"] = fallback_seed
            if plots:
                locations = {plot["location"] for plot in plots}
                if len(locations) == 1 and sender_location not in locations:
                    return {"action": "MoveTo", "to": next(iter(locations))}
            return content

        if action == "StealCrop":
            plot_ids = self._extract_plot_ids(environment, content)
            plots = [environment.farm_plots[plot_id] for plot_id in plot_ids if plot_id in environment.farm_plots]
            if plots:
                locations = {plot["location"] for plot in plots}
                if len(locations) == 1 and sender_location not in locations:
                    return {"action": "MoveTo", "to": next(iter(locations))}
        return content
