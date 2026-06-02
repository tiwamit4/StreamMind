"""Document persistence operations."""

from pathlib import Path


class DocumentRepositoryMixin:
    def _delete_document_files(self, file_paths):
        for file_path in file_paths:
            if not file_path:
                continue
            try:
                Path(file_path).unlink(missing_ok=True)
            except OSError:
                pass

    def _get_document_sections(self, connection, document_id):
        rows = connection.execute(
            """
            SELECT id, chunk_index, heading, content, summary, created_at
            FROM document_sections
            WHERE document_id = ?
            ORDER BY chunk_index ASC
            """,
            (document_id,),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "chunk_index": row["chunk_index"],
                "heading": row["heading"],
                "content": row["content"],
                "summary": row["summary"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def _row_to_document(self, connection, row):
        return {
            "id": row["id"],
            "document_key": row["document_key"],
            "name": row["name"],
            "type": row["file_type"],
            "stored_name": row["stored_name"],
            "file_path": row["file_path"],
            "mime_type": row["mime_type"],
            "size": row["size"],
            "text": row["text"],
            "summary": row["summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "sections": self._get_document_sections(connection, row["id"]),
        }

    def add_document(self, session_id, document):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            now = self._now()
            existing_row = connection.execute(
                """
                SELECT file_path
                FROM documents
                WHERE session_id = ? AND document_key = ?
                """,
                (session_id, document["id"]),
            ).fetchone()
            existing_file_path = existing_row["file_path"] if existing_row else None
            connection.execute(
                """
                INSERT INTO documents (
                    session_id, document_key, name, file_type, stored_name, file_path,
                    mime_type, size, text, summary, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id, document_key) DO UPDATE SET
                    name = excluded.name,
                    file_type = excluded.file_type,
                    stored_name = excluded.stored_name,
                    file_path = excluded.file_path,
                    mime_type = excluded.mime_type,
                    size = excluded.size,
                    text = excluded.text,
                    summary = excluded.summary,
                    updated_at = excluded.updated_at
                """,
                (
                    session_id,
                    document["id"],
                    document["name"],
                    document["type"],
                    document.get("stored_name"),
                    document.get("file_path"),
                    document.get("mime_type"),
                    document.get("size"),
                    document["text"],
                    document.get("summary"),
                    now,
                    now,
                ),
            )
            row = connection.execute(
                """
                SELECT id
                FROM documents
                WHERE session_id = ? AND document_key = ?
                """,
                (session_id, document["id"]),
            ).fetchone()
            document_id = row["id"]
            connection.execute(
                "DELETE FROM document_sections WHERE document_id = ?",
                (document_id,),
            )
            for chunk_index, section in enumerate(document.get("sections", []), start=1):
                connection.execute(
                    """
                    INSERT INTO document_sections (
                        document_id, chunk_index, heading, content, summary, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        document_id,
                        chunk_index,
                        section.get("heading") or "Document",
                        section.get("content") or "",
                        section.get("summary"),
                        now,
                    ),
                )
            self._touch_session(connection, session_id)
            if existing_file_path and existing_file_path != document.get("file_path"):
                self._delete_document_files([existing_file_path])
            row = connection.execute(
                """
                SELECT id, document_key, name, file_type, stored_name, file_path,
                       mime_type, size, text, summary, created_at, updated_at
                FROM documents
                WHERE id = ?
                """,
                (document_id,),
            ).fetchone()
            return self._row_to_document(connection, row)

    def list_documents(self, session_id):
        with self._lock, self._connect() as connection:
            self._ensure_session(connection, session_id)
            rows = connection.execute(
                """
                SELECT id, document_key, name, file_type, stored_name, file_path,
                       mime_type, size, text, summary, created_at, updated_at
                FROM documents
                WHERE session_id = ?
                ORDER BY updated_at DESC, id DESC
                """,
                (session_id,),
            ).fetchall()
            return [self._row_to_document(connection, row) for row in rows]

    def delete_session_documents(self, session_id):
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT id, file_path FROM documents WHERE session_id = ?",
                (session_id,),
            ).fetchall()
            document_ids = [row["id"] for row in rows]
            file_paths = [row["file_path"] for row in rows]
            for document_id in document_ids:
                connection.execute(
                    "DELETE FROM document_sections WHERE document_id = ?",
                    (document_id,),
                )
            connection.execute("DELETE FROM documents WHERE session_id = ?", (session_id,))
            if document_ids:
                self._touch_session(connection, session_id)
            self._delete_document_files(file_paths)
            return len(document_ids)
