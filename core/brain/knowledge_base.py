"""
core/brain/knowledge_base.py — Persistent Long-Term Knowledge & Memory Store for MARK LVI.

Uses SQLite with FTS5 (Full-Text Search) to maintain:
1. Verified Knowledge Base: topics, summaries, detailed notes, sources, confidence, practical usage.
2. Capability Matrix: tracks available, missing, and staged capabilities with required permissions.
3. Task Context: maintains active and historical multi-step tasks across conversations & restarts.
4. Learning Log: persistent audit trail of research, facts learned, and bug fixes.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "memory" / "brain.db"


@dataclass
class KnowledgeItem:
    id: Optional[int]
    topic: str
    category: str  # e.g., 'concept', 'system_api', 'code_pattern', 'hardware', 'user_preference'
    summary: str
    details: str
    sources: list[str]
    confidence: float  # 0.0 to 1.0
    verified: bool
    practical_usage: str
    created_at: float
    updated_at: float


@dataclass
class CapabilityEntry:
    capability_id: str
    name: str
    status: str  # 'ACTIVE', 'MISSING', 'STAGED', 'DISABLED'
    provider: str  # 'local_skill', 'system_api', 'firefox', 'plugin', 'none'
    description: str
    permissions: list[str]
    last_tested: Optional[float] = None


class KnowledgeBase:
    """Manages persistent SQLite knowledge, FTS5 indexing, capabilities, and tasks."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            # 1. Main Knowledge Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL DEFAULT 'concept',
                    summary TEXT NOT NULL,
                    details TEXT NOT NULL,
                    sources TEXT NOT NULL DEFAULT '[]',
                    confidence REAL NOT NULL DEFAULT 0.9,
                    verified INTEGER NOT NULL DEFAULT 1,
                    practical_usage TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
            """)

            # 2. FTS5 Virtual Table for full-text search
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                    topic,
                    summary,
                    details,
                    practical_usage,
                    content='knowledge_items',
                    content_rowid='id'
                );
            """)

            # FTS Triggers to keep index in sync
            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge_items BEGIN
                    INSERT INTO knowledge_fts(rowid, topic, summary, details, practical_usage)
                    VALUES (new.id, new.topic, new.summary, new.details, new.practical_usage);
                END;
            """)
            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge_items BEGIN
                    INSERT INTO knowledge_fts(knowledge_fts, rowid, topic, summary, details, practical_usage)
                    VALUES ('delete', old.id, old.topic, old.summary, old.details, old.practical_usage);
                END;
            """)
            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE ON knowledge_items BEGIN
                    INSERT INTO knowledge_fts(knowledge_fts, rowid, topic, summary, details, practical_usage)
                    VALUES ('delete', old.id, old.topic, old.summary, old.details, old.practical_usage);
                    INSERT INTO knowledge_fts(rowid, topic, summary, details, practical_usage)
                    VALUES (new.id, new.topic, new.summary, new.details, new.practical_usage);
                END;
            """)

            # 3. Capability Matrix Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS capability_matrix (
                    capability_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'MISSING',
                    provider TEXT NOT NULL DEFAULT 'none',
                    description TEXT NOT NULL,
                    permissions TEXT NOT NULL DEFAULT '[]',
                    last_tested REAL
                );
            """)

            # 4. Task Context & History Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS task_history (
                    task_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    steps TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
                    context TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
            """)

            # 5. Learning & Research Audit Log
            conn.execute("""
                CREATE TABLE IF NOT EXISTS learning_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    details TEXT NOT NULL,
                    timestamp REAL NOT NULL
                );
            """)
            conn.commit()

        # Seed standard initial capabilities if empty
        self._seed_default_capabilities()

    def _seed_default_capabilities(self):
        defaults = [
            ("time_date", "Time & Date", "ACTIVE", "local_skill", "Provides current time, date, and day in Hindi/English.", ["NONE"]),
            ("calculator", "Mathematical Calculator", "ACTIVE", "local_skill", "Evaluates basic and intermediate arithmetic safely.", ["NONE"]),
            ("system_diagnostics", "System Diagnostics", "ACTIVE", "local_skill", "Monitors CPU, RAM, battery, and storage.", ["READ_SYSTEM_STATS"]),
            ("system_volume", "Audio Volume Control", "ACTIVE", "system_api", "Controls PipeWire/PulseAudio output volume, mute, and unmute.", ["AUDIO_CONTROL"]),
            ("youtube_control", "YouTube & Music", "ACTIVE", "firefox", "Controls playback, searches, and playlists in Firefox single-tab.", ["BROWSER_CONTROL"]),
            ("screenshot", "Screen Capture", "ACTIVE", "system_api", "Captures desktop screen via Mutter/PipeWire/Wayland.", ["SCREEN_CAPTURE"]),
            ("companion_emotions", "Emotional Companion", "ACTIVE", "local_skill", "Understands user emotions, remembers preferences, and responds warmly.", ["NONE"]),
            ("camera_capture", "Webcam & Camera Access", "MISSING", "none", "Captures photos/video streams from attached USB/built-in cameras.", ["CAMERA_ACCESS"]),
            ("bluetooth_control", "Bluetooth Device Manager", "MISSING", "none", "Scans, pairs, connects, and disconnects Bluetooth peripherals.", ["BLUETOOTH_ADMIN"]),
        ]
        with self._get_connection() as conn:
            for cap_id, name, status, prov, desc, perms in defaults:
                conn.execute("""
                    INSERT OR IGNORE INTO capability_matrix (capability_id, name, status, provider, description, permissions)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (cap_id, name, status, prov, desc, json.dumps(perms)))
            conn.commit()

    # ── Knowledge Methods ─────────────────────────────────────────────────────

    def store_knowledge(
        self,
        topic: str,
        summary: str,
        details: str = "",
        sources: list[str] | None = None,
        category: str = "concept",
        confidence: float = 0.95,
        verified: bool = True,
        practical_usage: str = "",
    ) -> KnowledgeItem:
        """Stores or updates verified knowledge in SQLite with FTS5 indexing."""
        now = time.time()
        src_json = json.dumps(sources or [])
        clean_topic = topic.strip()

        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO knowledge_items (topic, category, summary, details, sources, confidence, verified, practical_usage, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(topic) DO UPDATE SET
                    category = excluded.category,
                    summary = excluded.summary,
                    details = excluded.details,
                    sources = excluded.sources,
                    confidence = excluded.confidence,
                    verified = excluded.verified,
                    practical_usage = excluded.practical_usage,
                    updated_at = excluded.updated_at;
            """, (
                clean_topic,
                category,
                summary.strip(),
                details.strip() or summary.strip(),
                src_json,
                confidence,
                1 if verified else 0,
                practical_usage.strip(),
                now,
                now,
            ))
            row = conn.execute("SELECT * FROM knowledge_items WHERE topic = ?", (clean_topic,)).fetchone()
            conn.commit()

        # Log learning event
        self.log_event("KNOWLEDGE_STORED", f"Learned: {clean_topic}", summary[:200])

        return KnowledgeItem(
            id=row["id"],
            topic=row["topic"],
            category=row["category"],
            summary=row["summary"],
            details=row["details"],
            sources=json.loads(row["sources"]),
            confidence=row["confidence"],
            verified=bool(row["verified"]),
            practical_usage=row["practical_usage"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def search_knowledge(self, query: str, limit: int = 5) -> list[KnowledgeItem]:
        """
        Searches knowledge base using SQLite FTS5 with BM25 ranking,
        falling back to exact/partial LIKE match.
        """
        clean_q = query.strip()
        if not clean_q:
            return []

        results = []
        with self._get_connection() as conn:
            # Prepare sanitized FTS query (alnum and spaces)
            safe_terms = "".join(c if c.isalnum() or c.isspace() else " " for c in clean_q).split()
            fts_query = " OR ".join(f'"{t}"*' for t in safe_terms if len(t) >= 2)

            if fts_query:
                try:
                    rows = conn.execute("""
                        SELECT k.* FROM knowledge_items k
                        JOIN knowledge_fts f ON k.id = f.rowid
                        WHERE knowledge_fts MATCH ?
                        ORDER BY bm25(knowledge_fts) ASC
                        LIMIT ?
                    """, (fts_query, limit)).fetchall()
                    for r in rows:
                        results.append(self._row_to_item(r))
                except Exception as e:
                    print(f"[KnowledgeBase] FTS query error: {e}")

            # Fallback to standard LIKE matching if FTS had no hits
            if not results:
                like_term = f"%{clean_q}%"
                rows = conn.execute("""
                    SELECT * FROM knowledge_items
                    WHERE topic LIKE ? OR summary LIKE ? OR practical_usage LIKE ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                """, (like_term, like_term, like_term, limit)).fetchall()
                for r in rows:
                    results.append(self._row_to_item(r))

        return results

    def get_knowledge(self, topic: str) -> Optional[KnowledgeItem]:
        """Fetch exact topic from knowledge base."""
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM knowledge_items WHERE topic = ?", (topic.strip(),)).fetchone()
            if row:
                return self._row_to_item(row)
        return None

    def list_topics(self) -> list[str]:
        """Return all known topics."""
        with self._get_connection() as conn:
            rows = conn.execute("SELECT topic FROM knowledge_items ORDER BY topic ASC").fetchall()
            return [r["topic"] for r in rows]

    def _row_to_item(self, r: sqlite3.Row) -> KnowledgeItem:
        return KnowledgeItem(
            id=r["id"],
            topic=r["topic"],
            category=r["category"],
            summary=r["summary"],
            details=r["details"],
            sources=json.loads(r["sources"]),
            confidence=r["confidence"],
            verified=bool(r["verified"]),
            practical_usage=r["practical_usage"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    # ── Capability Methods ────────────────────────────────────────────────────

    def has_capability(self, capability_id: str) -> bool:
        """Checks if a capability exists and is ACTIVE."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT status FROM capability_matrix WHERE capability_id = ?",
                (capability_id.strip(),)
            ).fetchone()
            return bool(row and row["status"] == "ACTIVE")

    def get_capability(self, capability_id: str) -> Optional[CapabilityEntry]:
        """Retrieve capability details."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM capability_matrix WHERE capability_id = ?",
                (capability_id.strip(),)
            ).fetchone()
            if row:
                return CapabilityEntry(
                    capability_id=row["capability_id"],
                    name=row["name"],
                    status=row["status"],
                    provider=row["provider"],
                    description=row["description"],
                    permissions=json.loads(row["permissions"]),
                    last_tested=row["last_tested"],
                )
        return None

    def register_capability(
        self,
        capability_id: str,
        name: str,
        status: str,
        provider: str,
        description: str,
        permissions: list[str],
    ) -> CapabilityEntry:
        """Register or update a capability."""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO capability_matrix (capability_id, name, status, provider, description, permissions, last_tested)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(capability_id) DO UPDATE SET
                    name = excluded.name,
                    status = excluded.status,
                    provider = excluded.provider,
                    description = excluded.description,
                    permissions = excluded.permissions,
                    last_tested = excluded.last_tested;
            """, (
                capability_id.strip(),
                name.strip(),
                status.strip(),
                provider.strip(),
                description.strip(),
                json.dumps(permissions),
                time.time(),
            ))
            conn.commit()
        return self.get_capability(capability_id)  # type: ignore

    def list_capabilities(self, status: Optional[str] = None) -> list[CapabilityEntry]:
        """List all capabilities, optionally filtered by status."""
        query = "SELECT * FROM capability_matrix"
        params: list[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status.strip())
        query += " ORDER BY capability_id ASC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [
                CapabilityEntry(
                    capability_id=r["capability_id"],
                    name=r["name"],
                    status=r["status"],
                    provider=r["provider"],
                    description=r["description"],
                    permissions=json.loads(r["permissions"]),
                    last_tested=r["last_tested"],
                )
                for r in rows
            ]

    # ── Task Context & Persistence ────────────────────────────────────────────

    def save_task(
        self,
        task_id: str,
        title: str,
        goal: str,
        steps: list[dict],
        status: str = "IN_PROGRESS",
        context: Optional[dict] = None,
    ) -> dict:
        """Saves a multi-step task state to persistent storage."""
        now = time.time()
        steps_json = json.dumps(steps)
        ctx_json = json.dumps(context or {})

        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO task_history (task_id, title, goal, steps, status, context, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    title = excluded.title,
                    goal = excluded.goal,
                    steps = excluded.steps,
                    status = excluded.status,
                    context = excluded.context,
                    updated_at = excluded.updated_at;
            """, (task_id, title, goal, steps_json, status, ctx_json, now, now))
            conn.commit()

        return {
            "task_id": task_id,
            "title": title,
            "goal": goal,
            "steps": steps,
            "status": status,
            "context": context or {},
            "updated_at": now,
        }

    def get_task(self, task_id: str) -> Optional[dict]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM task_history WHERE task_id = ?", (task_id,)).fetchone()
            if row:
                return {
                    "task_id": row["task_id"],
                    "title": row["title"],
                    "goal": row["goal"],
                    "steps": json.loads(row["steps"]),
                    "status": row["status"],
                    "context": json.loads(row["context"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
        return None

    def get_active_tasks(self) -> list[dict]:
        """Fetch all unfinished tasks across restarts."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM task_history
                WHERE status IN ('IN_PROGRESS', 'PAUSED')
                ORDER BY updated_at DESC
            """).fetchall()
            return [
                {
                    "task_id": r["task_id"],
                    "title": r["title"],
                    "goal": r["goal"],
                    "steps": json.loads(r["steps"]),
                    "status": r["status"],
                    "context": json.loads(r["context"]),
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]

    # ── Learning Audit Logging ────────────────────────────────────────────────

    def log_event(self, event_type: str, title: str, details: str = ""):
        """Appends an event to the persistent learning log."""
        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO learning_log (event_type, title, details, timestamp)
                VALUES (?, ?, ?, ?)
            """, (event_type, title, details, time.time()))
            conn.commit()

    def get_recent_learning_events(self, limit: int = 20) -> list[dict]:
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM learning_log ORDER BY timestamp DESC LIMIT ?
            """, (limit,)).fetchall()
            return [dict(r) for r in rows]


_global_kb: Optional[KnowledgeBase] = None


def get_knowledge_base() -> KnowledgeBase:
    global _global_kb
    if _global_kb is None:
        _global_kb = KnowledgeBase()
    return _global_kb
