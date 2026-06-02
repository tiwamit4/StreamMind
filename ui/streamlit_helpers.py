"""Reusable Streamlit helper functions for the chat UI."""

import logging
import re
import uuid
# pyrefly: ignore [missing-import]
import streamlit as st

from StreamMind.prompt.prompt import DEFAULT_PERSONA
from StreamMind.ui.api_client import StreamMindApiClient

logger = logging.getLogger(__name__)


@st.cache_resource
def get_api_client():
    logger.info("Initializing StreamMind API client for Streamlit.")
    return StreamMindApiClient()


def get_session_documents(api_client):
    return api_client.list_documents(st.session_state.session_id)


def add_uploaded_documents(api_client, uploaded_files):
    existing_ids = {
        document["document_key"]
        for document in get_session_documents(api_client)
    }
    added_count = 0

    for uploaded_file in uploaded_files:
        try:
            result = api_client.upload_document(st.session_state.session_id, uploaded_file)
            document = result["document"]
            if document["id"] in existing_ids:
                continue
            existing_ids.add(document["id"])
            added_count += 1
        except Exception as exc:
            logger.exception("Failed to upload document %s: %s", uploaded_file.name, exc)
            st.warning(f"Could not upload {uploaded_file.name}: {exc}")

    if added_count:
        logger.info(
            "Added %s document(s) for session_id=%s",
            added_count,
            st.session_state.session_id,
        )


def stream_answer(api_client, question):
    logger.info("Streaming answer for session_id=%s", st.session_state.session_id)
    yield from api_client.stream_answer(
        st.session_state.session_id,
        question,
        web_search=st.session_state.get("web_search_enabled", False),
        persona=st.session_state.get("persona", DEFAULT_PERSONA),
    )


def stream_regenerated_answer(api_client):
    logger.info("Regenerating answer for session_id=%s", st.session_state.session_id)
    yield from api_client.regenerate_answer(
        st.session_state.session_id,
        web_search=st.session_state.get("web_search_enabled", False),
        persona=st.session_state.get("persona", DEFAULT_PERSONA),
    )


def stream_edited_answer(api_client, message_id, question):
    logger.info(
        "Streaming edited answer for session_id=%s message_id=%s",
        st.session_state.session_id,
        message_id,
    )
    yield from api_client.edit_message_and_stream(
        st.session_state.session_id,
        message_id,
        question,
        web_search=st.session_state.get("web_search_enabled", False),
        persona=st.session_state.get("persona", DEFAULT_PERSONA),
    )


def render_stream(token_stream):
    st.session_state.stop_generation = False
    stop_slot = st.empty()
    output_slot = st.empty()
    answer = ""

    if stop_slot.button("Stop generating", key=f"stop-{uuid.uuid4()}"):
        st.session_state.stop_generation = True

    for token in token_stream:
        if st.session_state.get("stop_generation"):
            logger.info("Stopped generation for session_id=%s", st.session_state.session_id)
            break

        answer += token
        output_slot.markdown(answer)

    stop_slot.empty()
    st.session_state.stop_generation = False


def render_web_sources(api_client):
    sources = getattr(api_client, "last_web_sources", [])
    if not sources:
        return

    with st.expander("Sources"):
        for index, source in enumerate(sources, start=1):
            title = source.get("title") or source.get("url")
            date = source.get("published_date")
            label = f"{index}. {title}"
            if date:
                label = f"{label} ({date})"
            st.markdown(f"[{label}]({source['url']})")


def start_new_chat():
    st.session_state.session_id = str(uuid.uuid4())
    logger.info("Created new chat session_id=%s", st.session_state.session_id)


def select_chat(session_id):
    st.session_state.session_id = session_id
    logger.info("Selected chat session_id=%s", session_id)


def delete_current_chat(api_client):
    logger.info("Deleting chat session_id=%s", st.session_state.session_id)
    api_client.delete_history(st.session_state.session_id)
    start_new_chat()


def toggle_chat_pin(api_client, session):
    session_id = session["session_id"]
    pinned = not session.get("pinned", False)
    api_client.set_pinned(session_id, pinned)
    logger.info("Set pinned=%s for session_id=%s", pinned, session_id)


def request_regenerate_answer():
    st.session_state.pending_chat_action = {
        "type": "regenerate",
        "session_id": st.session_state.session_id,
    }
    logger.info("Requested answer regeneration for session_id=%s", st.session_state.session_id)


def request_edit_user_message(message, question):
    st.session_state.pending_chat_action = {
        "type": "edit_user_message",
        "session_id": st.session_state.session_id,
        "message_id": message["id"],
        "question": question,
    }
    logger.info(
        "Requested user-message edit for session_id=%s message_id=%s",
        st.session_state.session_id,
        message["id"],
    )


def create_export_file_name(current_session, extension):
    title = current_session["title"].lower()
    safe_title = re.sub(r"[^a-z0-9]+", "-", title).strip("-")
    safe_title = safe_title or current_session["session_id"]
    return f"{safe_title}.{extension}"


def export_session_as_markdown(current_session):
    lines = [
        f"# {current_session['title']}",
        "",
        f"Session ID: `{current_session['session_id']}`",
        "",
    ]
    for message in current_session.get("messages", []):
        if message.get("role") == "system":
            continue
        lines.extend(
            [
                f"## {message.get('role', 'message').title()}",
                "",
                message.get("content", ""),
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def export_session_as_text(current_session):
    lines = [
        current_session["title"],
        f"Session ID: {current_session['session_id']}",
        "",
    ]
    for message in current_session.get("messages", []):
        if message.get("role") == "system":
            continue
        lines.extend(
            [
                f"{message.get('role', 'message').upper()}:",
                message.get("content", ""),
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def improve_fallback_titles(api_client, sessions):
    attempted_session_ids = st.session_state.setdefault("title_attempted_session_ids", set())
    fallback_session_ids = [
        session["session_id"]
        for session in sessions
        if session.get("title_source") != "llm"
        and session["session_id"] not in attempted_session_ids
    ]

    if not fallback_session_ids:
        return False

    logger.info("Improving %s fallback chat titles.", len(fallback_session_ids))
    for session_id in fallback_session_ids:
        attempted_session_ids.add(session_id)
    try:
        api_client.improve_titles()
    except Exception as exc:
        logger.exception("Failed to improve chat titles: %s", exc)
        return False

    return True
