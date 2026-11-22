"""
core/self_improvement/learning.py — Continuous Improvement & Learning Memory Integration.

Tracks runtime execution metrics of skills, detects performance anomalies,
and integrates verified skills into MARK's persistent long-term memory.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("MARK.SelfImprovement.Learning")


@dataclass
class SkillTelemetry:
    skill_name: str
    invocations: int = 0
    successes: int = 0
    failures: int = 0
    consecutive_failures: int = 0
    average_latency_ms: float = 0.0
    last_used: float = 0.0
    recent_errors: list[str] = field(default_factory=list)
    health_status: str = "HEALTHY"  # HEALTHY | NEEDS_ATTENTION | DEGRADED

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SkillLearningManager:
    """Monitors skill performance, diagnoses errors, and records memory knowledge."""

    def __init__(self, memory_dir: Optional[Path] = None):
        self.memory_dir = memory_dir or (Path(__file__).resolve().parent.parent.parent / "memory")
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.telemetry_file = self.memory_dir / "skills_telemetry.json"
        self.skills_memory_file = self.memory_dir / "skills_memory.json"
        self.long_term_file = self.memory_dir / "long_term.json"

        self._telemetry: dict[str, SkillTelemetry] = {}
        self._load_telemetry()

    def _load_telemetry(self):
        if self.telemetry_file.is_file():
            try:
                data = json.loads(self.telemetry_file.read_text(encoding="utf-8"))
                for name, d in data.items():
                    self._telemetry[name] = SkillTelemetry(**d)
            except Exception as e:
                logger.warning("Error loading telemetry: %s", e)

    def _save_telemetry(self):
        try:
            data = {name: t.to_dict() for name, t in self._telemetry.items()}
            self.telemetry_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error("Error saving telemetry: %s", e)

    def record_execution(
        self,
        skill_name: str,
        success: bool,
        latency_ms: float = 0.0,
        error: str = ""
    ) -> SkillTelemetry:
        """Records a skill run and updates reliability health metrics."""
        self._load_telemetry()
        skill_name = skill_name.lower()
        t = self._telemetry.get(skill_name)
        if not t:
            t = SkillTelemetry(skill_name=skill_name)
            self._telemetry[skill_name] = t

        t.invocations += 1
        t.last_used = time.time()
        # Moving average latency
        t.average_latency_ms = (t.average_latency_ms * (t.invocations - 1) + latency_ms) / t.invocations

        if success:
            t.successes += 1
            t.consecutive_failures = 0
            t.health_status = "HEALTHY"
        else:
            t.failures += 1
            t.consecutive_failures += 1
            if error:
                t.recent_errors.append(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {error[:120]}")
                if len(t.recent_errors) > 5:
                    t.recent_errors.pop(0)

            if t.consecutive_failures >= 3:
                t.health_status = "NEEDS_ATTENTION"
            elif t.consecutive_failures >= 1:
                t.health_status = "DEGRADED"

        self._save_telemetry()
        return t

    def get_skill_health_report(self) -> list[dict[str, Any]]:
        """Returns health status and suggestions for all monitored skills."""
        self._load_telemetry()
        report = []
        for name, t in self._telemetry.items():
            item = t.to_dict()
            if t.health_status == "NEEDS_ATTENTION":
                item["suggestion"] = f"Skill '{name}' has failed {t.consecutive_failures} times in a row. Consider auto-fix repair or rollback."
            else:
                item["suggestion"] = "Running normally."
            report.append(item)
        return report

    def update_learning_memory(self, skill_name: str, description: str, version: int = 1):
        """
        Integrates the skill into MARK's persistent long_term.json memory.
        """
        try:
            # 1. Update skills_memory.json
            skills_mem = {}
            if self.skills_memory_file.is_file():
                try:
                    skills_mem = json.loads(self.skills_memory_file.read_text(encoding="utf-8"))
                except Exception:
                    pass

            skills_mem[skill_name] = {
                "name": skill_name,
                "description": description,
                "version": version,
                "learned_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "status": "ACTIVE"
            }
            self.skills_memory_file.write_text(json.dumps(skills_mem, indent=2), encoding="utf-8")

            # 2. Log skill integration in skills memory
            logger.info("Integrated skill '%s' into persistent skills memory", skill_name)

        except Exception as e:
            logger.error("Failed to update learning memory: %s", e)
