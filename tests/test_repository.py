import json

from StreamMind.db.repository import ChatHistoryRepository


def test_repository_creates_session_file_with_title(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)

    repo.add_message("session/one", "user", "How do I stream Groq responses?")

    data = repo.get_session("session/one")

    assert data["session_id"] == "session/one"
    assert data["title"] == "How do I stream Groq"
    assert data["title_source"] == "fallback"
    assert data["messages"][0]["role"] == "system"
    assert data["messages"][1]["role"] == "user"
    assert data["messages"][1]["created_at"]
    assert (tmp_path / "chat.db").exists()


def test_groq_messages_strip_metadata(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "hello")
    repo.add_message("session-one", "assistant", "hi")

    messages = repo.get_groq_messages("session-one")

    assert messages == [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
    ]


def test_groq_messages_respect_history_limit(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "first")
    repo.add_message("session-one", "assistant", "first answer")
    repo.add_message("session-one", "user", "second")
    repo.add_message("session-one", "assistant", "second answer")

    messages = repo.get_groq_messages("session-one", max_history_messages=2)

    assert messages == [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "second"},
        {"role": "assistant", "content": "second answer"},
    ]


def test_groq_messages_include_summary_before_recent_messages(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    for index in range(6):
        repo.add_message("session-one", "user", f"question {index}")
        repo.add_message("session-one", "assistant", f"answer {index}")

    deleted_count = repo.set_chat_summary_and_prune(
        "session-one",
        "Earlier conversation summary",
        keep_recent_messages=10,
    )
    messages = repo.get_groq_messages("session-one", max_history_messages=10)

    assert deleted_count == 2
    assert messages[0] == {"role": "system", "content": "You are a helpful assistant."}
    assert messages[1]["role"] == "system"
    assert "Earlier conversation summary" in messages[1]["content"]
    assert len([message for message in messages if message["role"] != "system"]) == 10
    assert messages[2]["content"] == "question 1"


def test_chat_summary_pruning_does_not_delete_documents(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_document(
        "session-one",
        {
            "id": "doc-key",
            "name": "notes.txt",
            "type": "txt",
            "text": "document text",
            "summary": "document summary",
            "sections": [],
        },
    )
    for index in range(6):
        repo.add_message("session-one", "user", f"question {index}")
        repo.add_message("session-one", "assistant", f"answer {index}")

    repo.set_chat_summary_and_prune(
        "session-one",
        "Earlier conversation summary",
        keep_recent_messages=10,
    )

    documents = repo.list_documents("session-one")
    assert documents[0]["name"] == "notes.txt"
    assert documents[0]["summary"] == "document summary"


def test_list_rename_and_delete_session(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "hello")

    sessions = repo.list_sessions()
    assert sessions[0]["session_id"] == "session-one"

    session = repo.rename_session("session-one", "Better title")
    assert session["title"] == "Better title"
    assert session["title_source"] == "manual"

    assert repo.delete_session("session-one") is True
    assert repo.delete_session("session-one") is False


def test_pinned_sessions_list_first(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("regular-chat", "user", "regular")
    repo.add_message("important-chat", "user", "important")

    pinned_session = repo.set_session_pinned("important-chat", True)
    sessions = repo.list_sessions()

    assert pinned_session["pinned"] is True
    assert sessions[0]["session_id"] == "important-chat"
    assert sessions[0]["pinned"] is True


def test_llm_title_source_marks_session_complete(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "hello")

    assert repo.should_generate_title("session-one") is True

    repo.rename_session("session-one", "Greeting", title_source="llm")

    assert repo.should_generate_title("session-one") is False
    assert repo.get_first_user_message("session-one") == "hello"


def test_search_sessions_matches_title_and_messages(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("space-chat", "user", "Tell me about galaxies")
    repo.add_message("food-chat", "user", "Tell me about pasta")

    title_matches = repo.search_sessions("galaxies")
    message_matches = repo.search_sessions("pasta")

    assert [session["session_id"] for session in title_matches] == ["space-chat"]
    assert [session["session_id"] for session in message_matches] == ["food-chat"]


def test_repository_stores_documents_with_section_summaries(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    document = {
        "id": "doc-key",
        "name": "notes.md",
        "type": "md",
        "stored_name": "stored-notes.md",
        "file_path": str(tmp_path / "stored-notes.md"),
        "mime_type": "text/markdown",
        "size": 35,
        "text": "# Intro\nVector search stores chunks.",
        "summary": "Vector search notes",
        "sections": [
            {
                "heading": "Intro",
                "content": "Vector search stores chunks.",
                "summary": "Vector search stores chunks.",
            }
        ],
    }

    saved_document = repo.add_document("session-one", document)
    documents = repo.list_documents("session-one")

    assert saved_document["name"] == "notes.md"
    assert saved_document["stored_name"] == "stored-notes.md"
    assert saved_document["file_path"] == str(tmp_path / "stored-notes.md")
    assert saved_document["mime_type"] == "text/markdown"
    assert saved_document["size"] == 35
    assert documents[0]["summary"] == "Vector search notes"
    assert documents[0]["sections"][0]["heading"] == "Intro"
    assert documents[0]["sections"][0]["summary"] == "Vector search stores chunks."


def test_search_sessions_matches_document_name_and_summary(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("doc-chat", "user", "read this")
    repo.add_document(
        "doc-chat",
        {
            "id": "doc-key",
            "name": "rag-notes.md",
            "type": "md",
            "text": "Embeddings and vector retrieval",
            "summary": "Embeddings and vector retrieval",
            "sections": [],
        },
    )

    name_matches = repo.search_sessions("rag-notes")
    summary_matches = repo.search_sessions("retrieval")

    assert [session["session_id"] for session in name_matches] == ["doc-chat"]
    assert [session["session_id"] for session in summary_matches] == ["doc-chat"]


def test_delete_session_documents_removes_documents(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    stored_file = tmp_path / "uploads" / "session-one" / "notes.txt"
    stored_file.parent.mkdir(parents=True)
    stored_file.write_text("hello", encoding="utf-8")
    repo.add_document(
        "session-one",
        {
            "id": "doc-key",
            "name": "notes.txt",
            "type": "txt",
            "stored_name": "notes.txt",
            "file_path": str(stored_file),
            "mime_type": "text/plain",
            "size": 5,
            "text": "hello",
            "summary": "hello",
            "sections": [
                {
                    "heading": "Document",
                    "content": "hello",
                    "summary": "hello",
                }
            ],
        },
    )

    assert repo.delete_session_documents("session-one") == 1
    assert repo.list_documents("session-one") == []
    assert not stored_file.exists()


def test_export_session_as_markdown_and_text(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "hello")
    repo.add_message("session-one", "assistant", "hi")

    markdown = repo.export_session_as_markdown("session-one")
    text = repo.export_session_as_text("session-one")

    assert "# hello" in markdown
    assert "## User" in markdown
    assert "hello" in markdown
    assert "USER:" in text
    assert "ASSISTANT:" in text


def test_delete_last_assistant_message(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "hello")
    repo.add_message("session-one", "assistant", "hi")

    assert repo.delete_last_assistant_message("session-one") is True

    messages = repo.get_messages("session-one")
    assert [message["role"] for message in messages] == ["system", "user"]
    assert repo.delete_last_assistant_message("session-one") is False


def test_update_last_user_message_removes_later_messages(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "hello")
    repo.add_message("session-one", "assistant", "hi")

    assert repo.update_last_user_message("session-one", "hello again") is True

    messages = repo.get_messages("session-one")
    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[-1]["content"] == "hello again"


def test_update_selected_user_message_removes_later_messages(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "first question")
    repo.add_message("session-one", "assistant", "first answer")
    repo.add_message("session-one", "user", "second question")

    first_question = repo.get_messages("session-one")[1]

    assert repo.update_user_message(
        "session-one",
        first_question["id"],
        "updated first question",
    ) is True

    messages = repo.get_messages("session-one")
    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[-1]["content"] == "updated first question"


def test_repository_migrates_existing_json_history(tmp_path):
    file_path = tmp_path / "chat_old-session.json"
    file_path.write_text(
        json.dumps(
            {
                "session_id": "old-session",
                "title": "Old Chat",
                "title_source": "fallback",
                "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a helpful assistant.",
                        "created_at": "2026-01-01T00:00:00+00:00",
                    },
                    {
                        "role": "user",
                        "content": "hello from json",
                        "created_at": "2026-01-01T00:00:00+00:00",
                    },
                ],
            }
        )
    )

    repo = ChatHistoryRepository(history_dir=tmp_path)
    session = repo.get_session("old-session")

    assert session["title"] == "Old Chat"
    assert session["messages"][-1]["content"] == "hello from json"


def test_set_session_persona_updates_system_prompt(tmp_path):
    repo = ChatHistoryRepository(history_dir=tmp_path)
    repo.add_message("session-one", "user", "help me code")

    session = repo.set_session_persona("session-one", "Coding tutor")
    messages = repo.get_groq_messages("session-one")

    assert session["persona"] == "Coding tutor"
    assert "coding tutor" in messages[0]["content"].lower()
