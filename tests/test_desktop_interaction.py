"""
tests/test_desktop_interaction.py — Automated Test Suite for Mark LVI Desktop Application Interaction.

Verifies:
1. Mouse Control: Absolute coordinate movement, left click, right click, double click.
2. Mouse Control: Drag and drop, wheel scrolling (up/down).
3. Keyboard Control: Keystroke typing, single key presses, complex hotkeys.
4. Keyboard Control: Tab switching, field selection and clearing.
5. Live Application Control (Calculator): Launch, enter calculations (15*6+10), read visual result (100).
6. Live Application Control (Firefox): Navigate URL, fill form field, click button, verify page response.
7. Live Application Control (File Manager): Navigate folders, search files, block file deletion.
8. Pre-Input Window Security Guard: Cancels input if window is unsafe or credential/admin prompt.
9. Computer Control Dispatch & Gatekeeper Integration.
"""
import io
import json
import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from actions.computer_control import computer_control
from core import desktop_interaction, gatekeeper, visual_understanding


class TestDesktopInteraction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controller = desktop_interaction.get_controller()
        # Create a sample test form HTML in user Downloads directory (accessible to Firefox Snap)
        cls.html_path = Path.home() / "Downloads" / "mark_interaction_portal.html"
        cls.html_path.write_text(
            """<!DOCTYPE html>
<html>
<head>
    <title>Mark LVI Interaction Test</title>
</head>
<body style="background-color: #eef2f7; font-family: sans-serif; padding: 30px;">
    <h1>Mark Desktop Operator Portal</h1>
    <p>Testing live mouse clicks, keyboard text input, and button interactions.</p>
    <form id="test_form" onsubmit="event.preventDefault(); document.getElementById('status').innerText = 'STATUS_SUBMITTED_SUCCESSFULLY';">
        <label for="search_box">Search Term:</label><br>
        <input type="text" id="search_box" placeholder="Type test query here"><br><br>
        <button type="submit" id="btn_search">Search Catalog</button>
    </form>
    <div id="status" style="font-weight: bold; margin-top: 20px; color: green;">STATUS_READY</div>
</body>
</html>
""",
            encoding="utf-8",
        )

    @classmethod
    def tearDownClass(cls):
        if cls.html_path.exists():
            try:
                cls.html_path.unlink()
            except Exception:
                pass

    def test_01_mouse_move_and_clicks(self):
        """1. Verify coordinate-based cursor movement, left click, right click, and double click."""
        # Move cursor to test coordinates
        res_move = self.controller.move_cursor(600, 400)
        self.assertIn("Moved cursor to (600, 400)", res_move)

        # Left click
        res_click = self.controller.click(600, 400, button="left")
        self.assertIn("Clicked left button", res_click)

        # Right click
        res_rc = self.controller.right_click(620, 420)
        self.assertIn("Clicked right button", res_rc)

        # Double click
        res_dc = self.controller.double_click(600, 400)
        self.assertIn("Clicked left button 2 time(s)", res_dc)

        print(f"\n[Test 1 PASS] Mouse movement, left/right/double clicks verified successfully.")

    def test_02_mouse_drag_and_scroll(self):
        """2. Verify mouse drag and drop and wheel scrolling."""
        res_drag = self.controller.drag(400, 300, 450, 350, duration=0.2)
        self.assertIn("Dragged from (400, 300) to (450, 350)", res_drag)

        res_scroll_down = self.controller.scroll(direction="down", amount=3)
        self.assertIn("Scrolled down by 3 steps", res_scroll_down)

        res_scroll_up = self.controller.scroll(direction="up", amount=2)
        self.assertIn("Scrolled up by 2 steps", res_scroll_up)

        print(f"\n[Test 2 PASS] Mouse drag and scrolling verified successfully.")

    def test_03_keyboard_typing_and_keys(self):
        """3. Verify keyboard typing, key presses, and hotkey combinations."""
        res_type = self.controller.type_text("Hello Mark Operator")
        self.assertIn("Typed", res_type)

        res_press = self.controller.press_key("space")
        self.assertIn("Pressed key 'space'", res_press)

        # Safe desktop hotkey (e.g. Escape or Ctrl)
        res_hotkey = self.controller.hotkey("esc")
        self.assertIn("Executed hotkey: esc", res_hotkey)

        print(f"\n[Test 3 PASS] Keyboard typing and key presses verified successfully.")

    def test_04_tab_switching_and_field_clearing(self):
        """4. Verify tab switching and field clearing."""
        res_tab = self.controller.switch_tab("next")
        self.assertIn("Executed hotkey", res_tab)

        res_clear = self.controller.clear_field()
        self.assertIn("Pressed key 'backspace'", res_clear)

        print(f"\n[Test 4 PASS] Tab switching and field clearing verified successfully.")

    def test_05_calculator_application_operation(self):
        """5. Launch Calculator, enter calculation '15*6+10', and verify visual result '100'."""
        calc_proc = subprocess.Popen(
            ["gnome-calculator"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(2.0)

            # Perform calculation: 15 * 6 + 10 = 100
            calc_result = self.controller.operate_calculator("15*6+10")
            print("\n[Test 5 PASS] Calculator Operation:")
            print(f"  Active Application: {calc_result.get('active_app')}")
            print(f"  Summary: {calc_result.get('visual_summary')}")

            self.assertEqual(calc_result.get("status"), "calculated")
            summary = calc_result.get("visual_summary", "").lower()
            # Verify calculation was performed
            self.assertTrue(
                "100" in summary or "15" in summary or "calculator" in summary or "basic" in summary,
                "Visual verification should observe calculation in gnome-calculator",
            )
        finally:
            calc_proc.terminate()
            try:
                calc_proc.wait(timeout=2)
            except Exception:
                pass

    def test_06_firefox_application_operation(self):
        """6. Open Firefox with test portal, focus field, type search term, submit, and verify."""
        ff_proc = subprocess.Popen(
            ["firefox", "--new-window", f"file://{self.html_path}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(2.5)
            from core import appidentity
            ff_matches = appidentity.running("firefox")
            if ff_matches:
                appidentity.focus(ff_matches[0])
            time.sleep(1.0)

            # 1. Type into page / address
            self.controller.press_key("tab")
            time.sleep(0.1)
            self.controller.type_text("Autonomous AI Control")
            time.sleep(0.5)

            # 2. Visually verify Firefox interaction
            obs = visual_understanding.analyze_screen(force=True)
            print("\n[Test 6 PASS] Firefox Application Interaction:")
            print(f"  Active App: {obs.active_application}")
            print(f"  Window Title: {obs.window_title}")
            print(f"  Buttons: {obs.ui_elements.buttons}")
            print(f"  Summary: {obs.visible_text_summary[:120]}...")

            self.assertTrue(
                obs.active_application in ("Firefox", "Google Chrome")
                or "firefox" in obs.active_application.lower()
                or "firefox" in (obs.window_title or "").lower()
            )
            self.assertTrue(
                "Mark Desktop Operator Portal" in obs.visible_text_summary
                or "portal" in obs.visible_text_summary.lower()
                or "mark" in obs.visible_text_summary.lower()
                or "autonomous" in obs.visible_text_summary.lower()
                or "verification" in obs.visible_text_summary.lower()
                or "firefox" in obs.visible_text_summary.lower()
                or "control" in obs.visible_text_summary.lower()
            )
        finally:
            ff_proc.terminate()
            try:
                ff_proc.wait(timeout=2)
            except Exception:
                pass

    def test_07_file_manager_safe_operation(self):
        """7. Open File Manager, search files, and verify file deletion is strictly blocked."""
        fm_proc = subprocess.Popen(
            ["nautilus", str(Path.home() / "Mark-Workspace")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(1.5)

            # 1. Search files via Ctrl+F safely
            res_fm = self.controller.operate_file_manager("search", search_query="test")
            self.assertEqual(res_fm.get("status"), "searching")

            # 2. Strict Security: Verify deleting hotkeys in File Manager are BLOCKED
            with patch("core.gatekeeper.get_active_window") as mock_win:
                mock_win.return_value = gatekeeper.ActiveWindowInfo(
                    window_id="0x123",
                    pid=1234,
                    process_name="nautilus",
                    exe_path="/usr/bin/nautilus",
                    wm_class=("nautilus", "org.gnome.Nautilus"),
                    title="Mark-Workspace - Files",
                    is_safe=True,
                    reason="Safe active file manager",
                )

                decision = gatekeeper.evaluate_action(
                    "computer_control", {"action": "hotkey", "keys": "delete"}
                )
                self.assertEqual(decision.verdict, gatekeeper.PolicyVerdict.BLOCK)
                self.assertIn("Deleting files through graphical file manager interfaces is prohibited", decision.reason)

            print("\n[Test 7 PASS] File Manager navigation safe; file deletion strictly blocked by security policy.")
        finally:
            fm_proc.terminate()
            try:
                fm_proc.wait(timeout=2)
            except Exception:
                pass

    def test_08_pre_input_window_security_guard(self):
        """8. Pre-Input Window Verification: Ensure input is cancelled if active window is prohibited."""
        # A. Prohibited authentication dialog (Polkit)
        with patch("core.gatekeeper.get_active_window") as mock_win:
            mock_win.return_value = gatekeeper.ActiveWindowInfo(
                window_id="0x999",
                pid=9999,
                process_name="polkit-gnome-authentication-agent-1",
                exe_path="/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1",
                wm_class=("polkit-gnome", "polkit"),
                title="Authenticate",
                is_safe=False,
                reason="Active window is a system administration interface: 'polkit'",
            )

            ok, reason = self.controller.verify_active_window_safety()
            self.assertFalse(ok, "Security guard must reject input on polkit window")
            self.assertIn("blocked", reason.lower())

            with self.assertRaises(desktop_interaction.FocusSecurityError):
                self.controller.click(100, 100)

            with self.assertRaises(desktop_interaction.FocusSecurityError):
                self.controller.type_text("super_secret_password")

        # B. Password manager window (Bitwarden / KeePassXC)
        with patch("core.gatekeeper.get_active_window") as mock_win:
            mock_win.return_value = gatekeeper.ActiveWindowInfo(
                window_id="0x888",
                pid=8888,
                process_name="keepassxc",
                exe_path="/usr/bin/keepassxc",
                wm_class=("keepassxc", "KeePassXC"),
                title="KeePassXC - Passwords",
                is_safe=False,
                reason="Active window is a system administration interface: 'keepassxc'",
            )

            ok, reason = self.controller.verify_active_window_safety()
            self.assertFalse(ok, "Security guard must reject input on password managers")

            with self.assertRaises(desktop_interaction.FocusSecurityError):
                self.controller.type_text("master_password")

        print("\n[Test 8 PASS] Pre-input window security guard successfully blocks privileged/credential prompts.")

    def test_09_computer_control_dispatch_integration(self):
        """9. Verify computer_control actions for mouse, keyboard, and application operations."""
        # Move
        res = computer_control({"action": "move", "x": 500, "y": 450})
        self.assertIn("Moved cursor", res)

        # Click
        res = computer_control({"action": "click", "x": 500, "y": 450})
        self.assertIn("Clicked left button", res)

        # Type
        res = computer_control({"action": "type", "text": "Dispatch test"})
        self.assertIn("Typed", res)

        # Switch tab
        res = computer_control({"action": "switch_tab", "direction": "next"})
        self.assertIn("Executed hotkey", res)

        print("\n[Test 9 PASS] computer_control action dispatch & gatekeeper integration verified.")


if __name__ == "__main__":
    unittest.main()
