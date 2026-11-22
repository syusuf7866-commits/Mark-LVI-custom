"""
core/self_improvement/approval.py — Human Approval Contract for Skill Integration.

Enforces mandatory human review before any new skill is integrated, enabled,
or granted permissions.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from core.self_improvement.evaluator import EvaluationReport
from core.self_improvement.researcher import TechnicalPlan

logger = logging.getLogger("MARK.SelfImprovement.Approval")


@dataclass
class SkillApprovalProposal:
    """A proposal awaiting explicit human approval."""
    proposal_id: str
    skill_name: str
    title: str
    description: str
    source_file: str
    target_file: str
    permissions_required: list[str]
    evaluation_summary: dict[str, Any]
    source_code_preview: str
    status: str = "PENDING_APPROVAL"  # PENDING_APPROVAL | APPROVED | REJECTED
    created_at: float = field(default_factory=time.time)
    reviewed_at: Optional[float] = None
    review_notes: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class HumanApprovalManager:
    """Manages the lifecycle of skill integration approval proposals."""

    def __init__(self, memory_dir: Optional[Path] = None):
        self.memory_dir = memory_dir or (Path(__file__).resolve().parent.parent.parent / "memory")
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.proposals_file = self.memory_dir / "pending_skill_proposals.json"
        self._proposals: dict[str, SkillApprovalProposal] = {}
        self._load()

    def _load(self):
        if self.proposals_file.is_file():
            try:
                data = json.loads(self.proposals_file.read_text(encoding="utf-8"))
                for pid, pdata in data.items():
                    self._proposals[pid] = SkillApprovalProposal(**pdata)
            except Exception as e:
                logger.warning("Error loading approval proposals: %s", e)

    def _save(self):
        try:
            serialized = {pid: p.to_dict() for pid, p in self._proposals.items()}
            self.proposals_file.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error("Error saving approval proposals: %s", e)

    def create_proposal(
        self,
        plan: TechnicalPlan,
        skill_file: Path,
        evaluation: EvaluationReport
    ) -> SkillApprovalProposal:
        """Creates a new proposal package for human review."""
        skill_name = plan.capability_id.lower()
        proposal_id = f"proposal_{skill_name}_{int(time.time())}"

        source_code = skill_file.read_text(encoding="utf-8")
        lines = source_code.splitlines()
        preview = "\n".join(lines[:40])
        if len(lines) > 40:
            preview += f"\n... [+{len(lines) - 40} more lines]"

        permissions = ["Least Privilege Execution (Sandbox/Process)"]
        if plan.security_guidelines:
            permissions.extend(plan.security_guidelines)

        proposal = SkillApprovalProposal(
            proposal_id=proposal_id,
            skill_name=skill_name,
            title=plan.title,
            description=plan.summary,
            source_file=str(skill_file),
            target_file=f"plugins/{skill_name}.py",
            permissions_required=permissions,
            evaluation_summary={
                "score": evaluation.score,
                "passed_tests": f"{evaluation.tests_passed}/{evaluation.tests_total}",
                "security_verified": evaluation.security_verified,
                "average_latency_ms": round(evaluation.average_duration_ms, 2)
            },
            source_code_preview=preview,
            status="PENDING_APPROVAL"
        )

        self._proposals[proposal_id] = proposal
        self._save()
        logger.info("Created skill proposal: %s for '%s'", proposal_id, skill_name)
        return proposal

    def get_pending_proposals(self) -> list[SkillApprovalProposal]:
        """Returns all proposals currently pending human approval."""
        self._load()
        return [p for p in self._proposals.values() if p.status == "PENDING_APPROVAL"]

    def get_proposal(self, proposal_id: str) -> Optional[SkillApprovalProposal]:
        self._load()
        return self._proposals.get(proposal_id)

    def approve(self, proposal_id: str, reviewer_notes: str = "") -> bool:
        """Explicitly approves a pending skill proposal."""
        self._load()
        prop = self._proposals.get(proposal_id)
        if not prop or prop.status != "PENDING_APPROVAL":
            return False

        prop.status = "APPROVED"
        prop.reviewed_at = time.time()
        prop.review_notes = reviewer_notes or "Approved by user"
        self._save()
        logger.info("Proposal '%s' APPROVED by user", proposal_id)
        return True

    def reject(self, proposal_id: str, reason: str = "") -> bool:
        """Explicitly rejects a pending skill proposal."""
        self._load()
        prop = self._proposals.get(proposal_id)
        if not prop or prop.status != "PENDING_APPROVAL":
            return False

        prop.status = "REJECTED"
        prop.reviewed_at = time.time()
        prop.review_notes = reason or "Rejected by user"
        self._save()
        logger.info("Proposal '%s' REJECTED: %s", proposal_id, reason)
        return True
