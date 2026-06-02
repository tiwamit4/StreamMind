"""Chat session persistence operations."""

from StreamMind.prompt.prompt import DEFAULT_CHAT_TITLE, DEFAULT_PERSONA


class SessionRepositoryMixin:
    def get_session(self, session_id):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            self._touch_session(connection, session_id)
            row = connection.execute(
                """
                SELECT session_id, title, title_source, persona, pinned, chat_summary, created_at, updated_at
                FROM sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

            return {
                "session_id": row["session_id"],
                "title": row["title"] or DEFAULT_CHAT_TITLE,
                "title_source": row["title_source"],
                "persona": row["persona"] or DEFAULT_PERSONA,
                "pinned": bool(row["pinned"]),
                "chat_summary": row["chat_summary"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "messages": self._get_messages(connection, session_id),
            }

    def session_exists(self, session_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return row is not None

    def get_title(self, session_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT title FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return row["title"] if row else None

    def should_generate_title(self, session_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT title_source FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return row is None or row["title_source"] != "llm"

    def get_first_user_message(self, session_id):
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT content
                FROM messages
                WHERE session_id = ? AND role = 'user'
                ORDER BY id ASC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            return row["content"] if row else None

    def list_sessions(self):
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    sessions.session_id,
                    sessions.title,
                    sessions.title_source,
                    sessions.persona,
                    sessions.pinned,
                    sessions.chat_summary,
                    sessions.created_at,
                    sessions.updated_at,
                    COUNT(messages.id) AS message_count
                FROM sessions
                LEFT JOIN messages ON messages.session_id = sessions.session_id
                GROUP BY sessions.session_id
                ORDER BY sessions.pinned DESC, sessions.updated_at DESC
                """
            ).fetchall()

            return [self._row_to_session(row) for row in rows]

    def search_sessions(self, query):
        query = query.strip()
        if not query:
            return self.list_sessions()

        like_query = f"%{query.lower()}%"
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    sessions.session_id,
                    sessions.title,
                    sessions.title_source,
                    sessions.persona,
                    sessions.pinned,
                    sessions.chat_summary,
                    sessions.created_at,
                    sessions.updated_at,
                    COUNT(messages.id) AS message_count
                FROM sessions
                LEFT JOIN messages ON messages.session_id = sessions.session_id
                WHERE LOWER(COALESCE(sessions.title, '')) LIKE ?
                   OR EXISTS (
                        SELECT 1
                        FROM messages search_messages
                        WHERE search_messages.session_id = sessions.session_id
                          AND search_messages.role != 'system'
                          AND LOWER(search_messages.content) LIKE ?
                   )
                   OR EXISTS (
                        SELECT 1
                        FROM documents search_documents
                        WHERE search_documents.session_id = sessions.session_id
                          AND (
                            LOWER(search_documents.name) LIKE ?
                            OR LOWER(COALESCE(search_documents.summary, '')) LIKE ?
                          )
                   )
                GROUP BY sessions.session_id
                ORDER BY sessions.pinned DESC, sessions.updated_at DESC
                """,
                (like_query, like_query, like_query, like_query),
            ).fetchall()

            return [self._row_to_session(row) for row in rows]

    def _row_to_session(self, row):
        return {
            "session_id": row["session_id"],
            "title": row["title"] or DEFAULT_CHAT_TITLE,
            "title_source": row["title_source"],
            "persona": row["persona"] or DEFAULT_PERSONA,
            "pinned": bool(row["pinned"]),
            "chat_summary": row["chat_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "message_count": row["message_count"],
        }

    def delete_session(self, session_id):
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not row:
                return False

            document_rows = connection.execute(
                "SELECT file_path FROM documents WHERE session_id = ?",
                (session_id,),
            ).fetchall()
            file_paths = [document["file_path"] for document in document_rows]
            connection.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            connection.execute(
                """
                DELETE FROM document_sections
                WHERE document_id IN (
                    SELECT id FROM documents WHERE session_id = ?
                )
                """,
                (session_id,),
            )
            connection.execute("DELETE FROM documents WHERE session_id = ?", (session_id,))
            connection.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            self._delete_document_files(file_paths)
            return True

    def cleanup_empty_sessions(self, active_session_id=None):
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT session_id
                FROM sessions
                WHERE (? IS NULL OR session_id != ?)
                  AND NOT EXISTS (
                    SELECT 1
                    FROM messages
                    WHERE messages.session_id = sessions.session_id
                      AND messages.role = 'user'
                  )
                """,
                (active_session_id, active_session_id),
            ).fetchall()
            session_ids = [row["session_id"] for row in rows]
            file_paths = []
            for session_id in session_ids:
                document_rows = connection.execute(
                    "SELECT file_path FROM documents WHERE session_id = ?",
                    (session_id,),
                ).fetchall()
                file_paths.extend(document["file_path"] for document in document_rows)
                connection.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
                connection.execute(
                    """
                    DELETE FROM document_sections
                    WHERE document_id IN (
                        SELECT id FROM documents WHERE session_id = ?
                    )
                    """,
                    (session_id,),
                )
                connection.execute("DELETE FROM documents WHERE session_id = ?", (session_id,))
                connection.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            self._delete_document_files(file_paths)
            return len(session_ids)

    def rename_session(self, session_id, title, title_source="manual"):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            connection.execute(
                """
                UPDATE sessions
                SET title = ?, title_source = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (self._create_title(title), title_source, self._now(), session_id),
            )

            row = self._get_session_row(connection, session_id)
            return self._session_with_messages(connection, row, session_id)

    def set_session_persona(self, session_id, persona):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            prompt = self._get_persona_prompt(persona)
            now = self._now()
            connection.execute(
                """
                UPDATE sessions
                SET persona = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (persona, now, session_id),
            )
            system_message = connection.execute(
                """
                SELECT id
                FROM messages
                WHERE session_id = ? AND role = 'system'
                ORDER BY id ASC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if system_message:
                connection.execute(
                    "UPDATE messages SET content = ?, created_at = ? WHERE id = ?",
                    (prompt, now, system_message["id"]),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO messages (session_id, role, content, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (session_id, "system", prompt, now),
                )

            row = self._get_session_row(connection, session_id)
            return self._session_with_messages(connection, row, session_id)

    def set_session_pinned(self, session_id, pinned):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            connection.execute(
                """
                UPDATE sessions
                SET pinned = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (1 if pinned else 0, self._now(), session_id),
            )
            row = self._get_session_row(connection, session_id)
            return self._session_with_messages(connection, row, session_id)

    def _get_session_row(self, connection, session_id):
        return connection.execute(
            """
            SELECT session_id, title, title_source, persona, pinned, chat_summary, created_at, updated_at
            FROM sessions
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()

    def _session_with_messages(self, connection, row, session_id):
        return {
            "session_id": row["session_id"],
            "title": row["title"] or DEFAULT_CHAT_TITLE,
            "title_source": row["title_source"],
            "persona": row["persona"] or DEFAULT_PERSONA,
            "pinned": bool(row["pinned"]),
            "chat_summary": row["chat_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "messages": self._get_messages(connection, session_id),
        }
