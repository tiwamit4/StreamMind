"""Chat message persistence and model-history preparation."""

from StreamMind.config import MAX_HISTORY_MESSAGES


class MessageRepositoryMixin:
    def _row_to_message(self, row):
        return {
            "id": row["id"],
            "role": row["role"],
            "content": row["content"],
            "created_at": row["created_at"],
        }

    def _get_messages(self, connection, session_id):
        rows = connection.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()
        return [self._row_to_message(row) for row in rows]

    def _prepare_messages_for_groq(
        self,
        messages,
        max_history_messages=MAX_HISTORY_MESSAGES,
        chat_summary=None,
    ):
        system_messages = [message for message in messages if message.get("role") == "system"]
        chat_messages = [message for message in messages if message.get("role") != "system"]
        summary_messages = []
        if chat_summary:
            summary_messages.append(
                {
                    "role": "system",
                    "content": (
                        "Summary of earlier chat history. Use it as background context; "
                        "the full older messages were summarized to save tokens.\n\n"
                        f"{chat_summary}"
                    ),
                }
            )
        limited_messages = system_messages[:1] + summary_messages + chat_messages[-max_history_messages:]
        return [
            {
                "role": message["role"],
                "content": message["content"],
            }
            for message in limited_messages
        ]

    def get_messages(self, session_id):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            self._touch_session(connection, session_id)
            return self._get_messages(connection, session_id)

    def get_groq_messages(self, session_id, max_history_messages=MAX_HISTORY_MESSAGES):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            self._touch_session(connection, session_id)
            row = connection.execute(
                "SELECT chat_summary FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            messages = self._get_messages(connection, session_id)
            return self._prepare_messages_for_groq(
                messages,
                max_history_messages,
                chat_summary=row["chat_summary"] if row else None,
            )

    def export_session_as_markdown(self, session_id):
        data = self.get_session(session_id)
        lines = [
            f"# {data['title']}",
            "",
            f"Session ID: `{data['session_id']}`",
            "",
        ]

        for message in data["messages"]:
            if message.get("role") == "system":
                continue

            role = message.get("role", "message").title()
            lines.extend(
                [
                    f"## {role}",
                    "",
                    message.get("content", ""),
                    "",
                ]
            )

        return "\n".join(lines).strip() + "\n"

    def export_session_as_text(self, session_id):
        data = self.get_session(session_id)
        lines = [
            data["title"],
            f"Session ID: {data['session_id']}",
            "",
        ]

        for message in data["messages"]:
            if message.get("role") == "system":
                continue

            role = message.get("role", "message").upper()
            lines.extend(
                [
                    f"{role}:",
                    message.get("content", ""),
                    "",
                ]
            )

        return "\n".join(lines).strip() + "\n"

    def get_last_user_message(self, session_id):
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT content
                FROM messages
                WHERE session_id = ? AND role = 'user'
                ORDER BY id DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            return row["content"] if row else None

    def get_old_messages_for_summary(self, session_id, keep_recent_messages=MAX_HISTORY_MESSAGES):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            summary_row = connection.execute(
                "SELECT chat_summary FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            rows = connection.execute(
                """
                SELECT id, role, content, created_at
                FROM messages
                WHERE session_id = ? AND role != 'system'
                ORDER BY id ASC
                """,
                (session_id,),
            ).fetchall()
            old_rows = rows[:-keep_recent_messages] if len(rows) > keep_recent_messages else []
            return {
                "chat_summary": summary_row["chat_summary"] if summary_row else None,
                "messages": [self._row_to_message(row) for row in old_rows],
            }

    def set_chat_summary_and_prune(self, session_id, summary, keep_recent_messages=MAX_HISTORY_MESSAGES):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            keep_boundary = connection.execute(
                """
                SELECT id
                FROM messages
                WHERE session_id = ? AND role != 'system'
                ORDER BY id DESC
                LIMIT 1 OFFSET ?
                """,
                (session_id, keep_recent_messages - 1),
            ).fetchone()
            if not keep_boundary:
                connection.execute(
                    "UPDATE sessions SET chat_summary = ?, updated_at = ? WHERE session_id = ?",
                    (summary, self._now(), session_id),
                )
                return 0

            deleted_count = connection.execute(
                """
                DELETE FROM messages
                WHERE session_id = ? AND role != 'system' AND id < ?
                """,
                (session_id, keep_boundary["id"]),
            ).rowcount
            connection.execute(
                "UPDATE sessions SET chat_summary = ?, updated_at = ? WHERE session_id = ?",
                (summary, self._now(), session_id),
            )
            return deleted_count

    def delete_last_assistant_message(self, session_id):
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT id
                FROM messages
                WHERE session_id = ? AND role = 'assistant'
                ORDER BY id DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if not row:
                return False

            connection.execute("DELETE FROM messages WHERE id = ?", (row["id"],))
            self._touch_session(connection, session_id)
            return True

    def update_last_user_message(self, session_id, content):
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT id
                FROM messages
                WHERE session_id = ? AND role = 'user'
                ORDER BY id DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if not row:
                return False

            connection.execute(
                "UPDATE messages SET content = ?, created_at = ? WHERE id = ?",
                (content, self._now(), row["id"]),
            )
            connection.execute(
                "DELETE FROM messages WHERE session_id = ? AND id > ?",
                (session_id, row["id"]),
            )
            self._touch_session(connection, session_id)
            return True

    def update_user_message(self, session_id, message_id, content):
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT id
                FROM messages
                WHERE session_id = ? AND id = ? AND role = 'user'
                """,
                (session_id, message_id),
            ).fetchone()
            if not row:
                return False

            connection.execute(
                "UPDATE messages SET content = ?, created_at = ? WHERE id = ?",
                (content, self._now(), message_id),
            )
            connection.execute(
                "DELETE FROM messages WHERE session_id = ? AND id > ?",
                (session_id, message_id),
            )
            self._touch_session(connection, session_id)
            return True

    def add_message(self, session_id, role, content):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)

            if role == "user":
                session = connection.execute(
                    "SELECT title FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if session and not session["title"]:
                    connection.execute(
                        """
                        UPDATE sessions
                        SET title = ?, title_source = ?
                        WHERE session_id = ?
                        """,
                        (self._create_title(content), "fallback", session_id),
                    )

            connection.execute(
                """
                INSERT INTO messages (session_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, content, self._now()),
            )
            self._touch_session(connection, session_id)
