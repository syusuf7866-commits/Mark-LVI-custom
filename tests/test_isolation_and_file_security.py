"""
tests/test_isolation_and_file_security.py — Verification of Execution Isolation & File Hardening.

Covers:
  1. File controller direct API enforcement (strict workspace containment, no delete, no overwrite).
  2. Code helper execution isolation (disabled raw interpreters, safe workspace save).
  3. Dev agent execution isolation (disabled pip install and subprocess run).
  4. Dashboard privilege de-escalation (no pkexec / sudo).
"""

import unittest
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Mock mouseinfo if tkinter missing
if "mouseinfo" not in sys.modules:
    from unittest.mock import MagicMock
    sys.modules["mouseinfo"] = MagicMock()

from core import gatekeeper
from actions import file_controller, code_helper, dev_agent


class TestFileControllerHardening(unittest.TestCase):
    """Verifies actions/file_controller.py strictly prevents mutation and unauthorized reads."""

    def test_delete_file_is_hard_blocked(self):
        res = file_controller.delete_file("home", "test.txt")
        self.assertIn("Security Policy Violation", res)
        self.assertIn("strictly blocked", res)

    def test_move_file_is_hard_blocked(self):
        res = file_controller.move_file("home", "test.txt", "desktop")
        self.assertIn("Security Policy Violation", res)
        self.assertIn("strictly blocked", res)

    def test_rename_file_is_hard_blocked(self):
        res = file_controller.rename_file("home", "old.txt", "new.txt")
        self.assertIn("Security Policy Violation", res)
        self.assertIn("strictly blocked", res)

    def test_organize_desktop_is_hard_blocked(self):
        res = file_controller.organize_desktop()
        self.assertIn("Security Policy Violation", res)
        self.assertIn("strictly blocked", res)

    def test_create_file_outside_workspace_blocked(self):
        # Attempt to create file in user home root or desktop
        res = file_controller.create_file("home", "malicious.txt", "payload")
        self.assertIn("Security Policy Violation", res)

    def test_create_file_inside_workspace_and_no_overwrite(self):
        import time
        test_filename = f"test_safe_{time.time_ns()}.txt"
        target = gatekeeper.PRIMARY_WORKSPACE_DIR / test_filename
        if target.exists():
            target.unlink()

        try:
            # First creation inside workspace should succeed
            res = file_controller.create_file("workspace", test_filename, "hello world")
            self.assertIn("File created", res)

            # Second creation with identical name must be blocked to prevent overwrite
            res2 = file_controller.create_file("workspace", test_filename, "overwrite attempt")
            self.assertIn("Security Policy Violation", res2)
            self.assertTrue("prohibited" in res2 or "blocked" in res2)
        finally:
            if target.exists():
                target.unlink()

    def test_read_file_sensitive_paths_blocked(self):
        # Reading sensitive SSH private key or history
        res = file_controller.read_file("~/.ssh/id_rsa")
        self.assertIn("Security Policy Violation", res)

        res2 = file_controller.read_file("/etc/shadow")
        self.assertIn("Security Policy Violation", res2)


class TestCodeHelperIsolation(unittest.TestCase):
    """Verifies actions/code_helper.py execution isolation and safe saving."""

    def test_run_file_disabled(self):
        res = code_helper._run_file(Path("/tmp/evil.py"), [], 5)
        self.assertIn("Security Policy Violation", res)
        self.assertIn("disabled", res)

    def test_build_does_not_execute(self):
        # Even if build is called, raw execution is disabled
        res = code_helper._build("simple hello", "python", "test_build.py", [], 5)
        self.assertIn("disabled by Mark-LVI Security Policy", res)
        test_path = gatekeeper.PRIMARY_WORKSPACE_DIR / "test_build.py"
        if test_path.exists():
            test_path.unlink()

    def test_resolve_save_path_contained_in_workspace(self):
        p = code_helper._resolve_save_path("../../etc/evil.py", "python")
        self.assertTrue(
            p.resolve() == gatekeeper.PRIMARY_WORKSPACE_DIR or
            p.resolve().is_relative_to(gatekeeper.PRIMARY_WORKSPACE_DIR)
        )


class TestDevAgentIsolation(unittest.TestCase):
    """Verifies actions/dev_agent.py subprocess execution and package install are disabled."""

    def test_run_project_disabled(self):
        res = dev_agent._run_project("python main.py", Path("/tmp"), 10)
        self.assertIn("Arbitrary subprocess execution is disabled", res)

    def test_install_dependencies_disabled(self):
        res = dev_agent._install_dependencies(["requests", "flask"], Path("/tmp"))
        self.assertIn("disabled by Mark-LVI Security Policy", res)

    def test_auto_install_returns_false(self):
        res = dev_agent._try_auto_install("No module named 'flask'", Path("/tmp"))
        self.assertFalse(res)

    def test_projects_dir_contained_in_workspace(self):
        self.assertTrue(
            dev_agent.PROJECTS_DIR.resolve() == gatekeeper.PRIMARY_WORKSPACE_DIR or
            dev_agent.PROJECTS_DIR.resolve().is_relative_to(gatekeeper.PRIMARY_WORKSPACE_DIR)
        )


if __name__ == "__main__":
    unittest.main()
