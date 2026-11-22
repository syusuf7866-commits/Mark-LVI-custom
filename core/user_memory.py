"""
core/user_memory.py — Persistent Explicit User Memory System for MARK LVI.

Ensures that facts the user explicitly tells MARK to remember ("yaad rakhna ki...",
"remember that...", "store this:...") are:
1. Immediately persisted to disk (memory/long_term.json & SQLite memory/brain.db).
2. Loaded on every startup and injected in full into the assistant's prompt.
3. Kept clean: only explicit user facts are saved; system spam/internal logs are excluded.
4. Queryable instantly locally ("kya yaad hai?", "what do you remember?", "mera [X] kya hai?").
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from core.language_manager import is_hindi

logger = logging.getLogger("MARK.UserMemory")

BASE_DIR = Path(__file__).resolve().parent.parent
LONG_TERM_PATH = BASE_DIR / "memory" / "long_term.json"


def _clean_fact_text(text: str) -> str:
    """Strips leading command words and punctuation from the fact string."""
    t = text.strip()
    # Strip common leading fillers
    t = re.sub(r"(?i)^(?:ki|that|to|this\s*:\s*|that\s*:\s*)\s*", "", t)
    t = re.sub(r"(?i)^(?:mark\s*,?\s*)", "", t)
    # Strip trailing punctuation for cleaner storage
    t = t.rstrip(".।!?,;: ")
    return t.strip()


def _generate_memory_key(fact: str) -> str:
    """Generates a concise, descriptive snake_case key from the fact string."""
    cleaned = re.sub(r"[^\w\s]", "", fact.lower())
    words = [w for w in cleaned.split() if len(w) > 1 and w not in (
        "mera", "meri", "mere", "mera", "hai", "tha", "thi", "the", "ko", "ki",
        "ka", "ke", "me", "mein", "par", "se", "aur", "my", "is", "are", "the",
        "that", "this", "on", "in", "at", "to", "for", "with"
    )]
    if not words:
        words = [w for w in cleaned.split() if w]
    chosen = words[:4]
    key = "_".join(chosen) if chosen else f"fact_{int(time.time())}"
    return key[:40]


def save_explicit_memory(fact: str, key: Optional[str] = None) -> tuple[bool, str, dict]:
    """
    Saves an explicit user fact persistently to long_term.json and SQLite brain.db.
    Returns: (success: bool, spoken_confirmation: str, metadata: dict)
    """
    clean_fact = _clean_fact_text(fact)
    if not clean_fact:
        msg = "Aapne kya yaad rakhne ko kaha, wo clear nahi tha." if is_hindi() else "I couldn't catch what you wanted me to remember."
        return False, msg, {}

    mem_key = (key or _generate_memory_key(clean_fact)).strip().lower().replace(" ", "_")
    today = datetime.now().strftime("%Y-%m-%d")

    # 1. Update long_term.json
    try:
        LONG_TERM_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {}
        if LONG_TERM_PATH.is_file():
            try:
                data = json.loads(LONG_TERM_PATH.read_text(encoding="utf-8"))
            except Exception:
                data = {}

        if "explicit_memories" not in data or not isinstance(data["explicit_memories"], dict):
            data["explicit_memories"] = {}
        if "notes" not in data or not isinstance(data["notes"], dict):
            data["notes"] = {}

        data["explicit_memories"][mem_key] = {
            "fact": clean_fact,
            "key": mem_key,
            "updated": today,
            "timestamp": time.time(),
        }
        # Mirror to notes for backward compatibility with existing recall_memory tool
        data["notes"][mem_key] = {
            "value": clean_fact,
            "updated": today,
        }

        LONG_TERM_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info("Saved explicit user memory '%s': %s", mem_key, clean_fact)
    except Exception as e:
        logger.error("Failed to save memory to long_term.json: %s", e)
        return False, f"Memory save error: {e}", {}

    # 2. Persist to SQLite brain.db (KnowledgeBase) with FTS5 search
    try:
        from core.brain.knowledge_base import get_knowledge_base
        kb = get_knowledge_base()
        kb.store_knowledge(
            topic=f"User Fact: {mem_key.replace('_', ' ').title()}",
            category="user_memory",
            summary=clean_fact,
            details=f"Explicitly requested to remember on {today}: {clean_fact}",
            sources=["user_direct_speech"],
            confidence=1.0,
            verified=True,
            practical_usage=f"Recall whenever user asks about {mem_key.replace('_', ' ')}",
        )
    except Exception as e:
        logger.warning("Could not sync to brain.db: %s", e)

    # 3. Spoken Confirmation Response
    if is_hindi():
        spoken = f"Maine yaad rakh liya hai: '{clean_fact}'. Ye hamesha store rahega, restart ke baad bhi."
    else:
        spoken = f"I have stored that: '{clean_fact}'. It will persist across restarts."

    meta = {
        "type": "memory_stored",
        "key": mem_key,
        "fact": clean_fact,
        "updated": today,
    }
    return True, spoken, meta


def get_all_explicit_memories() -> list[dict]:
    """Returns all explicit user memories, sorted with newest first."""
    if not LONG_TERM_PATH.is_file():
        return []
    try:
        data = json.loads(LONG_TERM_PATH.read_text(encoding="utf-8"))
        mems = data.get("explicit_memories", {})
        if not isinstance(mems, dict):
            return []
        items = []
        for k, v in mems.items():
            if isinstance(v, dict):
                fact = v.get("fact") or v.get("value") or ""
                if fact:
                    items.append({
                        "key": k,
                        "fact": fact,
                        "updated": v.get("updated", ""),
                        "timestamp": v.get("timestamp", 0.0),
                    })
            elif isinstance(v, str) and v.strip():
                items.append({
                    "key": k,
                    "fact": v.strip(),
                    "updated": "",
                    "timestamp": 0.0,
                })
        items.sort(key=lambda x: x.get("timestamp", 0.0), reverse=True)
        return items
    except Exception as e:
        logger.error("Error loading explicit memories: %s", e)
        return []


def search_explicit_memories(query: str) -> list[dict]:
    """Finds explicit user memories matching the query keywords."""
    clean_q = query.lower().strip()
    words = [w for w in re.split(r"[^\w]+", clean_q) if len(w) > 1 and w not in (
        "kya", "hai", "mera", "meri", "mere", "tha", "thi", "the", "ka", "ki",
        "ke", "ko", "what", "is", "my", "the", "remember", "yaad", "tumhe", "do", "you"
    )]
    all_mems = get_all_explicit_memories()
    if not words:
        return all_mems

    matches = []
    for m in all_mems:
        haystack = f"{m['key']} {m['fact']}".lower()
        score = sum(3 for w in words if w in haystack)
        if any(w == m['key'] for w in words):
            score += 5
        if score > 0:
            matches.append((score, m))

    matches.sort(key=lambda x: x[0], reverse=True)
    return [m for _s, m in matches]


def delete_explicit_memory(key: str) -> bool:
    """Removes an explicit memory by key."""
    if not LONG_TERM_PATH.is_file():
        return False
    try:
        data = json.loads(LONG_TERM_PATH.read_text(encoding="utf-8"))
        changed = False
        k = key.strip().lower()
        if "explicit_memories" in data and k in data["explicit_memories"]:
            del data["explicit_memories"][k]
            changed = True
        if "notes" in data and k in data["notes"]:
            del data["notes"][k]
            changed = True
        if changed:
            LONG_TERM_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return changed
    except Exception as e:
        logger.error("Error deleting memory '%s': %s", key, e)
        return False


def is_explicit_memory_command(text: str) -> tuple[bool, str, str]:
    """
    Classifies whether user prompt is an explicit memory command.
    Returns: (is_match, action_type, extracted_content)
    action_type can be: 'store', 'list', 'recall', 'forget'
    """
    clean = text.strip()
    if not clean:
        return False, "", ""

    # 1. STORE Patterns
    store_patterns = [
        r"(?i)^(?:mark\s*,?\s*)?(?:ye\s+)?(?:baat\s+)?yaad\s+(?:rakhna|rakho|rakh\s+lo|kar\s+lo)(?:\s+ki)?\s+(.+)$",
        r"(?i)^(?:mark\s*,?\s*)?(?:ye\s+)?(?:store|save|note)\s+(?:kar\s+lo|karo|rakho)(?:\s+ki)?\s+(.+)$",
        r"(?i)^(?:mark\s*,?\s*)?(?:please\s+)?(?:remember|store|note\s+down|save)(?:\s+that|\s+this)?(?::|\s+)?\s+(.+)$",
        r"(?i)^(?:mark\s*,?\s*)?(?:make\s+sure\s+to\s+)?remember\s+(?:that|this)?(?::|\s+)?\s+(.+)$",
        r"(?i)^(?:mark\s*,?\s*)?dhyan\s+rakhna\s+(?:ki\s+)?(.+)$",
    ]
    for pat in store_patterns:
        m = re.match(pat, clean)
        if m:
            fact = m.group(1).strip()
            # Avoid matching questions like "yaad hai ki..."
            if not fact.endswith("?"):
                return True, "store", fact

    # 2. LIST Patterns (what do you remember?)
    list_patterns = [
        r"(?i)^(?:mark\s*,?\s*)?(?:tumhe\s+)?kya\s+(?:kya\s+)?yaad\s+hai\??$",
        r"(?i)^(?:mark\s*,?\s*)?meri\s+memory(?:\s+check\s+karo|\s+dikhao|\s+batao)?\??$",
        r"(?i)^(?:mark\s*,?\s*)?what\s+do\s+you\s+remember(?:\s+about\s+me)?\??$",
        r"(?i)^(?:mark\s*,?\s*)?(?:show|check|list)\s+(?:my\s+)?memory\??$",
    ]
    for pat in list_patterns:
        if re.match(pat, clean):
            return True, "list", ""

    # 3. RECALL / QUERY Patterns (do you remember X?)
    recall_patterns = [
        r"(?i)^(?:mark\s*,?\s*)?(?:kya\s+tumhe\s+)?yaad\s+hai\s+(?:ki\s+)?(.+)\??$",
        r"(?i)^(?:mark\s*,?\s*)?(?:do\s+you\s+)?remember\s+(.+)\??$",
        r"(?i)^(?:mark\s*,?\s*)?mera\s+(.+?)\s+kya\s+hai\??$",
        r"(?i)^(?:mark\s*,?\s*)?what\s+is\s+my\s+(.+)\??$",
    ]
    for pat in recall_patterns:
        m = re.match(pat, clean)
        if m:
            query = m.group(1).rstrip("?").strip()
            return True, "recall", query

    # 4. FORGET Patterns
    forget_patterns = [
        r"(?i)^(?:mark\s*,?\s*)?(?:ye\s+)?(?:bhool\s+jao|delete\s+kar\s+do|remove\s+kar\s+do)\s+(?:ki\s+)?(.+)$",
        r"(?i)^(?:mark\s*,?\s*)?(?:forget|delete|remove)\s+(?:from\s+memory\s+)?(.+)$",
    ]
    for pat in forget_patterns:
        m = re.match(pat, clean)
        if m:
            target = m.group(1).strip()
            return True, "forget", target

    return False, "", ""


def handle_memory_command(text: str) -> tuple[bool, str, dict]:
    """
    Processes an explicit user memory command locally.
    Returns: (handled: bool, spoken_response: str, metadata: dict)
    """
    matched, action, content = is_explicit_memory_command(text)
    if not matched:
        return False, "", {}

    hindi = is_hindi()

    # ── Action: STORE ────────────────────────────────────────────────────────
    if action == "store":
        ok, msg, meta = save_explicit_memory(content)
        return True, msg, meta

    # ── Action: LIST ─────────────────────────────────────────────────────────
    elif action == "list":
        mems = get_all_explicit_memories()
        if not mems:
            msg = "Mujhe abhi tak aapne koi specific baat yaad rakhne ke liye nahi kahi hai." if hindi else "I haven't stored any explicit memories yet."
            return True, msg, {"type": "memory_list", "count": 0}

        lines = [f"• {m['fact']}" for m in mems[:8]]
        if hindi:
            head = f"Mujhe aapki ye {len(mems)} baatein yaad hain:\n"
            msg = head + "\n".join(lines)
        else:
            head = f"I have {len(mems)} remembered fact(s) stored for you:\n"
            msg = head + "\n".join(lines)
        return True, msg, {"type": "memory_list", "count": len(mems), "memories": mems}

    # ── Action: RECALL ───────────────────────────────────────────────────────
    elif action == "recall":
        matches = search_explicit_memories(content)
        if matches:
            top = matches[0]
            if hindi:
                msg = f"Haan, mujhe yaad hai: {top['fact']}."
            else:
                msg = f"Yes, I remember: {top['fact']}."
            return True, msg, {"type": "memory_recalled", "match": top}
        else:
            # Check SQLite KnowledgeBase fallback
            try:
                from core.brain.knowledge_base import get_knowledge_base
                kb = get_knowledge_base()
                results = kb.search_knowledge(content, limit=1)
                if results:
                    r = results[0]
                    fact = r.summary
                    msg = f"Haan, mujhe yaad hai: {fact}." if hindi else f"Yes, I recall: {fact}."
                    return True, msg, {"type": "memory_recalled", "source": "knowledge_base"}
            except Exception:
                pass

            if hindi:
                msg = f"Mujhe '{content}' ke baare mein kuch yaad nahi hai. Agar aap chahein toh mujhe yaad rakhne ko keh sakte hain."
            else:
                msg = f"I don't have anything stored about '{content}'. You can tell me to remember it anytime."
            return True, msg, {"type": "memory_not_found", "query": content}

    # ── Action: FORGET ───────────────────────────────────────────────────────
    elif action == "forget":
        matches = search_explicit_memories(content)
        if matches:
            target = matches[0]
            delete_explicit_memory(target["key"])
            msg = f"Theek hai, maine '{target['fact']}' bhula diya hai." if hindi else f"Understood, I have forgotten: '{target['fact']}'."
            return True, msg, {"type": "memory_forgotten", "key": target["key"]}
        else:
            msg = f"Mujhe '{content}' se related koi memory nahi mili." if hindi else f"I couldn't find any memory matching '{content}'."
            return True, msg, {"type": "memory_not_found"}

    return False, "", {}
