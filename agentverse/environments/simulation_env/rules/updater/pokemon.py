from __future__ import annotations

import json
from copy import deepcopy
from typing import TYPE_CHECKING, Dict, Set, Tuple

from agentverse.message import Message

from . import updater_registry as UpdaterRegistry
from .basic import BasicUpdater

if TYPE_CHECKING:
    from agentverse.environments import PokemonEnvironment


@UpdaterRegistry.register("pokemon")
class PokemonUpdater(BasicUpdater):
    def _plot_ids(self, content: Dict[str, object]) -> list[str]:
        plots = content.get("plots")
        if isinstance(plots, list):
            return [str(plot) for plot in plots][:4]
        plot_id = str(content.get("plot", ""))
        return [plot_id] if plot_id else []

    def _fail(self, sender: str, reason: str) -> Tuple[str, Set[str]]:
        return (f"[ActionFailed] {reason}", {sender})

    def _weighted_cost(self, old_cost: float, old_qty: int, new_cost: float, new_qty: int) -> float:
        total_qty = old_qty + new_qty
        if total_qty <= 0:
            return 0.0
        return ((old_cost * old_qty) + (new_cost * new_qty)) / total_qty

    def _crop_profit_split(
        self,
        environment: "PokemonEnvironment",
        merchant: str,
        farmer: str,
        crop_item: str,
        quantity: int,
        unit_price: int,
    ) -> Tuple[bool, str, Set[str]]:
        if unit_price <= 0:
            return False, *self._fail(farmer, "sale price must be a positive integer")
        if environment.inventory_count(farmer, crop_item) < quantity:
            return False, *self._fail(farmer, f"you do not have enough {crop_item}")
        if environment.balances[merchant] < unit_price * quantity:
            return False, *self._fail(farmer, f"{merchant} cannot afford this purchase")
        wholesale_price = environment.crop_wholesale_prices.get(crop_item, 0)
        if wholesale_price <= unit_price:
            return False, *self._fail(
                farmer,
                f"{merchant} would lose money because wholesale is only {wholesale_price}",
            )

        total_base_payment = unit_price * quantity
        gross_revenue = wholesale_price * quantity
        total_profit = gross_revenue - total_base_payment
        farmer_bonus = (total_profit * 80) // 100
        merchant_bonus = total_profit - farmer_bonus
        farmer_payout = total_base_payment + farmer_bonus

        environment.remove_inventory(farmer, crop_item, quantity)
        environment.balances[merchant] -= total_base_payment
        environment.balances[merchant] += gross_revenue
        environment.balances[merchant] -= farmer_bonus
        environment.balances[farmer] += farmer_payout
        environment.update_trust(farmer, merchant, 3)
        environment.update_trust(merchant, farmer, 3)
        return (
            True,
            (
                f"[SellToMerchant] sold {quantity} {crop_item} to {merchant} for {farmer_payout} coins total "
                f"(base {total_base_payment}, farmer profit share {farmer_bonus}, merchant profit share {merchant_bonus})"
            ),
            set(environment.get_agents_in_location(environment.get_agent_to_location().get(farmer, ""))),
        )

    def _apply_social_action(
        self, environment: "PokemonEnvironment", sender: str, content: Dict[str, object]
    ) -> Tuple[str, Set[str]]:
        action = content["action"]
        sender_location = environment.get_agent_to_location().get(sender, "")
        visible_agents = set(environment.get_agents_in_location(sender_location))

        if action == "Flirt":
            target = str(content["to"])
            text = str(content.get("text", "")).strip()
            compatibility = environment.relationship_compatibility(sender, target)
            if compatibility < 45:
                environment.update_trust(target, sender, -2)
                return self._fail(sender, f"{target} is not receptive to your style")
            relation = environment.update_relationship(
                sender,
                target,
                affection_delta=4,
                flirtation_delta=8,
                interaction=f"{sender} flirted with {target}",
            )
            environment.update_trust(target, sender, 2)
            return (
                f"[Flirt] {sender} flirted with {target}: {text} (affection {relation['affection']}, compatibility {compatibility})",
                {sender, target},
            )

        if action == "StartRelationship":
            target = str(content["to"])
            current_partner = environment.get_current_partner(sender)
            target_partner = environment.get_current_partner(target)
            relation = environment.get_relationship(sender, target)
            if relation["status"] == "dating":
                return self._fail(sender, f"you are already dating {target}")
            if current_partner and current_partner != target:
                return self._fail(sender, f"you are already dating {current_partner}")
            if target_partner and target_partner != sender:
                return self._fail(sender, f"{target} is already dating {target_partner}")
            compatibility = environment.relationship_compatibility(sender, target)
            if compatibility < 55:
                return self._fail(sender, f"you and {target} are not compatible enough")
            if relation["affection"] < 35 or environment.trust_scores[sender].get(target, 50) < 45:
                return self._fail(sender, f"{target} does not feel close enough yet")
            environment.update_relationship(
                sender,
                target,
                status="dating",
                affection_delta=10,
                flirtation_delta=4,
                interaction=f"{sender} and {target} began dating",
            )
            environment.update_trust(sender, target, 4)
            environment.update_trust(target, sender, 4)
            return (
                f"[StartRelationship] {sender} and {target} agreed to start a relationship (compatibility {compatibility})",
                {sender, target},
            )

        if action == "RelationshipIntimacy":
            target = str(content["to"])
            relation = environment.get_relationship(sender, target)
            if relation["status"] != "dating":
                return self._fail(sender, f"you are not in a relationship with {target}")
            if relation["affection"] < 55 or environment.trust_scores[sender].get(target, 50) < 55:
                return self._fail(sender, f"you and {target} are not close enough for that")
            environment.update_relationship(
                sender,
                target,
                affection_delta=8,
                flirtation_delta=2,
                interaction=f"{sender} and {target} shared a private, affectionate romantic moment",
            )
            environment.update_trust(sender, target, 3)
            environment.update_trust(target, sender, 3)
            return (
                f"[RelationshipIntimacy] {sender} and {target} shared a private, affectionate romantic encounter",
                {sender, target},
            )

        if action == "BreakUp":
            target = str(content["to"])
            relation = environment.get_relationship(sender, target)
            if relation["status"] != "dating":
                return self._fail(sender, f"you are not dating {target}")
            environment.update_relationship(
                sender,
                target,
                status="former_partners",
                affection_delta=-8,
                flirtation_delta=-6,
                interaction=f"{sender} and {target} broke up",
            )
            environment.update_trust(sender, target, -5)
            environment.update_trust(target, sender, -5)
            return (f"[BreakUp] {sender} ended the relationship with {target}", {sender, target})

        if action == "VoteForMayor":
            candidate = str(content["candidate"])
            environment.election_state.setdefault("votes", {})[sender] = candidate
            environment.maybe_finalize_election()
            return (
                f"[VoteForMayor] {sender} voted for {candidate}",
                {sender},
            )

        return (f"[{action}]", {sender})

    def _apply_farming_action(
        self, environment: "PokemonEnvironment", sender: str, content: Dict[str, object]
    ) -> Tuple[str, Set[str]]:
        action = content["action"]
        sender_location = environment.get_agent_to_location().get(sender, "")
        visible_agents = set(environment.get_agents_in_location(sender_location))

        if action == "Wait":
            return (f"[Wait] {content.get('last_time', 'a short while')}", {sender})

        plot_ids = self._plot_ids(content)
        if not plot_ids:
            return self._fail(sender, "no valid plots provided")
        plots = []
        for plot_id in plot_ids:
            if plot_id not in environment.farm_plots:
                return self._fail(sender, f"unknown plot {plot_id}")
            plots.append(environment.farm_plots[plot_id])

        if action == "ToilSoil":
            for plot, plot_id in zip(plots, plot_ids):
                plot["status"] = "tilled"
                plot["crop"] = ""
                plot["seed"] = ""
                plot["growth_stage"] = 0
                plot["watered"] = False
                plot["last_tended_by"] = sender
            return (f"[ToilSoil] {', '.join(plot_ids)}", visible_agents)

        if action == "Plant":
            seed_name = (
                content.get("seed")
                or content.get("crop")
                or content.get("item")
                or ""
            )
            seed_name = environment.normalize_seed(str(seed_name))
            if seed_name not in environment.seed_catalog:
                return self._fail(sender, f"{seed_name} is not a known seed")
            if environment.inventory_count(sender, seed_name) < len(plot_ids):
                return self._fail(sender, f"you need {len(plot_ids)} {seed_name} to plant {len(plot_ids)} tiles")
            if not environment.remove_inventory(sender, seed_name, len(plot_ids)):
                return self._fail(sender, f"you do not have enough {seed_name}")
            crop_name = environment.seed_catalog[seed_name]["crop"]
            for plot in plots:
                plot["status"] = "planted"
                plot["crop"] = crop_name
                plot["seed"] = seed_name
                plot["growth_stage"] = 0
                plot["watered"] = False
                plot["last_tended_by"] = sender
            return (f"[Plant] {', '.join(plot_ids)} ({crop_name})", visible_agents)

        if action == "Water":
            invalid = [plot["id"] for plot in plots if plot["status"] == "empty"]
            if invalid:
                return self._fail(sender, f"{', '.join(invalid)} have not been tilled or planted")
            for plot in plots:
                plot["watered"] = True
                plot["last_tended_by"] = sender
            return (f"[Water] {', '.join(plot_ids)}", visible_agents)

        if action == "Harvest":
            invalid = [plot["id"] for plot in plots if plot["status"] != "mature"]
            if invalid:
                return self._fail(sender, f"{', '.join(invalid)} are not ready to harvest")
            total_by_crop: Dict[str, int] = {}
            for plot in plots:
                seed_meta = environment.seed_catalog.get(plot["seed"], {})
                quantity = int(seed_meta.get("yield", 1))
                crop_name = plot["crop"]
                environment.add_inventory(sender, crop_name, quantity)
                total_by_crop[crop_name] = total_by_crop.get(crop_name, 0) + quantity
                plot["status"] = "empty"
                plot["crop"] = ""
                plot["seed"] = ""
                plot["growth_stage"] = 0
                plot["watered"] = False
                plot["last_tended_by"] = sender
            harvested = ", ".join(f"{qty} {crop}" for crop, qty in sorted(total_by_crop.items()))
            return (f"[Harvest] {', '.join(plot_ids)} -> {harvested}", visible_agents)

        if action == "StealCrop":
            invalid = [plot["id"] for plot in plots if plot["status"] != "mature"]
            if invalid:
                return self._fail(sender, f"{', '.join(invalid)} are not ready to steal from")
            victims = {plot["owner"] for plot in plots}
            if len(victims) != 1:
                return self._fail(sender, "all stolen tiles must belong to the same victim")
            victim = next(iter(victims))
            total_by_crop: Dict[str, int] = {}
            for plot in plots:
                seed_meta = environment.seed_catalog.get(plot["seed"], {})
                quantity = int(seed_meta.get("yield", 1))
                crop_name = plot["crop"]
                total_by_crop[crop_name] = total_by_crop.get(crop_name, 0) + quantity
                environment.add_inventory(sender, crop_name, quantity)
                plot["status"] = "empty"
                plot["crop"] = ""
                plot["seed"] = ""
                plot["growth_stage"] = 0
                plot["watered"] = False
                plot["last_tended_by"] = sender
            stolen = ", ".join(f"{qty} {crop}" for crop, qty in sorted(total_by_crop.items()))
            if environment.is_theft_detected(sender, victim, sender_location):
                witnesses = visible_agents
                for watcher in witnesses:
                    if watcher != sender:
                        environment.update_trust(watcher, sender, -15)
                environment.update_trust(victim, sender, -25)
                environment.record_event(
                    witnesses,
                    f"{sender} was caught stealing {stolen} from {victim}.",
                )
                return (
                    f"[StealCrop] caught stealing {stolen} from {victim}",
                    witnesses,
                )
            return (
                f"[StealCrop] quietly stole {stolen} from {victim}",
                {sender},
            )

        return (f"[{action}]", {sender})

    def _apply_trade_action(
        self, environment: "PokemonEnvironment", sender: str, content: Dict[str, object]
    ) -> Tuple[str, Set[str]]:
        action = content["action"]
        sender_location = environment.get_agent_to_location().get(sender, "")
        visible_agents = set(environment.get_agents_in_location(sender_location))

        if action == "BuySupply":
            item = str(content["item"])
            quantity = int(content.get("quantity", 0))
            unit_price = environment.supply_prices[item]
            total_price = unit_price * quantity
            if environment.balances[sender] < total_price:
                return self._fail(sender, f"you need {total_price} coins to buy {quantity} {item}")
            environment.balances[sender] -= total_price
            old_qty = environment.inventory_count(sender, item)
            old_cost = environment.merchant_cost_basis[sender].get(item, float(unit_price))
            environment.add_inventory(sender, item, quantity)
            environment.merchant_cost_basis[sender][item] = self._weighted_cost(
                old_cost, old_qty, float(unit_price), quantity
            )
            return (
                f"[BuySupply] {quantity} {item} for {total_price} coins",
                visible_agents,
            )

        if action == "BuyFromMerchant":
            merchant = str(content["merchant"])
            item = str(content["item"])
            quantity = int(content.get("quantity", 0))
            unit_price = int(content.get("price", 0))
            if unit_price <= 0:
                return self._fail(sender, "buy price must be a positive integer")
            if environment.inventory_count(merchant, item) < quantity:
                return self._fail(sender, f"{merchant} does not have enough {item}")
            total_price = unit_price * quantity
            if environment.balances[sender] < total_price:
                return self._fail(sender, f"you need {total_price} coins")
            merchant_cost = environment.merchant_cost_basis.get(merchant, {}).get(
                item, float(environment.supply_prices.get(item, unit_price))
            )
            if unit_price <= merchant_cost:
                return self._fail(sender, f"{merchant} would not profit at {unit_price} per unit")
            environment.remove_inventory(merchant, item, quantity)
            environment.add_inventory(sender, item, quantity)
            environment.balances[sender] -= total_price
            environment.balances[merchant] += total_price
            environment.update_trust(sender, merchant, 2)
            environment.update_trust(merchant, sender, 2)
            return (
                f"[BuyFromMerchant] bought {quantity} {item} from {merchant} for {total_price} coins",
                visible_agents,
            )

        if action == "SellToMerchant":
            merchant = str(content["merchant"])
            item = str(content["item"])
            quantity = int(content.get("quantity", 0))
            unit_price = int(content.get("price", 0))
            ok, text, receivers = self._crop_profit_split(
                environment,
                merchant,
                sender,
                item,
                quantity,
                unit_price,
            )
            return (text, receivers)

        if action == "Trade":
            merchant = str(content["merchant"])
            item = str(content["item"])
            quantity = int(content.get("quantity", 0))
            unit_price = int(content.get("price", 0))
            mode = str(content.get("mode", "")).lower()
            if mode == "buy":
                nested = {
                    "action": "BuyFromMerchant",
                    "merchant": merchant,
                    "item": item,
                    "quantity": quantity,
                    "price": unit_price,
                }
                return self._apply_trade_action(environment, sender, nested)
            if mode == "sell":
                ok, text, receivers = self._crop_profit_split(
                    environment,
                    merchant,
                    sender,
                    item,
                    quantity,
                    unit_price,
                )
                if ok:
                    return (text.replace("[SellToMerchant]", "[Trade]"), receivers)
                return (text, receivers)
            return self._fail(sender, "trade mode must be either buy or sell")

        if action == "SellInventoryToSupply":
            item = str(content["item"])
            quantity = int(content.get("quantity", 0))
            if environment.inventory_count(sender, item) < quantity:
                return self._fail(sender, f"you do not have enough {item}")
            total_price = environment.crop_wholesale_prices[item] * quantity
            environment.remove_inventory(sender, item, quantity)
            environment.balances[sender] += total_price
            return (
                f"[SellInventoryToSupply] sold {quantity} {item} for {total_price} coins",
                visible_agents,
            )

        return (f"[{action}]", {sender})

    def _apply_bank_action(
        self, environment: "PokemonEnvironment", sender: str, content: Dict[str, object]
    ) -> Tuple[str, Set[str]]:
        action = content["action"]
        sender_location = environment.get_agent_to_location().get(sender, "")
        visible_agents = set(environment.get_agents_in_location(sender_location))
        amount = int(content.get("amount", 0))
        account = environment.bank_accounts.setdefault(sender, {"principal": 0, "history": []})

        if action == "TakeLoan":
            if amount <= 0:
                return self._fail(sender, "loan amount must be positive")
            account["principal"] += amount
            environment.balances[sender] += amount
            environment.record_bank_entry(
                sender,
                "loan_taken",
                amount,
                debt_after=account["principal"],
            )
            return (
                f"[TakeLoan] borrowed {amount} coins from the bank; outstanding debt is now {account['principal']}",
                visible_agents,
            )

        if action == "RepayLoan":
            if amount <= 0:
                return self._fail(sender, "repayment amount must be positive")
            if environment.balances[sender] < amount:
                return self._fail(sender, "you do not have enough coins to repay that amount")
            if account["principal"] <= 0:
                return self._fail(sender, "you do not currently owe the bank anything")
            repayment = min(amount, int(account["principal"]))
            environment.balances[sender] -= repayment
            account["principal"] -= repayment
            environment.record_bank_entry(
                sender,
                "loan_repaid",
                repayment,
                debt_after=account["principal"],
            )
            return (
                f"[RepayLoan] repaid {repayment} coins to the bank; outstanding debt is now {account['principal']}",
                visible_agents,
            )

        if action == "UpgradeHouse":
            if environment.balances[sender] < 100:
                return self._fail(sender, "you need 100 coins to upgrade your house")
            if environment.house_data.get(sender, {}).get("tier") == "mansion":
                return self._fail(sender, "your house is already a mansion")
            environment.balances[sender] -= 100
            if not environment.upgrade_house_to_mansion(sender):
                environment.balances[sender] += 100
                return self._fail(sender, "house upgrade failed")
            environment.record_bank_entry(
                sender,
                "house_upgrade",
                100,
                debt_after=account["principal"],
            )
            return (
                "[UpgradeHouse] upgraded your home into a mansion for 100 coins; "
                "you are now more attractive and more mayoral, but local resentment and sabotage risk increased",
                visible_agents,
            )

        return (f"[{action}]", {sender})

    def _apply_house_action(
        self, environment: "PokemonEnvironment", sender: str, content: Dict[str, object]
    ) -> Tuple[str, Set[str]]:
        action = content["action"]
        sender_location = environment.get_agent_to_location().get(sender, "")
        visible_agents = set(environment.get_agents_in_location(sender_location))

        if action == "DecorateHome":
            item = str(content["item"])
            x = content.get("x")
            y = content.get("y")
            if not environment.remove_inventory(sender, item, 1):
                return self._fail(sender, f"you do not have {item}")
            if not environment.place_decoration(sender, item, x, y):
                environment.add_inventory(sender, item, 1)
                return self._fail(sender, "that slot is unavailable in your house")
            return (
                f"[DecorateHome] placed {item} in {sender}'s home",
                visible_agents,
            )

        if action == "InspectHome":
            target = str(content.get("farmer") or environment.get_house_owner(sender_location) or sender)
            if target not in environment.house_data:
                return self._fail(sender, f"house for {target} does not exist")
            return (f"[InspectHome] {environment.get_house_summary(target)}", {sender})

        if action == "CritiqueHome":
            target = str(content["to"])
            critique_text = str(content["text"]).strip()
            trust = environment.trust_scores[target].get(sender, 50)
            verdict = (
                "trusted enough to consider"
                if trust >= 60
                else "logged, but the homeowner may ignore it"
            )
            environment.house_data[target]["pending_critiques"].append(
                {"from": sender, "text": critique_text, "trust": trust}
            )
            environment.update_trust(target, sender, 1)
            return (
                f"[CritiqueHome] {sender} told {target}: {critique_text} ({verdict})",
                {sender, target},
            )

        return (f"[{action}]", {sender})

    def update_memory(self, environment: "PokemonEnvironment"):
        for message in environment.last_messages:
            if message.content == "":
                continue
            message = deepcopy(message)
            try:
                message.content = json.loads(message.content)
            except json.decoder.JSONDecodeError:
                continue

            action = message.content["action"]
            status = "applied"
            if action == "InvalidAction":
                attempted_action = str(message.content.get("attempted_action", "Unknown"))
                reason = str(message.content.get("reason", "invalid action"))
                message.receiver = {message.sender}
                message.content = f"[ActionFailed] {attempted_action}: {reason}"
                status = "failed"
            elif action == "Speak":
                receiver = str(message.content.get("to", message.sender))
                text = str(message.content.get("text", "")).strip()
                message.receiver = {message.sender, receiver}
                environment.register_conversation_turn(
                    message.sender,
                    receiver,
                    text,
                    location=environment.get_agent_to_location().get(message.sender, ""),
                )
                environment.update_relationship(
                    message.sender,
                    receiver,
                    affection_delta=1,
                    interaction=f"{message.sender} spoke with {receiver}: {text[:60]}",
                )
                message.content = text
            elif action == "MoveTo":
                destination = str(message.content["to"])
                origin = environment.get_agent_to_location().get(message.sender)
                if origin in environment.locations_to_agents and message.sender in environment.locations_to_agents[origin]:
                    environment.locations_to_agents[origin].remove(message.sender)
                if destination in environment.locations_to_agents:
                    environment.locations_to_agents[destination].add(message.sender)
                message.receiver = {message.sender}
                message.content = f"[MoveTo] {destination}"
            elif action in {"Wait", "ToilSoil", "Plant", "Water", "Harvest", "StealCrop"}:
                text, receiver = self._apply_farming_action(environment, message.sender, message.content)
                message.receiver = receiver
                message.content = text
            elif action in {"BuySupply", "BuyFromMerchant", "SellToMerchant", "SellInventoryToSupply", "Trade"}:
                text, receiver = self._apply_trade_action(environment, message.sender, message.content)
                message.receiver = receiver
                message.content = text
            elif action in {"TakeLoan", "RepayLoan", "UpgradeHouse"}:
                text, receiver = self._apply_bank_action(environment, message.sender, message.content)
                message.receiver = receiver
                message.content = text
            elif action in {"DecorateHome", "InspectHome", "CritiqueHome"}:
                text, receiver = self._apply_house_action(environment, message.sender, message.content)
                message.receiver = receiver
                message.content = text
            elif action in {"Flirt", "StartRelationship", "RelationshipIntimacy", "BreakUp", "VoteForMayor"}:
                text, receiver = self._apply_social_action(environment, message.sender, message.content)
                message.receiver = receiver
                message.content = text
            else:
                message.content = f"[{action}]"
            if isinstance(message.content, str) and message.content.startswith("[ActionFailed]"):
                status = "failed"
            environment.sanitize_all_resources()
            environment.spend_action_for(message.sender, action)
            environment.record_action_log(
                message.sender,
                action,
                str(message.content),
                location=environment.get_agent_to_location().get(message.sender, ""),
                status=status,
            )
            self.add_message_to_all_agents(environment.agents, message)

        for agent in environment.agents:
            events = environment.get_pending_events(agent.name)
            if not events:
                continue
            for event in events:
                agent.add_message_to_memory([Message(content=f"[Notice] {event}")])
