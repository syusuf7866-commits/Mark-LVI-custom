"""
tests/test_companion.py — Verification of MARK Personal Companion System.

Tests:
1. Emotion & Tone Perception (Hindi, Hinglish, English; frustration, sarcasm, curiosity, empathy, happiness).
2. Companion Persona & Non-Robotic Directives.
3. Persistent Topic Tracking & Memory Inspection/Correction.
4. Quiet Hours & Proactive Conversation Gating.
5. Dynamic Startup Greeting Generation (Contextual, no robotic templates).
6. Floating Orb States & Expression Animation Mapping.
7. Smart Intent Router Companion Handlers.
8. Security & Gatekeeper Enforced Verification.
"""

import os
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from core.companion import (
    EmotionState,
    EmotionAnalysis,
    CompanionManager,
    analyze_emotion,
)
from core.intent_router import get_intent_router
from core import gatekeeper


class TestCompanionSystem(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.state_file = Path(self.temp_dir) / "test_companion_state.json"
        self.companion = CompanionManager(storage_path=self.state_file)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # ── 1. Emotion & Tone Perception ──────────────────────────────────────────

    def test_emotion_perception_happiness_hinglish(self):
        """User expressing excitement / joy in Hinglish."""
        res = analyze_emotion("Waah maza aa gaya MARK, kya baat hai!")
        self.assertEqual(res.primary_emotion, EmotionState.HAPPY)
        self.assertIn("joyful", res.tone_description)

    def test_emotion_perception_frustration(self):
        """User expressing frustration."""
        res = analyze_emotion("Are yaar ye kaam kyu nahi kar raha, bekaar system hai")
        self.assertTrue(res.is_frustrated)
        self.assertIn("frustrated", res.tone_description)

    def test_emotion_perception_curiosity(self):
        """User asking deep curiosity question."""
        res = analyze_emotion("Mark explain karo black hole kaise banta hai aur batao")
        self.assertEqual(res.primary_emotion, EmotionState.CURIOUS)
        self.assertIn("curious", res.tone_description)

    def test_emotion_perception_confusion(self):
        """User expressing confusion."""
        res = analyze_emotion("Kuch samajh nahi aaya kya matlab hai iska?")
        self.assertEqual(res.primary_emotion, EmotionState.CONFUSED)
        self.assertIn("confused", res.tone_description)

    def test_emotion_perception_empathetic_sad(self):
        """User feeling down / stressed."""
        res = analyze_emotion("Aaj mood kharab hai, exam ki bahut tension hai")
        self.assertEqual(res.primary_emotion, EmotionState.EMPATHETIC)
        self.assertIn("sad", res.tone_description)

    def test_emotion_perception_sarcasm(self):
        """User playfully teasing with sarcasm."""
        res = analyze_emotion("Haan haan tu toh sab janta hai bada scientist")
        self.assertTrue(res.is_sarcastic)
        self.assertIn("sarcastic", res.tone_description)

    # ── 2. Companion Persona & Directives ─────────────────────────────────────

    def test_companion_persona_directive(self):
        """Directive contains companion persona, opinions, Hinglish, and honest AI boundaries."""
        prompt = self.companion.get_companion_prompt_directive(user_name="Suhail")
        self.assertIn("Suhail", prompt)
        self.assertIn("You are not a cold corporate chatbot", prompt)
        self.assertIn("Have genuine opinions", prompt)
        self.assertIn("disagree politely", prompt)
        self.assertIn("never falsely claim biological organs", prompt)
        # Verify no robotic template encouragement
        self.assertNotIn("How can I help you today", prompt)

    # ── 3. Persistent Unfinished Topics ───────────────────────────────────────

    def test_unfinished_topic_lifecycle(self):
        """Tracks unfinished topic, lists pending, and marks completed."""
        # Initial topic should exist from defaults
        pending = self.companion.get_unfinished_topics(only_pending=True)
        self.assertTrue(any("math" in t["topic"].lower() for t in pending))

        # Add new topic
        tid = self.companion.record_unfinished_topic("Quantum Computing Notes", "Review section 4")
        self.assertIsNotNone(tid)

        pending2 = self.companion.get_unfinished_topics(only_pending=True)
        self.assertTrue(any("quantum" in t["topic"].lower() for t in pending2))

        # Complete topic
        done = self.companion.complete_topic("quantum")
        self.assertTrue(done)

        pending3 = self.companion.get_unfinished_topics(only_pending=True)
        self.assertFalse(any("quantum" in t["topic"].lower() for t in pending3))

    # ── 4. Memory Inspection & Correction ─────────────────────────────────────

    def test_memory_inspection_and_correction(self):
        """Inspects companion memory state and corrects an entry."""
        state = self.companion.inspect_memory()
        self.assertIn("user_profile", state)
        self.assertEqual(state["user_profile"]["name"], "User")

        # Correct an entry
        self.companion.correct_memory("user_profile.goal", "Crack BCA Semester with 90%")
        updated = self.companion.inspect_memory()
        self.assertEqual(updated["user_profile"]["goal"], "Crack BCA Semester with 90%")

    # ── 5. Quiet Hours & Proactive Trigger ────────────────────────────────────

    def test_quiet_hours_detection(self):
        """Detects quiet hours properly."""
        # Midnight 2 AM should be quiet
        dt_night = datetime(2026, 11, 10, 2, 0, 0)
        self.assertTrue(self.companion.is_in_quiet_hours(dt_night))

        # 3 PM should not be quiet
        dt_day = datetime(2026, 11, 10, 15, 0, 0)
        self.assertFalse(self.companion.is_in_quiet_hours(dt_day))

    def test_proactive_conversation_gate(self):
        """Blocks proactive triggering during quiet hours or recent speech."""
        with patch.object(self.companion, "is_in_quiet_hours", return_value=True):
            should_speak, _, meta = self.companion.should_initiate_proactive(
                last_user_speech_time=0.0, is_busy_or_speaking=False
            )
            self.assertFalse(should_speak)
            self.assertEqual(meta["reason"], "quiet_hours")

    # ── 6. Startup Greeting (No Robotic Templates) ────────────────────────────

    def test_startup_greeting_prompt(self):
        """Greeting prompt is contextual, friendly, and forbids robotic templates."""
        p_hindi = self.companion.get_startup_greeting_prompt(user_name="Suhail", hindi=True)
        self.assertIn("Suhail", p_hindi)
        self.assertIn("DO NOT use robotic templates", p_hindi)
        self.assertNotIn("Main aapki kya madad kar sakta hoon?", p_hindi)

        p_eng = self.companion.get_startup_greeting_prompt(user_name="Suhail", hindi=False)
        self.assertIn("Suhail", p_eng)
        self.assertIn("DO NOT use robotic templates", p_eng)
        self.assertNotIn("How can I assist you today?", p_eng)

    # ── 7. Intent Router Companion Integration ────────────────────────────────

    def test_intent_router_companion_tasks(self):
        """Intent router checks pending tasks and completes topics locally."""
        router = get_intent_router()
        handled, reply, meta = router.route("kya pending hai?")
        self.assertTrue(handled)
        self.assertIn("pending", reply.lower())

        handled2, reply2, meta2 = router.route("math ho gaya")
        self.assertTrue(handled2)
        self.assertIn("completed mark kar diya", reply2.lower())

    # ── 8. Gatekeeper Security Preserved ──────────────────────────────────────

    def test_gatekeeper_security_not_bypassed(self):
        """Gatekeeper still blocks malicious OS commands without exception."""
        decision = gatekeeper.evaluate_action("computer_settings", {"action": "restart_computer"})
        self.assertTrue(decision.is_blocked)
        self.assertIn("Security Policy Violation", decision.reason)


if __name__ == "__main__":
    unittest.main()
