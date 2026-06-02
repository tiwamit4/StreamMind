"""Shared SQLite repository helpers."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

from StreamMind.prompt.prompt import (
    DEFAULT_CHAT_TITLE,
    DEFAULT_PERSONA,
    MAX_CHAT_TITLE_LENGTH,
    MAX_CHAT_TITLE_WORDS,
    PERSONA_PROMPTS,
    SYSTEM_PROMPT,
)


class BaseRepository:
    def __init__(self, history_dir=None, db_path=None):
        self.history_dir = history_dir or Path(__file__).resolve().parent.parent / "chat_history"
        self.history_dir = Path(self.history_dir)
        self.db_path = Path(db_path) if db_path else self.history_dir / "chat.db"
        self._lock = RLock()
        self._initialize_database()
        self._migrate_json_history()

    def _connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _now(self):
        return datetime.now(UTC).isoformat()

    def _get_persona_prompt(self, persona):
        return PERSONA_PROMPTS.get(persona, SYSTEM_PROMPT)

    def _create_title(self, content):
        words = content.strip().split()
        title = " ".join(words[:MAX_CHAT_TITLE_WORDS])
        if len(title) > MAX_CHAT_TITLE_LENGTH:
            return f"{title[:MAX_CHAT_TITLE_LENGTH - 3]}..."
        return title or DEFAULT_CHAT_TITLE

    def _create_title_from_messages(self, messages):
        for message in messages:
            if message.get("role") == "user":
                return self._create_title(message.get("content", ""))
        return None

    def _ensure_session(self, connection, session_id):
        session = connection.execute(
            "SELECT session_id FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

        if not session:
            now = self._now()
            connection.execute(
                """
                INSERT INTO sessions (
                    session_id, title, title_source, persona, pinned, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, None, None, DEFAULT_PERSONA, 0, now, now),
            )
            persona = DEFAULT_PERSONA
        else:
            persona_row = connection.execute(
                "SELECT persona FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            persona = persona_row["persona"] or DEFAULT_PERSONA

        system_message = connection.execute(
            """
            SELECT id FROM messages
            WHERE session_id = ? AND role = 'system'
            LIMIT 1
            """,
            (session_id,),
        ).fetchone()

        if not system_message:
            connection.execute(
                """
                INSERT INTO messages (session_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, "system", self._get_persona_prompt(persona), self._now()),
            )

    def _touch_session(self, connection, session_id):
        connection.execute(
            "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
            (self._now(), session_id),
        )
