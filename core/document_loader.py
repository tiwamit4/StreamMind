"""Document extraction helpers for uploaded chat files."""

import csv
import hashlib
from io import BytesIO, StringIO
from pathlib import Path
import re
import uuid

from StreamMind.config import DOCUMENT_UPLOAD_DIR

MAX_DOCUMENT_CONTEXT_CHARS = 16000
MAX_SUMMARY_WORDS = 45
MAX_SECTION_CHARS = 4000


def safe_path_part(value, fallback="file"):
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value or "").strip("._-")
    return cleaned or fallback


def save_original_uploaded_file(session_id, uploaded_file, upload_dir=None):
    upload_root = Path(upload_dir or DOCUMENT_UPLOAD_DIR)
    project_root = Path(__file__).resolve().parent.parent
    if not upload_root.is_absolute():
        upload_root = project_root / upload_root

    session_dir = upload_root / safe_path_part(session_id, "session")
    session_dir.mkdir(parents=True, exist_ok=True)

    original_name = uploaded_file.name or "uploaded-file"
    safe_name = safe_path_part(Path(original_name).name, "uploaded-file")
    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    file_path = session_dir / stored_name
    file_path.write_bytes(uploaded_file.getvalue())

    return {
        "original_name": original_name,
        "stored_name": stored_name,
        "file_path": str(file_path),
        "size": uploaded_file.size,
        "mime_type": getattr(uploaded_file, "type", None),
    }


def summarize_text(text, max_words=MAX_SUMMARY_WORDS):
    words = re.sub(r"\s+", " ", text).strip().split()
    summary = " ".join(words[:max_words])
    if len(words) > max_words:
        return f"{summary}..."
    return summary


def split_document_sections(text):
    lines = text.splitlines()
    sections = []
    current_heading = "Document"
    current_lines = []

    def add_section():
        content = "\n".join(current_lines).strip()
        if content:
            sections.append(
                {
                    "heading": current_heading,
                    "content": content,
                    "summary": summarize_text(content),
                }
            )

    for line in lines:
        stripped = line.strip()
        is_markdown_heading = stripped.startswith("#") and stripped.lstrip("#").strip()
        is_page_heading = stripped.startswith("[Page ") and stripped.endswith("]")
        if is_markdown_heading or is_page_heading:
            add_section()
            current_heading = stripped.lstrip("#").strip()
            current_lines = []
            continue

        current_lines.append(line)

    add_section()

    if not sections and text.strip():
        sections.append(
            {
                "heading": "Document",
                "content": text.strip(),
                "summary": summarize_text(text),
            }
        )

    chunked_sections = []
    for section in sections:
        content = section["content"]
        if len(content) <= MAX_SECTION_CHARS:
            chunked_sections.append(section)
            continue

        for chunk_index, start in enumerate(range(0, len(content), MAX_SECTION_CHARS), start=1):
            chunk = content[start : start + MAX_SECTION_CHARS].strip()
            if chunk:
                chunked_sections.append(
                    {
                        "heading": f"{section['heading']} Part {chunk_index}",
                        "content": chunk,
                        "summary": summarize_text(chunk),
                    }
                )

    return chunked_sections


def decode_text_file(uploaded_file):
    raw_bytes = uploaded_file.getvalue()
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("latin-1", errors="replace")


def extract_csv_text(uploaded_file):
    text = decode_text_file(uploaded_file)
    reader = csv.reader(StringIO(text))
    rows = []
    for row_index, row in enumerate(reader):
        rows.append(" | ".join(row))
        if row_index >= 250:
            rows.append("[CSV truncated after 251 rows]")
            break
    return "\n".join(rows)


def extract_pdf_text(uploaded_file):
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Install pypdf to read PDF files: pip install pypdf") from exc

    reader = PdfReader(BytesIO(uploaded_file.getvalue()))
    pages = []
    for page_number, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text() or ""
        if page_text.strip():
            pages.append(f"[Page {page_number}]\n{page_text}")
    return "\n\n".join(pages)


def extract_uploaded_file(uploaded_file):
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix in {".txt", ".md"}:
        text = decode_text_file(uploaded_file)
    elif suffix == ".csv":
        text = extract_csv_text(uploaded_file)
    elif suffix == ".pdf":
        text = extract_pdf_text(uploaded_file)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")

    text = text.strip()
    file_hash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
    sections = split_document_sections(text)

    return {
        "id": f"{uploaded_file.name}-{uploaded_file.size}-{file_hash[:12]}",
        "name": uploaded_file.name,
        "type": suffix.lstrip("."),
        "text": text,
        "summary": summarize_text(text),
        "sections": sections,
    }


def score_document_sections(sections, query=None):
    if not query:
        return [(0, section) for section in sections]

    query_terms = {
        term
        for term in re.findall(r"[A-Za-z0-9]+", query.lower())
        if len(term) > 2
    }
    scored_sections = []
    for section in sections:
        heading = section.get("heading", "").lower()
        content = section.get("content", "").lower()
        summary = section.get("summary", "").lower()
        score = 0
        for term in query_terms:
            if term in heading:
                score += 5
            if term in summary:
                score += 3
            if term in content:
                score += 1
        scored_sections.append((score, section))

    return sorted(scored_sections, key=lambda item: item[0], reverse=True)


def build_document_context(documents, query=None, max_chars=MAX_DOCUMENT_CONTEXT_CHARS):
    if not documents:
        return None

    sections = []
    remaining_chars = max_chars
    for document in documents:
        if remaining_chars <= 0:
            break

        header = f"Document: {document['name']}\n"
        summary = document.get("summary") or summarize_text(document.get("text", ""))
        section_summaries = []
        scored_sections = score_document_sections(document.get("sections", []), query)
        selected_sections = [
            section
            for score, section in scored_sections
            if not query or score > 0
        ]
        if not selected_sections and document.get("sections"):
            selected_sections = [section for _, section in scored_sections[:3]]

        for section in selected_sections:
            section_summaries.append(
                f"- {section.get('heading', 'Section')}: {section.get('summary', '')}"
            )

        metadata = f"{header}Summary: {summary}"
        if section_summaries:
            metadata = f"{metadata}\nSection summaries:\n" + "\n".join(section_summaries)

        content_parts = [metadata]
        for section in selected_sections:
            section_content = section.get("content", "")
            if section_content:
                content_parts.append(
                    f"Section: {section.get('heading', 'Section')}\n{section_content}"
                )

        content = "\n\n".join(content_parts)[:remaining_chars]
        sections.append(content)
        remaining_chars -= len(content)

    return "\n\n---\n\n".join(sections)
