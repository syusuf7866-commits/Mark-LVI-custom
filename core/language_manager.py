"""
core/language_manager.py — Language System & Preference Persistence for MARK LVI.

Supports ONLY:
1. Hindi (hi-IN) — Default
2. English (en-US)

Handles:
- Persistent language preferences across restarts (config/api_keys.json & memory).
- Dynamic switching ("Speak in English" / "Hindi mein bolo").
- Natural Hindi (Hinglish) greetings and conversational phrasing.
- Strict restriction guarding against any third-party language drift.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"
MEMORY_PATH = BASE_DIR / "memory" / "long_term.json"

LANG_HINDI = "Hindi"
LANG_ENGLISH = "English"

SUPPORTED_LANGUAGES = {
    LANG_HINDI: {"code": "hi", "locale": "hi-IN", "display": "हिन्दी (Hindi)"},
    LANG_ENGLISH: {"code": "en", "locale": "en-US", "display": "English (US)"},
}

_lock = threading.Lock()
_current_language = LANG_HINDI


def get_current_language() -> str:
    """Return the active language: 'Hindi' or 'English'."""
    global _current_language
    with _lock:
        return _current_language


def is_hindi() -> bool:
    return get_current_language() == LANG_HINDI


def is_english() -> bool:
    return get_current_language() == LANG_ENGLISH


def get_language_code() -> str:
    """Return 'hi' or 'en'."""
    return "hi" if is_hindi() else "en"


def get_language_locale() -> str:
    """Return 'hi-IN' or 'en-US'."""
    return "hi-IN" if is_hindi() else "en-US"


def set_language(lang: str) -> tuple[bool, str]:
    """
    Switch active language strictly to Hindi or English.
    Persists preference to config and memory.
    """
    global _current_language
    clean = lang.strip().lower()

    if clean in ("hi", "hindi", "hin", "hi-in", "hinglish"):
        target = LANG_HINDI
    elif clean in ("en", "english", "eng", "en-us", "en-gb"):
        target = LANG_ENGLISH
    else:
        # Strict restriction: unsupported languages rejected
        return False, f"Unsupported language '{lang}'. MARK supports only Hindi and English."

    with _lock:
        _current_language = target

    # Persist to config/api_keys.json
    try:
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            data["language"] = target
            CONFIG_PATH.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print(f"[LanguageManager] Note saving config: {e}")

    # Persist to memory/long_term.json
    try:
        if MEMORY_PATH.exists():
            mem = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
            if "identity" not in mem:
                mem["identity"] = {}
            mem["identity"]["language"] = {
                "value": target,
                "updated": "2026-11-10"
            }
            MEMORY_PATH.write_text(json.dumps(mem, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print(f"[LanguageManager] Note saving memory: {e}")

    return True, target


def load_saved_language() -> str:
    """Load saved language from config or memory, defaulting to Hindi."""
    global _current_language
    lang = LANG_HINDI

    try:
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            saved = data.get("language")
            if saved and saved.strip().capitalize() in SUPPORTED_LANGUAGES:
                lang = saved.strip().capitalize()
        elif MEMORY_PATH.exists():
            mem = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
            val = (mem.get("identity", {}).get("language", {}) or {}).get("value")
            if val and val.strip().capitalize() in SUPPORTED_LANGUAGES:
                lang = val.strip().capitalize()
    except Exception:
        lang = LANG_HINDI

    with _lock:
        _current_language = lang
    return _current_language


def get_startup_greeting(user_name: str = "") -> str:
    """Return natural greeting in the selected language on launch."""
    name_str = f" {user_name}" if user_name else ""
    if is_hindi():
        return f"Namaste{name_str} sir, main Mark hoon. Main aapki kya madad kar sakta hoon?"
    else:
        return f"Hello{name_str} sir, I'm Mark. How can I assist you today?"


# Initialize language preference on import
load_saved_language()
