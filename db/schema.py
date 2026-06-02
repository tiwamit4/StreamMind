"""SQLite schema creation and migrations."""


class SchemaMixin:
    def _initialize_database(self):
        self.history_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT,
                    title_source TEXT,
                    persona TEXT,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    chat_summary TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(sessions)").fetchall()
            }
            if "persona" not in columns:
                connection.execute("ALTER TABLE sessions ADD COLUMN persona TEXT")
            if "pinned" not in columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0"
                )
            if "chat_summary" not in columns:
                connection.execute("ALTER TABLE sessions ADD COLUMN chat_summary TEXT")

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                    ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_session_id_id
                ON messages (session_id, id)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    document_key TEXT NOT NULL,
                    name TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    stored_name TEXT,
                    file_path TEXT,
                    mime_type TEXT,
                    size INTEGER,
                    text TEXT NOT NULL,
                    summary TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE (session_id, document_key),
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                    ON DELETE CASCADE
                )
                """
            )
            document_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(documents)").fetchall()
            }
            if "stored_name" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN stored_name TEXT")
            if "file_path" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN file_path TEXT")
            if "mime_type" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN mime_type TEXT")
            if "size" not in document_columns:
                connection.execute("ALTER TABLE documents ADD COLUMN size INTEGER")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS document_sections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    heading TEXT NOT NULL,
                    content TEXT NOT NULL,
                    summary TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id)
                    ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_documents_session_id
                ON documents (session_id, updated_at)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_document_sections_document_id
                ON document_sections (document_id, chunk_index)
                """
            )
