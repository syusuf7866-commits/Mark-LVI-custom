"""
core/self_improvement/engine.py — Unified Self-Improvement Engine for MARK.

Orchestrates the entire lifecycle:
1. Skill Discovery
2. Solution Research
3. Skill Code Generation
4. Isolated Sandboxed Testing & Security Audit
5. Automatic Evaluation & Error Detection
6. Human Approval Review Package
7. Controlled Plugin Integration & Versioned Rollback
8. Continuous Monitoring & Persistent Learning Integration
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from core.self_improvement.discovery import CapabilityGap, SkillDiscovery
from core.self_improvement.researcher import SolutionResearcher, TechnicalPlan
from core.self_improvement.sandbox import CodeSandbox
from core.self_improvement.generator import SkillGenerator
from core.self_improvement.evaluator import EvaluationReport, SkillEvaluator
from core.self_improvement.approval import HumanApprovalManager, SkillApprovalProposal
from core.self_improvement.registry import SkillRegistryManager
from core.self_improvement.learning import SkillLearningManager

logger = logging.getLogger("MARK.SelfImprovement.Engine")


class SelfImprovementEngine:
    """The central coordinator for MARK's self-improvement and learning subsystem."""

    def __init__(self, project_root: Optional[Path] = None):
        self.project_root = project_root or Path(__file__).resolve().parent.parent.parent

        self.discovery = SkillDiscovery(self.project_root)
        self.researcher = SolutionResearcher()
        self.sandbox = CodeSandbox()
        self.generator = SkillGenerator()
        self.evaluator = SkillEvaluator(self.sandbox)
        self.approval = HumanApprovalManager()
        self.registry = SkillRegistryManager(self.project_root)
        self.learning = SkillLearningManager()

    def discover_capability(self, query: str) -> tuple[bool, str, Optional[CapabilityGap]]:
        """
        Inspects whether a capability is already covered or missing.
        Returns: (is_covered: bool, message: str, gap: Optional[CapabilityGap])
        """
        covered, tool = self.discovery.is_capability_covered(query)
        if covered:
            return True, f"Capability already supported by '{tool}'.", None

        gap = self.discovery.analyze_missing_capability(query)
        return False, f"Missing capability identified: '{gap.name}' ({gap.capability_id}).", gap

    def develop_skill_candidate(self, query_or_gap: str | CapabilityGap) -> tuple[bool, str, Optional[SkillApprovalProposal]]:
        """
        Runs the research -> development -> sandbox testing -> evaluation loop.
        Produces an approval proposal awaiting explicit human verification.
        """
        if isinstance(query_or_gap, str):
            covered, _, gap = self.discover_capability(query_or_gap)
            if not gap:
                gap = self.discovery.analyze_missing_capability(query_or_gap)
        else:
            gap = query_or_gap

        # 1. Research Solution
        plan = self.researcher.research(gap)

        # 2. Generate Modular Skill Code
        skill_code, test_code = self.generator.generate_skill_code(plan)
        skill_file, test_file = self.generator.stage_skill(plan, skill_code, test_code)

        # 3. Isolated Sandbox Evaluation & Security Audit
        report = self.evaluator.evaluate_skill(skill_file, plan, test_file)

        if not report.passed:
            err_msg = report.error_summary or "; ".join(report.violations) or "Failed evaluation tests"
            logger.warning("Skill candidate '%s' failed evaluation: %s", gap.capability_id, err_msg)
            return False, f"Skill development failed evaluation: {err_msg}", None

        # 4. Generate Human Approval Proposal
        proposal = self.approval.create_proposal(plan, skill_file, report)
        msg = (
            f"Skill candidate '{proposal.title}' ({proposal.skill_name}) developed and verified successfully.\n"
            f"Proposal ID: {proposal.proposal_id}\n"
            f"Score: {report.score * 100:.0f}%, Security Verified: {report.security_verified}\n"
            f"Status: Awaiting human approval."
        )
        return True, msg, proposal

    def approve_and_integrate(self, proposal_id: str, changelog: str = "Initial integration") -> tuple[bool, str]:
        """
        Explicitly approves a pending proposal and safely integrates it into MARK's plugins.
        """
        proposal = self.approval.get_proposal(proposal_id)
        if not proposal:
            return False, f"Proposal '{proposal_id}' not found."

        # Approve proposal
        ok_app = self.approval.approve(proposal_id)
        if not ok_app:
            return False, f"Could not approve proposal '{proposal_id}'."

        approved_prop = self.approval.get_proposal(proposal_id)
        if not approved_prop:
            return False, f"Proposal '{proposal_id}' not found after approval."

        # Integrate through registry
        ok_int, int_msg = self.registry.integrate_approved_skill(approved_prop, changelog=changelog)
        if not ok_int:
            return False, f"Integration failed: {int_msg}"

        # Update persistent memory
        manifest = self.registry._manifests.get(proposal.skill_name)
        ver = manifest.current_version if manifest else 1
        self.learning.update_learning_memory(proposal.skill_name, proposal.description, version=ver)

        return True, f"Skill '{proposal.title}' approved and integrated successfully: {int_msg}"

    def reject_proposal(self, proposal_id: str, reason: str = "") -> tuple[bool, str]:
        """Rejects a pending proposal."""
        ok = self.approval.reject(proposal_id, reason=reason)
        if ok:
            return True, f"Proposal '{proposal_id}' has been rejected."
        return False, f"Proposal '{proposal_id}' not found or already reviewed."

    def rollback_skill(self, skill_name: str, target_version: Optional[int] = None) -> tuple[bool, str]:
        """Rolls back a skill to a previous version or uninstalls it."""
        ok, msg = self.registry.rollback_skill(skill_name, target_version=target_version)
        if ok:
            # Update telemetry and memory
            self.learning.record_execution(skill_name, False, error=f"Rolled back: {msg}")
        return ok, msg

    def get_system_overview(self) -> dict[str, Any]:
        """Returns complete overview of self-improvement state."""
        return {
            "installed_skills": self.registry.list_installed_skills(),
            "pending_proposals": [p.to_dict() for p in self.approval.get_pending_proposals()],
            "skills_health": self.learning.get_skill_health_report()
        }


# Global singleton instance
_ENGINE: Optional[SelfImprovementEngine] = None

def get_self_improvement_engine() -> SelfImprovementEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = SelfImprovementEngine()
    return _ENGINE
