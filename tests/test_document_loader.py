from StreamMind.core.document_loader import (
    build_document_context,
    extract_uploaded_file,
    save_original_uploaded_file,
    score_document_sections,
    split_document_sections,
)


class FakeUpload:
    def __init__(self, name, content):
        self.name = name
        self._content = content
        self.size = len(content)

    def getvalue(self):
        return self._content


def test_extract_uploaded_text_file():
    uploaded_file = FakeUpload("notes.txt", b"hello document")

    document = extract_uploaded_file(uploaded_file)

    assert document["name"] == "notes.txt"
    assert document["type"] == "txt"
    assert document["text"] == "hello document"
    assert document["summary"] == "hello document"
    assert document["sections"][0]["summary"] == "hello document"


def test_save_original_uploaded_file_uses_safe_session_folder(tmp_path):
    uploaded_file = FakeUpload("../notes.txt", b"hello document")

    stored_file = save_original_uploaded_file("session/one", uploaded_file, upload_dir=tmp_path)

    assert stored_file["original_name"] == "../notes.txt"
    assert stored_file["stored_name"].endswith("_notes.txt")
    assert stored_file["size"] == len(b"hello document")
    assert ".." not in stored_file["file_path"]
    assert "session_one" in stored_file["file_path"]
    assert (tmp_path / "session_one" / stored_file["stored_name"]).read_bytes() == b"hello document"


def test_split_document_sections_uses_markdown_headings():
    sections = split_document_sections("# Intro\nHello\n## Details\nMore text")

    assert [section["heading"] for section in sections] == ["Intro", "Details"]
    assert sections[0]["summary"] == "Hello"


def test_build_document_context_limits_content():
    documents = [
        {
            "name": "long.txt",
            "text": "abcdef",
        }
    ]

    context = build_document_context(documents, max_chars=80)

    assert "Document: long.txt" in context
    assert "abcdef" in context


def test_build_document_context_retrieves_relevant_section():
    documents = [
        {
            "name": "notes.md",
            "sections": [
                {
                    "heading": "Billing",
                    "content": "Invoices are paid with net thirty terms.",
                    "summary": "Payment terms.",
                },
                {
                    "heading": "Deployment",
                    "content": "The service is deployed with Docker and Uvicorn.",
                    "summary": "Deployment notes.",
                },
            ],
        }
    ]

    context = build_document_context(documents, query="How do I deploy the service?")

    assert "Deployment" in context
    assert "Billing" not in context


def test_score_document_sections_prefers_matching_heading():
    sections = [
        {"heading": "Billing", "content": "Docker is mentioned once.", "summary": ""},
        {"heading": "Docker", "content": "Container deployment notes.", "summary": ""},
    ]

    scored = score_document_sections(sections, "Docker")

    assert scored[0][1]["heading"] == "Docker"
