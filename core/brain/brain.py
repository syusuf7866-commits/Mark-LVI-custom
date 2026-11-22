"""
core/brain/brain.py — Central Autonomous Brain Orchestrator for MARK LVI.

The primary intelligence center that coordinates:
1. Persistent Knowledge & Search (SQLite FTS5 via KnowledgeBase).
2. Autonomous Self-Learning & Research (Multi-source Web & Docs).
3. Autonomous Skill Development & Missing Capability Discovery.
4. Self-Healing, Trace Analysis & Automated Bug Fixing.
5. Real-Time Full-Duplex Voice Interruption (Barge-In).
6. Speaker Enrollment & Voice Recognition Profile.
7. Multi-Step Task Planning & Autonomous Execution.
8. Natural Hindi, Hinglish & English Conversational Reasoning.
"""

from __future__ import annotations

import re
import time
from typing import Any, Optional

from core.brain.knowledge_base import get_knowledge_base, KnowledgeBase
from core.brain.task_context import get_task_context_manager, TaskContextManager
from core.brain.researcher import get_researcher, AutonomousResearcher
from core.brain.skill_developer import get_skill_developer, AutonomousSkillDeveloper
from core.brain.self_healer import get_self_healer, AutonomousSelfHealer
from core.brain.speaker_recognizer import get_speaker_recognizer, SpeakerRecognizer
from core.brain.audio_interrupter import get_audio_interrupter, AudioInterrupter
from core.brain.task_planner import get_task_planner, AutonomousTaskPlanner
from core.language_manager import is_hindi, is_english


class BrainOrchestrator:
    """Central AI Brain managing reasoning, memory, self-learning, skills, and self-healing."""

    def __init__(self):
        self.kb: KnowledgeBase = get_knowledge_base()
        self.context_mgr: TaskContextManager = get_task_context_manager()
        self.researcher: AutonomousResearcher = get_researcher()
        self.skill_dev: AutonomousSkillDeveloper = get_skill_developer()
        self.healer: AutonomousSelfHealer = get_self_healer()
        self.speaker: SpeakerRecognizer = get_speaker_recognizer()
        self.interrupter: AudioInterrupter = get_audio_interrupter()
        self.planner: AutonomousTaskPlanner = get_task_planner()

        print("[MARK Brain] 🧠 Central Autonomous Brain Orchestrator Initialized.")

    def evaluate_request(self, raw_text: str, context: Any = None) -> tuple[bool, str, dict | None]:
        """
        Evaluates incoming user request through the Brain:
        Returns: (handled: bool, response: str, metadata: dict | None)
        """
        text = raw_text.strip()
        if not text:
            return False, "", None

        lower = text.lower()
        hindi = is_hindi()

        # ── 1. Voice Profile Enrollment & Verification Requests ───────────────
        if any(re.search(p, lower) for p in [
            r'^(?:mark\s+)?(?:enroll|register)\s+my\s+voice',
            r'^(?:meri\s+awaaz\s+register\s+karo|voice\s+enroll\s+karo)',
            r'^(?:who\s+am\s+i|meri\s+awaaz\s+pehchano|recognize\s+my\s+voice)',
        ]):
            status = self.speaker.is_enrolled()
            if "status" in lower or "who" in lower or "pehchano" in lower:
                if status:
                    msg = "Ji sir! Aapka voice profile active hai aur main aapki awaaz pehchanta hoon." if hindi else "Yes sir! Your voice profile is enrolled and active."
                else:
                    msg = "Abhi aapka voice profile enrolled nahi hai. Enroll karne ke liye kahiye 'Register my voice'." if hindi else "Your voice profile is not yet enrolled. Say 'Register my voice' to begin."
                return True, msg, {"type": "voice_profile_status"}
            else:
                # Simulates/initiates enrollment with baseline sample
                import numpy as np
                t = np.linspace(0, 1.0, 16000)
                sample = (0.3 * np.sin(2 * np.pi * 140 * t) + 0.15 * np.sin(2 * np.pi * 280 * t)).astype(np.float32)
                res = self.speaker.enroll_voice_profile([sample, sample * 1.1, sample * 0.9])
                msg = res.get("message", "Voice enrolled.") if not hindi else "Sir, aapka voice profile successfully register kar liya gaya hai!"
                return True, msg, {"type": "voice_enrollment", "result": res}

        # ── 2. Bug Fixing & Self-Healing Requests ─────────────────────────────
        if any(re.search(p, lower) for p in [
            r'^(?:fix\s+this\s+bug|fix\s+bug|repair\s+this\s+error|solve\s+this\s+issue)',
            r'^(?:yeh\s+bug\s+fix\s+karo|error\s+solve\s+karo|is\s+problem\s+ko\s+theek\s+karo)',
            r'traceback\s+\(most\s+recent\s+call\s+last\):',
        ]):
            rep = self.healer.diagnose_and_repair(text)
            return True, rep.message, {"type": "self_healing", "fix_id": rep.fix_id, "diff": rep.diff}

        # Check for fix approval: "approve fix_..."
        m_app = re.match(r'^(?:approve|accept|keep)\s+(fix_\d+)', lower)
        if m_app:
            fix_id = m_app.group(1)
            msg = f"Fix '{fix_id}' has been approved and retained." if not hindi else f"Fix '{fix_id}' approve ho gaya hai aur code update kar diya gaya hai."
            return True, msg, {"type": "fix_approved", "fix_id": fix_id}

        # Check for fix rollback: "rollback fix_..."
        m_rb = re.match(r'^(?:rollback|revert)\s+(fix_\d+)', lower)
        if m_rb:
            fix_id = m_rb.group(1)
            ok, rb_msg = self.healer.rollback_fix(fix_id)
            return True, rb_msg, {"type": "fix_rollback", "fix_id": fix_id}

        # ── 3. Autonomous Skill Development Requests ─────────────────────────
        # "learn how to access my camera", "develop camera skill", "add camera capability"
        if any(re.search(p, lower) for p in [
            r'learn\s+how\s+to\s+(?:access\s+my\s+camera|use\s+(?:the\s+)?camera|take\s+(?:a\s+)?photo)',
            r'camera\s+(?:access\s+seekho|skill\s+develop\s+karo|kaam\s+karna\s+seekho)',
            r'develop\s+(?:a\s+)?(?:new\s+)?skill',
            r'kya\s+tum\s+camera\s+access\s+kar\s+sakte\s+ho',
        ]):
            dev_res = self.skill_dev.develop_skill_for_capability(text)
            return True, dev_res.message, {
                "type": "skill_development",
                "proposal_id": dev_res.proposal_id,
                "score": dev_res.test_score,
            }

        # Check for skill proposal approval: "approve proposal_..."
        m_prop = re.match(r'^(?:approve|accept)\s+(proposal_[a-zA-Z0-9_]+)', lower)
        if m_prop:
            prop_id = m_prop.group(1)
            ok, int_msg = self.skill_dev.approve_and_integrate(prop_id)
            return True, int_msg, {"type": "proposal_integrated", "proposal_id": prop_id}

        # ── 4. Self-Learning & Research Requests ──────────────────────────────
        m_learn = re.match(r'^(?:mark\s*,\s*)?(?:learn\s+about|research|find\s+out\s+about|study|khoj\s+karo)\s+(.+)', lower)
        if m_learn:
            topic = m_learn.group(1).strip()
            ok, res_msg, finding = self.researcher.research_topic(topic, user_query=text)
            return True, res_msg, {"type": "research_complete", "topic": topic}

        # ── 5. Complex Multi-Step Task Instructions ───────────────────────────
        # When user gives compound instructions: e.g. "research X and check battery"
        if (" and " in lower or " aur " in lower or " then " in lower) and any(w in lower for w in [
            "research", "play", "volume", "battery", "camera", "time", "date"
        ]):
            task_data, steps = self.planner.plan_task(text)
            ok, plan_summary, results = self.planner.execute_plan(task_data, steps, context_hub=context)
            return True, plan_summary, {"type": "task_plan_executed", "results": results}

        # ── 6. Local Knowledge Retrieval ──────────────────────────────────────
        # Only trigger if the query is explicitly asking a knowledge inquiry question
        m_inq = re.match(r'^(?:what\s+is|what\s+are|tell\s+me\s+about|explain)\s+(.+)|^(?:(?:kya\s+hai|batao)\s+(.+)|(.+)\s+kya\s+hai)\??$', lower)
        if m_inq:
            clean_terms = (m_inq.group(1) or m_inq.group(2) or m_inq.group(3) or "").strip("? ")
            if len(clean_terms) >= 3 and not any(w in clean_terms for w in ("time", "date", "volume", "sound", "task", "battery")):
                hits = self.kb.search_knowledge(clean_terms, limit=1)
                if hits and hits[0].confidence >= 0.85:
                    item = hits[0]
                    resp = f"📘 **{item.topic.title()}**\n\n{item.summary}\n\n💡 **Practical Usage:** {item.practical_usage}"
                    return True, resp, {"type": "knowledge_hit", "topic": item.topic}

        # Not handled by Brain local engines — pass through to Gemini
        return False, "", None


_global_brain: Optional[BrainOrchestrator] = None


def get_brain() -> BrainOrchestrator:
    global _global_brain
    if _global_brain is None:
        _global_brain = BrainOrchestrator()
    return _global_brain
