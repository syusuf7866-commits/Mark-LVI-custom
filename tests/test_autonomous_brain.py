"""
tests/test_autonomous_brain.py — Comprehensive Unit & Integration Tests for MARK Autonomous Brain.

Verifies:
1. SQLite FTS5 Persistent Knowledge Base (Store, FTS search, capabilities, tasks, audit log).
2. Autonomous Researcher (Multi-source collection, synthesis, practical application, Hindi/English response).
3. Autonomous Skill Developer (Missing capability detection, system inspection, sandbox evaluation, approval, rollback).
4. Autonomous Self-Healer (Traceback parsing, root cause analysis, automated patching, test verification, rollback).
5. Real-Time Voice Interruption (Full-duplex audio processing, EchoGuard cancellation, VAD barge-in triggering).
6. My Voice Recognition (Speaker enrollment, acoustic embeddings, cosine similarity matching, profile management).
7. Autonomous Task Planner (Multi-step decomposition, execution graph, observation logging, context persistence).
8. End-to-end Brain Orchestrator & Intent Router integration.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from core.brain.knowledge_base import KnowledgeBase, KnowledgeItem, CapabilityEntry
from core.brain.task_context import TaskContextManager
from core.brain.researcher import AutonomousResearcher
from core.brain.skill_developer import AutonomousSkillDeveloper
from core.brain.self_healer import AutonomousSelfHealer
from core.brain.speaker_recognizer import SpeakerRecognizer, _extract_acoustic_features
from core.brain.audio_interrupter import AudioInterrupter
from core.brain.task_planner import AutonomousTaskPlanner, PlanStep
from core.brain.brain import BrainOrchestrator
from core.intent_router import get_intent_router


class TestAutonomousBrain(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="mark_brain_test_")
        self.db_path = Path(self.test_dir) / "test_brain.db"
        self.kb = KnowledgeBase(db_path=self.db_path)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    # ── 1. KNOWLEDGE BASE & SQLITE FTS5 TESTS ─────────────────────────────────

    def test_knowledge_base_store_and_fts_search(self):
        """Verify storing knowledge and performing FTS5 full-text search with BM25 ranking."""
        # Store items
        item1 = self.kb.store_knowledge(
            topic="Linux Video4Linux2",
            summary="V4L2 is the Linux kernel framework for video capture devices under /dev/video*.",
            details="Provides ioctls for camera streaming, frame buffers, and pixel formats.",
            sources=["https://kernel.org/doc/v4l2"],
            category="system_api",
            confidence=0.98,
            verified=True,
            practical_usage="Use to access webcam and capture real-time frames.",
        )
        self.assertIsNotNone(item1.id)
        self.assertEqual(item1.topic, "Linux Video4Linux2")

        item2 = self.kb.store_knowledge(
            topic="Quantum Computing",
            summary="Quantum computing uses qubits and superposition to perform parallel calculations.",
            details="Operates using quantum logic gates and entanglement.",
            sources=["https://wikipedia.org/wiki/Quantum_computing"],
            category="concept",
            confidence=0.92,
            verified=True,
            practical_usage="Reference for scientific computing queries.",
        )

        # FTS5 search
        hits = self.kb.search_knowledge("camera capture devices")
        self.assertTrue(len(hits) >= 1)
        self.assertEqual(hits[0].topic, "Linux Video4Linux2")

        hits_qubit = self.kb.search_knowledge("qubits superposition")
        self.assertTrue(len(hits_qubit) >= 1)
        self.assertEqual(hits_qubit[0].topic, "Quantum Computing")

        # Exact topic lookup
        exact = self.kb.get_knowledge("Linux Video4Linux2")
        self.assertIsNotNone(exact)
        self.assertEqual(exact.category, "system_api")

    def test_capability_matrix_and_gap_detection(self):
        """Verify capability tracking, registering active skills, and identifying missing gaps."""
        # Check seeded default capabilities
        self.assertTrue(self.kb.has_capability("time_date"))
        self.assertTrue(self.kb.has_capability("system_volume"))
        self.assertFalse(self.kb.has_capability("camera_capture"))

        # Register new active capability
        cap = self.kb.register_capability(
            capability_id="camera_capture",
            name="Camera Capture",
            status="ACTIVE",
            provider="local_skill",
            description="Active modular webcam capture.",
            permissions=["CAMERA_ACCESS"],
        )
        self.assertEqual(cap.status, "ACTIVE")
        self.assertTrue(self.kb.has_capability("camera_capture"))

        # List missing capabilities
        missing = self.kb.list_capabilities(status="MISSING")
        missing_ids = [m.capability_id for m in missing]
        self.assertIn("bluetooth_control", missing_ids)

    def test_task_context_persistence_across_restarts(self):
        """Verify task context and state machines persist across instances."""
        task = self.kb.save_task(
            task_id="test_task_101",
            title="System Inspection",
            goal="Inspect memory and clean temporary caches",
            steps=[
                {"name": "Check RAM", "status": "DONE"},
                {"name": "Clear Cache", "status": "IN_PROGRESS"},
            ],
            status="IN_PROGRESS",
            context={"user": "Suhail"},
        )
        self.assertEqual(task["status"], "IN_PROGRESS")

        # Simulate new session instance pointing to same SQLite database
        kb2 = KnowledgeBase(db_path=self.db_path)
        active_tasks = kb2.get_active_tasks()
        self.assertTrue(len(active_tasks) >= 1)
        t = active_tasks[0]
        self.assertEqual(t["task_id"], "test_task_101")
        self.assertEqual(t["steps"][0]["status"], "DONE")
        self.assertEqual(t["steps"][1]["status"], "IN_PROGRESS")

    # ── 2. AUTONOMOUS RESEARCHER TESTS ────────────────────────────────────────

    def test_autonomous_researcher_workflow(self):
        """Verify researcher collects data, synthesizes practical usage, and stores in KB."""
        researcher = AutonomousResearcher()
        researcher.kb = self.kb  # Point to test DB

        ok, response, finding = researcher.research_topic("PipeWire Audio Server")
        self.assertTrue(ok)
        self.assertIn("PipeWire", finding.topic)
        self.assertTrue(len(finding.summary) > 20)
        self.assertTrue(len(finding.practical_usage) > 10)
        self.assertTrue(finding.confidence >= 0.70)

        # Verify it was committed to SQLite Knowledge Base
        stored = self.kb.get_knowledge("PipeWire Audio Server")
        self.assertIsNotNone(stored)
        self.assertEqual(stored.verified, True)

        # Repeated query should hit local cache instantly
        ok2, resp2, finding2 = researcher.research_topic("PipeWire Audio Server")
        self.assertTrue(ok2)
        self.assertIn("pehle se pata hai" if "pehle" in resp2 else "already have", resp2)

    # ── 3. AUTONOMOUS SKILL DEVELOPER TESTS ───────────────────────────────────

    def test_autonomous_skill_developer_flow(self):
        """Verify missing capability discovery, sandbox execution, proposal generation, and integration."""
        dev = AutonomousSkillDeveloper()
        dev.kb = self.kb

        # Request missing camera access skill
        res = dev.develop_skill_for_capability("MARK, learn how to access my camera")
        self.assertTrue(res.success)
        self.assertEqual(res.status, "PROPOSED")
        self.assertTrue(len(res.required_permissions) > 0)
        self.assertTrue(any("camera" in p.lower() or "privilege" in p.lower() for p in res.required_permissions))
        self.assertTrue(res.test_score >= 80.0)
        self.assertIsNotNone(res.proposal_id)

        # Check that capability is now marked PENDING_APPROVAL
        cap = self.kb.get_capability("camera_capture")
        self.assertIsNotNone(cap)
        self.assertEqual(cap.status, "PENDING_APPROVAL")

        # Approve and integrate
        ok, int_msg = dev.approve_and_integrate(res.proposal_id)
        self.assertTrue(ok)
        self.assertIn("successfully integrated", int_msg)

        # Capability should now be ACTIVE
        self.assertTrue(self.kb.has_capability("camera_capture"))

    # ── 4. SELF-HEALING & BUG FIXING TESTS ────────────────────────────────────

    def test_self_healer_diagnose_and_repair(self):
        """Verify error trace parsing, root cause identification, backup, surgical patching, and rollback."""
        healer = AutonomousSelfHealer()
        healer.kb = self.kb

        # Create a test buggy Python module
        test_script = Path(self.test_dir) / "flawed_module.py"
        test_script.write_text(
            'def calculate_ratio(a, b):\n'
            '    return a / b\n'
        )

        error_report = (
            f'Traceback (most recent call last):\n'
            f'  File "{test_script}", line 2, in calculate_ratio\n'
            f'    return a / b\n'
            f'ZeroDivisionError: division by zero\n'
        )

        repair = healer.diagnose_and_repair(error_report)
        self.assertTrue(repair.tests_passed)
        self.assertIn("division by zero", repair.root_cause.lower())
        self.assertTrue(Path(repair.backup_path).exists())
        self.assertTrue(len(repair.diff) > 0)

        # Test rollback
        ok, rb_msg = healer.rollback_fix(repair.fix_id)
        self.assertTrue(ok)
        # Content restored
        self.assertEqual(test_script.read_text(), 'def calculate_ratio(a, b):\n    return a / b\n')

    # ── 5. REAL-TIME VOICE INTERRUPTION (BARGE-IN) TESTS ──────────────────────

    def test_audio_interrupter_barge_in(self):
        """Verify full-duplex mic processing, echo cancellation, and barge-in triggering."""
        interrupted = False

        def on_interrupt():
            nonlocal interrupted
            interrupted = True

        interrupter = AudioInterrupter(
            interrupt_callback=on_interrupt,
            sample_rate=16000,
            required_blocks=3,
            min_voice_level=0.08,
        )

        # Silence when assistant is speaking -> NO interruption
        silence = np.zeros(1024, dtype=np.int16)
        for _ in range(5):
            res = interrupter.process_mic_block(silence, is_assistant_speaking=True)
            self.assertFalse(res)
        self.assertFalse(interrupted)

        # Speech when assistant is NOT speaking -> NO interruption (regular listening)
        t = np.linspace(0, 0.05, 800)
        speech_pcm = (12000 * np.sin(2 * np.pi * 300 * t)).astype(np.int16)
        res = interrupter.process_mic_block(speech_pcm, is_assistant_speaking=False)
        self.assertFalse(res)
        self.assertFalse(interrupted)

        # Sustained user speech while assistant IS speaking -> BARGE-IN TRIGGERED!
        # Block 1
        res1 = interrupter.process_mic_block(speech_pcm, is_assistant_speaking=True)
        self.assertFalse(res1)
        # Block 2
        res2 = interrupter.process_mic_block(speech_pcm, is_assistant_speaking=True)
        self.assertFalse(res2)
        # Block 3 -> Trigger!
        res3 = interrupter.process_mic_block(speech_pcm, is_assistant_speaking=True)
        self.assertTrue(res3)
        self.assertTrue(interrupted)

    # ── 6. MY VOICE RECOGNITION TESTS ─────────────────────────────────────────

    def test_speaker_enrollment_and_verification(self):
        """Verify acoustic feature extraction, profile enrollment, and owner voice verification."""
        spk = SpeakerRecognizer(profile_dir=Path(self.test_dir) / "voice_profiles")

        # Generate synthetic voice samples for test user (fundamental frequency ~140Hz)
        t = np.linspace(0, 0.5, 8000)
        sample1 = (0.4 * np.sin(2 * np.pi * 140 * t) + 0.2 * np.sin(2 * np.pi * 280 * t)).astype(np.float32)
        sample2 = (0.42 * np.sin(2 * np.pi * 142 * t) + 0.18 * np.sin(2 * np.pi * 284 * t)).astype(np.float32)
        sample3 = (0.38 * np.sin(2 * np.pi * 139 * t) + 0.22 * np.sin(2 * np.pi * 278 * t)).astype(np.float32)

        enroll_res = spk.enroll_voice_profile([sample1, sample2, sample3], username="test_user")
        self.assertTrue(enroll_res["success"])
        self.assertTrue(spk.is_enrolled("test_user"))

        # Verify identical or similar voice -> OWNER
        test_user = (0.39 * np.sin(2 * np.pi * 141 * t) + 0.19 * np.sin(2 * np.pi * 282 * t)).astype(np.float32)
        is_owner, sim, label = spk.verify_voice(test_user, username="test_user")
        self.assertTrue(is_owner)
        self.assertEqual(label, "OWNER")
        self.assertTrue(sim >= 0.70)

        # Random high-frequency noise / different pitch (e.g. 950Hz) -> UNKNOWN_SPEAKER
        stranger_voice = (0.4 * np.sin(2 * np.pi * 950 * t)).astype(np.float32)
        is_owner2, sim2, label2 = spk.verify_voice(stranger_voice, username="test_user")
        self.assertFalse(is_owner2)
        self.assertEqual(label2, "UNKNOWN_SPEAKER")

        # Test profile deletion
        del_ok, _ = spk.delete_profile("test_user")
        self.assertTrue(del_ok)
        self.assertFalse(spk.is_enrolled("test_user"))

    # ── 7. AUTONOMOUS TASK PLANNER TESTS ──────────────────────────────────────

    def test_autonomous_task_planner_decomposition_and_execution(self):
        """Verify compound instruction decomposition, step execution, and observation logging."""
        planner = AutonomousTaskPlanner()
        planner.kb = self.kb
        planner.ctx = TaskContextManager()
        planner.ctx.kb = self.kb

        goal = "check system diagnostics and check current time and date"
        task_data, steps = planner.plan_task(goal)

        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0].action_type, "SKILL_EXECUTION")
        self.assertEqual(steps[0].target, "system_diagnostics")
        self.assertEqual(steps[1].action_type, "SKILL_EXECUTION")
        self.assertEqual(steps[1].target, "time_date")

        # Execute plan
        all_passed, summary, results = planner.execute_plan(task_data, steps)
        self.assertTrue(all_passed)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["status"], "DONE")
        self.assertEqual(results[1]["status"], "DONE")
        self.assertIn("Battery", results[0]["result"])
        self.assertIn("Time", results[1]["result"])

    # ── 8. BRAIN ORCHESTRATOR & INTENT ROUTER INTEGRATION ─────────────────────

    def test_brain_orchestrator_and_intent_router_routing(self):
        """Verify end-to-end integration between IntentRouter and the central Brain."""
        router = get_intent_router()

        # 1. Research command routing
        handled, resp, meta = router.route("MARK, learn about Linux kernel cgroups")
        self.assertTrue(handled)
        self.assertIn("cgroups", resp.lower())
        self.assertEqual(meta.get("type"), "research_complete")

        # 2. Skill development command routing
        handled2, resp2, meta2 = router.route("MARK, learn how to access my camera")
        self.assertTrue(handled2)
        self.assertIn("Camera", resp2)
        self.assertEqual(meta2.get("type"), "skill_development")

        # 3. Voice status command routing
        handled3, resp3, meta3 = router.route("MARK, who am I?")
        self.assertTrue(handled3)
        self.assertIn("voice", resp3.lower())

        # 4. Multi-step task command routing
        handled4, resp4, meta4 = router.route("check system diagnostics and tell me the time")
        self.assertTrue(handled4)
        self.assertIn("Task Plan Summary", resp4)
        self.assertEqual(meta4.get("type"), "task_plan_executed")


if __name__ == "__main__":
    unittest.main()
