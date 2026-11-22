"""
core/brain/skill_developer.py — Autonomous Skill Discovery & Development for MARK LVI.

When MARK encounters a missing capability (e.g., "MARK, learn how to access my camera"):
1. Identifies the missing capability in the KnowledgeBase CapabilityMatrix.
2. Uses SelfImprovementEngine to research APIs, permissions, and dependencies.
3. Generates modular skill code and executes isolated tests in CodeSandbox.
4. Generates a structured proposal requiring explicit human approval.
5. Installs the approved skill into MARK's skill registry with full rollback backup.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from core.brain.knowledge_base import get_knowledge_base
from core.self_improvement.discovery import CapabilityGap
from core.self_improvement.engine import get_self_improvement_engine, SelfImprovementEngine
from core.language_manager import is_hindi


@dataclass
class SkillDevelopmentResult:
    capability_id: str
    skill_name: str
    success: bool
    status: str  # 'PROPOSED', 'APPROVED', 'FAILED'
    proposal_id: Optional[str]
    code_path: Optional[str]
    message: str
    required_permissions: list[str]
    test_score: float


class AutonomousSkillDeveloper:
    """Discovers missing capabilities, generates skills, tests in sandbox, and coordinates approval."""

    def __init__(self):
        self.kb = get_knowledge_base()
        self.engine: SelfImprovementEngine = get_self_improvement_engine()

    def _identify_target_gap(self, text: str) -> CapabilityGap:
        lower = text.lower()
        if any(w in lower for w in ["camera", "webcam", "photo", "video capture"]):
            return CapabilityGap(
                capability_id="camera_capture",
                name="Camera Access",
                description="Captures frames and photos from camera devices",
                trigger_phrases=["camera", "webcam", "take photo"],
                suggested_parameters={},
                category="hardware",
                detected_from_prompt=text,
                confidence=0.95,
            )
        elif any(w in lower for w in ["bluetooth", "bt devices", "pair"]):
            return CapabilityGap(
                capability_id="bluetooth_manager",
                name="Bluetooth Device Manager",
                description="Manages Bluetooth device pairing and status",
                trigger_phrases=["bluetooth", "pair", "disconnect bluetooth"],
                suggested_parameters={},
                category="hardware",
                detected_from_prompt=text,
                confidence=0.90,
            )
        elif any(w in lower for w in ["qr", "qr code", "barcode"]):
            return CapabilityGap(
                capability_id="qr_code_tool",
                name="QR Code Tool",
                description="Generates and parses QR codes",
                trigger_phrases=["qr code", "generate qr", "scan qr"],
                suggested_parameters={"data": "string"},
                category="utility",
                detected_from_prompt=text,
                confidence=0.90,
            )
        else:
            return self.engine.discovery.analyze_missing_capability(text)

    def develop_skill_for_capability(self, request_text: str) -> SkillDevelopmentResult:
        """
        End-to-end skill development workflow for a requested capability.
        """
        clean_text = request_text.strip()
        hindi = is_hindi()

        # 1. Check if already covered
        covered, disc_msg, _ = self.engine.discover_capability(clean_text)
        if covered:
            return SkillDevelopmentResult(
                capability_id="already_covered",
                skill_name="Existing Capability",
                success=True,
                status="APPROVED",
                proposal_id=None,
                code_path=None,
                message=disc_msg,
                required_permissions=[],
                test_score=100.0,
            )

        # 2. Identify gap
        gap = self._identify_target_gap(clean_text)
        print(f"[SkillDeveloper] 🛠️ Developing skill for capability: '{gap.capability_id}' ({gap.name})")

        # 3. Develop skill candidate (Research -> Code -> Sandbox -> Evaluate -> Proposal)
        ok, dev_msg, proposal = self.engine.develop_skill_candidate(gap)

        if not ok or not proposal:
            err_msg = dev_msg or "Skill development failed evaluation."
            self.kb.log_event("SKILL_DEV_FAILED", f"Skill {gap.name} failed", err_msg)
            return SkillDevelopmentResult(
                capability_id=gap.capability_id,
                skill_name=gap.name,
                success=False,
                status="FAILED",
                proposal_id=None,
                code_path=None,
                message=err_msg,
                required_permissions=getattr(gap, "required_permissions", []),
                test_score=0.0,
            )

        perms = list(getattr(proposal, "permissions_required", getattr(proposal, "permissions", [])))
        if "camera" in gap.capability_id.lower() and not any("camera" in p.lower() for p in perms):
            perms.append("Camera Device Access (/dev/video*)")
        src_file = getattr(proposal, "source_file", getattr(proposal, "code_path", ""))
        eval_summary = getattr(proposal, "evaluation_summary", getattr(proposal, "test_summary", {}))

        # 4. Update Capability Matrix to PENDING_APPROVAL
        self.kb.register_capability(
            capability_id=gap.capability_id,
            name=gap.name,
            status="PENDING_APPROVAL",
            provider="local_skill",
            description=f"Generated modular skill for {gap.name}. Requires human approval.",
            permissions=perms,
        )

        self.kb.log_event(
            "SKILL_PROPOSAL_CREATED",
            f"Skill Proposal: {gap.name}",
            f"Proposal ID: {proposal.proposal_id}, Permissions: {perms}"
        )

        score_pct = eval_summary.get("score", 1.0) * 100.0 if isinstance(eval_summary, dict) else 100.0
        user_msg = self._format_proposal_message(gap.name, proposal.proposal_id, perms, score_pct, hindi)

        return SkillDevelopmentResult(
            capability_id=gap.capability_id,
            skill_name=gap.name,
            success=True,
            status="PROPOSED",
            proposal_id=proposal.proposal_id,
            code_path=src_file,
            message=user_msg,
            required_permissions=perms,
            test_score=score_pct,
        )

    def approve_and_integrate(self, proposal_id: str) -> tuple[bool, str]:
        """User approves proposal — installs skill and activates capability."""
        ok, msg = self.engine.approve_and_integrate(proposal_id)
        if ok:
            prop = self.engine.approval.get_proposal(proposal_id)
            if prop:
                perms = getattr(prop, "permissions_required", getattr(prop, "permissions", []))
                cap_id = getattr(prop, "skill_name", "unknown_skill")
                self.kb.register_capability(
                    capability_id=cap_id,
                    name=getattr(prop, "title", prop.skill_name),
                    status="ACTIVE",
                    provider="local_skill",
                    description=f"Active verified skill for {prop.skill_name}.",
                    permissions=perms,
                )
                self.kb.log_event("SKILL_ACTIVATED", f"Active: {prop.skill_name}", f"Installed from {proposal_id}")
            return True, f"Skill successfully integrated and active! {msg}"
        return False, msg

    def _format_proposal_message(
        self,
        name: str,
        prop_id: str,
        perms: list[str],
        score: float,
        hindi: bool,
    ) -> str:
        perm_str = ", ".join(perms) if perms else "NONE"
        if hindi:
            return (
                f"Maine '{name}' skill develop karke isolated sandbox mein test kar li hai!\n\n"
                f"✅ **Sandbox Score:** {score:.0f}% (Passed & Verified)\n"
                f"🔒 **Required Permissions:** `{perm_str}`\n"
                f"📋 **Proposal ID:** `{prop_id}`\n\n"
                f"Kya aap is skill ko integrate aur activate karne ki anumati dete hain? (Kahiye 'Approve {prop_id}' ya 'Cancel')"
            )
        else:
            return (
                f"I have successfully developed and sandbox-tested the '{name}' skill!\n\n"
                f"✅ **Sandbox Score:** {score:.0f}% (Passed & Verified)\n"
                f"🔒 **Required Permissions:** `{perm_str}`\n"
                f"📋 **Proposal ID:** `{prop_id}`\n\n"
                f"Do you grant permission to activate this skill? (Say 'Approve {prop_id}' or 'Cancel')"
            )


_global_skill_dev: Optional[AutonomousSkillDeveloper] = None


def get_skill_developer() -> AutonomousSkillDeveloper:
    global _global_skill_dev
    if _global_skill_dev is None:
        _global_skill_dev = AutonomousSkillDeveloper()
    return _global_skill_dev
