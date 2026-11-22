"""
core/self_improvement/researcher.py — Solution Research for Missing Capabilities.

Researches appropriate algorithms, standard library APIs, and implementation
approaches, strictly prioritizing pre-installed and Python standard library tools.
"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from core.self_improvement.discovery import CapabilityGap

logger = logging.getLogger("MARK.SelfImprovement.Researcher")

# Standard library modules safe for sandboxed skills
APPROVED_STDLIB_MODULES = {
    "math", "datetime", "time", "re", "json", "hashlib", "base64",
    "string", "random", "collections", "itertools", "functools",
    "urllib.parse", "csv", "pathlib", "typing", "dataclasses", "uuid", "decimal"
}


@dataclass
class TechnicalPlan:
    """The technical implementation blueprint for a skill."""
    capability_id: str
    title: str
    summary: str
    suggested_modules: list[str] = field(default_factory=list)
    algorithm_outline: str = ""
    parameters_schema: dict[str, Any] = field(default_factory=dict)
    sample_inputs: list[dict[str, Any]] = field(default_factory=list)
    security_guidelines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SolutionResearcher:
    """Researches technical approaches using Gemini or safe offline heuristics."""

    def __init__(self):
        pass

    def research(self, gap: CapabilityGap) -> TechnicalPlan:
        """
        Formulates a concrete technical design for the capability gap.
        Uses Gemini when available, or safe heuristic synthesis.
        """
        logger.info("Researching solution for capability: %s", gap.capability_id)

        # Attempt to use Gemini for architectural research
        try:
            from core import gemini
            prompt = (
                f"You are MARK's Self-Improvement Architecture Researcher.\n"
                f"Design a clean, secure, self-contained Python skill for:\n"
                f"Capability ID: {gap.capability_id}\n"
                f"Name: {gap.name}\n"
                f"Description: {gap.description}\n\n"
                f"STRICT RULES:\n"
                f"1. Use ONLY Python standard library modules (e.g. math, datetime, re, json, hashlib, base64, urllib.parse, etc.).\n"
                f"2. DO NOT require external pip packages.\n"
                f"3. Must run completely without root or sudo permissions.\n"
                f"4. Prohibit os.system, subprocess with shell=True, ctypes, or access to sensitive credentials.\n\n"
                f"Return JSON strictly with format:\n"
                f"{{\n"
                f'  "summary": "Short 1-sentence explanation of logic",\n'
                f'  "suggested_modules": ["math", "json"],\n'
                f'  "algorithm_outline": "Step 1: ... Step 2: ...",\n'
                f'  "sample_inputs": [{{"input_text": "sample"}}],\n'
                f'  "security_guidelines": ["No filesystem write outside workspace"]\n'
                f"}}"
            )
            resp = gemini.text(prompt, tier=gemini.FAST, timeout_ms=15000)
            if resp:
                # Strip markdown code blocks
                clean_json = resp.strip()
                if "```json" in clean_json:
                    clean_json = clean_json.split("```json")[1].split("```")[0].strip()
                elif "```" in clean_json:
                    clean_json = clean_json.split("```")[1].split("```")[0].strip()
                data = json.loads(clean_json)
                import importlib.util
                raw_modules = data.get("suggested_modules", ["json", "re"])
                safe_modules = [m for m in raw_modules if importlib.util.find_spec(m) is not None]
                if not safe_modules:
                    safe_modules = ["json", "re", "math"]

                return TechnicalPlan(
                    capability_id=gap.capability_id,
                    title=gap.name,
                    summary=data.get("summary", gap.description),
                    suggested_modules=safe_modules,
                    algorithm_outline=data.get("algorithm_outline", "Implement logic using standard library."),
                    parameters_schema=gap.suggested_parameters,
                    sample_inputs=data.get("sample_inputs", [{"input_text": "test"}]),
                    security_guidelines=data.get("security_guidelines", ["Read-only inputs", "No privilege escalation"])
                )
        except Exception as e:
            logger.warning("Gemini research unavailable (%s), using deterministic synthesis", e)

        # Deterministic safe fallback
        suggested = ["json", "re", "math", "datetime"]
        return TechnicalPlan(
            capability_id=gap.capability_id,
            title=gap.name,
            summary=f"Implements {gap.name} using Python standard library algorithms.",
            suggested_modules=suggested,
            algorithm_outline=f"Parses inputs, computes {gap.name} result deterministically, and formats spoken string.",
            parameters_schema=gap.suggested_parameters,
            sample_inputs=[{"input_text": "sample_data"}],
            security_guidelines=["Least privilege execution", "Safe standard library only", "No file deletion or system calls"]
        )
