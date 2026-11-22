"""
actions/self_improvement.py — Self-Improvement Engine Action Tool for MARK LVI.

Allows MARK to discover missing capabilities, develop new sandboxed skills,
evaluate them, request human approval, safely integrate, and rollback.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from core import confirm, outcome
from core.self_improvement.engine import get_self_improvement_engine

logger = logging.getLogger("MARK.Action.SelfImprovement")

TOOL = {
    "name": "self_improvement",
    "description": (
        "Manages MARK's Self-Improvement Engine. Use to: "
        "1. 'discover': inspect whether a requested capability is missing. "
        "2. 'develop': research, generate code, test in sandbox, and create a human approval proposal. "
        "3. 'list_pending': view skill proposals waiting for user approval. "
        "4. 'approve': approve and safely integrate a verified skill proposal. "
        "5. 'reject': reject a proposed skill. "
        "6. 'rollback': roll back or uninstall a skill. "
        "7. 'status': view installed skills, versions, and health status."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: discover | develop | list_pending | approve | reject | rollback | status"
            },
            "query": {
                "type": "STRING",
                "description": "The task or capability description to discover or develop."
            },
            "proposal_id": {
                "type": "STRING",
                "description": "The proposal ID to approve or reject."
            },
            "skill_name": {
                "type": "STRING",
                "description": "The name of the skill to rollback."
            },
            "reason": {
                "type": "STRING",
                "description": "Optional notes or rejection reason."
            }
        },
        "required": ["action"]
    }
}


def self_improvement(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None
) -> str:
    """Action entry point discovered by core/action_loader.py."""
    if not isinstance(parameters, dict):
        parameters = {}

    action = str(parameters.get("action", "status")).lower().strip()
    query = str(parameters.get("query", "")).strip()
    proposal_id = str(parameters.get("proposal_id", "")).strip()
    skill_name = str(parameters.get("skill_name", "")).strip()
    reason = str(parameters.get("reason", "")).strip()

    engine = get_self_improvement_engine()

    try:
        if action == "discover":
            if not query:
                return outcome.failed("self_improvement", "Missing 'query' parameter for discovery.")
            covered, msg, gap = engine.discover_capability(query)
            return outcome.done(
                "self_improvement",
                covered=covered,
                message=msg,
                gap=gap.to_dict() if gap else None
            )

        elif action == "develop":
            if not query:
                return outcome.failed("self_improvement", "Missing 'query' parameter to develop.")
            ok, msg, proposal = engine.develop_skill_candidate(query)
            if not ok:
                return outcome.failed("self_improvement", msg)
            return outcome.done(
                "self_improvement",
                message=msg,
                proposal_id=proposal.proposal_id if proposal else None,
                skill_name=proposal.skill_name if proposal else None,
                status="PENDING_APPROVAL",
                requires_approval=True
            )

        elif action == "list_pending":
            pending = engine.approval.get_pending_proposals()
            return outcome.done(
                "self_improvement",
                count=len(pending),
                proposals=[p.to_dict() for p in pending]
            )

        elif action == "approve":
            if not proposal_id:
                return outcome.failed("self_improvement", "Missing 'proposal_id' to approve.")
            ok, msg = engine.approve_and_integrate(proposal_id, changelog=reason or "Approved by user")
            if not ok:
                return outcome.failed("self_improvement", msg)
            return outcome.done("self_improvement", message=msg, verified=True)

        elif action == "reject":
            if not proposal_id:
                return outcome.failed("self_improvement", "Missing 'proposal_id' to reject.")
            ok, msg = engine.reject_proposal(proposal_id, reason=reason)
            return outcome.done("self_improvement", message=msg)

        elif action == "rollback":
            if not skill_name:
                return outcome.failed("self_improvement", "Missing 'skill_name' to rollback.")
            ok, msg = engine.rollback_skill(skill_name)
            if not ok:
                return outcome.failed("self_improvement", msg)
            return outcome.done("self_improvement", message=msg, rolled_back=True)

        elif action == "status":
            overview = engine.get_system_overview()
            return outcome.done("self_improvement", **overview)

        else:
            return outcome.failed(
                "self_improvement",
                f"Unknown action '{action}'. Valid actions: discover, develop, list_pending, approve, reject, rollback, status."
            )

    except Exception as e:
        logger.error("SelfImprovement tool failure: %s", e, exc_info=True)
        return outcome.failed("self_improvement", f"Execution failed: {e}")
