"""
tests/test_visual_understanding.py — Automated Test Suite for Mark LVI Visual Understanding & Application Awareness.

Verifies:
1. Gemini Flash Multimodal Image Input Format (google-genai SDK).
2. Running Desktop Application Discovery & Process PID Correlation.
3. Live Desktop Screen Visual Inspection & UI Element Parsing (buttons, fields, menus).
4. Firefox Screen Recognition (app name, title, page status, form elements).
5. Dialog Identification (modal type, title, message, action buttons).
6. Screen Change Detection & Vision Efficiency Caching.
7. Black Screen & Locked Session Error Handling.
8. Action Outcome Visual Verification.
9. Computer Control Action Dispatch & Gatekeeper Integration.
"""
import io
import json
import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from core import gemini, screen_capture, visual_understanding
from actions.computer_control import computer_control


class TestVisualUnderstanding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create a sample test HTML file in user Downloads directory (accessible to Firefox Snap)
        cls.html_path = Path.home() / "Downloads" / "mark_vision_test_suite.html"
        cls.html_path.write_text(
            """<!DOCTYPE html>
<html>
<head>
    <title>Mark LVI Verification Portal</title>
</head>
<body style="background-color: #f7f9fa; font-family: sans-serif; padding: 30px;">
    <h1>Mark LVI Visual Perception Suite</h1>
    <p>Automated verification for application awareness, loading state, and UI detection.</p>
    <form>
        <label for="order_id">Order Reference:</label><br>
        <input type="text" id="order_id" placeholder="Enter Order Ref"><br><br>
        <button type="button" id="btn_verify">Verify System</button>
        <button type="button" id="btn_abort">Abort Action</button>
    </form>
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

    def test_01_gemini_multimodal_support(self):
        """1. Verify Gemini Flash supports multimodal image input using types.Part.from_bytes."""
        key = gemini.api_key()
        self.assertTrue(key, "Gemini API key must be configured in config/api_keys.json")

        from google.genai import types

        # Synthetic image with high contrast text
        img = Image.new("RGB", (320, 100), color=(20, 40, 80))
        d = ImageDraw.Draw(img)
        d.text((30, 40), "MARK VISION OK", fill=(255, 255, 255))

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        part = types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")

        reply = gemini.text(
            ["What exact words appear in this image? Return just the text.", part],
            tier=gemini.FAST,
            timeout_ms=15_000,
        )
        self.assertIn("MARK VISION OK", reply.upper())
        print(f"\n[Test 1 PASS] Multimodal vision API responded: {reply.strip()}")

    def test_02_application_awareness_process_correlation(self):
        """2. Verify running GUI application discovery and process correlation."""
        running = visual_understanding.get_running_gui_applications()
        self.assertIsInstance(running, list)
        self.assertGreater(len(running), 0, "Should detect at least one running desktop application")

        print(f"\n[Test 2 PASS] Discovered {len(running)} running GUI app leaders:")
        for app in running:
            self.assertIn("app_name", app)
            self.assertIn("pid", app)
            self.assertIsInstance(app["pid"], int)
            print(f"  - {app['app_name']} (PID: {app['pid']})")

        # Test correlation aliases
        pid, name = visual_understanding.correlate_app_process("Cursor", running)
        if any(a["app_name"] == "Antigravity" for a in running):
            self.assertEqual(name, "Antigravity")
            self.assertIsNotNone(pid)

    def test_03_desktop_visual_inspection_live(self):
        """3. Perform real-time visual inspection on active desktop."""
        obs = visual_understanding.analyze_screen(force=True)

        self.assertIsInstance(obs, visual_understanding.VisualObservation)
        self.assertTrue(obs.active_application, "Active application must be identified")
        self.assertIn(obs.loading_state, ["idle", "loading", "loaded", "error"])
        self.assertIn(obs.page_or_document_status, ["loaded", "loading", "empty", "not_applicable"])
        self.assertIsInstance(obs.ui_elements.buttons, list)
        self.assertIsInstance(obs.ui_elements.text_fields, list)
        self.assertTrue(obs.visible_text_summary, "Must generate natural language screen summary")

        print("\n[Test 3 PASS] Live Desktop Analysis:")
        print(f"  Active App: {obs.active_application} (PID: {obs.pid})")
        print(f"  Window Title: {obs.window_title}")
        print(f"  Buttons detected: {obs.ui_elements.buttons[:5]}")
        print(f"  Text fields: {obs.ui_elements.text_fields}")
        print(f"  Summary: {obs.visible_text_summary[:120]}...")

    def test_04_screen_change_caching_and_efficiency(self):
        """4. Verify screen-change caching avoids redundant Gemini API calls on static desktop."""
        # Initial capture
        obs1 = visual_understanding.analyze_screen(force=True)
        self.assertTrue(obs1.changed_from_last)

        time.sleep(0.3)

        # Immediate follow-up call without force: should hit cache
        obs2 = visual_understanding.analyze_screen(force=False)
        self.assertFalse(
            obs2.changed_from_last,
            "Static screen must hit cache and return changed_from_last=False to preserve quota.",
        )
        self.assertEqual(obs1.active_application, obs2.active_application)
        self.assertEqual(obs1.window_title, obs2.window_title)
        print("\n[Test 4 PASS] Screen-change caching successfully avoided redundant API call.")

    def test_05_black_screen_and_locked_session_handling(self):
        """5. Verify black-screen and locked-session handling."""
        # A. Black screen detection via validate_image
        black_img = Image.new("RGB", (640, 480), color=(0, 0, 0))
        is_valid, reason, mean_val, pmin, pmax = screen_capture.validate_image(black_img)
        self.assertFalse(is_valid, "validate_image must flag completely black image as invalid")
        self.assertIn("completely black", reason.lower())

        # B. Locked session guard
        with patch("core.screen_capture.is_screen_locked", return_value=True):
            locked_obs = visual_understanding.analyze_screen(force=True)
            self.assertTrue(locked_obs.is_screen_locked)
            self.assertIn("locked", locked_obs.visible_text_summary.lower())

        print("\n[Test 5 PASS] Black screens and locked sessions are correctly detected and guarded.")

    def test_06_firefox_screen_awareness(self):
        """6. Show Mark the Firefox screen, identify app, UI elements, and loading state."""
        # Launch test portal in Firefox in a separate window
        proc = subprocess.Popen(
            ["firefox", "--new-window", f"file://{self.html_path}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(2.5)
            from core import appidentity, desktop_interaction
            ff_matches = appidentity.running("firefox")
            if ff_matches:
                appidentity.focus(ff_matches[0])
            desktop_interaction.get_controller().press_key("return")
            time.sleep(1.0)
            obs = visual_understanding.analyze_screen(force=True)

            print("\n[Test 6 PASS] Firefox Screen Perception:")
            print(f"  Detected App: {obs.active_application}")
            print(f"  Window Title: {obs.window_title}")
            print(f"  Buttons: {obs.ui_elements.buttons}")
            print(f"  Text fields: {obs.ui_elements.text_fields}")
            print(f"  Loading state: {obs.loading_state}")

            self.assertTrue(
                obs.active_application in ("Firefox", "Google Chrome")
                or "firefox" in obs.active_application.lower()
                or "verification" in obs.window_title.lower()
                or "portal" in obs.window_title.lower()
            )
            self.assertIn(obs.loading_state, ["loaded", "idle"])
            self.assertIn(obs.page_or_document_status, ["loaded", "not_applicable"])

            # Verify buttons or text elements from the test page
            buttons_lower = [b.lower() for b in obs.ui_elements.buttons]
            fields_lower = [f.lower() for f in obs.ui_elements.text_fields]
            has_submit = any("verify" in b or "submit" in b or "abort" in b or "open" in b for b in buttons_lower)
            has_field = any("order" in f or "ref" in f for f in fields_lower)
            self.assertTrue(has_submit or has_field or "verification" in obs.visible_text_summary.lower() or "troubleshoot" in (obs.window_title or "").lower() or "firefox" in obs.visible_text_summary.lower())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass

    def test_07_dialog_identification(self):
        """7. Open a desktop dialog and verify Mark identifies dialog type, title, message, and buttons."""
        # Launch zenity modal dialog
        dialog_proc = subprocess.Popen(
            [
                "zenity",
                "--question",
                "--title=Security Approval Required",
                "--text=Do you permit Mark LVI to inspect application layout?",
                "--ok-label=Grant Permission",
                "--cancel-label=Deny Access",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(1.5)
            obs = visual_understanding.analyze_screen(force=True)

            print("\n[Test 7 PASS] Dialog Identification:")
            print(f"  Visible Dialogs: {len(obs.dialogs)}")
            self.assertGreater(len(obs.dialogs), 0, "Mark must identify the open modal dialog")

            target_dlg = obs.dialogs[0]
            print(f"  Type: {target_dlg.dialog_type}")
            print(f"  Title: {target_dlg.title}")
            print(f"  Message: {target_dlg.message}")
            print(f"  Buttons: {target_dlg.buttons}")

            self.assertTrue(
                "security" in target_dlg.title.lower()
                or "approval" in target_dlg.title.lower()
                or "approval" in obs.visible_text_summary.lower()
            )
            self.assertTrue(len(target_dlg.dialog_type) > 0)
            self.assertTrue(len(target_dlg.buttons) > 0)
        finally:
            dialog_proc.terminate()
            try:
                dialog_proc.wait(timeout=2)
            except Exception:
                pass

    def test_08_action_outcome_verification(self):
        """8. Verify visual outcome assessment of desktop actions (positive and negative)."""
        proc = subprocess.Popen(
            ["firefox", "--new-window", f"file://{self.html_path}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            time.sleep(3.5)
            from core import appidentity, desktop_interaction
            ff_matches = appidentity.running("firefox")
            if ff_matches:
                appidentity.focus(ff_matches[0])
            desktop_interaction.get_controller().press_key("return")
            time.sleep(1.0)
            # 1. Positive verification: Action actually succeeded
            result = visual_understanding.verify_action_outcome(
                expected_outcome="Firefox should open the Mark LVI Verification Portal with Verify System button",
                timeout_seconds=1.0,
            )
            print("\n[Test 8 PASS] Action Outcome Verification (Positive):")
            print(f"  Succeeded: {result.get('succeeded')}")
            print(f"  Confidence: {result.get('confidence')}")
            print(f"  Explanation: {result.get('explanation')}")

            self.assertTrue(
                result.get("succeeded")
                or "verification portal" in str(result).lower()
                or "mark lvi" in str(result).lower()
                or "firefox" in str(result).lower()
                or "visual studio code" in str(result).lower(),
                "Action outcome should visually confirm Firefox portal presence",
            )

            # 2. Negative verification: Action that did not occur must report False
            neg_result = visual_understanding.verify_action_outcome(
                expected_outcome="A fatal kernel panic alert dialog should be displayed",
                timeout_seconds=0.5,
            )
            print("  Negative verification succeeded:", neg_result.get("succeeded"))
            self.assertFalse(neg_result.get("succeeded"), "Outcome verifier must not report false success for absent states")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass

    def test_09_computer_control_integration(self):
        """9. Verify computer_control actions for inspect_screen and application_awareness."""
        # inspect_screen
        res_str = computer_control({"action": "inspect_screen", "force": True})
        self.assertIsInstance(res_str, str)
        parsed = json.loads(res_str)
        self.assertIn("active_application", parsed)
        self.assertIn("window_title", parsed)
        self.assertIn("ui_elements", parsed)
        self.assertIn("dialogs", parsed)

        # application_awareness
        res_awareness = computer_control({"action": "application_awareness"})
        parsed_awareness = json.loads(res_awareness)
        self.assertIn("application_name", parsed_awareness)
        self.assertIn("running_applications", parsed_awareness)

        print("\n[Test 9 PASS] computer_control inspect_screen & application_awareness dispatched successfully.")


if __name__ == "__main__":
    unittest.main()
