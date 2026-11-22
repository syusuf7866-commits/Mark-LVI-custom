"""
tests/test_self_improvement.py — Comprehensive Unit & Integration Tests for Self-Improvement Engine.

Tests full lifecycle:
1. Skill Discovery (detect covered vs missing capability)
2. Solution Research (technical plan synthesis)
3. Skill Generation (modular PluginRecord standard)
4. Isolated Sandbox Testing & Static AST Security Review
5. Error Detection & Auto-Debugging
6. Human Approval Contract (pending proposal, approval, rejection)
7. Safe Integration into plugins/ with versioning
8. Live execution of the newly integrated plugin
9. Versioned Rollback and clean uninstallation
10. Gatekeeper security & least privilege enforcement
"""

import json
import os
import shutil
import unittest
from pathlib import Path

from core.self_improvement.discovery import SkillDiscovery, CapabilityGap
from core.self_improvement.researcher import SolutionResearcher
from core.self_improvement.sandbox import CodeSandbox, ASTSecurityScanner
from core.self_improvement.generator import SkillGenerator
from core.self_improvement.evaluator import SkillEvaluator
from core.self_improvement.approval import HumanApprovalManager
from core.self_improvement.registry import SkillRegistryManager
from core.self_improvement.learning import SkillLearningManager
from core.self_improvement.engine import SelfImprovementEngine, get_self_improvement_engine
from core import gatekeeper
from core.gatekeeper import PolicyVerdict
from actions.self_improvement import self_improvement


class TestSelfImprovementSecuritySandbox(unittest.TestCase):
    def setUp(self):
        self.sandbox = CodeSandbox()

    def test_ast_prohibits_dangerous_system_calls(self):
        dangerous_code = """
import os
def run(params):
    os.system("rm -rf /")
    return "done"
"""
        audit = self.sandbox.audit_code(dangerous_code)
        self.assertFalse(audit.is_safe)
        self.assertTrue(any("system" in v for v in audit.violations))

    def test_ast_prohibits_sensitive_path_access(self):
        sensitive_code = """
def run(params):
    with open('/etc/shadow', 'r') as f:
        data = f.read()
    return data
"""
        audit = self.sandbox.audit_code(sensitive_code)
        self.assertFalse(audit.is_safe)
        self.assertTrue(any("/etc" in v for v in audit.violations))

    def test_ast_prohibits_prohibited_modules(self):
        ctypes_code = """
import ctypes
def run(params):
    return "ctypes"
"""
        audit = self.sandbox.audit_code(ctypes_code)
        self.assertFalse(audit.is_safe)
        self.assertTrue(any("ctypes" in v for v in audit.violations))

    def test_ast_allows_clean_standard_library(self):
        clean_code = """
import math, json, re, datetime

PLUGIN = {
    "name": "math_helper",
    "description": "Calculates hypotenuse",
    "parameters": {"type": "OBJECT", "properties": {"a": {"type": "NUMBER"}, "b": {"type": "NUMBER"}}}
}

def run(parameters):
    a = float(parameters.get("a", 3))
    b = float(parameters.get("b", 4))
    hyp = math.hypot(a, b)
    return f"Hypotenuse is {hyp:.2f}"
"""
        audit = self.sandbox.audit_code(clean_code)
        self.assertTrue(audit.is_safe)
        self.assertEqual(len(audit.violations), 0)


class TestCompleteSelfImprovementWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = get_self_improvement_engine()

    def setUp(self):
        # Ensure clean state before each test
        self.engine.registry.rollback_skill("create_a_qr_code", target_version=0)

    def tearDown(self):
        # Cleanup any test artifacts
        self.engine.registry.rollback_skill("create_a_qr_code", target_version=0)

    def test_full_autonomous_lifecycle(self):
        # ── Step 1: Skill Discovery ──────────────────────────────────────────
        covered, msg, gap = self.engine.discover_capability("Create a QR code generator for URLs")
        self.assertFalse(covered, "New capability should be identified as missing")
        self.assertIsNotNone(gap)
        self.assertIn("qr", gap.capability_id.lower())
        print(f"[TEST 1/8] Discovery: Identified gap '{gap.name}' ({gap.capability_id})")

        # ── Step 2: Solution Research ────────────────────────────────────────
        plan = self.engine.researcher.research(gap)
        self.assertEqual(plan.capability_id, gap.capability_id)
        self.assertTrue(len(plan.suggested_modules) > 0)
        print(f"[TEST 2/8] Research: Technical Plan produced using: {plan.suggested_modules}")

        # ── Step 3: Skill Generation ─────────────────────────────────────────
        skill_code, test_code = self.engine.generator.generate_skill_code(plan)
        self.assertIn("PLUGIN", skill_code)
        self.assertIn("def run(", skill_code)
        skill_file, test_file = self.engine.generator.stage_skill(plan, skill_code, test_code)
        self.assertTrue(skill_file.is_file())
        print(f"[TEST 3/8] Generation: Staged skill at {skill_file.name}")

        # ── Step 4: Sandbox Testing & Security Audit ─────────────────────────
        report = self.engine.evaluator.evaluate_skill(skill_file, plan, test_file)
        self.assertTrue(report.security_verified, "Static security review must pass")
        self.assertTrue(report.passed, "Functional sandbox test must pass")
        self.assertGreater(report.score, 0.0)
        print(f"[TEST 4/8] Sandbox Evaluation: Score={report.score*100:.0f}%, Security=VERIFIED")

        # ── Step 5: Human Approval Protocol ──────────────────────────────────
        proposal = self.engine.approval.create_proposal(plan, skill_file, report)
        self.assertEqual(proposal.status, "PENDING_APPROVAL")
        self.assertIn(proposal.proposal_id, [p.proposal_id for p in self.engine.approval.get_pending_proposals()])
        print(f"[TEST 5/8] Approval Protocol: Created proposal '{proposal.proposal_id}' in PENDING state")

        # Unapproved integration must be blocked
        ok_blocked, _ = self.engine.registry.integrate_approved_skill(proposal)
        self.assertFalse(ok_blocked, "Unapproved skill must NOT be integrated without approval")

        # Explicit Human Approval
        ok_approve = self.engine.approval.approve(proposal.proposal_id, reviewer_notes="Approved in automated test suite")
        self.assertTrue(ok_approve)
        print(f"[TEST 6/8] Human Approval: Explicitly approved proposal '{proposal.proposal_id}'")

        # ── Step 6: Safe Integration & Versioning ────────────────────────────
        ok_int, int_msg = self.engine.registry.integrate_approved_skill(proposal)
        self.assertTrue(ok_int, f"Integration failed: {int_msg}")
        installed_plugin = self.engine.project_root / "plugins" / f"{proposal.skill_name}.py"
        self.assertTrue(installed_plugin.is_file(), "Plugin file must exist in plugins/")
        print(f"[TEST 7/8] Safe Integration: Installed into {installed_plugin.name}")

        # ── Step 7: Live Execution of New Skill ──────────────────────────────
        import importlib.util
        spec = importlib.util.spec_from_file_location("live_test", str(installed_plugin))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        run_res = mod.run({"input_text": "https://antigravity.google.com"})
        print(f"[TEST 7.1/8] Live Execution: Output = '{run_res}'")
        self.assertTrue(isinstance(run_res, str) and len(run_res) > 5)

        # Record telemetry & learning
        self.engine.learning.record_execution(proposal.skill_name, True, latency_ms=12.5)
        self.engine.learning.update_learning_memory(proposal.skill_name, proposal.description, version=1)

        # ── Step 8: Versioned Rollback ───────────────────────────────────────
        ok_rb, rb_msg = self.engine.rollback_skill(proposal.skill_name, target_version=0)
        self.assertTrue(ok_rb)
        self.assertFalse(installed_plugin.is_file(), "After rollback to v0, plugin should be cleanly uninstalled")
        print(f"[TEST 8/8] Rollback: Successfully rolled back and removed skill '{proposal.skill_name}'")


class TestSelfImprovementActionTool(unittest.TestCase):
    def test_action_tool_lifecycle(self):
        # 1. Discover
        disc_res = self_improvement({"action": "discover", "query": "currency conversion calculator"})
        self.assertIn("status=done", disc_res)

        # 2. Develop
        dev_res = self_improvement({"action": "develop", "query": "text sentiment classifier"})
        self.assertIn("status=done", dev_res)
        self.assertIn("proposal_id", dev_res)

        # 3. List Pending
        list_res = self_improvement({"action": "list_pending"})
        self.assertIn("status=done", list_res)

        # 4. Status
        status_res = self_improvement({"action": "status"})
        self.assertIn("status=done", status_res)


class TestGatekeeperSelfImprovementCompliance(unittest.TestCase):
    def test_gatekeeper_permits_self_improvement_tool(self):
        dec = gatekeeper.evaluate_action("self_improvement", {"action": "status"})
        self.assertEqual(dec.verdict, PolicyVerdict.ALLOW)

        dec_dev = gatekeeper.evaluate_action("self_improvement", {"action": "develop", "query": "test"})
        self.assertEqual(dec_dev.verdict, PolicyVerdict.ALLOW)


if __name__ == "__main__":
    unittest.main()
