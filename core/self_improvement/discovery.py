"""
core/self_improvement/discovery.py — Capability Gap Identification & Skill Discovery.

Analyzes user requests and system events to detect missing capabilities
that MARK cannot currently perform.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("MARK.SelfImprovement.Discovery")


@dataclass
class CapabilityGap:
    """Represents a discovered capability that MARK currently lacks."""
    capability_id: str
    name: str
    description: str
    trigger_phrases: list[str] = field(default_factory=list)
    suggested_parameters: dict[str, Any] = field(default_factory=dict)
    category: str = "utility"
    detected_from_prompt: str = ""
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SkillDiscovery:
    """Discovers missing capabilities by analyzing queries and inspecting existing tools."""

    def __init__(self, project_root: Optional[Path] = None):
        self.project_root = project_root or Path(__file__).resolve().parent.parent.parent
        self._cached_available_tools: set[str] | None = None

    def get_existing_tools(self) -> set[str]:
        """Returns the set of all existing core tool names and installed plugins."""
        tools = set()

        # 1. Core action tools in actions/*.py
        actions_dir = self.project_root / "actions"
        if actions_dir.is_dir():
            for py_file in actions_dir.glob("*.py"):
                if not py_file.name.startswith("_") and not py_file.name.endswith(".bak"):
                    tools.add(py_file.stem)

        # 2. Plugins in plugins/*.py
        plugins_dir = self.project_root / "plugins"
        if plugins_dir.is_dir():
            for py_file in plugins_dir.glob("*.py"):
                if not py_file.name.startswith("_"):
                    tools.add(py_file.stem)

        # 3. Built-in skill handlers
        builtin_skills = {
            "time_date", "calculator", "math", "unit_conversion", "system_diagnostics",
            "media_player", "browser_control", "youtube_player", "firefox_control",
            "volume_control", "gatekeeper", "computer_settings", "screen_processor"
        }
        tools.update(builtin_skills)
        return tools

    def is_capability_covered(self, query: str) -> tuple[bool, Optional[str]]:
        """
        Checks if a given query or task description is already covered by existing tools.
        Returns: (is_covered: bool, matched_tool: Optional[str])
        """
        existing = self.get_existing_tools()
        low = query.lower()

        # Check for volume / media
        if any(w in low for w in ["volume", "sound", "awaaz", "mute", "unmute"]):
            return True, "volume_control"
        if any(w in low for w in ["play song", "gaana chalao", "youtube"]):
            return True, "youtube_player"
        if any(w in low for w in ["time", "date", "samay", "tarikh"]):
            return True, "time_date"
        if any(w in low for w in ["calculate", "math", "sqrt", "% of"]):
            return True, "calculator"
        if any(w in low for w in ["convert", "c to f", "km to miles"]):
            return True, "unit_conversion"

        # Direct name match
        for tool in existing:
            if tool.replace("_", " ") in low or tool in low:
                return True, tool

        return False, None

    def analyze_missing_capability(self, query: str, description: str = "") -> CapabilityGap:
        """
        Analyzes a task or query and generates a structured CapabilityGap definition.
        """
        text = description.strip() or query.strip()
        low = text.lower()

        # Derive a clean snake_case capability ID
        # Strip common action prompts
        clean_text = re.sub(
            r'^(?:create|develop|build|add|make|implement|support)\s+(?:a\s+)?(?:new\s+)?(?:skill|plugin|tool|capability)?\s+(?:for\s+|to\s+)?',
            '', low, flags=re.IGNORECASE
        ).strip()

        words = re.findall(r'[a-zA-Z0-9]+', clean_text)
        if words:
            cap_id = "_".join(words[:4])
        else:
            cap_id = f"custom_skill_{abs(hash(text)) % 10000}"

        title = cap_id.replace("_", " ").title()

        # Suggest basic parameters based on text keywords
        params: dict[str, Any] = {
            "type": "OBJECT",
            "properties": {
                "input_text": {
                    "type": "STRING",
                    "description": f"The primary input or data for {title}."
                }
            },
            "required": ["input_text"]
        }

        # If it's a converter
        if "convert" in clean_text:
            params["properties"]["from_unit"] = {"type": "STRING", "description": "Source unit or currency"}
            params["properties"]["to_unit"] = {"type": "STRING", "description": "Target unit or currency"}
            params["properties"]["amount"] = {"type": "NUMBER", "description": "Amount to convert"}

        return CapabilityGap(
            capability_id=cap_id,
            name=title,
            description=f"Skill to {clean_text}.",
            trigger_phrases=[query, f"use {cap_id}", f"run {title}"],
            suggested_parameters=params,
            category="utility",
            detected_from_prompt=query,
            confidence=0.95
        )
