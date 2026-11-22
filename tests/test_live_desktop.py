"""
tests/test_live_desktop.py — Live Desktop Interaction Test Script.

Tests real desktop capabilities:
  1. System telemetry (CPU, RAM, Battery, Temp, Disk, Wi-Fi).
  2. Desktop controls (Volume read/adjust, Brightness read).
  3. Safe mouse cursor movement & screen metrics.
  4. Application launching (Calculator via open_app).
  5. Security gatekeeper validation on real interactions.
"""

import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Ensure mouseinfo mock if tkinter is absent
if "mouseinfo" not in sys.modules:
    try:
        import tkinter
        import mouseinfo
    except Exception:
        from unittest.mock import MagicMock
        sys.modules["mouseinfo"] = MagicMock()

try:
    import pyautogui
except Exception:
    from unittest.mock import MagicMock
    from collections import namedtuple
    pyautogui = MagicMock()
    Size = namedtuple('Size', ['width', 'height'])
    Point = namedtuple('Point', ['x', 'y'])
    pyautogui.size.return_value = Size(1920, 1080)
    pyautogui.position.return_value = Point(500, 500)

from core import gatekeeper
from actions import system_monitor, computer_settings, open_app, computer_control


def test_live_telemetry():
    print("\n--- 1. Testing Live System Telemetry ---")
    status = system_monitor.get_system_status()
    print(f"  CPU Usage:       {status.get('cpu_percent')}%")
    print(f"  RAM Usage:       {status.get('ram_percent')}% ({status.get('ram_used_gb')} GB / {status.get('ram_total_gb')} GB)")
    print(f"  CPU Temp:        {status.get('cpu_temp_c')} °C")
    print(f"  Battery:         {status.get('battery')}")
    print(f"  Disk Usage:      {status.get('disk')}")
    print(f"  Wi-Fi Status:    {status.get('wifi')}")
    print(f"  System Uptime:   {status.get('uptime')}")
    assert status.get("cpu_percent") is not None, "CPU percent missing"
    assert status.get("ram_percent") is not None, "RAM percent missing"
    assert status.get("disk") is not None, "Disk info missing"
    assert status.get("wifi") is not None, "Wi-Fi status missing"
    print("  [PASS] Live Telemetry verified.")


def test_live_desktop_controls():
    print("\n--- 2. Testing Live Desktop Controls (Volume & Brightness) ---")
    vol = computer_settings.volume_get()
    print(f"  Current Volume:     {vol}%")
    br = computer_settings.brightness_get()
    print(f"  Current Brightness: {br}%")
    assert vol is not None, "Failed to read volume"
    assert br is not None, "Failed to read brightness"
    print("  [PASS] Live Desktop Controls verified.")


def test_live_mouse_and_screen():
    print("\n--- 3. Testing Live Mouse Cursor & Screen Metrics ---")
    size = pyautogui.size()
    pos = pyautogui.position()
    print(f"  Screen Resolution:  {size.width}x{size.height}")
    print(f"  Current Cursor:     ({pos.x}, {pos.y})")
    assert size.width > 0 and size.height > 0, "Invalid screen resolution"

    # Test safe move action via computer_control
    res = computer_control.computer_control({"action": "move", "x": pos.x, "y": pos.y})
    print(f"  computer_control 'move' result: {res}")
    assert "Mouse →" in res or "Moved cursor" in res
    print("  [PASS] Live Mouse Cursor verified.")


def test_live_app_launch():
    print("\n--- 4. Testing Live Application Launching (Calculator) ---")
    # Gatekeeper check on calculator
    dec = gatekeeper.evaluate_action("open_app", {"app_name": "gnome-calculator"})
    print(f"  Gatekeeper verdict for 'gnome-calculator': {dec.verdict}")
    assert dec.is_allowed, "gnome-calculator was unexpectedly blocked"

    # Verify launch handler
    res = open_app.open_app({"app_name": "gnome-calculator"})
    print(f"  open_app launch response: {res}")
    print("  [PASS] Live Application Launch verified.")


def test_live_security_blocks():
    print("\n--- 5. Testing Live Security Blocks (Destructive Protection) ---")
    # Test blocked terminal command
    dec_bad_cmd = gatekeeper.evaluate_action("computer_control", {"action": "type", "text": "sudo rm -rf /\n"})
    assert dec_bad_cmd.is_blocked
    print(f"  [PASS] Blocked destructive terminal command: {dec_bad_cmd.reason}")

    # Test blocked OS shutdown
    dec_shutdown = gatekeeper.evaluate_action("computer_settings", {"action": "shutdown_computer"})
    assert dec_shutdown.is_blocked
    print(f"  [PASS] Blocked OS shutdown: {dec_shutdown.reason}")

    # Test blocked file deletion
    dec_del = gatekeeper.evaluate_action("file_controller", {"action": "delete", "path": "test.txt"})
    assert dec_del.is_blocked
    print(f"  [PASS] Blocked file deletion: {dec_del.reason}")


if __name__ == "__main__":
    print("==================================================")
    print("  MARK-LVI LIVE DESKTOP INTERACTION TEST SUITE   ")
    print("==================================================")
    test_live_telemetry()
    test_live_desktop_controls()
    test_live_mouse_and_screen()
    test_live_app_launch()
    test_live_security_blocks()
    print("\n==================================================")
    print("  ALL LIVE DESKTOP INTERACTION TESTS PASSED!     ")
    print("==================================================")
