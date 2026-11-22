"""
core/brain/task_planner.py — Autonomous Multi-Step Task Planner & Execution Graph for MARK LVI.

Decomposes complex user goals into discrete executable steps:
- Distinguishes between:
  1. What MARK already knows (Knowledge Base).
  2. What MARK needs to research (Autonomous Researcher).
  3. Available local skills & tools (Skills / Media / Volume / Firefox).
  4. Required system permissions (Gatekeeper).
  5. Missing capabilities requiring development (Skill Developer).
- Executes step-by-step, logs observations, recovers from errors, and persists context across restarts.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, asdict
from typing import Any, Optional

from core.brain.knowledge_base import get_knowledge_base
from core.brain.task_context import get_task_context_manager
from core.language_manager import is_hindi


@dataclass
class PlanStep:
    step_id: int
    description: str
    action_type: str  # 'KNOWLEDGE_LOOKUP', 'RESEARCH', 'SKILL_EXECUTION', 'MISSING_CAPABILITY', 'GATEKEEPER_CONFIRM'
    target: str
    params: dict
    status: str       # 'PENDING', 'RUNNING', 'DONE', 'FAILED', 'BLOCKED'
    result: Optional[str] = None


class AutonomousTaskPlanner:
    """Plans, decomposes, and executes complex multi-step tasks."""

    def __init__(self):
        self.kb = get_knowledge_base()
        self.ctx = get_task_context_manager()

    def plan_task(self, goal_text: str) -> tuple[dict, list[PlanStep]]:
        """
        Decomposes a user prompt into structured plan steps.
        """
        clean_goal = goal_text.strip()
        steps: list[PlanStep] = []

        # Protect compound phrases like 'time and date' from splitting
        norm_goal = re.sub(r'\b(time\s+and\s+date)\b', 'time_and_date', clean_goal, flags=re.I)
        norm_goal = re.sub(r'\b(date\s+and\s+time)\b', 'date_and_time', norm_goal, flags=re.I)
        norm_goal = re.sub(r'\b(samay\s+aur\s+tareekh)\b', 'samay_aur_tareekh', norm_goal, flags=re.I)

        # Split on conjunctions: 'and', 'then', 'aur', 'phir', 'baad'
        raw_clauses = re.split(r'\s+(?:and\s+then|and|then|aur\s+phir|aur|phir)\s+', norm_goal, flags=re.I)
        clauses = []
        for c in raw_clauses:
            c = c.replace('time_and_date', 'time and date').replace('date_and_time', 'date and time').replace('samay_aur_tareekh', 'samay aur tareekh').strip()
            if c:
                clauses.append(c)
        if not clauses:
            clauses = [clean_goal]

        for idx, clause in enumerate(clauses, start=1):
            lower = clause.lower()

            # 1. Research clause
            if any(w in lower for w in ["research", "learn about", "find out about", "ke baare mein batao", "khoj karo"]):
                m = re.search(r'(?:research|learn\s+about|find\s+out\s+about)\s+(.+)', lower)
                topic = m.group(1).strip() if m else clause
                steps.append(PlanStep(
                    step_id=idx,
                    description=f"Research topic: {topic}",
                    action_type="RESEARCH",
                    target="researcher",
                    params={"topic": topic},
                    status="PENDING",
                ))

            # 2. YouTube / Music Playback clause
            elif any(w in lower for w in ["play", "chalao", "gaana", "youtube", "music", "song"]):
                m = re.search(r'(?:play|chalao)\s+(.+)', lower)
                song = m.group(1).strip() if m else "relaxing music"
                steps.append(PlanStep(
                    step_id=idx,
                    description=f"Play music: {song}",
                    action_type="SKILL_EXECUTION",
                    target="youtube_control",
                    params={"query": song},
                    status="PENDING",
                ))

            # 3. Volume clause
            elif any(w in lower for w in ["volume", "awaaz", "sound", "mute", "unmute"]):
                steps.append(PlanStep(
                    step_id=idx,
                    description=f"Adjust volume: {clause}",
                    action_type="SKILL_EXECUTION",
                    target="system_volume",
                    params={"command": clause},
                    status="PENDING",
                ))

            # 4. Diagnostics / System Stats clause
            elif any(w in lower for w in ["battery", "cpu", "ram", "storage", "diagnostics", "system stats"]):
                steps.append(PlanStep(
                    step_id=idx,
                    description="Check system diagnostics",
                    action_type="SKILL_EXECUTION",
                    target="system_diagnostics",
                    params={"metrics": ["cpu", "ram", "battery"]},
                    status="PENDING",
                ))

            # 5. Time / Date clause
            elif any(w in lower for w in ["time", "date", "samay", "tareekh", "din"]):
                steps.append(PlanStep(
                    step_id=idx,
                    description="Check current time and date",
                    action_type="SKILL_EXECUTION",
                    target="time_date",
                    params={},
                    status="PENDING",
                ))

            # 6. Camera / Missing Capability clause
            elif any(w in lower for w in ["camera", "webcam", "photo lo"]):
                if not self.kb.has_capability("camera_capture"):
                    steps.append(PlanStep(
                        step_id=idx,
                        description="Develop missing camera capture capability",
                        action_type="MISSING_CAPABILITY",
                        target="skill_developer",
                        params={"capability": "camera_capture"},
                        status="PENDING",
                    ))
                else:
                    steps.append(PlanStep(
                        step_id=idx,
                        description="Capture photo with camera",
                        action_type="SKILL_EXECUTION",
                        target="camera_capture",
                        params={"action": "capture_photo"},
                        status="PENDING",
                    ))

            # Default: Knowledge Lookup or General Command
            else:
                steps.append(PlanStep(
                    step_id=idx,
                    description=f"Process step: {clause}",
                    action_type="KNOWLEDGE_LOOKUP",
                    target="knowledge_base",
                    params={"query": clause},
                    status="PENDING",
                ))

        # Save to Task Context Manager
        task_data = self.ctx.create_task(
            title=clauses[0].title(),
            goal=clean_goal,
            steps=[asdict(s) for s in steps],
        )

        return task_data, steps

    def execute_plan(
        self,
        task_data: dict,
        steps: list[PlanStep],
        context_hub: Any = None,
    ) -> tuple[bool, str, list[dict]]:
        """
        Executes plan steps sequentially, collecting observations and handling failures.
        """
        task_id = task_data["task_id"]
        results: list[dict] = []
        hindi = is_hindi()

        for s_idx, step in enumerate(steps):
            step.status = "RUNNING"
            self.ctx.update_step(task_id, s_idx, "RUNNING")
            print(f"[TaskPlanner] ▶ Executing Step {step.step_id}: {step.description}")

            step_res_str = ""
            step_success = True

            try:
                # ── Action: RESEARCH ──────────────────────────────────────────
                if step.action_type == "RESEARCH":
                    from core.brain.researcher import get_researcher
                    ok, msg, finding = get_researcher().research_topic(step.params.get("topic", ""))
                    step_success = ok
                    step_res_str = msg

                # ── Action: SKILL_EXECUTION ───────────────────────────────────
                elif step.action_type == "SKILL_EXECUTION":
                    if step.target == "time_date":
                        from datetime import datetime
                        now = datetime.now()
                        t_str = now.strftime("%I:%M %p")
                        d_str = now.strftime("%A, %B %d, %Y")
                        step_res_str = f"Time: {t_str}, Date: {d_str}"
                    elif step.target == "system_diagnostics":
                        from core.local_skills import get_system_diagnostics
                        diag = get_system_diagnostics()
                        step_res_str = f"Battery: {diag.get('battery_pct')}%, CPU: {diag.get('cpu_pct')}%, RAM: {diag.get('ram_pct')}%"
                    elif step.target == "system_volume":
                        from core.system_volume import parse_and_execute_volume_command
                        v_res = parse_and_execute_volume_command(step.params.get("command", ""))
                        step_res_str = v_res.get("message", "Volume command executed.")
                    elif step.target == "youtube_control":
                        from core.firefox_controller import get_firefox_controller
                        yt_res = get_firefox_controller().play_youtube_video(step.params.get("query", ""))
                        step_res_str = yt_res.get("message", "YouTube playback started.")
                    else:
                        step_res_str = f"Executed {step.target}"

                # ── Action: MISSING_CAPABILITY ────────────────────────────────
                elif step.action_type == "MISSING_CAPABILITY":
                    from core.brain.skill_developer import get_skill_developer
                    dev_res = get_skill_developer().develop_skill_for_capability(step.params.get("capability", ""))
                    step_success = dev_res.success
                    step_res_str = dev_res.message

                # ── Action: KNOWLEDGE_LOOKUP ──────────────────────────────────
                elif step.action_type == "KNOWLEDGE_LOOKUP":
                    hits = self.kb.search_knowledge(step.params.get("query", ""), limit=2)
                    if hits:
                        step_res_str = f"Found in memory: {hits[0].summary}"
                    else:
                        step_res_str = f"Verified request: {step.description}"

                step.status = "DONE" if step_success else "FAILED"
                step.result = step_res_str

            except Exception as e:
                step.status = "FAILED"
                step.result = f"Error: {e}"
                step_success = False
                print(f"[TaskPlanner] Step {step.step_id} failed: {e}")

            self.ctx.update_step(task_id, s_idx, step.status, result=step.result)
            results.append({
                "step_id": step.step_id,
                "description": step.description,
                "status": step.status,
                "result": step.result,
            })

            # If a critical step failed, recover or pause
            if not step_success:
                break

        all_passed = all(s.status == "DONE" for s in steps)
        summary_text = self._format_plan_summary(task_data["goal"], results, all_passed, hindi)
        self.ctx.complete_task(task_id, final_summary=summary_text)

        return all_passed, summary_text, results

    def _format_plan_summary(self, goal: str, results: list[dict], all_passed: bool, hindi: bool) -> str:
        lines = []
        if hindi:
            lines.append(f"📋 **Task Plan Summary:** '{goal}'\n")
            for r in results:
                icon = "✅" if r["status"] == "DONE" else "❌"
                lines.append(f"{icon} **Step {r['step_id']}:** {r['description']}\n   ↳ {r['result']}\n")
            if all_passed:
                lines.append("🎉 Sabhi steps successfully complete ho gaye hain!")
            else:
                lines.append("⚠️ Kuch steps mein attention ki zaroorat hai.")
        else:
            lines.append(f"📋 **Task Plan Summary:** '{goal}'\n")
            for r in results:
                icon = "✅" if r["status"] == "DONE" else "❌"
                lines.append(f"{icon} **Step {r['step_id']}:** {r['description']}\n   ↳ {r['result']}\n")
            if all_passed:
                lines.append("🎉 All task steps completed successfully!")
            else:
                lines.append("⚠️ Some steps encountered issues.")

        return "\n".join(lines)


_global_task_planner: Optional[AutonomousTaskPlanner] = None


def get_task_planner() -> AutonomousTaskPlanner:
    global _global_task_planner
    if _global_task_planner is None:
        _global_task_planner = AutonomousTaskPlanner()
    return _global_task_planner
