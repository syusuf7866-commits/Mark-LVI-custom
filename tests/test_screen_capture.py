"""
tests/test_screen_capture.py — Comprehensive Screen Capture Test Suite.

Verifies:
  1. Desktop session detection (Wayland vs X11).
  2. Multi-monitor discovery.
  3. Desktop capture (non-black, valid resolution, real pixel intensity).
  4. Active window capture.
  5. Black / empty image rejection.
  6. Visual change detection between frames.
  7. Real-world target captures: Desktop, Firefox, File Manager (Nautilus).
"""

import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Mock mouseinfo if tkinter missing
if "mouseinfo" not in sys.modules:
    from unittest.mock import MagicMock
    sys.modules["mouseinfo"] = MagicMock()

from core import screen_capture


class TestScreenCaptureEngine(unittest.TestCase):
    """Unit and functional tests for core/screen_capture.py."""

    def test_01_session_detection(self):
        sess = screen_capture.get_session_type()
        print(f"\n[Test] Detected Session: {sess.value}")
        self.assertIn(sess, [
            screen_capture.SessionType.WAYLAND,
            screen_capture.SessionType.X11,
            screen_capture.SessionType.WINDOWS,
            screen_capture.SessionType.DARWIN
        ])
        desktop_env = screen_capture.get_desktop_environment()
        print(f"[Test] Detected Desktop Environment: {desktop_env}")
        self.assertTrue(len(desktop_env) > 0)

    def test_02_monitor_discovery(self):
        monitors = screen_capture.get_monitors()
        print(f"[Test] Discovered {len(monitors)} monitor(s): {monitors}")
        self.assertGreaterEqual(len(monitors), 1)
        self.assertIn("connector", monitors[0])

    def test_03_desktop_capture_not_black(self):
        res = screen_capture.capture_desktop()
        print(f"[Test] Desktop capture resolution: {res.width}x{res.height}")
        print(f"[Test] Backend used: {res.backend}")
        print(f"[Test] Pixel stats: mean={res.pixel_mean:.2f}, min={res.pixel_min}, max={res.pixel_max}")

        self.assertGreater(res.width, 640)
        self.assertGreater(res.height, 480)
        self.assertTrue(res.is_valid, f"Screenshot was invalid: {res.error}")
        self.assertGreater(res.pixel_mean, 1.0, "Screen appears completely black!")
        self.assertGreater(res.pixel_max, 30, "Screen has no visible highlights!")

    def test_04_active_window_capture(self):
        res = screen_capture.capture_active_window()
        print(f"[Test] Active window capture resolution: {res.width}x{res.height}")
        print(f"[Test] Pixel stats: mean={res.pixel_mean:.2f}, min={res.pixel_min}, max={res.pixel_max}")

        self.assertGreater(res.width, 100)
        self.assertGreater(res.height, 100)
        self.assertTrue(res.is_valid, f"Window capture was invalid: {res.error}")
        self.assertGreater(res.pixel_max, 20, "Window frame has no content!")

    def test_05_black_image_detection(self):
        # Create an all-zero synthetic image
        black_img = Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8))
        valid, reason, p_mean, p_min, p_max = screen_capture.validate_image(black_img)
        self.assertFalse(valid)
        self.assertIn("completely black", reason)

        # Create a real synthetic image
        real_img = Image.fromarray(np.full((100, 100, 3), 128, dtype=np.uint8))
        valid2, reason2, p_mean2, p_min2, p_max2 = screen_capture.validate_image(real_img)
        self.assertTrue(valid2)

    def test_06_screen_change_detection(self):
        img_a = Image.fromarray(np.full((200, 200, 3), 50, dtype=np.uint8))
        img_b = Image.fromarray(np.full((200, 200, 3), 50, dtype=np.uint8))
        changed, diff = screen_capture.detect_screen_change(img_a, img_b)
        self.assertFalse(changed)
        self.assertAlmostEqual(diff, 0.0, places=3)

        # Different image
        img_c = Image.fromarray(np.full((200, 200, 3), 180, dtype=np.uint8))
        changed2, diff2 = screen_capture.detect_screen_change(img_a, img_c)
        self.assertTrue(changed2)
        self.assertGreater(diff2, 0.1)

    def test_07_real_application_captures(self):
        """Tests real desktop captures of Firefox and File Manager."""
        print("\n--- Testing Real Application Captures ---")

        # 1. Desktop baseline
        baseline = screen_capture.capture_desktop()
        self.assertTrue(baseline.is_valid)
        print(f"  [PASS] Full desktop baseline: {baseline.width}x{baseline.height}, mean={baseline.pixel_mean:.2f}")

        p_nautilus = None
        p_firefox = None
        try:
            # 2. File Manager (Nautilus)
            p_nautilus = subprocess.Popen(["nautilus", str(Path.home() / "Downloads")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1.0)
            nautilus_cap = screen_capture.capture_active_window()
            self.assertTrue(nautilus_cap.is_valid)
            self.assertGreater(nautilus_cap.pixel_mean, 2.0)
            print(f"  [PASS] File Manager active window capture: {nautilus_cap.width}x{nautilus_cap.height}, mean={nautilus_cap.pixel_mean:.2f}")

            # 3. Firefox with --new-window
            p_firefox = subprocess.Popen(["firefox", "--new-window", "https://www.google.com"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(2.5)
            firefox_cap = screen_capture.capture_active_window()
            desktop_after = screen_capture.capture_desktop()
            self.assertTrue(firefox_cap.is_valid)
            self.assertGreater(firefox_cap.pixel_mean, 2.0)
            print(f"  [PASS] Firefox active window capture: {firefox_cap.width}x{firefox_cap.height}, mean={firefox_cap.pixel_mean:.2f}")

            # 4. Verify visual change was detected between baseline and application windows
            changed, diff = screen_capture.detect_screen_change(baseline.image, desktop_after.image)
            print(f"  [PASS] Screen change verified: changed={changed}, diff_metric={diff:.4f}")
            self.assertTrue(changed or diff > 0.005)
        finally:
            if p_nautilus:
                try:
                    p_nautilus.terminate()
                    p_nautilus.wait(timeout=2)
                except Exception: pass
            if p_firefox:
                try:
                    p_firefox.terminate()
                    p_firefox.wait(timeout=2)
                except Exception: pass


if __name__ == "__main__":
    unittest.main()
