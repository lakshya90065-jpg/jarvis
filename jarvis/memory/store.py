"""SQLite-backed memory for activity learning, facts, and user-taught skills."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from jarvis.config import get_app_dir


class MemoryStore:
    """Stores past activities, learned lessons, facts, and user-taught skills."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (get_app_dir() / "jarvis_memory.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT UNIQUE NOT NULL,
                    value TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    source TEXT DEFAULT 'user_taught',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS skills (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT NOT NULL,
                    instructions TEXT NOT NULL,
                    times_used INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    goal TEXT NOT NULL,
                    tools_used TEXT DEFAULT '[]',
                    outcome TEXT NOT NULL,
                    success INTEGER DEFAULT 1,
                    lesson TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    # --- Facts & Preferences ---
    def learn_fact(
        self, key: str, value: str, category: str = "general", source: str = "user_taught"
    ) -> Dict[str, Any]:
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO facts (key, value, category, source, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value=excluded.value,
                    category=excluded.category,
                    source=excluded.source,
                    updated_at=excluded.updated_at
                """,
                (key.strip(), value.strip(), category.strip(), source, now),
            )
        return {"ok": True, "key": key, "value": value, "category": category}

    def forget_fact(self, key: str) -> Dict[str, Any]:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM facts WHERE key = ?", (key.strip(),))
        return {"ok": cur.rowcount > 0, "deleted": cur.rowcount}

    def list_facts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value, category, source, updated_at FROM facts ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- User-Taught Skills ---
    def teach_skill(self, name: str, description: str, instructions: str) -> Dict[str, Any]:
        now = self._now()
        clean_name = name.strip().lower().replace(" ", "_")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO skills (name, description, instructions, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    description=excluded.description,
                    instructions=excluded.instructions,
                    updated_at=excluded.updated_at
                """,
                (clean_name, description.strip(), instructions.strip(), now, now),
            )
        return {"ok": True, "skill": clean_name, "description": description}

    def delete_skill(self, name: str) -> Dict[str, Any]:
        clean_name = name.strip().lower().replace(" ", "_")
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM skills WHERE name = ?", (clean_name,))
        return {"ok": cur.rowcount > 0, "deleted": cur.rowcount}

    def list_skills(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name, description, instructions, times_used, updated_at FROM skills ORDER BY times_used DESC, updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def increment_skill_use(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE skills SET times_used = times_used + 1, updated_at = ? WHERE name = ?",
                (self._now(), name.strip().lower()),
            )

    # --- Activity Learning ---
    def log_activity(
        self,
        goal: str,
        tools_used: List[str],
        outcome: str,
        success: bool = True,
        lesson: str = "",
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO activities (goal, tools_used, outcome, success, lesson, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    goal[:500],
                    json.dumps(tools_used),
                    outcome[:1500],
                    1 if success else 0,
                    lesson[:500],
                    self._now(),
                ),
            )
            return int(cur.lastrowid or 0)

    def list_activities(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, goal, tools_used, outcome, success, lesson, created_at FROM activities ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["tools_used"] = json.loads(d["tools_used"])
            except Exception:
                d["tools_used"] = []
            d["success"] = bool(d["success"])
            out.append(d)
        return out

    # --- Recall / Context Injection ---
    def recall(self, query: str, limit: int = 6) -> Dict[str, Any]:
        terms = [t.lower() for t in query.split() if len(t) > 2]

        def score_text(text: str) -> int:
            low = text.lower()
            return sum(1 for t in terms if t in low)

        facts = self.list_facts(limit=100)
        matched_facts = sorted(
            [f for f in facts if not terms or score_text(f"{f['key']} {f['value']} {f['category']}") > 0],
            key=lambda f: score_text(f"{f['key']} {f['value']}"),
            reverse=True,
        )[:limit]

        skills = self.list_skills()
        matched_skills = sorted(
            [s for s in skills if not terms or score_text(f"{s['name']} {s['description']} {s['instructions']}") > 0],
            key=lambda s: score_text(f"{s['name']} {s['description']}"),
            reverse=True,
        )[:limit]

        activities = self.list_activities(limit=80)
        matched_activities = sorted(
            [a for a in activities if not terms or score_text(f"{a['goal']} {a['outcome']} {a['lesson']}") > 0],
            key=lambda a: score_text(f"{a['goal']} {a['lesson']}"),
            reverse=True,
        )[:limit]

        return {
            "facts": matched_facts,
            "skills": matched_skills,
            "past_activities": matched_activities,
        }

    def build_context_prompt(self, user_query: str) -> str:
        """Build a concise memory & taught-skills block for the system prompt."""
        mem = self.recall(user_query, limit=5)
        parts: List[str] = []

        if mem["facts"]:
            lines = [f"- {f['key']}: {f['value']}" for f in mem["facts"]]
            parts.append("Known User Facts & Preferences:\n" + "\n".join(lines))

        if mem["skills"]:
            lines = [
                f"- Skill `{s['name']}` ({s['description']}): {s['instructions']}"
                for s in mem["skills"]
            ]
            parts.append("User-Taught Skills (follow when relevant):\n" + "\n".join(lines))

        if mem["past_activities"]:
            lines = []
            for a in mem["past_activities"]:
                status = "SUCCESS" if a["success"] else "FAILED"
                lesson = f" | Lesson: {a['lesson']}" if a["lesson"] else ""
                lines.append(f"- [{status}] Goal: {a['goal']} -> {a['outcome'][:180]}{lesson}")
            parts.append("Relevant Past Activity:\n" + "\n".join(lines))

        return "\n\n".join(parts)
