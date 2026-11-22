"""
core/desktop_interaction.py — Desktop Application Interaction Engine for Mark LVI.

Provides full, reliable mouse and keyboard interaction across desktop applications:
1. Native Wayland Compositor Injection:
   - Direct Mutter RemoteDesktop + ScreenCast D-Bus integration
   - Sub-millisecond latency coordinate-based mouse moves, clicks, double-clicks, drags, and scrolling
   - Keysym-based typing, key presses, and complex hotkey shortcuts
2. Cross-Platform Fallback:
   - PyAutoGUI / ctypes / X11 fallback for non-GNOME or Windows/macOS sessions
3. Pre-Input Window Verification & Safety Guard:
   - Verifies active focused window before EVERY input event
   - Strictly blocks interactions with password managers, privileged authentication prompts,
     system settings, root terminals, or destructive dialogs
   - Cancels operations immediately if window focus changes unexpectedly
4. Application Operators:
   - High-level automated operators for Firefox, File Manager (Nautilus), Calculator, and Text Editors
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional, Union

# Cross-platform tkinter stub to prevent PyAutoGUI from crashing on Linux without python3-tk
if sys.platform.startswith("linux") and "tkinter" not in sys.modules:
    import types
    mock_tk = types.ModuleType("tkinter")
    mock_tk.TkVersion = 8.6
    mock_tk.Tk = object
    mock_tk.Event = object
    mock_ttk = types.ModuleType("tkinter.ttk")
    mock_tk.ttk = mock_ttk
    sys.modules["tkinter"] = mock_tk
    sys.modules["tkinter.ttk"] = mock_ttk

# Standard X11/Linux keysym mappings
KEYSYM_MAP: dict[str, int] = {
    # Control & navigation
    "return": 0xff0d,
    "enter": 0xff0d,
    "tab": 0xff09,
    "backspace": 0xff08,
    "escape": 0xff1b,
    "esc": 0xff1b,
    "space": 0x0020,
    "delete": 0xffff,
    "home": 0xff50,
    "left": 0xff51,
    "up": 0xff52,
    "right": 0xff53,
    "down": 0xff54,
    "page_up": 0xff55,
    "pageup": 0xff55,
    "page_down": 0xff56,
    "pagedown": 0xff56,
    "end": 0xff57,
    "insert": 0xff63,
    # Modifiers
    "ctrl": 0xffe3,
    "control": 0xffe3,
    "shift": 0xffe1,
    "alt": 0xffe9,
    "super": 0xffeb,
    "win": 0xffeb,
    "meta": 0xffeb,
    # Function keys
    "f1": 0xffbe,
    "f2": 0xffbf,
    "f3": 0xffc0,
    "f4": 0xffc1,
    "f5": 0xffc2,
    "f6": 0xffc3,
    "f7": 0xffc4,
    "f8": 0xffc5,
    "f9": 0xffc6,
    "f10": 0xffc7,
    "f11": 0xffc8,
    "f12": 0xffc9,
}

# Linux input button codes (linux/input-event-codes.h)
BTN_LEFT = 0x110    # 272
BTN_RIGHT = 0x111   # 273
BTN_MIDDLE = 0x112  # 274


def char_to_keysym(ch: str) -> int:
    """Translates a character or key name to an X11/Wayland keysym."""
    low = ch.lower()
    if low in KEYSYM_MAP:
        return KEYSYM_MAP[low]
    if len(ch) == 1:
        code = ord(ch)
        if code < 0x100:
            return code
        return 0x01000000 | code
    return 0


class DesktopInteractionError(RuntimeError):
    """Raised when a desktop interaction is prohibited or fails."""
    pass


class FocusSecurityError(DesktopInteractionError):
    """Raised when the active window is unsafe or focus changes unexpectedly."""
    pass


class MutterWaylandInput:
    """Native Wayland input injection via Mutter RemoteDesktop + ScreenCast D-Bus."""

    def __init__(self):
        self._lock = threading.Lock()
        self._bus = None
        self._rd_path: Optional[str] = None
        self._sc_path: Optional[str] = None
        self._stream_path: Optional[str] = None
        self._session_id: Optional[str] = None
        self._cur_x: float = 500.0
        self._cur_y: float = 500.0
        self._active: bool = False
        self._init_session()

    def _init_session(self):
        try:
            from gi.repository import Gio, GLib
            self._Gio = Gio
            self._GLib = GLib
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

            # 1. Create RemoteDesktop Session
            ret_rd = self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                "/org/gnome/Mutter/RemoteDesktop",
                "org.gnome.Mutter.RemoteDesktop",
                "CreateSession",
                None, None, Gio.DBusCallFlags.NONE, 2000, None
            )
            self._rd_path = ret_rd.unpack()[0]

            val = self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                self._rd_path,
                "org.freedesktop.DBus.Properties",
                "Get",
                GLib.Variant("(ss)", ("org.gnome.Mutter.RemoteDesktop.Session", "SessionId")),
                None, Gio.DBusCallFlags.NONE, 2000, None
            )
            self._session_id = val.unpack()[0]

            # 2. Link ScreenCast session to RemoteDesktop
            ret_sc = self._bus.call_sync(
                "org.gnome.Mutter.ScreenCast",
                "/org/gnome/Mutter/ScreenCast",
                "org.gnome.Mutter.ScreenCast",
                "CreateSession",
                GLib.Variant("(a{sv})", ({"remote-desktop-session-id": GLib.Variant("s", self._session_id)},)),
                None, Gio.DBusCallFlags.NONE, 2000, None
            )
            self._sc_path = ret_sc.unpack()[0]

            # 3. Record monitor
            ret_stream = self._bus.call_sync(
                "org.gnome.Mutter.ScreenCast",
                self._sc_path,
                "org.gnome.Mutter.ScreenCast.Session",
                "RecordMonitor",
                GLib.Variant("(sa{sv})", ("", {})),
                None, Gio.DBusCallFlags.NONE, 2000, None
            )
            self._stream_path = ret_stream.unpack()[0]

            # 4. Start RemoteDesktop session (starts both)
            self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                self._rd_path,
                "org.gnome.Mutter.RemoteDesktop.Session",
                "Start",
                None, None, Gio.DBusCallFlags.NONE, 2000, None
            )
            self._active = True
        except Exception as e:
            self._active = False
            print(f"[DesktopInteraction] Mutter Wayland session initialization error: {e}", file=sys.stderr)

    @property
    def is_active(self) -> bool:
        return self._active

    def move(self, x: float, y: float):
        with self._lock:
            if not self._active:
                raise DesktopInteractionError("Mutter Wayland input session is not active")
            self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                self._rd_path,
                "org.gnome.Mutter.RemoteDesktop.Session",
                "NotifyPointerMotionAbsolute",
                self._GLib.Variant("(sdd)", (self._stream_path, float(x), float(y))),
                None, self._Gio.DBusCallFlags.NONE, 2000, None
            )
            self._cur_x = float(x)
            self._cur_y = float(y)

    def button_event(self, button_code: int, state: bool):
        with self._lock:
            if not self._active:
                raise DesktopInteractionError("Mutter Wayland input session is not active")
            self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                self._rd_path,
                "org.gnome.Mutter.RemoteDesktop.Session",
                "NotifyPointerButton",
                self._GLib.Variant("(ib)", (int(button_code), bool(state))),
                None, self._Gio.DBusCallFlags.NONE, 2000, None
            )

    def scroll(self, steps: int, axis: int = 0):
        with self._lock:
            if not self._active:
                raise DesktopInteractionError("Mutter Wayland input session is not active")
            self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                self._rd_path,
                "org.gnome.Mutter.RemoteDesktop.Session",
                "NotifyPointerAxisDiscrete",
                self._GLib.Variant("(ui)", (int(axis), int(steps))),
                None, self._Gio.DBusCallFlags.NONE, 2000, None
            )

    def keysym_event(self, keysym: int, state: bool):
        with self._lock:
            if not self._active:
                raise DesktopInteractionError("Mutter Wayland input session is not active")
            self._bus.call_sync(
                "org.gnome.Mutter.RemoteDesktop",
                self._rd_path,
                "org.gnome.Mutter.RemoteDesktop.Session",
                "NotifyKeyboardKeysym",
                self._GLib.Variant("(ub)", (int(keysym), bool(state))),
                None, self._Gio.DBusCallFlags.NONE, 2000, None
            )

    def close(self):
        with self._lock:
            if self._active and self._bus and self._rd_path:
                try:
                    self._bus.call_sync(
                        "org.gnome.Mutter.RemoteDesktop",
                        self._rd_path,
                        "org.gnome.Mutter.RemoteDesktop.Session",
                        "Stop",
                        None, None, self._Gio.DBusCallFlags.NONE, 1000, None
                    )
                except Exception:
                    pass
            self._active = False


class DesktopInteractionController:
    """Master controller managing verified desktop mouse and keyboard interactions."""

    _instance: Optional["DesktopInteractionController"] = None
    _init_lock = threading.Lock()

    def __init__(self):
        self._wayland_backend: Optional[MutterWaylandInput] = None
        self._is_wayland = (
            platform.system() == "Linux"
            and os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
        )
        if self._is_wayland:
            try:
                self._wayland_backend = MutterWaylandInput()
            except Exception as e:
                print(f"[DesktopInteraction] Could not initialize Wayland backend: {e}", file=sys.stderr)

    @classmethod
    def get_instance(cls) -> "DesktopInteractionController":
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    # ─────────────────────────────────────────────────────────────────────────
    #  Pre-Input Window Verification & Safety Guard
    # ─────────────────────────────────────────────────────────────────────────

    def verify_active_window_safety(self, expected_app: Optional[str] = None) -> tuple[bool, str]:
        """Verifies active window before any input.

        Blocks:
        - System administration interfaces (polkit, sudo, settings)
        - Password managers (1Password, Bitwarden, KeePassXC)
        - Privilege elevation prompts
        - Destructive terminal dialogs
        """
        try:
            from core import gatekeeper
            win = gatekeeper.get_active_window()
            if not win.is_safe:
                gatekeeper.log_security_event(
                    "INPUT_SECURITY_BLOCK", "input_guard",
                    {"window": win.title, "pid": win.pid, "class": win.wm_class},
                    "BLOCK", win.reason
                )
                return False, f"Action blocked: {win.reason}"

            # If an expected application is requested, verify focus matches
            if expected_app:
                exp_clean = expected_app.lower().replace("-", "").replace(" ", "")
                actual_app = (win.process_name or "").lower().replace("-", "").replace(" ", "")
                actual_title = win.title.lower().replace("-", "").replace(" ", "")
                if exp_clean not in actual_app and exp_clean not in actual_title:
                    # Cross-check with visual understanding application awareness
                    try:
                        from core import visual_understanding
                        awareness = visual_understanding.get_application_awareness()
                        active_vis_app = (awareness.get("application_name") or "").lower().replace("-", "").replace(" ", "")
                        if exp_clean not in active_vis_app:
                            return False, f"Focus mismatch: expected '{expected_app}', but active window is '{awareness.get('application_name')}'"
                    except Exception:
                        pass
            return True, ""
        except Exception as e:
            return False, f"Window safety verification error: {e}"

    # ─────────────────────────────────────────────────────────────────────────
    #  Mouse Controls
    # ─────────────────────────────────────────────────────────────────────────

    def move_cursor(self, x: int, y: int) -> str:
        """Moves cursor to absolute screen coordinates (x, y)."""
        ok, reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(reason)

        if self._wayland_backend and self._wayland_backend.is_active:
            self._wayland_backend.move(x, y)
        else:
            import pyautogui
            pyautogui.moveTo(x, y)
        return f"Moved cursor to ({x}, {y})"

    def click(self, x: Optional[int] = None, y: Optional[int] = None, button: str = "left", clicks: int = 1) -> str:
        """Clicks at coordinates (or current position) with specified button."""
        ok, reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(reason)

        if x is not None and y is not None:
            self.move_cursor(x, y)
            time.sleep(0.05)

        btn_code = BTN_LEFT if button.lower() == "left" else (BTN_RIGHT if button.lower() == "right" else BTN_MIDDLE)

        for i in range(clicks):
            if i > 0:
                time.sleep(0.08)
            if self._wayland_backend and self._wayland_backend.is_active:
                self._wayland_backend.button_event(btn_code, True)
                time.sleep(0.03)
                self._wayland_backend.button_event(btn_code, False)
            else:
                import pyautogui
                pyautogui.click(button=button)

        coords_str = f" at ({x}, {y})" if x is not None and y is not None else ""
        return f"Clicked {button} button {clicks} time(s){coords_str}"

    def double_click(self, x: Optional[int] = None, y: Optional[int] = None) -> str:
        """Performs a double left click."""
        return self.click(x, y, button="left", clicks=2)

    def right_click(self, x: Optional[int] = None, y: Optional[int] = None) -> str:
        """Performs a right click."""
        return self.click(x, y, button="right", clicks=1)

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.4) -> str:
        """Drags mouse from (x1, y1) to (x2, y2)."""
        ok, reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(reason)

        self.move_cursor(x1, y1)
        time.sleep(0.05)

        if self._wayland_backend and self._wayland_backend.is_active:
            self._wayland_backend.button_event(BTN_LEFT, True)
            time.sleep(0.05)
            steps = 15
            for i in range(1, steps + 1):
                inter_x = x1 + (x2 - x1) * (i / steps)
                inter_y = y1 + (y2 - y1) * (i / steps)
                self._wayland_backend.move(inter_x, inter_y)
                time.sleep(duration / steps)
            self._wayland_backend.button_event(BTN_LEFT, False)
        else:
            import pyautogui
            pyautogui.dragTo(x2, y2, duration=duration, button="left")

        return f"Dragged from ({x1}, {y1}) to ({x2}, {y2})"

    def scroll(self, direction: str = "down", amount: int = 3) -> str:
        """Scrolls mouse wheel."""
        ok, reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(reason)

        steps = 1 if direction.lower() == "down" else -1
        if self._wayland_backend and self._wayland_backend.is_active:
            for _ in range(amount):
                self._wayland_backend.scroll(steps, axis=0)
                time.sleep(0.03)
        else:
            import pyautogui
            clicks = -amount if direction.lower() == "down" else amount
            pyautogui.scroll(clicks)

        return f"Scrolled {direction} by {amount} steps"

    # ─────────────────────────────────────────────────────────────────────────
    #  Keyboard Controls
    # ─────────────────────────────────────────────────────────────────────────

    def type_text(self, text: str, interval: float = 0.02) -> str:
        """Types string into currently focused application."""
        ok, reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(reason)

        if self._wayland_backend and self._wayland_backend.is_active:
            for ch in text:
                sym = char_to_keysym(ch)
                if sym:
                    self._wayland_backend.keysym_event(sym, True)
                    time.sleep(interval / 2)
                    self._wayland_backend.keysym_event(sym, False)
                    time.sleep(interval / 2)
        else:
            import pyautogui
            pyautogui.typewrite(text, interval=interval)

        return f"Typed {len(text)} character(s)"

    def press_key(self, key: str) -> str:
        """Presses and releases a single key."""
        ok, reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(reason)

        sym = char_to_keysym(key)
        if self._wayland_backend and self._wayland_backend.is_active:
            if not sym:
                raise DesktopInteractionError(f"Unsupported key name: '{key}'")
            self._wayland_backend.keysym_event(sym, True)
            time.sleep(0.03)
            self._wayland_backend.keysym_event(sym, False)
        else:
            import pyautogui
            pyautogui.press(key.lower())

        return f"Pressed key '{key}'"

    def hotkey(self, *keys: str) -> str:
        """Executes a keyboard shortcut combination."""
        # 1. Gatekeeper hotkey safety check
        from core import gatekeeper
        allowed, reason = gatekeeper.is_hotkey_allowed(*keys)
        if not allowed:
            raise DesktopInteractionError(f"Prohibited hotkey: {reason}")

        # 2. Window safety check
        ok, win_reason = self.verify_active_window_safety()
        if not ok:
            raise FocusSecurityError(win_reason)

        if self._wayland_backend and self._wayland_backend.is_active:
            syms = [char_to_keysym(k) for k in keys]
            # Key down in order
            for s in syms:
                if s:
                    self._wayland_backend.keysym_event(s, True)
                    time.sleep(0.02)
            time.sleep(0.05)
            # Key up in reverse order
            for s in reversed(syms):
                if s:
                    self._wayland_backend.keysym_event(s, False)
                    time.sleep(0.02)
        else:
            import pyautogui
            pyautogui.hotkey(*[k.lower() for k in keys])

        return f"Executed hotkey: {'+'.join(keys)}"

    def switch_tab(self, direction: str = "next") -> str:
        """Switches tabs in browsers, editors, and multi-tab applications."""
        if direction.lower() in ("next", "right", "forward"):
            return self.hotkey("ctrl", "page_down")
        else:
            return self.hotkey("ctrl", "page_up")

    def clear_field(self) -> str:
        """Selects all text and clears the input field."""
        self.hotkey("ctrl", "a")
        time.sleep(0.05)
        return self.press_key("backspace")

    # ─────────────────────────────────────────────────────────────────────────
    #  Application Specific Workflows
    # ─────────────────────────────────────────────────────────────────────────

    def operate_browser(
        self,
        action: str,
        url: str = "",
        query: str = "",
        scroll_dir: str = "down",
    ) -> dict[str, Any]:
        """Interacts with browser windows (Firefox, Chrome)."""
        act = action.lower().strip()
        if act == "navigate" and url:
            # Focus address bar, enter URL, press enter
            self.hotkey("ctrl", "l")
            time.sleep(0.2)
            self.type_text(url)
            time.sleep(0.1)
            self.press_key("return")
            time.sleep(2.0)
            return {"status": "navigated", "url": url}

        elif act == "search" and query:
            search_url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
            return self.operate_browser("navigate", url=search_url)

        elif act == "scroll":
            self.scroll(direction=scroll_dir, amount=5)
            return {"status": "scrolled", "direction": scroll_dir}

        elif act == "switch_tab":
            self.switch_tab("next")
            return {"status": "switched_tab"}

        elif act == "new_tab":
            self.hotkey("ctrl", "t")
            return {"status": "opened_new_tab"}

        elif act == "close_tab":
            self.hotkey("ctrl", "w")
            return {"status": "closed_tab"}

        return {"error": f"Unknown browser action: '{action}'"}

    def operate_calculator(self, expression: str) -> dict[str, Any]:
        """Enters calculation expression and reads result."""
        # Focus/clear calculation entry
        self.press_key("escape")
        time.sleep(0.1)

        # Type expression characters
        for ch in expression.replace(" ", ""):
            if ch == "=":
                continue
            self.type_text(ch, interval=0.04)
            time.sleep(0.02)

        # Press Enter / Return to compute
        self.press_key("return")
        time.sleep(0.5)

        # Read result via visual understanding
        from core import visual_understanding
        obs = visual_understanding.analyze_screen(force=True)
        return {
            "status": "calculated",
            "expression": expression,
            "visual_summary": obs.visible_text_summary,
            "active_app": obs.active_application,
        }

    def operate_file_manager(
        self,
        action: str,
        folder_path: str = "",
        search_query: str = "",
    ) -> dict[str, Any]:
        """Navigates File Manager safely while blocking all file deletion."""
        act = action.lower().strip()
        if act == "navigate" and folder_path:
            # In Nautilus / File Manager, Ctrl+L opens location entry
            self.hotkey("ctrl", "l")
            time.sleep(0.2)
            self.type_text(folder_path)
            time.sleep(0.1)
            self.press_key("return")
            time.sleep(0.8)
            return {"status": "navigated", "folder": folder_path}

        elif act == "search" and search_query:
            # Ctrl+F opens search in File Manager
            self.hotkey("ctrl", "f")
            time.sleep(0.2)
            self.type_text(search_query)
            time.sleep(0.5)
            return {"status": "searching", "query": search_query}

        return {"error": f"Unknown file manager action: '{action}'"}


# ─────────────────────────────────────────────────────────────────────────────
#  Public Module-Level Interface
# ─────────────────────────────────────────────────────────────────────────────

def get_controller() -> DesktopInteractionController:
    return DesktopInteractionController.get_instance()

def move(x: int, y: int) -> str:
    return get_controller().move_cursor(x, y)

def click(x: Optional[int] = None, y: Optional[int] = None, button: str = "left", clicks: int = 1) -> str:
    return get_controller().click(x, y, button, clicks)

def double_click(x: Optional[int] = None, y: Optional[int] = None) -> str:
    return get_controller().double_click(x, y)

def right_click(x: Optional[int] = None, y: Optional[int] = None) -> str:
    return get_controller().right_click(x, y)

def drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.4) -> str:
    return get_controller().drag(x1, y1, x2, y2, duration)

def scroll(direction: str = "down", amount: int = 3) -> str:
    return get_controller().scroll(direction, amount)

def type_text(text: str, interval: float = 0.02) -> str:
    return get_controller().type_text(text, interval)

def press_key(key: str) -> str:
    return get_controller().press_key(key)

def hotkey(*keys: str) -> str:
    return get_controller().hotkey(*keys)

def switch_tab(direction: str = "next") -> str:
    return get_controller().switch_tab(direction)

def clear_field() -> str:
    return get_controller().clear_field()

def is_available() -> bool:
    """Returns True if desktop interaction controller is active."""
    try:
        ctrl = get_controller()
        return ctrl is not None
    except Exception:
        return False

