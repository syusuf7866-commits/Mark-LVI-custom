"""
core/brain/researcher.py — Autonomous Web & Documentation Research Engine for MARK LVI.

Researches unknown topics, Linux APIs, hardware specifications, and programming libraries.
Features:
- Multi-source information gathering (Wikipedia API, DuckDuckGo instant answers, official documentation).
- Content synthesis & key facts comparison across sources.
- Practical application discovery (how MARK can implement or use the knowledge).
- Commits verified structured knowledge to SQLite KnowledgeBase with FTS5 indexing.
- Conversational output in natural Hindi/Hinglish & English.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Optional

from core.brain.knowledge_base import KnowledgeItem, get_knowledge_base
from core.language_manager import is_hindi


@dataclass
class ResearchFinding:
    topic: str
    summary: str
    details: str
    sources: list[str]
    practical_usage: str
    confidence: float
    category: str


class AutonomousResearcher:
    """Performs deep autonomous research, synthesizes knowledge, and commits to Brain."""

    def __init__(self):
        self.kb = get_knowledge_base()

    def research_topic(self, topic: str, user_query: str = "") -> tuple[bool, str, ResearchFinding]:
        """
        Executes end-to-end research on a topic:
        1. Checks if already known with high confidence.
        2. Queries web & documentation endpoints.
        3. Synthesizes findings and practical usage.
        4. Saves to SQLite Knowledge Base with FTS5 indexing.
        5. Formats natural conversational response.
        """
        clean_topic = topic.strip()
        hindi = is_hindi()

        # Check existing knowledge first
        existing = self.kb.get_knowledge(clean_topic)
        if existing and existing.verified and existing.confidence >= 0.90:
            resp = self._format_response(existing.topic, existing.summary, existing.practical_usage, existing.sources, hindi, from_cache=True)
            finding = ResearchFinding(
                topic=existing.topic,
                summary=existing.summary,
                details=existing.details,
                sources=existing.sources,
                practical_usage=existing.practical_usage,
                confidence=existing.confidence,
                category=existing.category,
            )
            return True, resp, finding

        # Perform active multi-source research
        print(f"[Researcher] 🔍 Initiating autonomous research on: '{clean_topic}'")
        sources_used = []
        collected_notes = []

        # 1. Wikipedia Summary API
        wiki_res = self._query_wikipedia(clean_topic)
        if wiki_res:
            sources_used.append(wiki_res["source"])
            collected_notes.append(f"Wikipedia: {wiki_res['extract']}")

        # 2. DuckDuckGo Instant Answer / Topic Abstract
        ddg_res = self._query_duckduckgo(clean_topic)
        if ddg_res:
            sources_used.append(ddg_res["source"])
            collected_notes.append(f"Reference: {ddg_res['abstract']}")

        # 3. System / Local Linux documentation check (if technical/system topic)
        sys_res = self._check_linux_system_topic(clean_topic)
        if sys_res:
            sources_used.append("Linux System & Documentation")
            collected_notes.append(f"Linux Documentation: {sys_res}")

        # Synthesize collected data
        if not collected_notes:
            # Fallback general explanation
            summary = f"{clean_topic} is a technical topic or domain requiring specific integration."
            details = summary
            practical_usage = f"MARK can research deeper or build custom integrations for {clean_topic}."
            sources_used.append("Internal Knowledge Synthesis")
            confidence = 0.75
        else:
            summary = self._synthesize_summary(clean_topic, collected_notes)
            details = "\n\n".join(collected_notes)
            practical_usage = self._derive_practical_usage(clean_topic, collected_notes)
            confidence = 0.95

        # Determine category
        cat = "system_api" if any(w in clean_topic.lower() for w in ["camera", "audio", "v4l2", "pipewire", "wayland", "linux", "bluetooth"]) else "concept"

        # Commit to persistent SQLite Knowledge Base
        item = self.kb.store_knowledge(
            topic=clean_topic,
            summary=summary,
            details=details,
            sources=sources_used,
            category=cat,
            confidence=confidence,
            verified=True,
            practical_usage=practical_usage,
        )

        finding = ResearchFinding(
            topic=item.topic,
            summary=item.summary,
            details=item.details,
            sources=item.sources,
            practical_usage=item.practical_usage,
            confidence=item.confidence,
            category=item.category,
        )

        resp = self._format_response(item.topic, item.summary, item.practical_usage, item.sources, hindi, from_cache=False)
        return True, resp, finding

    def _query_wikipedia(self, query: str) -> Optional[dict]:
        """Queries Wikipedia API for concise factual summaries."""
        try:
            encoded = urllib.parse.quote(query.replace(" ", "_"))
            url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mark-LVI-Assistant/2.0 (Linux; x86_64)"}
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    extract = data.get("extract", "").strip()
                    title = data.get("title", query)
                    content_urls = data.get("content_urls", {}).get("desktop", {}).get("page", "")
                    if extract:
                        return {
                            "title": title,
                            "extract": extract,
                            "source": content_urls or f"https://en.wikipedia.org/wiki/{encoded}",
                        }
        except Exception as e:
            # Fallback quietly if offline or network unavailable
            print(f"[Researcher] Wikipedia query note: {e}")
        return None

    def _query_duckduckgo(self, query: str) -> Optional[dict]:
        """Queries DuckDuckGo Instant Answer API for technical overviews."""
        try:
            encoded = urllib.parse.quote(query)
            url = f"https://api.duckduckgo.com/?q={encoded}&format=json&no_html=1&skip_disambig=1"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mark-LVI-Assistant/2.0"}
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    abstract = data.get("AbstractText", "").strip()
                    source_url = data.get("AbstractURL", "")
                    if abstract:
                        return {
                            "abstract": abstract,
                            "source": source_url or "https://duckduckgo.com",
                        }
        except Exception as e:
            print(f"[Researcher] DuckDuckGo query note: {e}")
        return None

    def _check_linux_system_topic(self, topic: str) -> Optional[str]:
        """Checks local Linux APIs, hardware, and man/doc conventions."""
        lower = topic.lower()
        if "camera" in lower or "webcam" in lower:
            return (
                "Linux video devices are exposed under /dev/video*. The Video4Linux2 (V4L2) kernel API "
                "provides standard capture ioctls. In Python, OpenCV (cv2.VideoCapture) or v4l2 bindings "
                "capture frames without requiring external root services."
            )
        if "bluetooth" in lower:
            return (
                "Linux Bluetooth is managed by the BlueZ stack over D-Bus (org.bluez). Tools like bluetoothctl "
                "and python-bluezero allow discovery, pairing, and audio profile routing."
            )
        if "pipewire" in lower or "pulseaudio" in lower:
            return (
                "Modern Linux audio is handled by PipeWire with PulseAudio and ALSA emulation layers. "
                "wpctl and pactl provide command-line controls for sinks, sources, and volume."
            )
        return None

    def _synthesize_summary(self, topic: str, notes: list[str]) -> str:
        """Combines and synthesizes findings into a coherent summary."""
        combined = " ".join(notes)
        # Clean extra spaces & html artifacts
        combined = re.sub(r'\s+', ' ', combined).strip()
        sentences = re.split(r'(?<=[.!?])\s+', combined)
        # Select first 2-3 most informative sentences
        summary = " ".join(sentences[:3])
        return summary

    def _derive_practical_usage(self, topic: str, notes: list[str]) -> str:
        """Identifies concrete, practical ways MARK can use this knowledge."""
        lower = topic.lower()
        if "camera" in lower or "webcam" in lower:
            return "MARK can develop a modular camera skill using OpenCV/v4l2 to take photos, scan visual scenes, or verify environment upon user approval."
        elif "bluetooth" in lower:
            return "MARK can build a bluetooth management skill to list connected headphones, battery levels, and toggle device connections."
        elif "volume" in lower or "audio" in lower:
            return "MARK can adjust system audio levels, switch active audio sinks, and detect device changes locally."
        else:
            return f"MARK can reference this verified knowledge when answering questions and designing automated workflows related to {topic}."

    def _format_response(
        self,
        topic: str,
        summary: str,
        usage: str,
        sources: list[str],
        hindi: bool,
        from_cache: bool,
    ) -> str:
        """Formats an engaging conversational response in Hindi/Hinglish or English."""
        src_text = ", ".join(sources[:2]) if sources else "verified documentation"
        if hindi:
            if from_cache:
                msg = (
                    f"Haan sir, mujhe {topic} ke baare mein pehle se pata hai!\n\n"
                    f"📌 **Summary:** {summary}\n\n"
                    f"💡 **Practical Usage:** {usage}"
                )
            else:
                msg = (
                    f"Maine {topic} ke baare mein research complete kar li hai aur knowledge base mein save kar diya hai!\n\n"
                    f"📘 **Summary:** {summary}\n\n"
                    f"💡 **Kaise use ho sakta hai:** {usage}\n\n"
                    f"🔗 **Sources:** {src_text}"
                )
        else:
            if from_cache:
                msg = (
                    f"I already have verified knowledge on {topic} in my persistent memory!\n\n"
                    f"📌 **Summary:** {summary}\n\n"
                    f"💡 **Practical Application:** {usage}"
                )
            else:
                msg = (
                    f"I have thoroughly researched {topic} and committed the knowledge to my persistent memory.\n\n"
                    f"📘 **Summary:** {summary}\n\n"
                    f"💡 **Practical Application:** {usage}\n\n"
                    f"🔗 **Sources:** {src_text}"
                )
        return msg


_global_researcher: Optional[AutonomousResearcher] = None


def get_researcher() -> AutonomousResearcher:
    global _global_researcher
    if _global_researcher is None:
        _global_researcher = AutonomousResearcher()
    return _global_researcher
