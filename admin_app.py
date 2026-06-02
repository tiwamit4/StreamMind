"""Streamlit admin dashboard for inspecting StreamMind data."""

import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from StreamMind.config import (
    MAX_HISTORY_MESSAGES,
    MAX_TOKENS,
    MODEL_NAME,
    MODEL_OPTIONS,
    TEMPERATURE,
)
from StreamMind.ui.streamlit_helpers import get_api_client


st.set_page_config(
    page_title="StreamMind Admin",
    page_icon=":material/admin_panel_settings:",
    layout="wide",
)


def ensure_backend(api_client):
    if api_client.is_available():
        return

    if not api_client.can_start_local_server():
        st.error("StreamMind API is not running.")
        st.caption(f"Admin is trying to connect to: {api_client.base_url}")
        st.stop()

    with st.spinner("Starting StreamMind API backend..."):
        api_client.start_local_server()
        if not api_client.wait_until_available():
            st.error("StreamMind API did not start in time.")
            st.caption(f"Admin is trying to connect to: {api_client.base_url}")
            st.stop()
        st.rerun()


def load_session(api_client, session_id):
    if not session_id:
        return None
    return api_client.get_history(session_id)


def load_documents(api_client, session_id):
    if not session_id:
        return []
    return api_client.list_documents(session_id)


def message_counts(messages):
    counts = {}
    for message in messages:
        role = message.get("role", "unknown")
        counts[role] = counts.get(role, 0) + 1
    return counts


def render_sessions_table(sessions):
    rows = [
        {
            "title": session.get("title"),
            "session_id": session.get("session_id"),
            "persona": session.get("persona"),
            "pinned": session.get("pinned"),
            "messages": session.get("message_count"),
            "title_source": session.get("title_source"),
            "updated_at": session.get("updated_at"),
            "created_at": session.get("created_at"),
        }
        for session in sessions
    ]
    st.dataframe(rows, width="stretch", hide_index=True)


def render_messages(messages):
    rows = [
        {
            "id": message.get("id"),
            "role": message.get("role"),
            "created_at": message.get("created_at"),
            "content": message.get("content", "")[:500],
        }
        for message in messages
    ]
    st.dataframe(rows, width="stretch", hide_index=True)


def render_documents(documents):
    rows = [
        {
            "name": document.get("name"),
            "type": document.get("type"),
            "document_key": document.get("document_key"),
            "sections": len(document.get("sections", [])),
            "text_chars": len(document.get("text", "")),
            "updated_at": document.get("updated_at"),
            "summary": document.get("summary"),
        }
        for document in documents
    ]
    st.dataframe(rows, width="stretch", hide_index=True)


def render_document_detail(documents):
    if not documents:
        st.info("No documents attached to this session.")
        return

    document_names = [document.get("name", "Untitled") for document in documents]
    selected_name = st.selectbox("Document", document_names)
    document = documents[document_names.index(selected_name)]

    st.code(document.get("document_key", ""), language="text")
    if document.get("summary"):
        st.write(document["summary"])

    sections = document.get("sections", [])
    if sections:
        st.subheader("Sections")
        section_rows = [
            {
                "index": section.get("chunk_index"),
                "heading": section.get("heading"),
                "content_chars": len(section.get("content", "")),
                "summary": section.get("summary"),
            }
            for section in sections
        ]
        st.dataframe(section_rows, width="stretch", hide_index=True)

    with st.expander("Full Text"):
        st.text_area(
            "Document text",
            value=document.get("text", ""),
            height=300,
            disabled=True,
            label_visibility="collapsed",
        )


def render_raw_json(label, data):
    st.download_button(
        f"Download {label}",
        json.dumps(data, indent=2),
        file_name=f"streammind-{label}.json",
        mime="application/json",
    )
    st.json(data)


api_client = get_api_client()
ensure_backend(api_client)

st.title("StreamMind Admin")
st.caption(api_client.base_url)

with st.sidebar:
    st.header("Filters")
    query = st.text_input("Search sessions", placeholder="Title, message, or document")
    refresh = st.button("Refresh", width="stretch")
    if refresh:
        st.rerun()

sessions = api_client.list_sessions(query)
session_count = len(sessions)
message_total = sum(session.get("message_count", 0) for session in sessions)
pinned_count = sum(1 for session in sessions if session.get("pinned"))

metric_col_1, metric_col_2, metric_col_3, metric_col_4 = st.columns(4)
metric_col_1.metric("Sessions", session_count)
metric_col_2.metric("Messages", message_total)
metric_col_3.metric("Pinned", pinned_count)
metric_col_4.metric("Default Model", MODEL_NAME)

tab_overview, tab_session, tab_documents, tab_runtime, tab_raw = st.tabs(
    ["Overview", "Session", "Documents", "Runtime", "Raw"]
)

with tab_overview:
    st.subheader("Sessions")
    if sessions:
        render_sessions_table(sessions)
    else:
        st.info("No sessions found.")

session_options = {
    f"{session.get('title')} | {session.get('session_id')}": session.get("session_id")
    for session in sessions
}
selected_label = None
selected_session_id = None
if session_options:
    with st.sidebar:
        st.header("Session")
        selected_label = st.selectbox("Inspect", list(session_options))
        selected_session_id = session_options[selected_label]

selected_session = load_session(api_client, selected_session_id)
selected_documents = load_documents(api_client, selected_session_id)

with tab_session:
    if not selected_session:
        st.info("Select a session to inspect.")
    else:
        st.subheader(selected_session["title"])
        st.code(selected_session["session_id"], language="text")

        detail_col_1, detail_col_2, detail_col_3, detail_col_4 = st.columns(4)
        detail_col_1.metric("Persona", selected_session.get("persona") or "Unknown")
        detail_col_2.metric("Pinned", "Yes" if selected_session.get("pinned") else "No")
        detail_col_3.metric("Messages", len(selected_session.get("messages", [])))
        detail_col_4.metric("Documents", len(selected_documents))

        counts = message_counts(selected_session.get("messages", []))
        st.write(
            {
                "system": counts.get("system", 0),
                "user": counts.get("user", 0),
                "assistant": counts.get("assistant", 0),
            }
        )

        if selected_session.get("chat_summary"):
            with st.expander("Chat Summary", expanded=True):
                st.write(selected_session["chat_summary"])

        st.subheader("Messages")
        render_messages(selected_session.get("messages", []))

with tab_documents:
    if not selected_session:
        st.info("Select a session to inspect documents.")
    else:
        st.subheader("Attached Documents")
        if selected_documents:
            render_documents(selected_documents)
        render_document_detail(selected_documents)

with tab_runtime:
    st.subheader("API")
    st.write(
        {
            "base_url": api_client.base_url,
            "available": api_client.is_available(),
        }
    )

    st.subheader("Configured Defaults")
    st.write(
        {
            "model": MODEL_NAME,
            "model_options": MODEL_OPTIONS,
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "max_history_messages": MAX_HISTORY_MESSAGES,
        }
    )

with tab_raw:
    raw_target = st.radio("Data", ["sessions", "selected session", "selected documents"])
    if raw_target == "sessions":
        render_raw_json("sessions", sessions)
    elif raw_target == "selected session":
        render_raw_json("session", selected_session or {})
    else:
        render_raw_json("documents", selected_documents)
