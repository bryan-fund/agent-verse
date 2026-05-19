import json
import math
import struct
import textwrap
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pyxel


ROOT = Path("/Users/jaden/Documents/agentverse")
ASSETS = ROOT / "ui" / "dist" / "assets"
WORLD_STATE_URL = "http://127.0.0.1:10002/world_state"
RUNNER_STATUS_URL = "http://127.0.0.1:10002/runner_status"
RUNNER_START_URL = "http://127.0.0.1:10002/runner/start"
RUNNER_STOP_URL = "http://127.0.0.1:10002/runner/stop"
CHAT_URL = "http://127.0.0.1:10002/chat"
AGENT_ACTION_URL = "http://127.0.0.1:10002/agent_action"

SCREEN_WIDTH = 480
SCREEN_HEIGHT = 270
WORLD_VIEW_WIDTH = 320
SIDE_PANEL_X = WORLD_VIEW_WIDTH
TILE_SIZE = 16
WORLD_SCALE = 0.10

HOUSE_BANK = 0
CHAR_BANK = 1
PYXEL_PALETTE = [
    (0x00, 0x00, 0x00),
    (0x2B, 0x33, 0x5F),
    (0x7E, 0x20, 0x72),
    (0x19, 0x95, 0x9C),
    (0x8B, 0x48, 0x52),
    (0x39, 0x5C, 0x98),
    (0xA9, 0xC1, 0xFF),
    (0xEE, 0xEE, 0xEE),
    (0xD4, 0x18, 0x6C),
    (0xD3, 0x84, 0x41),
    (0xE9, 0xC3, 0x5B),
    (0x70, 0xC6, 0xA9),
    (0x76, 0x96, 0xDE),
    (0xA3, 0xA3, 0xA3),
    (0xFF, 0x97, 0x98),
    (0xED, 0xC7, 0xB0),
]
USER_ACTIONS = [
    "Wait",
    "MoveTo",
    "Speak",
    "ToilSoil",
    "Plant",
    "Water",
    "Harvest",
    "StealCrop",
    "BuySupply",
    "BuyFromMerchant",
    "SellToMerchant",
    "Trade",
    "TakeLoan",
    "RepayLoan",
    "UpgradeHouse",
    "DecorateHome",
    "InspectHome",
    "CritiqueHome",
    "Flirt",
    "StartRelationship",
    "RelationshipIntimacy",
    "BreakUp",
    "VoteForMayor",
]


@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int

    def contains(self, px: int, py: int) -> bool:
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h


class AgentVersePyxelUI:
    def __init__(self) -> None:
        pyxel.init(SCREEN_WIDTH, SCREEN_HEIGHT, title="AgentVerse Pyxel", fps=30)
        pyxel.mouse(True)

        self.world_state: Dict[str, Any] = {}
        self.agent_order: List[str] = []
        self.agent_locations: Dict[str, str] = {}
        self.location_rects: Dict[str, Rect] = {}
        self.agent_screen_positions: Dict[str, Tuple[int, int]] = {}
        self.selected_agent: Optional[str] = None
        self.selected_location: Optional[str] = None
        self.dashboard_tabs: List[str] = ["ACTIONS", "CONVOS", "AGENT", "REPORTS", "USER"]
        self.dashboard_tab_index: int = 0
        self.page_offsets: Dict[str, int] = {
            "ACTIONS": 0,
            "CONVOS": 0,
            "AGENT": 0,
            "REPORTS": 0,
            "USER": 0,
        }
        self.cam_x: float = 0
        self.cam_y: float = 0
        self.dragging_world: bool = False
        self.drag_prev: Tuple[int, int] = (0, 0)
        self.last_refresh_frame: int = -999
        self.refresh_error: str = ""
        self.runner_enabled: bool = False
        self.runner_meta: Dict[str, Any] = {}
        self.world_pixel_width = 320
        self.world_pixel_height = 220
        self.previous_mouse_down = False
        self.last_clicked_history_sender: Optional[str] = None
        self.selected_history_entry: Optional[Dict[str, Any]] = None
        self.last_state_signature: Tuple[Any, Any, Any] = ("", 0, 0)
        self.last_state_change_frame: int = 0
        self.user_mode: str = "CHAT"
        self.user_active_field: Optional[str] = None
        self.user_form: Dict[str, str] = {
            "receiver": "",
            "message": "",
            "sender": "Farmer01",
            "action_name": "Wait",
            "params": "last_time=10 minutes",
        }
        self.user_status: str = "Waiting for the next user turn."
        self.user_field_rects: Dict[str, Rect] = {}
        self.user_button_rects: Dict[str, Rect] = {}

        self._load_assets()
        self.refresh_world_state(force=True)
        pyxel.run(self.update, self.draw)

    def _load_assets(self) -> None:
        self._load_png_bank(HOUSE_BANK, str(ASSETS / "sprout-lands" / "wooden_house.png"))
        self._load_png_bank(CHAR_BANK, str(ASSETS / "trait-characters" / "characters_v3_colour.png"))

    def _load_png_bank(self, bank: int, path: str) -> None:
        width, height, rows = self._png_to_pyxel_rows(path)
        pyxel.images[bank].set(0, 0, rows)

    def _png_to_pyxel_rows(self, path: str) -> Tuple[int, int, List[str]]:
        with open(path, "rb") as file:
            data = file.read()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("unsupported sprite sheet format")
        pos = 8
        width = height = 0
        color_type = None
        idat = b""
        while pos < len(data):
            chunk_len = struct.unpack(">I", data[pos : pos + 4])[0]
            pos += 4
            chunk_type = data[pos : pos + 4]
            pos += 4
            chunk = data[pos : pos + chunk_len]
            pos += chunk_len + 4
            if chunk_type == b"IHDR":
                width, height, _bit_depth, color_type, _comp, _flt, _inter = struct.unpack(">IIBBBBB", chunk)
            elif chunk_type == b"IDAT":
                idat += chunk
            elif chunk_type == b"IEND":
                break
        if color_type != 6:
            raise ValueError("expected RGBA sprite sheet")
        raw = zlib.decompress(idat)
        stride = width * 4
        prev = bytearray(stride)
        cursor = 0
        rows: List[str] = []
        for _y in range(height):
            filter_type = raw[cursor]
            cursor += 1
            row = bytearray(raw[cursor : cursor + stride])
            cursor += stride
            if filter_type == 1:
                for index in range(stride):
                    row[index] = (row[index] + (row[index - 4] if index >= 4 else 0)) & 255
            elif filter_type == 2:
                for index in range(stride):
                    row[index] = (row[index] + prev[index]) & 255
            elif filter_type == 3:
                for index in range(stride):
                    left = row[index - 4] if index >= 4 else 0
                    up = prev[index]
                    row[index] = (row[index] + ((left + up) // 2)) & 255
            elif filter_type == 4:
                for index in range(stride):
                    left = row[index - 4] if index >= 4 else 0
                    up = prev[index]
                    up_left = prev[index - 4] if index >= 4 else 0
                    row[index] = (row[index] + self._paeth(left, up, up_left)) & 255
            prev = row
            encoded = []
            for pixel in range(0, stride, 4):
                r, g, b, a = row[pixel : pixel + 4]
                encoded.append(self._nearest_palette_hex(r, g, b, a))
            rows.append("".join(encoded))
        return width, height, rows

    def _paeth(self, a: int, b: int, c: int) -> int:
        prediction = a + b - c
        pa = abs(prediction - a)
        pb = abs(prediction - b)
        pc = abs(prediction - c)
        if pa <= pb and pa <= pc:
            return a
        if pb <= pc:
            return b
        return c

    def _nearest_palette_hex(self, r: int, g: int, b: int, a: int) -> str:
        if a < 128:
            return "0"
        best_index = 1
        best_distance = None
        for index, (pr, pg, pb) in enumerate(PYXEL_PALETTE[1:], start=1):
            distance = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
            if best_distance is None or distance < best_distance:
                best_index = index
                best_distance = distance
        return format(best_index, "x")

    def http_json(self, url: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None) -> Any:
        body = None
        headers = {}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=body, method=method, headers=headers)
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.loads(response.read().decode("utf-8"))

    def refresh_world_state(self, force: bool = False) -> None:
        if not force and pyxel.frame_count - self.last_refresh_frame < 30:
            return
        self.last_refresh_frame = pyxel.frame_count
        try:
            self.world_state = self.http_json(WORLD_STATE_URL)
            runner = self.http_json(RUNNER_STATUS_URL)
            self.runner_meta = dict(runner)
            self.runner_enabled = bool(runner.get("enabled"))
            self.refresh_error = ""
            self.agent_order = list(self.world_state.get("agent_order", []))
            self.agent_locations = dict(self.world_state.get("locations", {}))
            self._rebuild_world_geometry()
            signature = (
                self.world_state.get("time"),
                len(self.world_state.get("action_logs", [])),
                len(self.world_state.get("conversation_logs", [])),
            )
            if signature != self.last_state_signature:
                self.last_state_signature = signature
                self.last_state_change_frame = pyxel.frame_count
            if not self.selected_agent and self.agent_order:
                self.selected_agent = self.agent_order[0]
            if self.current_tab() != "AGENT":
                items = self.items_for_current_tab()
                if items and self.selected_history_entry is None:
                    self.selected_history_entry = items[0]
        except Exception as exc:  # pragma: no cover - network failure path
            self.refresh_error = str(exc)

    def _rebuild_world_geometry(self) -> None:
        self.world_pixel_width = WORLD_VIEW_WIDTH
        self.world_pixel_height = SCREEN_HEIGHT
        self.location_rects = {}
        home_names = [f"Farmer{index:02d} Home" for index in range(1, 21)]
        cols = 5
        home_w = 54
        home_h = 28
        start_x = 10
        start_y = 16
        gap_x = 6
        gap_y = 8
        for index, name in enumerate(home_names):
            col = index % cols
            row = index // cols
            self.location_rects[name] = Rect(
                x=start_x + col * (home_w + gap_x),
                y=start_y + row * (home_h + gap_y),
                w=home_w,
                h=home_h,
            )

        landmark_w = 86
        landmark_h = 34
        self.location_rects["Market"] = Rect(20, 190, landmark_w, landmark_h)
        self.location_rects["Bank"] = Rect(118, 190, landmark_w, landmark_h)
        self.location_rects["Plaza"] = Rect(216, 190, 46, 34)
        self.location_rects["Park"] = Rect(272, 190, 38, 34)
        self.agent_screen_positions = {}
        occupants: Dict[str, List[str]] = {}
        for agent, location in self.agent_locations.items():
            occupants.setdefault(location, []).append(agent)
        for location, agents in occupants.items():
            rect = self.location_rects.get(location)
            if not rect:
                continue
            agents = sorted(agents)
            for index, agent in enumerate(agents):
                cols = max(1, min(3 if location.endswith(" Home") else 4, rect.w // 14))
                gx = index % cols
                gy = index // cols
                px = rect.x + 6 + gx * 14
                py = rect.y + rect.h - 16 - gy * 12
                self.agent_screen_positions[agent] = (px, py)

    def screen_to_world(self, x: int, y: int) -> Tuple[int, int]:
        return x, y

    def update(self) -> None:
        self.handle_camera()
        self.handle_clicks()
        typing_in_user_field = self.handle_user_text_input()
        if pyxel.btnp(pyxel.KEY_R) and not typing_in_user_field:
            self.toggle_runner()
        if pyxel.btnp(pyxel.KEY_SPACE) and not typing_in_user_field:
            self.refresh_world_state(force=True)
        if pyxel.btnp(pyxel.KEY_TAB) and not typing_in_user_field:
            self.dashboard_tab_index = (self.dashboard_tab_index + 1) % len(self.dashboard_tabs)
            items = self.items_for_current_tab()
            self.selected_history_entry = items[0] if items else None
            self.user_active_field = None
        if pyxel.btnp(pyxel.KEY_Q) and not typing_in_user_field:
            self.page_previous()
        if pyxel.btnp(pyxel.KEY_E) and not typing_in_user_field:
            self.page_next()
        self.refresh_world_state()

    def handle_camera(self) -> None:
        self.cam_x = 0
        self.cam_y = 0

    def handle_clicks(self) -> None:
        mouse_down = pyxel.btn(pyxel.MOUSE_BUTTON_LEFT)
        just_pressed = mouse_down and not self.previous_mouse_down
        self.previous_mouse_down = mouse_down
        if not just_pressed:
            return

        if pyxel.mouse_x >= WORLD_VIEW_WIDTH:
            self.handle_side_panel_click()
            return

        wx, wy = self.screen_to_world(pyxel.mouse_x, pyxel.mouse_y)
        for agent, (ax, ay) in reversed(list(self.agent_screen_positions.items())):
            if abs(wx - ax) <= 8 and abs(wy - ay) <= 8:
                self.selected_agent = agent
                self.selected_location = self.agent_locations.get(agent)
                return

        for location, rect in self.location_rects.items():
            if rect.contains(wx, wy):
                self.selected_location = location
                return

    def handle_side_panel_click(self) -> None:
        local_y = pyxel.mouse_y
        if 8 <= pyxel.mouse_x <= SCREEN_WIDTH - 8 and 8 <= local_y <= 22:
            self.toggle_runner()
            return
        if 60 <= local_y <= 74:
            tab_w = 26
            tab_gap = 2
            for index, _ in enumerate(self.dashboard_tabs):
                tab_x = SIDE_PANEL_X + 8 + index * (tab_w + tab_gap)
                if tab_x <= pyxel.mouse_x <= tab_x + tab_w:
                    self.dashboard_tab_index = index
                    items = self.items_for_current_tab()
                    self.selected_history_entry = items[0] if items else None
                    self.user_active_field = None
                    return
        if self.current_tab() == "USER" and self.handle_user_turn_click():
            return
        if 248 <= local_y <= 262:
            if SIDE_PANEL_X + 8 <= pyxel.mouse_x <= SIDE_PANEL_X + 42:
                self.page_previous()
                return
            if SCREEN_WIDTH - 42 <= pyxel.mouse_x <= SCREEN_WIDTH - 8:
                self.page_next()
                return
        self.handle_history_row_click(local_y)

    def current_tab(self) -> str:
        return self.dashboard_tabs[self.dashboard_tab_index]

    def page_previous(self) -> None:
        tab = self.current_tab()
        if tab in {"AGENT", "USER"}:
            return
        self.page_offsets[tab] = max(0, self.page_offsets.get(tab, 0) - self.page_size_for(tab))
        items = self.items_for_current_tab()
        offset = self.page_offsets.get(tab, 0)
        if items[offset: offset + self.page_size_for(tab)]:
            self.selected_history_entry = items[offset]

    def page_next(self) -> None:
        tab = self.current_tab()
        if tab in {"AGENT", "USER"}:
            return
        items = self.items_for_current_tab()
        next_offset = self.page_offsets.get(tab, 0) + self.page_size_for(tab)
        if next_offset < len(items):
            self.page_offsets[tab] = next_offset
            self.selected_history_entry = items[next_offset]

    def page_size_for(self, tab: str) -> int:
        return 3 if tab in {"ACTIONS", "CONVOS", "REPORTS"} else 0

    def items_for_current_tab(self) -> List[Dict[str, Any]]:
        tab = self.current_tab()
        if tab == "ACTIONS":
            return list(reversed(self.world_state.get("action_logs", [])))
        if tab == "CONVOS":
            return list(reversed(self.world_state.get("conversation_logs", [])))
        if tab == "REPORTS":
            return list(reversed(self.world_state.get("daily_reports", [])))
        if tab == "USER":
            return []
        return self.build_agent_history_items(self.selected_agent)

    def current_user_turn(self) -> Dict[str, Any]:
        user_turn = self.world_state.get("user_turn")
        if isinstance(user_turn, dict):
            return user_turn
        runner_turn = self.runner_meta.get("user_turn")
        if isinstance(runner_turn, dict):
            return runner_turn
        return {"ready": False, "round": 0, "completed_agents": 0, "total_agents": len(self.agent_order)}

    def handle_user_turn_click(self) -> bool:
        for name, rect in self.user_button_rects.items():
            if rect.contains(pyxel.mouse_x, pyxel.mouse_y):
                if name == "mode_chat":
                    self.user_mode = "CHAT"
                    self.user_active_field = "message"
                elif name == "mode_action":
                    self.user_mode = "ACTION"
                    self.user_active_field = "params"
                elif name == "submit_chat":
                    self.submit_user_chat()
                elif name == "submit_action":
                    self.submit_user_action()
                return True
        for name, rect in self.user_field_rects.items():
            if rect.contains(pyxel.mouse_x, pyxel.mouse_y):
                self.user_active_field = name
                return True
        self.user_active_field = None
        return False

    def handle_user_text_input(self) -> bool:
        if self.current_tab() != "USER" or not self.user_active_field:
            return False
        active = self.user_active_field
        consumed = False
        if pyxel.btnp(pyxel.KEY_BACKSPACE):
            self.user_form[active] = self.user_form.get(active, "")[:-1]
            return True
        delete_key = getattr(pyxel, "KEY_DELETE", None)
        if delete_key is not None and pyxel.btnp(delete_key):
            self.user_form[active] = ""
            return True
        if pyxel.btnp(pyxel.KEY_ESCAPE):
            self.user_active_field = None
            return True
        keymap = [
            ("KEY_SPACE", " "),
            ("KEY_MINUS", "-"),
            ("KEY_EQUALS", "="),
            ("KEY_COMMA", ","),
            ("KEY_PERIOD", "."),
            ("KEY_SLASH", "/"),
        ]
        for key_name, char in keymap:
            key_code = getattr(pyxel, key_name, None)
            if key_code is not None and pyxel.btnp(key_code):
                self.user_form[active] = self.user_form.get(active, "") + char
                consumed = True
        for digit in "0123456789":
            key_code = getattr(pyxel, f"KEY_{digit}", None)
            if key_code is not None and pyxel.btnp(key_code):
                self.user_form[active] = self.user_form.get(active, "") + digit
                consumed = True
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            key_code = getattr(pyxel, f"KEY_{letter}", None)
            if key_code is not None and pyxel.btnp(key_code):
                self.user_form[active] = self.user_form.get(active, "") + letter.lower()
                consumed = True
        return consumed

    def submit_user_chat(self) -> None:
        user_turn = self.current_user_turn()
        if not user_turn.get("ready"):
            self.user_status = "User turn is not ready yet."
            return
        receiver = self.resolve_agent_name(self.user_form.get("receiver", ""))
        message = self.user_form.get("message", "").strip()
        if not receiver:
            self.user_status = "Set a valid receiver."
            return
        if not message:
            self.user_status = "Chat message is empty."
            return
        try:
            receiver_id = self.agent_order.index(receiver)
        except ValueError:
            self.user_status = "Receiver is not in the current agent order."
            return
        try:
            self.http_json(
                CHAT_URL,
                method="POST",
                payload={
                    "content": message,
                    "sender": "Brendan",
                    "receiver": receiver,
                    "receiver_id": receiver_id,
                },
            )
            self.user_form["message"] = ""
            self.user_status = f"Sent chat to {receiver}."
            self.refresh_world_state(force=True)
        except Exception as exc:  # pragma: no cover
            self.user_status = f"Chat failed: {exc}"

    def submit_user_action(self) -> None:
        user_turn = self.current_user_turn()
        if not user_turn.get("ready"):
            self.user_status = "User turn is not ready yet."
            return
        sender = self.resolve_agent_name(self.user_form.get("sender", ""))
        action_name = self.user_form.get("action_name", "").strip()
        if not sender:
            self.user_status = "Set a valid sender."
            return
        if not action_name:
            self.user_status = "Action name is empty."
            return
        payload = {"action": action_name}
        try:
            payload.update(self.parse_action_params(self.user_form.get("params", "")))
        except ValueError as exc:
            self.user_status = f"Params error: {exc}"
            return
        try:
            result = self.http_json(
                AGENT_ACTION_URL,
                method="POST",
                payload={"sender": sender, "action": payload},
            )
            if not result.get("ok"):
                self.user_status = f"Action failed: {result.get('error', 'unknown error')}"
                return
            self.user_status = f"Committed {action_name} as {sender}."
            self.refresh_world_state(force=True)
        except Exception as exc:  # pragma: no cover
            self.user_status = f"Action failed: {exc}"

    def parse_action_params(self, raw: str) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        for chunk in [part.strip() for part in raw.split(",") if part.strip()]:
            if "=" not in chunk:
                raise ValueError(f"expected key=value in '{chunk}'")
            key, value = [part.strip() for part in chunk.split("=", 1)]
            if not key:
                raise ValueError("missing parameter key")
            if "|" in value:
                params[key] = [self.coerce_param_value(item.strip()) for item in value.split("|") if item.strip()]
            else:
                params[key] = self.coerce_param_value(value)
        return params

    def coerce_param_value(self, value: str) -> Any:
        lowered = value.lower()
        if lowered in {"true", "false"}:
            return lowered == "true"
        if value.isdigit():
            return int(value)
        return value

    def resolve_agent_name(self, raw: str) -> str:
        query = raw.strip().lower()
        if not query:
            return ""
        for agent in self.agent_order:
            if query == agent.lower():
                return agent
        compact = query.replace(" ", "")
        for agent in self.agent_order:
            if compact == agent.lower():
                return agent
        return ""

    def handle_history_row_click(self, local_y: int) -> None:
        row_top = 106
        row_height = 18 if self.current_tab() != "AGENT" else 20
        if local_y < row_top or local_y > 160:
            return
        if self.current_tab() == "AGENT":
            return
        row = (local_y - row_top) // row_height
        items = self.items_for_current_tab()
        index = self.page_offsets.get(self.current_tab(), 0) + row
        if not (0 <= index < len(items)):
            return
        entry = items[index]
        self.selected_history_entry = entry
        sender = entry.get("sender") or entry.get("from") or entry.get("agent")
        if isinstance(sender, str) and sender:
            self.selected_agent = sender
            self.last_clicked_history_sender = sender

    def toggle_runner(self) -> None:
        try:
            url = RUNNER_STOP_URL if self.runner_enabled else RUNNER_START_URL
            self.http_json(url, method="POST")
            self.runner_enabled = not self.runner_enabled
        except Exception as exc:  # pragma: no cover
            self.refresh_error = str(exc)

    def draw(self) -> None:
        pyxel.cls(1)
        self.draw_world()
        self.draw_side_panel()

    def draw_world(self) -> None:
        pyxel.clip(0, 0, WORLD_VIEW_WIDTH, SCREEN_HEIGHT)
        self.draw_terrain()
        self.draw_locations()
        self.draw_agents()
        self.draw_selected_home_overlay()
        pyxel.clip()
        pyxel.rectb(0, 0, WORLD_VIEW_WIDTH, SCREEN_HEIGHT, 13)

    def draw_terrain(self) -> None:
        pyxel.cls(11)
        for y in range(0, SCREEN_HEIGHT, 14):
            pyxel.line(0, y, WORLD_VIEW_WIDTH, y, 10)
        for x in range(0, WORLD_VIEW_WIDTH, 16):
            pyxel.line(x, 0, x, SCREEN_HEIGHT, 3)
        pyxel.rect(8, 8, 302, 166, 11)
        pyxel.rectb(8, 8, 302, 166, 3)
        pyxel.text(118, 4, "RESIDENTIAL BLOCKS", 3)
        pyxel.rect(12, 184, 296, 46, 11)
        pyxel.rectb(12, 184, 296, 46, 4)
        pyxel.text(116, 178, "CIVIC DISTRICT", 4)

    def draw_locations(self) -> None:
        for name, rect in self.location_rects.items():
            rect = self.location_rects.get(name)
            if not rect:
                continue
            if name.endswith(" Home"):
                self.draw_home(name, rect)
            elif name == "Market":
                self.draw_market(rect)
            elif name == "Bank":
                self.draw_bank(rect)
            elif name == "Plaza":
                self.draw_plaza(rect)
            elif name == "Park":
                self.draw_park(rect)
            label_y = rect.y - 10
            pyxel.text(rect.x + 1, label_y + 1, name.replace("Farmer", "F").replace(" Home", ""), 1)
            pyxel.text(rect.x, label_y, name.replace("Farmer", "F").replace(" Home", ""), 7)

    def draw_home(self, name: str, rect: Rect) -> None:
        owner = name.replace(" Home", "")
        accent = self.color_for_agent(owner)
        house = (self.world_state.get("houses") or {}).get(owner, {})
        tier = str(house.get("tier", "house"))
        border = 10 if tier == "mansion" else accent
        pyxel.rect(rect.x, rect.y, rect.w, rect.h, 12)
        pyxel.rectb(rect.x, rect.y, rect.w, rect.h, border)
        pyxel.rect(rect.x + 2, rect.y + rect.h - 6, rect.w - 4, 4, 11)
        pyxel.line(rect.x + 4, rect.y + rect.h - 8, rect.x + rect.w - 5, rect.y + rect.h - 8, 3)
        pyxel.line(rect.x + 6, rect.y + rect.h - 2, rect.x + rect.w - 7, rect.y + rect.h - 2, 3)
        if tier == "mansion":
            self.draw_house_shape(rect, roof=10, wall=7, trim=13, door=4, accent=border, mansion=True)
            pyxel.text(rect.x + rect.w - 14, rect.y + 2, "M", 10)
        else:
            self.draw_house_shape(rect, roof=accent, wall=7, trim=13, door=4, accent=border, mansion=False)
        pyxel.rect(rect.x + 2, rect.y + 2, 5, 5, border)
        self.draw_plot_dots(owner, rect.x + 4, rect.y + rect.h - 6)

    def draw_house_shape(
        self,
        rect: Rect,
        *,
        roof: int,
        wall: int,
        trim: int,
        door: int,
        accent: int,
        mansion: bool,
    ) -> None:
        body_x = rect.x + 11
        body_y = rect.y + (9 if mansion else 10)
        body_w = rect.w - 22
        body_h = 11 if mansion else 10
        roof_peak_y = rect.y + (1 if mansion else 3)
        roof_left_x = rect.x + 8
        roof_right_x = rect.x + rect.w - 9
        roof_base_y = body_y
        pyxel.tri(roof_left_x, roof_base_y, rect.x + rect.w // 2, roof_peak_y, roof_right_x, roof_base_y, roof)
        pyxel.line(roof_left_x, roof_base_y, roof_right_x, roof_base_y, 1)
        pyxel.rect(body_x, body_y, body_w, body_h, wall)
        pyxel.rectb(body_x, body_y, body_w, body_h, trim)
        window_y = body_y + 2
        pyxel.rect(body_x + 4, window_y, 4, 4, 6)
        pyxel.rect(body_x + body_w - 8, window_y, 4, 4, 6)
        pyxel.rect(body_x + body_w // 2 - 2, body_y + body_h - 5, 5, 5, door)
        pyxel.line(body_x + body_w // 2, body_y + body_h - 5, body_x + body_w // 2, body_y + body_h - 1, 1)
        if mansion:
            pyxel.rect(body_x - 2, body_y + body_h - 2, 2, 2, accent)
            pyxel.rect(body_x + body_w, body_y + body_h - 2, 2, 2, accent)
            pyxel.rect(body_x + 1, body_y - 2, body_w - 2, 2, 15)

    def draw_plot_dots(self, owner: str, x: int, y: int) -> None:
        plots = [plot for plot in self.world_state.get("farm_plots", {}).values() if plot["owner"] == owner]
        counts = {"red": 0, "yellow": 0, "green": 0}
        for plot in plots:
            status = plot.get("status", "empty")
            if status == "mature":
                counts["green"] += 1
            elif status in {"planted", "sprout"}:
                counts["yellow"] += 1
            else:
                counts["red"] += 1
        colors = [8, 10, 11]
        values = [counts["red"], counts["yellow"], counts["green"]]
        for index, (color, value) in enumerate(zip(colors, values)):
            pyxel.circ(x + index * 8, y, 2, color)
            if value > 0:
                pyxel.text(x + index * 8 + 3, y - 2, str(min(9, value)), 5)

    def draw_selected_home_overlay(self) -> None:
        location = self.selected_location or self.agent_locations.get(self.selected_agent or "", "")
        if not location or not location.endswith(" Home"):
            return
        owner = location.replace(" Home", "")
        house = (self.world_state.get("houses") or {}).get(owner)
        if not house:
            return
        panel_x = 14
        panel_y = 94
        panel_w = 156
        panel_h = 132
        pyxel.rect(panel_x, panel_y, panel_w, panel_h, 1)
        pyxel.rectb(panel_x, panel_y, panel_w, panel_h, 13)
        title = f"{owner.replace('Farmer', 'F')} {house.get('tier', 'house')}"
        pyxel.text(panel_x + 4, panel_y + 4, title[:24], 10 if house.get("tier") == "mansion" else 7)
        pyxel.text(panel_x + 4, panel_y + 12, "8x8 farm grid", 6)
        grid_x = panel_x + 10
        grid_y = panel_y + 24
        cell = 12
        owner_plots = sorted(
            [plot for plot in self.world_state.get("farm_plots", {}).values() if plot["owner"] == owner],
            key=lambda plot: (int(plot.get("grid_y", 0)), int(plot.get("grid_x", 0))),
        )
        by_coord = {(int(plot.get("grid_x", 0)), int(plot.get("grid_y", 0))): plot for plot in owner_plots}
        for gy in range(8):
            for gx in range(8):
                cx = grid_x + gx * cell
                cy = grid_y + gy * cell
                pyxel.rectb(cx, cy, 10, 10, 5)
                plot = by_coord.get((gx, gy), {})
                status = str(plot.get("status", "empty"))
                color = 8
                if status in {"planted", "sprout"}:
                    color = 10
                elif status == "mature":
                    color = 11
                pyxel.circ(cx + 5, cy + 5, 3, color)
        legend_y = panel_y + 122
        pyxel.circ(panel_x + 10, legend_y, 3, 8)
        pyxel.text(panel_x + 16, legend_y - 2, "early", 7)
        pyxel.circ(panel_x + 54, legend_y, 3, 10)
        pyxel.text(panel_x + 60, legend_y - 2, "grow", 7)
        pyxel.circ(panel_x + 98, legend_y, 3, 11)
        pyxel.text(panel_x + 104, legend_y - 2, "mature", 7)

    def draw_market(self, rect: Rect) -> None:
        pyxel.rect(rect.x, rect.y, rect.w, rect.h, 10)
        pyxel.rectb(rect.x, rect.y, rect.w, rect.h, 9)
        for index, merchant in enumerate(sorted((self.world_state.get("merchant_profit") or {}).keys())):
            chip_x = rect.x + 8 + index * 18
            pyxel.rect(chip_x, rect.y + 8, 14, 10, 6 if merchant == self.selected_agent else 5)
            pyxel.text(chip_x + 2, rect.y + 10, f"M{index+1}", 0)
        pyxel.rect(rect.x + 12, rect.y + rect.h - 10, rect.w - 24, 4, 4)
        pyxel.text(rect.x + 28, rect.y + 22, "TRADE", 1)

    def draw_bank(self, rect: Rect) -> None:
        pyxel.rect(rect.x, rect.y, rect.w, rect.h, 6)
        pyxel.rectb(rect.x, rect.y, rect.w, rect.h, 7)
        pyxel.rect(rect.x + rect.w // 2 - 10, rect.y + 8, 20, 14, 7)
        pyxel.text(rect.x + rect.w // 2 - 3, rect.y + 12, "$", 1)
        pyxel.text(rect.x + 16, rect.y + 24, "LOANS", 1)
        pyxel.text(rect.x + 12, rect.y + rect.h - 10, "5% APR/DAY", 1)

    def draw_plaza(self, rect: Rect) -> None:
        pyxel.rect(rect.x, rect.y, rect.w, rect.h, 12)
        pyxel.rectb(rect.x, rect.y, rect.w, rect.h, 13)
        pyxel.circ(rect.x + rect.w // 2, rect.y + rect.h // 2, 8, 7)
        pyxel.text(rect.x + 8, rect.y + 24, "MEET", 1)

    def draw_park(self, rect: Rect) -> None:
        pyxel.rect(rect.x, rect.y, rect.w, rect.h, 3)
        pyxel.rectb(rect.x, rect.y, rect.w, rect.h, 11)
        pyxel.line(rect.x + rect.w // 2, rect.y + 6, rect.x + rect.w // 2, rect.y + rect.h - 6, 10)
        pyxel.line(rect.x + 6, rect.y + rect.h // 2, rect.x + rect.w - 6, rect.y + rect.h // 2, 10)
        pyxel.circ(rect.x + 10, rect.y + 10, 4, 11)
        pyxel.circ(rect.x + rect.w - 10, rect.y + rect.h - 10, 4, 11)

    def draw_agents(self) -> None:
        for agent in self.agent_order:
            pos = self.agent_screen_positions.get(agent)
            if not pos:
                continue
            x, y = pos
            self.draw_agent_sprite(agent, x, y)
            if agent == self.selected_agent:
                pyxel.circb(x + 4, y + 4, 7, 10)

    def draw_agent_sprite(self, agent: str, x: int, y: int) -> None:
        profile = (self.world_state.get("agent_profiles") or {}).get(agent, {})
        frame = int(profile.get("sprite_frame", 0)) % 200
        cols = 10
        u = (frame % cols) * 16
        v = (frame // cols) * 16
        pyxel.rect(x + 1, y + 1, 14, 14, 7)
        pyxel.rect(x + 4, y + 14, 8, 2, 1)
        pyxel.blt(x, y, CHAR_BANK, u, v, 16, 16, 0)
        role = (self.world_state.get("agent_roles") or {}).get(agent, "")
        if role == "merchant":
            pyxel.rectb(x - 1, y - 1, 18, 18, 10)
        else:
            pyxel.rectb(x, y, 16, 16, 12)

    def draw_side_panel(self) -> None:
        pyxel.rect(SIDE_PANEL_X, 0, SCREEN_WIDTH - SIDE_PANEL_X, SCREEN_HEIGHT, 0)
        pyxel.rectb(SIDE_PANEL_X, 0, SCREEN_WIDTH - SIDE_PANEL_X, SCREEN_HEIGHT, 13)
        self.draw_runner_chip()
        self.draw_header()
        self.draw_tab_bar()
        self.draw_history_panel()
        self.draw_pager()
        if self.refresh_error:
            self.draw_wrapped_text(SIDE_PANEL_X + 8, SCREEN_HEIGHT - 42, f"Backend error: {self.refresh_error}", 8, 17, 8)

    def draw_runner_chip(self) -> None:
        label = "RUNNER ON" if self.runner_enabled else "RUNNER OFF"
        color = 3 if self.runner_enabled else 8
        pyxel.rect(SIDE_PANEL_X + 8, 8, 80, 14, color)
        pyxel.text(SIDE_PANEL_X + 18, 13, label, 0)
        pyxel.text(SIDE_PANEL_X + 92, 13, "R TOGGLE", 7)

    def draw_header(self) -> None:
        day = self.world_state.get("day_number", "-")
        sim_time = self.world_state.get("time", "")
        pyxel.text(SIDE_PANEL_X + 8, 30, f"DAY {day}", 10)
        pyxel.text(SIDE_PANEL_X + 8, 40, sim_time[11:16] if sim_time else "--:--", 7)
        mayor = self.world_state.get("mayor") or "none"
        pyxel.text(SIDE_PANEL_X + 8, 50, f"MAYOR {mayor}", 6)
        stale_frames = pyxel.frame_count - self.last_state_change_frame
        if stale_frames > 300:
            pyxel.text(SIDE_PANEL_X + 104, 30, "STALE", 8)
        batch = self.runner_meta.get("batch_size")
        if batch:
            pyxel.text(SIDE_PANEL_X + 88, 40, f"B{batch}", 12)
        last_error = str(self.runner_meta.get("last_error") or "")
        if last_error:
            pyxel.text(SIDE_PANEL_X + 88, 50, "ERR", 8)

    def draw_tab_bar(self) -> None:
        y = 60
        tab_w = 26
        tab_gap = 2
        labels = {
            "ACTIONS": "ACT",
            "CONVOS": "CNV",
            "AGENT": "AGN",
            "REPORTS": "RPT",
            "USER": "USR",
        }
        for index, tab in enumerate(self.dashboard_tabs):
            x = SIDE_PANEL_X + 8 + index * (tab_w + tab_gap)
            active = index == self.dashboard_tab_index
            pyxel.rect(x, y, tab_w, 12, 5 if active else 1)
            pyxel.rectb(x, y, tab_w, 12, 13 if active else 6)
            pyxel.text(x + 4, y + 3, labels.get(tab, tab[:3]), 0 if active else 7)

    def draw_history_panel(self) -> None:
        x = SIDE_PANEL_X + 8
        y = 76
        w = SCREEN_WIDTH - SIDE_PANEL_X - 16
        h = 186 if self.current_tab() == "USER" else 168
        pyxel.rect(x, y, w, h, 1)
        pyxel.rectb(x, y, w, h, 13)
        tab = self.current_tab()
        title = {
            "ACTIONS": "ALL ACTION HISTORY",
            "CONVOS": "ALL CONVERSATION HISTORY",
            "AGENT": f"{(self.selected_agent or 'NO AGENT').upper()} INFO",
            "REPORTS": "DAILY REPORT HISTORY",
            "USER": "USER TURN CONTROLS",
        }[tab]
        pyxel.text(x + 6, y + 6, title[:28], 10)
        if tab == "AGENT":
            self.draw_agent_info_panel(x + 6, y + 18, w - 12)
            return
        if tab == "USER":
            self.draw_user_turn_panel(x + 6, y + 18, w - 12)
            return
        items = self.items_for_current_tab()
        offset = self.page_offsets.get(tab, 0)
        visible = items[offset : offset + self.page_size_for(tab)]
        row_y = y + 20
        detail_h = 82
        detail_y = y + h - detail_h - 4
        if not visible:
            pyxel.text(x + 6, row_y, "NO HISTORY", 7)
            self.draw_selected_detail_panel(x + 4, detail_y, w - 8, detail_h)
            return
        for entry in visible:
            if tab == "ACTIONS":
                self.draw_action_row(x + 6, row_y, entry)
                row_y += 18
            elif tab == "CONVOS":
                self.draw_conversation_row(x + 6, row_y, entry)
                row_y += 18
            elif tab == "REPORTS":
                self.draw_report_row(x + 6, row_y, entry)
                row_y += 18
            else:
                self.draw_agent_history_row(x + 6, row_y, entry)
                row_y += 20
        self.draw_selected_detail_panel(x + 4, detail_y, w - 8, detail_h)

    def draw_agent_info_panel(self, x: int, y: int, w: int) -> None:
        if not self.selected_agent:
            pyxel.text(x, y, "NO AGENT SELECTED", 7)
            return

        agent = self.selected_agent
        profile = (self.world_state.get("agent_profiles") or {}).get(agent, {})
        balances = self.world_state.get("balances") or {}
        inventories = self.world_state.get("inventories") or {}
        debts = self.world_state.get("bank_accounts") or {}
        actions_remaining = self.world_state.get("actions_remaining") or {}
        relationships = self.world_state.get("relationship_status") or {}

        location = self.agent_locations.get(agent, "unknown")
        balance = balances.get(agent, 0)
        inventory = inventories.get(agent, {})
        debt = ((debts.get(agent) or {}).get("principal", 0))
        actions = actions_remaining.get(agent, "exempt")
        role = (self.world_state.get("agent_roles") or {}).get(agent, "?")
        traits = (profile.get("traits") or {})

        pyxel.text(x, y, agent[:20], self.color_for_agent(agent))
        pyxel.text(x, y + 8, f"{role} @ {location[:14]}", 7)
        pyxel.text(x, y + 16, f"balance {balance}", 10)
        pyxel.text(x + 70, y + 16, f"debt {debt}", 8 if debt else 11)
        pyxel.text(x, y + 24, f"actions {actions}", 6)

        partner = self.current_partner_for(agent, relationships)
        if partner:
            pyxel.text(x, y + 32, f"partner {partner[:12]}", 13)
        else:
            pyxel.text(x, y + 32, "partner none", 5)

        interest_text = ", ".join(profile.get("interests", [])[:2]) or "none"
        self.draw_wrapped_text(x, y + 40, interest_text, 24, 8, 11, max_lines=2)

        inv_items = list(sorted(inventory.items()))
        pyxel.text(x, y + 58, "inventory", 10)
        if not inv_items:
            pyxel.text(x, y + 66, "empty", 5)
        else:
            row_y = y + 66
            for name, qty in inv_items[:2]:
                self.draw_wrapped_text(x, row_y, f"{name} x{qty}", 22, 8, 7, max_lines=1)
                row_y += 10

        pyxel.text(x, y + 90, "traits", 10)
        trait_lines = [
            f"cha {traits.get('charisma','?')} int {traits.get('intelligence','?')}",
            f"wis {traits.get('wisdom','?')} str {traits.get('strength','?')}",
            f"flr {traits.get('flirtation','?')} det {traits.get('determination','?')}",
            f"evl {traits.get('evil','?')} crp {traits.get('creepy_presence', traits.get('creepy','?'))}",
        ]
        for index, line in enumerate(trait_lines):
            pyxel.text(x, y + 98 + index * 8, line[:24], 7)

    def draw_user_turn_panel(self, x: int, y: int, w: int) -> None:
        self.user_field_rects = {}
        self.user_button_rects = {}
        turn = self.current_user_turn()
        ready = bool(turn.get("ready"))
        round_number = turn.get("round", 0)
        completed = turn.get("completed_agents", 0)
        total = turn.get("total_agents", len(self.agent_order))
        status_color = 11 if ready else 8
        pyxel.text(x, y, f"ROUND {round_number}  {completed}/{total}", 6)
        pyxel.text(x, y + 8, "USER TURN READY" if ready else "WAITING FOR AGENT ROUND", status_color)
        if self.runner_meta.get("paused_for_user_turn"):
            pyxel.text(x + 108, y + 8, "PAUSED", 10)

        mode_y = y + 20
        self.draw_user_button("mode_chat", x, mode_y, 42, 12, "CHAT", self.user_mode == "CHAT")
        self.draw_user_button("mode_action", x + 48, mode_y, 42, 12, "ACT", self.user_mode == "ACTION")

        fields_y = y + 38
        if self.user_mode == "CHAT":
            self.draw_user_field("receiver", x, fields_y, w, "TO", self.user_form.get("receiver", ""))
            self.draw_user_field("message", x, fields_y + 20, w, "MSG", self.user_form.get("message", ""))
            self.draw_user_button("submit_chat", x, fields_y + 42, 64, 12, "SEND", ready)
            self.draw_wrapped_text(x + 70, fields_y + 42, "Click a field, type, then SEND.", 20, 8, 7, max_lines=2)
            status_y = fields_y + 60
        else:
            self.draw_user_field("sender", x, fields_y, w, "AS", self.user_form.get("sender", ""))
            self.draw_user_field("action_name", x, fields_y + 20, w, "ACT", self.user_form.get("action_name", ""))
            self.draw_user_field("params", x, fields_y + 40, w, "ARGS", self.user_form.get("params", ""))
            self.draw_user_button("submit_action", x, fields_y + 62, 64, 12, "APPLY", ready)
            self.draw_wrapped_text(x + 70, fields_y + 62, "Use key=value, key=a|b for lists.", 20, 8, 7, max_lines=2)
            status_y = fields_y + 80

        pyxel.text(x, status_y, self.user_status[:31], 11 if ready else 7)
        actions_y = status_y + 12
        pyxel.text(x, actions_y, "AVAILABLE ACTIONS", 10)
        self.draw_wrapped_text(x, actions_y + 8, ",".join(USER_ACTIONS), 34, 5, 7, max_lines=6)

    def draw_user_field(self, name: str, x: int, y: int, w: int, label: str, value: str) -> None:
        field_rect = Rect(x + 24, y - 2, w - 24, 14)
        self.user_field_rects[name] = field_rect
        active = self.user_active_field == name
        pyxel.text(x, y + 2, label, 10)
        pyxel.rect(field_rect.x, field_rect.y, field_rect.w, field_rect.h, 1)
        pyxel.rectb(field_rect.x, field_rect.y, field_rect.w, field_rect.h, 13 if active else 5)
        shown = value[-26:] if len(value) > 26 else value
        pyxel.text(field_rect.x + 3, field_rect.y + 4, shown, 7)

    def draw_user_button(self, name: str, x: int, y: int, w: int, h: int, label: str, enabled: bool) -> None:
        self.user_button_rects[name] = Rect(x, y, w, h)
        fill = 3 if enabled else 5
        border = 11 if enabled else 13
        text_color = 0 if enabled else 7
        pyxel.rect(x, y, w, h, fill)
        pyxel.rectb(x, y, w, h, border)
        pyxel.text(x + 6, y + 3, label, text_color)

    def current_partner_for(self, agent: str, relationships: Dict[str, Any]) -> str:
        for relation in relationships.values():
            agents = relation.get("agents") or []
            if relation.get("status") == "dating" and agent in agents:
                for other in agents:
                    if other != agent:
                        return other
        return ""

    def draw_action_row(self, x: int, y: int, entry: Dict[str, Any]) -> None:
        color = 8 if entry.get("status") == "failed" else 7
        sender = str(entry.get("sender", "?"))
        action = str(entry.get("action", "?"))
        pyxel.text(x, y, f"{sender[:8]} {action[:10]}", color)
        pyxel.text(x, y + 8, str(entry.get("summary", ""))[:24], 5)

    def draw_conversation_row(self, x: int, y: int, entry: Dict[str, Any]) -> None:
        sender = str(entry.get("from", "?"))
        receiver = str(entry.get("to", "?"))
        pyxel.text(x, y, f"{sender[:7]}->{receiver[:7]}", 11)
        pyxel.text(x, y + 8, str(entry.get("text", ""))[:24], 7)

    def draw_report_row(self, x: int, y: int, entry: Dict[str, Any]) -> None:
        day = entry.get("day_number", "?")
        mayor = entry.get("mayor") or "none"
        top = (entry.get("merchant_rankings") or [{}])[0]
        top_merchant = top.get("merchant", "?")
        top_profit = top.get("profit", "?")
        pyxel.text(x, y, f"DAY {day} MAYOR {str(mayor)[:8]}", 10)
        pyxel.text(x, y + 8, f"TOP {str(top_merchant)[:8]} {top_profit}", 7)

    def build_agent_history_items(self, agent: Optional[str]) -> List[Dict[str, Any]]:
        if not agent:
            return []
        actions = [
            {
                "kind": "action",
                "time": entry.get("time", ""),
                "text": f"{entry.get('action','?')}: {entry.get('summary','')}",
                "status": entry.get("status", "applied"),
                "agent": agent,
            }
            for entry in (self.world_state.get("agent_action_history", {}) or {}).get(agent, [])
        ]
        conversations = [
            {
                "kind": "conversation",
                "time": entry.get("time", ""),
                "text": f"{entry.get('from','?')}->{entry.get('to','?')}: {entry.get('text','')}",
                "status": "conversation",
                "agent": agent,
            }
            for entry in (self.world_state.get("agent_conversation_history", {}) or {}).get(agent, [])
        ]
        bank_entries = [
            {
                "kind": "bank",
                "time": entry.get("time", ""),
                "text": f"{entry.get('event','bank')} {entry.get('amount',0)} debt->{entry.get('debt_after',0)}",
                "status": "bank",
                "agent": agent,
            }
            for entry in ((self.world_state.get("bank_accounts") or {}).get(agent, {}) or {}).get("history", [])
        ]
        combined = actions + conversations + bank_entries
        combined.sort(key=lambda item: item.get("time", ""), reverse=True)
        return combined

    def draw_agent_history_row(self, x: int, y: int, entry: Dict[str, Any]) -> None:
        kind = entry.get("kind", "action")
        color = 6 if kind == "bank" else (11 if kind == "conversation" else (8 if entry.get("status") == "failed" else 7))
        pyxel.text(x, y, f"{kind[:4].upper()} {str(entry.get('time',''))[11:16]}", color)
        pyxel.text(x, y + 8, str(entry.get("text", ""))[:24], 5)

    def draw_selected_detail_panel(self, x: int, y: int, w: int, h: int) -> None:
        if self.current_tab() == "AGENT":
            return
        pyxel.rect(x, y, w, h, 0)
        pyxel.rectb(x, y, w, h, 13)
        entry = self.selected_history_entry
        if not entry:
            pyxel.text(x + 4, y + 4, "SELECT A ROW FOR DETAILS", 5)
            return
        pyxel.text(x + 4, y + 4, self.format_entry_label(entry)[:34], 10)
        self.draw_wrapped_text(x + 4, y + 14, self.format_entry_detail(entry), 34, 8, 7, max_lines=7)

    def format_entry_label(self, entry: Dict[str, Any]) -> str:
        if self.current_tab() == "ACTIONS":
            return f"{entry.get('sender','?')} {entry.get('action','?')} {entry.get('status','')}".strip()
        if self.current_tab() == "CONVOS":
            return f"{entry.get('from','?')} -> {entry.get('to','?')}"
        if self.current_tab() == "REPORTS":
            return f"DAY {entry.get('day_number','?')} REPORT"
        return str(entry.get("kind", "entry")).upper()

    def format_entry_detail(self, entry: Dict[str, Any]) -> str:
        if self.current_tab() == "ACTIONS":
            details = entry.get("details")
            if details:
                return json.dumps(details, ensure_ascii=True) if isinstance(details, dict) else str(details)
            return str(entry.get("summary") or "")
        if self.current_tab() == "CONVOS":
            return str(entry.get("text") or "")
        if self.current_tab() == "REPORTS":
            return str(entry.get("summary") or entry)
        return str(entry.get("text") or "")

    def draw_pager(self) -> None:
        tab = self.current_tab()
        if tab in {"AGENT", "USER"}:
            return
        items = self.items_for_current_tab()
        page_size = self.page_size_for(tab)
        offset = self.page_offsets.get(tab, 0)
        if page_size <= 0:
            page = 1
            pages = 1
        else:
            page = 1 + (offset // page_size)
            pages = max(1, math.ceil(len(items) / page_size)) if items else 1
        y = 250
        pyxel.rect(SIDE_PANEL_X + 8, y, 34, 12, 1)
        pyxel.rectb(SIDE_PANEL_X + 8, y, 34, 12, 13)
        pyxel.text(SIDE_PANEL_X + 18, y + 3, "PREV", 7)
        pyxel.rect(SCREEN_WIDTH - 42, y, 34, 12, 1)
        pyxel.rectb(SCREEN_WIDTH - 42, y, 34, 12, 13)
        pyxel.text(SCREEN_WIDTH - 34, y + 3, "NEXT", 7)
        pyxel.text(SIDE_PANEL_X + 72, y + 3, f"{page}/{pages}", 10)
        pyxel.text(SIDE_PANEL_X + 106, y + 3, "TAB Q/E", 6 if page_size > 0 else 5)

    def draw_wrapped_text(
        self,
        x: int,
        y: int,
        text: str,
        max_chars: int,
        line_height: int,
        color: int,
        max_lines: int = 3,
    ) -> None:
        lines = textwrap.wrap(text, width=max_chars) or [""]
        for index, line in enumerate(lines[:max_lines]):
            pyxel.text(x, y + index * line_height, line, color)

    def color_for_agent(self, agent: str) -> int:
        profile = (self.world_state.get("agent_profiles") or {}).get(agent, {})
        style = str(profile.get("aesthetic_preference", ""))
        if "antique" in style:
            return 9
        if "sunlit" in style or "market" in style:
            return 10
        if "cottage" in style:
            return 11
        if "rustic" in style:
            return 4
        return 7


if __name__ == "__main__":
    AgentVersePyxelUI()
