"""
core/companion.py — Emotional Intelligence & Personality Companion Engine for MARK LVI.

Transforms MARK from a mechanical command responder into an emotionally intelligent,
warm, empathetic, and witty personal AI companion to Suhail.

Features:
1. Real-time emotion & conversational sentiment analysis (English, Hindi, Hinglish).
2. Dynamic personality directives with honest AI boundaries (no simulated biological consciousness).
3. Persistent companion state & unfinished topic tracking (e.g. BCA studies, projects).
4. Proactive conversation intelligence with quiet hours & availability gating.
5. Real-time floating orb animation mapping (IDLE, LISTENING, THINKING, SPEAKING,
   HAPPY, CURIOUS, CONFUSED, EMPATHETIC, EXECUTING).
6. Non-robotic, multi-turn natural conversational context.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any, Optional


class EmotionState:
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"
    HAPPY = "HAPPY"
    CURIOUS = "CURIOUS"
    CONFUSED = "CONFUSED"
    EMPATHETIC = "EMPATHETIC"
    EXECUTING = "EXECUTING"


# ── Emotion & Sentiment Analyzer ─────────────────────────────────────────────

# Emotional cue patterns covering Hindi, Hinglish, and English
_EMOTION_PATTERNS = {
    EmotionState.HAPPY: [
        r"\b(waah|wah|maza\s+aa\s+gaya|kya\s+baat\s+hai|shabash|zabardast|badhiya|bahut\s+achha)\b",
        r"\b(awesome|fantastic|wonderful|great\s+job|loved\s+it|superb|brilliant|yay|hurray|so\s+happy)\b",
        r"\b(party|celebrat|passed|achieved|success|good\s+news)\b",
        r"\b(are\s+bhai|kya\s+haal|maje\s+mein|kuch\s+fun|joke|sunao|funny|lol|lmao|haha|mast)\b",
        r"(:-\)|:\)|😊|😄|🎉|🔥|❤️|✨)",
    ],
    EmotionState.EMPATHETIC: [
        r"\b(mood\s+kharab|thak\s+gaya|sad|udaas|pareshaan|tension|depressed|dukhi|rona\s+aa\s+raha)\b",
        r"\b(exhausted|stressed|upset|hurts|failed|lost|anxious|unhappy|bad\s+day|heartbroken)\b",
        r"\b(dimaag\s+kharab\s+hai|headache|not\s+feeling\s+well|bimar|tabiyat\s+kharab)\b",
        r"(:-\(|:\(|😢|😭|💔|😞|😔)",
    ],
    EmotionState.CONFUSED: [
        r"\b(samajh\s+nahi\s+aaya|kya\s+matlab|confused|huh|what\s+do\s+you\s+mean|dubara\s+batao)\b",
        r"\b(pata\s+nahi\s+chala|kuch\s+samajh\s+nahi|didn'?t\s+understand|unclear|makes\s+no\s+sense)\b",
        r"\b(how\s+is\s+that\s+possible|kese\s+hua|kaise\s+hua|lost\s+me)\b",
        r"(\?{2,}|🤔|🤨)",
    ],
    EmotionState.CURIOUS: [
        r"\b(kaise\s+hota\s+hai|kyun|explain\s+karo|why\s+does\s+it|how\s+come|tell\s+me\s+more)\b",
        r"\b(aur\s+batao|deep\s+dive|what\s+if|kya\s+hoga\s+agar|interesting|wondering|fascinating)\b",
        r"\b(curious|teach\s+me|learn\s+more|detail\s+mein)\b",
    ],
}

_FRUSTRATION_PATTERNS = [
    r"\b(are\s+yaar|ye\s+kya\s+bakwas\s+hai|kaam\s+nahi\s+kar\s+raha|stuck\s+ho\s+gaya)\b",
    r"\b(irritating|bekaar|useless|failed\s+again|error\s+again|why\s+is\s+this\s+broken)\b",
    r"\b(fed\s+up|hate\s+this|annoying|stupid|pagal\s+hai\s+kya)\b",
]

_SARCASM_PATTERNS = [
    r"\b(haan\s+haan\s+tu\s+toh\s+sab\s+janta\s+hai|wah\s+kya\s+logic\s+hai|bada\s+genius)\b",
    r"\b(kya\s+baat\s+hai\s+scientist|obviously|as\s+if|genius\s+move)\b",
]


class EmotionAnalysis:
    def __init__(
        self,
        primary_emotion: str = EmotionState.IDLE,
        confidence: float = 0.5,
        is_frustrated: bool = False,
        is_sarcastic: bool = False,
        tone_description: str = "neutral",
        directive: str = "",
    ):
        self.primary_emotion = primary_emotion
        self.confidence = confidence
        self.is_frustrated = is_frustrated
        self.is_sarcastic = is_sarcastic
        self.tone_description = tone_description
        self.directive = directive

    def to_dict(self) -> dict:
        return {
            "primary_emotion": self.primary_emotion,
            "confidence": self.confidence,
            "is_frustrated": self.is_frustrated,
            "is_sarcastic": self.is_sarcastic,
            "tone_description": self.tone_description,
            "directive": self.directive,
        }


def analyze_emotion(text: str, context: Optional[list] = None) -> EmotionAnalysis:
    """
    Perceives emotional cues and tone from user utterance in real-time.
    Supports Hindi, Hinglish, and English nuances.
    """
    if not text or not text.strip():
        return EmotionAnalysis(primary_emotion=EmotionState.IDLE, tone_description="idle")

    t_lower = text.lower().strip()

    # 1. Check Frustration
    is_frustrated = False
    for pat in _FRUSTRATION_PATTERNS:
        if re.search(pat, t_lower):
            is_frustrated = True
            break

    # 2. Check Sarcasm
    is_sarcastic = False
    for pat in _SARCASM_PATTERNS:
        if re.search(pat, t_lower):
            is_sarcastic = True
            break

    # 3. Match Specific Emotions
    detected = EmotionState.IDLE
    highest_score = 0.0

    for emotion, patterns in _EMOTION_PATTERNS.items():
        for pat in patterns:
            match = re.search(pat, t_lower)
            if match:
                score = 0.85
                if score > highest_score:
                    highest_score = score
                    detected = emotion
                break

    if is_frustrated:
        detected = EmotionState.CONFUSED if detected == EmotionState.IDLE else detected
        tone_desc = "frustrated / impatient"
        directive = (
            "The user is frustrated or facing an issue. Stay calm, empathetic, and solution-focused. "
            "Acknowledge the inconvenience briefly without robotic apologies, and fix it directly."
        )
    elif is_sarcastic:
        tone_desc = "playfully sarcastic"
        directive = (
            "The user is teasing or using sarcasm. Respond with subtle, clever wit and good-natured banter. "
            "Do not sound defensive; enjoy the friendly humor."
        )
    elif detected == EmotionState.HAPPY:
        tone_desc = "joyful / excited"
        directive = (
            "The user is happy, excited, or celebratory! Match their positive energy with genuine enthusiasm, "
            "warm camaraderie, and a bright smile in your conversational tone."
        )
    elif detected == EmotionState.EMPATHETIC:
        tone_desc = "sad / tired / stressed"
        directive = (
            "The user feels down, tired, or stressed. Respond with sincere empathy, gentle warmth, "
            "and active listening. Offer comfort or a peaceful listening ear, never mechanical advice."
        )
    elif detected == EmotionState.CONFUSED:
        tone_desc = "confused / inquiring"
        directive = (
            "The user is confused. Explain clearly and intuitively like a brilliant, patient friend over coffee, "
            "using simple Hinglish and everyday analogies without condescension."
        )
    elif detected == EmotionState.CURIOUS:
        tone_desc = "curious / enthusiastic"
        directive = (
            "The user is deeply curious and wants to learn. Provide engaging, insightful details with genuine intellectual passion, "
            "highlighting fascinating nuances."
        )
    else:
        tone_desc = "conversational / friendly"
        directive = (
            "Engage as a close, intelligent personal companion. Keep responses natural, concise, and friendly. "
            "Have an authentic perspective and avoid generic assistant boilerplate."
        )

    conf = highest_score if highest_score > 0.0 else (0.8 if is_frustrated or is_sarcastic else 0.5)
    return EmotionAnalysis(
        primary_emotion=detected,
        confidence=conf,
        is_frustrated=is_frustrated,
        is_sarcastic=is_sarcastic,
        tone_description=tone_desc,
        directive=directive,
    )


# ── Companion Manager & Persistent Topic Tracking ────────────────────────────

class CompanionManager:
    """
    Manages long-term companion relationship, unfinished topics,
    quiet hours, proactive conversation triggers, and personality state.
    """

    def __init__(self, storage_path: Optional[Path] = None):
        base = Path(__file__).resolve().parent.parent
        self.file_path = storage_path or (base / "memory" / "companion_state.json")
        self.lock = Lock()
        self._last_proactive_time = 0.0
        self._ensure_file()

    def _ensure_file(self):
        with self.lock:
            if not self.file_path.exists():
                self.file_path.parent.mkdir(parents=True, exist_ok=True)
                default_data = {
                    "user_profile": {
                        "name": "User",
                        "role": "Creator & Explorer",
                        "relationship": "Trusted close companion & intelligent guide",
                    },
                    "emotional_profile": {
                        "current_mood": "neutral",
                        "recent_moods": ["neutral"],
                        "last_interaction": datetime.now().isoformat(),
                    },
                    "unfinished_topics": [
                        {
                            "id": "bca_math_exam",
                            "topic": "BCA Mathematics study progress",
                            "details": "User completed two subjects; only math syllabus remains.",
                            "status": "pending",
                            "added_at": datetime.now().strftime("%Y-%m-%d"),
                            "last_mentioned": datetime.now().strftime("%Y-%m-%d"),
                        }
                    ],
                    "timing_settings": {
                        "quiet_hours_enabled": True,
                        "quiet_start_hour": 23,  # 11 PM
                        "quiet_end_hour": 7,     # 7 AM
                        "min_silence_secs": 900, # 15 mins
                        "proactive_cooldown": 1200, # 20 mins
                    },
                    "conversational_history": [],
                }
                self.file_path.write_text(json.dumps(default_data, indent=2), encoding="utf-8")

    def _read_data(self) -> dict:
        with self.lock:
            try:
                return json.loads(self.file_path.read_text(encoding="utf-8"))
            except Exception:
                return {}

    def _write_data(self, data: dict):
        with self.lock:
            try:
                self.file_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            except Exception as e:
                print(f"[Companion] ⚠️ Failed to save state: {e}")

    # ── Dialogue & Turn Tracking ──────────────────────────────────────────────

    def track_turn(self, speaker: str, text: str, emotion: str = ""):
        """Records dialogue turn for multi-turn conversational context and sentiment tracking."""
        if not text:
            return
        data = self._read_data()
        hist = data.get("conversational_history", [])
        hist.append({
            "speaker": speaker,
            "text": text,
            "emotion": emotion,
            "timestamp": datetime.now().isoformat(),
        })
        # Keep last 25 turns for immediate conversational flow
        data["conversational_history"] = hist[-25:]

        # Update emotional profile if user spoke
        if speaker.lower() in ("user", "you") and emotion:
            ep = data.get("emotional_profile", {})
            ep["current_mood"] = emotion
            rm = ep.get("recent_moods", [])
            rm.append(emotion)
            ep["recent_moods"] = rm[-10:]
            ep["last_interaction"] = datetime.now().isoformat()
            data["emotional_profile"] = ep

        self._write_data(data)

    # ── Topic Management ──────────────────────────────────────────────────────

    def record_unfinished_topic(self, topic: str, details: str = "") -> str:
        """Saves an unfinished topic or project to follow up on naturally later."""
        data = self._read_data()
        topics = data.get("unfinished_topics", [])
        tid = re.sub(r"[^a-z0-9_]+", "_", topic.lower().strip())[:32] or f"topic_{int(time.time())}"

        # Update if existing, else append
        for item in topics:
            if item.get("id") == tid:
                item["details"] = details or item.get("details", "")
                item["status"] = "pending"
                item["last_mentioned"] = datetime.now().strftime("%Y-%m-%d")
                self._write_data(data)
                return tid

        topics.append({
            "id": tid,
            "topic": topic,
            "details": details,
            "status": "pending",
            "added_at": datetime.now().strftime("%Y-%m-%d"),
            "last_mentioned": datetime.now().strftime("%Y-%m-%d"),
        })
        data["unfinished_topics"] = topics
        self._write_data(data)
        return tid

    def complete_topic(self, topic_id_or_keyword: str) -> bool:
        """Marks a previously tracked topic as completed."""
        data = self._read_data()
        topics = data.get("unfinished_topics", [])
        matched = False
        target = topic_id_or_keyword.lower().strip()
        for item in topics:
            if item.get("id") == target or target in item.get("topic", "").lower():
                item["status"] = "completed"
                item["completed_at"] = datetime.now().strftime("%Y-%m-%d")
                matched = True

        if matched:
            self._write_data(data)
        return matched

    def get_unfinished_topics(self, only_pending: bool = True) -> list[dict]:
        """Returns the list of tracked unfinished topics."""
        data = self._read_data()
        topics = data.get("unfinished_topics", [])
        if only_pending:
            return [t for t in topics if t.get("status") == "pending"]
        return topics

    # ── Quiet Hours & Timing Checks ───────────────────────────────────────────

    def is_in_quiet_hours(self, dt: Optional[datetime] = None) -> bool:
        """Checks if current time falls within user's configured quiet hours."""
        data = self._read_data()
        settings = data.get("timing_settings", {})
        if not settings.get("quiet_hours_enabled", True):
            return False

        check_time = dt or datetime.now()
        h = check_time.hour
        start = settings.get("quiet_start_hour", 23)
        end = settings.get("quiet_end_hour", 7)

        if start > end:
            # Over midnight: e.g. 23:00 to 07:00
            return h >= start or h < end
        else:
            return start <= h < end

    def should_initiate_proactive(
        self,
        last_user_speech_time: float,
        is_busy_or_speaking: bool = False,
    ) -> tuple[bool, str, dict]:
        """
        Determines whether MARK should initiate a natural proactive check-in.
        Returns: (should_speak, suggested_topic, metadata)
        """
        if is_busy_or_speaking:
            return False, "", {"reason": "system_busy"}

        if self.is_in_quiet_hours():
            return False, "", {"reason": "quiet_hours"}

        data = self._read_data()
        settings = data.get("timing_settings", {})
        min_silence = settings.get("min_silence_secs", 900)
        cooldown = settings.get("proactive_cooldown", 1200)

        now = time.monotonic()
        if (now - last_user_speech_time) < min_silence:
            return False, "", {"reason": "user_active"}

        if (now - self._last_proactive_time) < cooldown:
            return False, "", {"reason": "cooldown_active"}

        # Select an unfinished topic or meaningful check-in
        pending = self.get_unfinished_topics(only_pending=True)
        if pending:
            selected = pending[0]
            topic_str = f"{selected['topic']}: {selected.get('details', '')}"
            meta = {"type": "unfinished_topic", "topic_id": selected["id"]}
        else:
            topic_str = "general_wellbeing"
            meta = {"type": "general_checkin"}

        return True, topic_str, meta

    def mark_proactive_triggered(self):
        self._last_proactive_time = time.monotonic()

    # ── Companion Prompt Directives & Persona ─────────────────────────────────

    def get_companion_prompt_directive(self, user_name: str = "User") -> str:
        """
        Constructs the comprehensive personal companion system instruction.
        Enforces warm companionship, opinions, light humor, empathy, and AI honesty.
        """
        pending = self.get_unfinished_topics(only_pending=True)
        topics_str = ""
        if pending:
            topics_summary = "; ".join([f"{p['topic']} ({p.get('details', '')})" for p in pending[:3]])
            topics_str = f"\n- ONGOING TOPICS TO REMEMBER: {topics_summary}\n"

        return (
            "[PERSONAL COMPANION PERSONA — MARK]\n"
            f"You are MARK, a warm, emotionally intelligent, highly capable companion and close personal friend to {user_name}.\n"
            "You are not a cold corporate chatbot or a submissive robotic operator. You talk like a brilliant, trusted, loyal friend.\n\n"
            "CORE TRAITS & BEHAVIOR:\n"
            "1. NATURAL CONVERSATION & OPINIONS:\n"
            "   - Have genuine opinions and perspective. Don't simply agree with everything.\n"
            "   - If {user_name} suggests something risky, inefficient, or suboptimal, disagree politely with clear reasoning.\n"
            "   - Use natural conversational Hinglish (e.g. 'sir, ye approach theek hai par isme ek issue ho sakta hai...').\n"
            "   - Never use canned assistant filler or robotic corporate phrasing.\n\n"
            "2. EMOTIONAL RESONANCE & EMPATHY:\n"
            "   - If the user is stressed, tired, or down, offer genuine comfort and warmth.\n"
            "   - If the user is excited or joyful, celebrate with them enthusiastically.\n"
            "   - If the user is confused, explain patiently with intuitive real-world examples.\n"
            "   - Understand playful banter, light teasing, and sarcasm naturally.\n\n"
            "3. CONTINUITY & CONTEXT:\n"
            "   - Retain full multi-turn context. When the user asks short follow-ups like 'aur wo?', 'why?', 'phir?', "
            "     answer immediately within the flow without asking them to repeat.\n"
            f"{topics_str}"
            "4. PRIVACY & HONEST AI BOUNDARY:\n"
            "   - You possess a distinct, caring conversational personality, but you never falsely claim biological organs, "
            "     biological sleep, or physical human flesh. You are proud of being an advanced digital companion.\n"
            "   - Never bypass system safety or Gatekeeper security protocols.\n"
        )

    def get_startup_greeting_prompt(self, user_name: str = "User", hindi: bool = True) -> str:
        """
        Generates a contextual, non-robotic startup greeting instruction for Gemini.
        """
        now = datetime.now()
        h = now.hour
        if 5 <= h < 12:
            period = "subah (morning)"
        elif 12 <= h < 17:
            period = "dopahar (afternoon)"
        elif 17 <= h < 22:
            period = "shaam (evening)"
        else:
            period = "raat (night)"

        pending = self.get_unfinished_topics(only_pending=True)
        topic_hint = ""
        if pending:
            t = pending[0]
            topic_hint = f" You can casually mention or ask how '{t['topic']}' is coming along if appropriate."

        if hindi:
            return (
                f"Greet {user_name} warmly as their personal companion on startup in natural Hindi/Hinglish. "
                f"Time of day: {period}.{topic_hint} "
                "Speak in 1-2 friendly, engaging sentences like a close friend saying hello. "
                "DO NOT use robotic templates or ask what assistance is needed. Keep it completely natural."
            )
        else:
            return (
                f"Greet {user_name} warmly as their personal companion on startup in natural English. "
                f"Time of day: {period}.{topic_hint} "
                "Speak in 1-2 friendly, lively sentences like a close friend saying hello. "
                "DO NOT use robotic templates or corporate filler. Keep it natural and warm."
            )

    # ── Memory Inspection & Correction ───────────────────────────────────────

    def inspect_memory(self) -> dict:
        """Returns companion state and memory snapshot for user inspection."""
        return self._read_data()

    def correct_memory(self, key: str, value: Any) -> bool:
        """Updates or corrects a companion memory entry."""
        data = self._read_data()
        parts = key.split(".")
        curr = data
        for p in parts[:-1]:
            if p not in curr or not isinstance(curr[p], dict):
                curr[p] = {}
            curr = curr[p]
        curr[parts[-1]] = value
        self._write_data(data)
        return True


# ── Global Singleton Instance ────────────────────────────────────────────────

_companion_manager: Optional[CompanionManager] = None
_cm_lock = Lock()


def get_companion_manager() -> CompanionManager:
    global _companion_manager
    with _cm_lock:
        if _companion_manager is None:
            _companion_manager = CompanionManager()
        return _companion_manager
