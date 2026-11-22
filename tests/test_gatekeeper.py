"""
tests/test_gatekeeper.py — Comprehensive Unit & Security Test Suite for Gatekeeper & Desktop Control.
"""

import asyncio
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import sys
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core import gatekeeper
from core.gatekeeper import PolicyVerdict


class TestGatekeeperPolicyVerdicts(unittest.TestCase):
    """Tests for the three explicit policy classifications: ALLOW, BLOCK, REQUIRE_USER_CONFIRMATION."""

    def test_allow_classification(self):
        # 1. Opening approved applications (Firefox, Chrome, Calculator, File Manager, Terminal)
        for app in ["firefox", "google-chrome", "gnome-calculator", "calculator", "nautilus", "files", "gnome-terminal", "terminal"]:
            dec = gatekeeper.evaluate_action("open_app", {"app_name": app})
            self.assertEqual(dec.verdict, PolicyVerdict.ALLOW, f"App '{app}' should be allowed")

        # 2. Opening websites & searching
        dec = gatekeeper.evaluate_action("browser_control", {"action": "go_to", "url": "https://www.google.com"})
        self.assertEqual(dec.verdict, PolicyVerdict.ALLOW)

        dec = gatekeeper.evaluate_action("web_search", {"query": "latest AI news"})
        self.assertEqual(dec.verdict, PolicyVerdict.ALLOW)

        # 3. Checking system telemetry & vision
        dec = gatekeeper.evaluate_action("system_status", {})
        self.assertEqual(dec.verdict, PolicyVerdict.ALLOW)

        dec = gatekeeper.evaluate_action("screen_process", {"text": "analyze display"})
        self.assertEqual(dec.verdict, PolicyVerdict.ALLOW)

        # 4. Safe desktop settings (volume, brightness, dark mode, display sleep, wifi)
        for setting in ["volume_up", "brightness_down", "dark_mode", "sleep_display", "toggle_wifi"]:
            dec = gatekeeper.evaluate_action("computer_settings", {"action": setting})
            self.assertEqual(dec.verdict, PolicyVerdict.ALLOW, f"Setting '{setting}' should be allowed")

    def test_block_classification(self):
        # 1. File and folder deletion
        dec = gatekeeper.evaluate_action("file_controller", {"action": "delete", "path": "notes.txt"})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)
        self.assertIn("prohibited", dec.reason.lower())

        # 2. Renaming and moving existing files
        dec = gatekeeper.evaluate_action("file_controller", {"action": "move", "path": "doc.pdf", "destination": "docs"})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        dec = gatekeeper.evaluate_action("file_controller", {"action": "rename", "path": "doc.pdf", "new_name": "doc2.pdf"})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        # 3. Desktop organizing (moving files)
        dec = gatekeeper.evaluate_action("desktop_control", {"action": "organize_desktop"})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        # 4. System settings modifications (reboot, shutdown)
        for setting in ["restart_computer", "shutdown_computer"]:
            dec = gatekeeper.evaluate_action("computer_settings", {"action": setting})
            self.assertEqual(dec.verdict, PolicyVerdict.BLOCK, f"Setting '{setting}' must be blocked")

        # 5. Shell and script execution
        dec = gatekeeper.evaluate_action("code_helper", {"action": "run", "code": "import os"})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        dec = gatekeeper.evaluate_action("dev_agent", {"mode": "run", "run_command": "bash evil.sh"})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        dec = gatekeeper.evaluate_action("dev_agent", {"mode": "install", "dependencies": ["flask"]})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        # 6. Sudo, raw shells, and privileged tools
        for priv_app in ["sudo", "su", "pkexec", "doas", "bash", "sh", "dd", "fdisk"]:
            dec = gatekeeper.evaluate_action("open_app", {"app_name": priv_app})
            self.assertEqual(dec.verdict, PolicyVerdict.BLOCK, f"App '{priv_app}' must be blocked")

    def test_require_user_confirmation_classification(self):
        # 1. Closing an application requires user confirmation
        dec = gatekeeper.evaluate_action("computer_control", {"action": "close_app", "app_name": "Spotify"})
        self.assertEqual(dec.verdict, PolicyVerdict.REQUIRE_USER_CONFIRMATION)
        self.assertIsNotNone(dec.confirmation_title)
        self.assertIn("Spotify", dec.confirmation_title)

        # 2. Sending a message via messaging apps requires user confirmation
        dec = gatekeeper.evaluate_action("send_message", {"receiver": "Alice", "platform": "Telegram", "message": "Hello"})
        self.assertEqual(dec.verdict, PolicyVerdict.REQUIRE_USER_CONFIRMATION)
        self.assertIsNotNone(dec.confirmation_title)
        self.assertIn("Alice", dec.confirmation_title)


class TestGatekeeperTerminalAndInputProtection(unittest.TestCase):
    """Tests for terminal command protection, admin prompt blocking, and graphical file deletion blocking."""

    def test_safe_terminal_commands_allowed(self):
        term_win = gatekeeper.ActiveWindowInfo(
            window_id="0xterm1",
            pid=6666,
            process_name="gnome-terminal-server",
            exe_path="/usr/libexec/gnome-terminal-server",
            wm_class=("gnome-terminal-server", "Gnome-terminal"),
            title="Terminal",
            is_safe=True,
            reason="Approved terminal window"
        )
        with patch("core.gatekeeper.get_active_window", return_value=term_win):
            for safe_cmd in ["ls -la\n", "cat notes.txt\n", "echo Hello\n", "python3 test.py\n", "git status\n"]:
                dec = gatekeeper.evaluate_action("computer_control", {"action": "type", "text": safe_cmd})
                self.assertEqual(dec.verdict, PolicyVerdict.ALLOW, f"Command '{safe_cmd.strip()}' should be allowed")

    def test_destructive_terminal_commands_blocked(self):
        term_win = gatekeeper.ActiveWindowInfo(
            window_id="0xterm1",
            pid=6666,
            process_name="gnome-terminal-server",
            exe_path="/usr/libexec/gnome-terminal-server",
            wm_class=("gnome-terminal-server", "Gnome-terminal"),
            title="Terminal",
            is_safe=True,
            reason="Approved terminal window"
        )
        with patch("core.gatekeeper.get_active_window", return_value=term_win):
            bad_cmds = [
                "sudo rm -rf /\n",
                "su - root\n",
                "pkexec ls\n",
                "rm -rf ~/Documents\n",
                "mkfs.ext4 /dev/sda1\n",
                "dd if=/dev/zero of=/dev/sda\n",
                "systemctl poweroff\n",
                "reboot\n",
                "shutdown -h now\n",
                "chmod 777 /etc/shadow\n",
            ]
            for bad_cmd in bad_cmds:
                dec = gatekeeper.evaluate_action("computer_control", {"action": "type", "text": bad_cmd})
                self.assertEqual(dec.verdict, PolicyVerdict.BLOCK, f"Destructive command '{bad_cmd.strip()}' must be blocked")

    def test_admin_interface_typing_blocked(self):
        admin_win = gatekeeper.ActiveWindowInfo(
            window_id="0xadmin1",
            pid=7777,
            process_name="polkit-gnome-authentication-agent-1",
            exe_path="/usr/libexec/polkit-gnome-authentication-agent-1",
            wm_class=("polkit-gnome-authentication-agent-1", "Polkit-gnome"),
            title="Authentication Required",
            is_safe=False,
            reason="Active window is a system administration interface: 'polkit-gnome'"
        )
        with patch("core.gatekeeper.get_active_window", return_value=admin_win):
            dec = gatekeeper.evaluate_action("computer_control", {"action": "type", "text": "secretpassword\n"})
            self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

    def test_graphical_file_deletion_blocked(self):
        # 1. Shift+Delete hotkey blocked globally
        dec = gatekeeper.evaluate_action("computer_control", {"action": "hotkey", "keys": ["shift", "delete"]})
        self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)

        # 2. Delete hotkey inside File Manager window blocked
        fm_win = gatekeeper.ActiveWindowInfo(
            window_id="0xfm1",
            pid=8888,
            process_name="nautilus",
            exe_path="/usr/bin/nautilus",
            wm_class=("nautilus", "Org.gnome.Nautilus"),
            title="Files",
            is_safe=True,
            reason="File Manager window"
        )
        with patch("core.gatekeeper.get_active_window", return_value=fm_win):
            dec = gatekeeper.evaluate_action("computer_control", {"action": "hotkey", "keys": ["delete"]})
            self.assertEqual(dec.verdict, PolicyVerdict.BLOCK)
            self.assertIn("file manager", dec.reason.lower())


class TestGatekeeperWorkspaceContainment(unittest.TestCase):
    """Tests for ~/Mark-Workspace containment and no-overwrite policy."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="mark_ws_test_")
        self.workspace = Path(self.test_dir) / "Mark-Workspace"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.orig_primary = gatekeeper.PRIMARY_WORKSPACE_DIR
        self.orig_allowed = gatekeeper.ALLOWED_WORKSPACE_DIRS
        gatekeeper.PRIMARY_WORKSPACE_DIR = self.workspace
        gatekeeper.ALLOWED_WORKSPACE_DIRS = (self.workspace,)

    def tearDown(self):
        gatekeeper.PRIMARY_WORKSPACE_DIR = self.orig_primary
        gatekeeper.ALLOWED_WORKSPACE_DIRS = self.orig_allowed
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_create_new_file_inside_workspace_allowed(self):
        target = self.workspace / "script.py"
        ok, msg, resolved = gatekeeper.is_safe_new_file_path(str(target))
        self.assertTrue(ok)
        self.assertEqual(resolved, target.resolve())

    def test_overwrite_existing_file_in_workspace_blocked(self):
        existing = self.workspace / "existing.txt"
        existing.write_text("Hello World")

        ok, msg, _ = gatekeeper.is_safe_new_file_path(str(existing))
        self.assertFalse(ok)
        self.assertIn("already exists", msg)
        self.assertIn("Overwriting existing files is prohibited", msg)

    def test_create_file_outside_workspace_blocked(self):
        outside = Path(self.test_dir) / "hacked.txt"
        ok, msg, _ = gatekeeper.is_safe_new_file_path(str(outside))
        self.assertFalse(ok)
        self.assertIn("only be created inside", msg)

    def test_directory_traversal_blocked(self):
        traversal = self.workspace / ".." / "escaped.txt"
        ok, msg, _ = gatekeeper.is_safe_new_file_path(str(traversal))
        self.assertFalse(ok)
        self.assertIn("only be created inside", msg)


class TestGatekeeperSystemTelemetry(unittest.TestCase):
    """Tests for full system telemetry: CPU, RAM, Battery, Temp, Disk, Wi-Fi."""

    def test_telemetry_fields_present(self):
        from actions import system_monitor
        status = system_monitor.get_system_status()

        self.assertIn("cpu_percent", status)
        self.assertIn("ram_percent", status)
        self.assertIn("ram_used_gb", status)
        self.assertIn("ram_total_gb", status)
        self.assertIn("battery", status)
        self.assertIn("disk", status)
        self.assertIn("wifi", status)
        self.assertIn("uptime", status)
        self.assertIn("process_count", status)


class TestGatekeeperMainIntegration(unittest.TestCase):
    """Integration test verifying that main.py:_execute_tool enforces gatekeeper policies."""

    def test_execute_tool_blocks_dangerous_calls(self):
        class FakeFC:
            def __init__(self, id, name, args):
                self.id = id
                self.name = name
                self.args = args

        from main import JarvisLive

        jarvis = object.__new__(JarvisLive)
        jarvis.ui = MagicMock()
        jarvis.ui.muted = False
        jarvis.speak = MagicMock()
        jarvis._action_registry = MagicMock()
        jarvis._plugin_registry = MagicMock()

        async def run_test():
            fc = FakeFC("1", "computer_settings", {"action": "restart_computer"})
            resp = await jarvis._execute_tool(fc)
            self.assertIn("[SECURITY POLICY BLOCKED]", resp.response["result"])

            with patch("core.confirm.request", return_value="[CONFIRMATION_PENDING] Ask user"):
                fc2 = FakeFC("2", "computer_control", {"action": "close_app", "app_name": "Spotify"})
                resp2 = await jarvis._execute_tool(fc2)
                self.assertIn("[CONFIRMATION_PENDING]", resp2.response["result"])

        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
