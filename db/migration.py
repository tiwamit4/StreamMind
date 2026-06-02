"""Legacy chat-history migrations."""

import json

from StreamMind.prompt.prompt import DEFAULT_PERSONA


class JsonMigrationMixin:
    def _migrate_json_history(self):
        for file_path in self.history_dir.glob("chat_*.json"):
            with file_path.open("r", encoding="utf-8") as file:
                data = json.load(file)

            session_id = file_path.stem.removeprefix("chat_")
            if isinstance(data, dict):
                session_id = data.get("session_id", session_id)
                title = data.get("title")
                title_source = data.get("title_source")
                persona = data.get("persona") or DEFAULT_PERSONA
                created_at = data.get("created_at") or self._now()
                updated_at = data.get("updated_at") or created_at
                messages = data.get("messages", [])
            else:
                title = self._create_title_from_messages(data)
                title_source = "fallback" if title else None
                persona = DEFAULT_PERSONA
                created_at = self._now()
                updated_at = created_at
                messages = data

            with self._connect() as connection:
                exists = connection.execute(
                    "SELECT 1 FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if exists:
                    continue

                connection.execute(
                    """
                    INSERT INTO sessions (
                        session_id, title, title_source, persona, pinned, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        title,
                        title_source,
                        persona,
                        0,
                        created_at,
                        updated_at,
                    ),
                )

                for message in messages:
                    connection.execute(
                        """
                        INSERT INTO messages (session_id, role, content, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            session_id,
                            message.get("role", "user"),
                            message.get("content", ""),
                            message.get("created_at") or self._now(),
                        ),
                    )
