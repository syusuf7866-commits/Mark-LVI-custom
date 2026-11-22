"""
core/brain/task_context.py — Persistent Task Context & Goal Tracking for MARK LVI.

Maintains active objectives, unfinished tasks, follow-up reminders,
and conversation thread states across restarts using SQLite backend.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Optional

from core.brain.knowledge_base import get_knowledge_base


class TaskContextManager:
    """Manages active multi-step task contexts, persistence, and state transitions."""

    def __init__(self):
        self.kb = get_knowledge_base()
        self._current_task_id: Optional[str] = None

    @property
    def current_task_id(self) -> Optional[str]:
        return self._current_task_id

    def create_task(self, title: str, goal: str, steps: list[dict] | None = None, context: dict | None = None) -> dict:
        """Create and track a new task."""
        task_id = f"task_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        self._current_task_id = task_id
        task = self.kb.save_task(
            task_id=task_id,
            title=title,
            goal=goal,
            steps=steps or [],
            status="IN_PROGRESS",
            context=context or {},
        )
        self.kb.log_event("TASK_CREATED", f"Task: {title}", goal)
        return task

    def update_step(self, task_id: str, step_index: int, status: str, result: Any = None) -> Optional[dict]:
        """Update a step inside an active task."""
        task = self.kb.get_task(task_id)
        if not task:
            return None

        steps = task["steps"]
        if 0 <= step_index < len(steps):
            steps[step_index]["status"] = status
            if result is not None:
                steps[step_index]["result"] = result
            steps[step_index]["completed_at"] = time.time() if status == "DONE" else None

        # Check if all steps complete
        all_done = all(s.get("status") == "DONE" for s in steps) if steps else False
        new_status = "COMPLETED" if all_done else task["status"]

        updated = self.kb.save_task(
            task_id=task_id,
            title=task["title"],
            goal=task["goal"],
            steps=steps,
            status=new_status,
            context=task["context"],
        )
        return updated

    def complete_task(self, task_id: str, final_summary: str = "") -> Optional[dict]:
        """Mark task as completed."""
        task = self.kb.get_task(task_id)
        if not task:
            return None
        ctx = task["context"]
        if final_summary:
            ctx["final_summary"] = final_summary
        updated = self.kb.save_task(
            task_id=task_id,
            title=task["title"],
            goal=task["goal"],
            steps=task["steps"],
            status="COMPLETED",
            context=ctx,
        )
        if self._current_task_id == task_id:
            self._current_task_id = None
        self.kb.log_event("TASK_COMPLETED", f"Completed: {task['title']}", final_summary)
        return updated

    def get_unfinished_tasks(self) -> list[dict]:
        """Fetch all unfinished tasks across conversations."""
        return self.kb.get_active_tasks()


_global_task_context: Optional[TaskContextManager] = None


def get_task_context_manager() -> TaskContextManager:
    global _global_task_context
    if _global_task_context is None:
        _global_task_context = TaskContextManager()
    return _global_task_context
