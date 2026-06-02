"""Streamlit UI for the StreamMind Groq assistant."""

import json
import logging
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from StreamMind.config import (
    MAX_TOKENS,
    MODEL_NAME,
    MODEL_OPTIONS,
    TEMPERATURE,
)
from StreamMind.prompt.prompt import DEFAULT_PERSONA, PERSONA_PROMPTS
from StreamMind.ui.streamlit_helpers import (
    add_uploaded_documents,
    create_export_file_name,
    delete_current_chat,
    export_session_as_markdown,
    export_session_as_text,
    get_api_client,
    get_session_documents,
    improve_fallback_titles,
    render_stream,
    render_web_sources,
    request_edit_user_message,
    request_regenerate_answer,
    select_chat,
    start_new_chat,
    stream_answer,
    stream_edited_answer,
    stream_regenerated_answer,
    toggle_chat_pin,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


st.set_page_config(page_title="StreamMind Groq Chat", page_icon=":speech_balloon:")

api_client = get_api_client()

if not api_client.is_available():
    if api_client.can_start_local_server():
        with st.spinner("Starting StreamMind API backend..."):
            api_client.start_local_server()
            if not api_client.wait_until_available():
                st.error("StreamMind API did not start in time. Please check the terminal logs.")
                st.caption(f"Streamlit is trying to connect to: {api_client.base_url}")
                st.stop()
            st.rerun()
    else:
        st.error(
            "StreamMind API is not running. Start the FastAPI backend first, then refresh this page."
        )
        st.code(
            "uvicorn main:app --host 0.0.0.0 --port 8089 --reload",
            language="bash",
        )
        st.caption(f"Streamlit is trying to connect to: {api_client.base_url}")
        st.stop()

if "session_id" not in st.session_state:
    start_new_chat()

# Auto-cleanup: if no question is asked in any chat and it is not the active chat, delete it
try:
    api_client.cleanup_empty_sessions(active_session_id=st.session_state.session_id)
except Exception as exc:
    logger.exception("Failed to clean up question-less inactive chats: %s", exc)

with st.sidebar:
    st.title("StreamMind")

    with st.expander("Model settings"):
        model = st.selectbox(
            "Model",
            MODEL_OPTIONS,
            index=MODEL_OPTIONS.index(MODEL_NAME),
        )
        temperature = st.slider(
            "Temperature",
            min_value=0.0,
            max_value=1.0,
            value=float(TEMPERATURE),
            step=0.1,
        )
        max_tokens = st.number_input(
            "Max tokens",
            min_value=64,
            max_value=8192,
            value=int(MAX_TOKENS),
            step=64,
        )
        # max_history_messages = st.number_input(
        #     "History limit",
        #     min_value=2,
        #     max_value=100,
        #     value=int(MAX_HISTORY_MESSAGES),
        #     step=2,
        # )

    api_client.configure(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        # max_history_messages=max_history_messages,
    )

    selected_session = api_client.get_history(st.session_state.session_id)
    if selected_session:
        current_persona = selected_session.get("persona") or DEFAULT_PERSONA
    else:
        current_persona = st.session_state.get("persona", DEFAULT_PERSONA)

    persona_options = list(PERSONA_PROMPTS)
    persona = st.selectbox(
        "Persona",
        persona_options,
        index=persona_options.index(current_persona),
    )
    st.session_state.persona = persona

    if selected_session:
        if selected_session.get("persona") != persona:
            api_client.set_persona(st.session_state.session_id, persona)
            logger.info(
                "Updated persona for session_id=%s persona=%s",
                st.session_state.session_id,
                persona,
            )
            st.rerun()

    if st.button("New chat", use_container_width=True):
        start_new_chat()
        st.rerun()

    all_sessions = api_client.list_sessions()

    if improve_fallback_titles(api_client, all_sessions):
        st.rerun()

    search_query = st.text_input("Search chats", placeholder="Search title or message")
    sessions = api_client.list_sessions(search_query)

    if sessions:
        st.caption("Chats")

    for session in sessions:
        title = session["title"]
        session_id = session["session_id"]
        is_current = session_id == st.session_state.session_id
        label_parts = []
        if session.get("pinned"):
            label_parts.append("Pinned")
        label_parts.append(title)
        label = " - ".join(label_parts)
        if is_current:
            label = f"{label} *"

        if st.button(label, key=f"chat-{session_id}", use_container_width=True):
            select_chat(session_id)
            st.rerun()

        if is_current:
            action_col, delete_col = st.columns(2)
            with action_col:
                pin_label = "Unpin" if session.get("pinned") else "Pin"
                if st.button(
                    pin_label,
                    key=f"pin-{session_id}",
                    use_container_width=True,
                ):
                    toggle_chat_pin(api_client, session)
                    st.rerun()

            with delete_col:
                if st.button(
                    "Delete",
                    key=f"delete-{session_id}",
                    use_container_width=True,
                ):
                    delete_current_chat(api_client)
                    st.rerun()

st.title("StreamMind Groq Chat")

stream_after_display = False
pending_action = st.session_state.pop("pending_chat_action", None)
if pending_action and pending_action["session_id"] == st.session_state.session_id:
    action_type = pending_action["type"]

    if action_type == "regenerate":
        stream_after_display = pending_action
    elif action_type == "edit_user_message":
        stream_after_display = pending_action

current_session = api_client.get_history(st.session_state.session_id)
if current_session:
    messages = current_session["messages"]
else:
    messages = []

last_user_message = next(
    (
        message["content"]
        for message in reversed(messages)
        if message.get("role") == "user"
    ),
    None,
)

if current_session:
    if current_session.get("chat_summary"):
        with st.expander("Earlier chat summary"):
            st.write(current_session["chat_summary"])

    with st.expander("Chat options"):
        pin_label = "Unpin chat" if current_session.get("pinned") else "Pin chat"
        if st.button(pin_label):
            toggle_chat_pin(api_client, current_session)
            st.rerun()

        new_title = st.text_input("Rename chat", value=current_session["title"])

        if st.button("Save title"):
            api_client.rename_session(
                st.session_state.session_id,
                new_title,
            )
            logger.info("Renamed chat session_id=%s", st.session_state.session_id)
            st.rerun()

        export_json = json.dumps(current_session, indent=2)
        export_markdown = export_session_as_markdown(current_session)
        export_text = export_session_as_text(current_session)

        col_json, col_markdown, col_text = st.columns(3)
        with col_json:
            st.download_button(
                "JSON",
                export_json,
                file_name=create_export_file_name(current_session, "json"),
                mime="application/json",
                use_container_width=True,
            )
        with col_markdown:
            st.download_button(
                "Markdown",
                export_markdown,
                file_name=create_export_file_name(current_session, "md"),
                mime="text/markdown",
                use_container_width=True,
            )
        with col_text:
            st.download_button(
                "TXT",
                export_text,
                file_name=create_export_file_name(current_session, "txt"),
                mime="text/plain",
                use_container_width=True,
            )

for message in messages:
    if message["role"] == "system":
        continue

    with st.chat_message(message["role"]):
        st.markdown(message["content"])

    if message["role"] == "user":
        with st.expander("Edit question"):
            edited_question = st.text_area(
                "Edit question",
                value=message["content"],
                key=f"edit-question-{message['id']}",
            )

            if st.button(
                "Save edit and regenerate",
                key=f"save-question-{message['id']}",
                disabled=not edited_question.strip(),
            ):
                request_edit_user_message(message, edited_question)
                st.rerun()

if stream_after_display:
    with st.chat_message("assistant"):
        if stream_after_display["type"] == "regenerate":
            render_stream(stream_regenerated_answer(api_client))
            render_web_sources(api_client)
        elif stream_after_display["type"] == "edit_user_message":
            render_stream(
                stream_edited_answer(
                    api_client,
                    stream_after_display["message_id"],
                    stream_after_display["question"],
                )
            )
            render_web_sources(api_client)
    st.rerun()

if current_session and last_user_message:
    if st.button("Regenerate"):
        request_regenerate_answer()
        st.rerun()

documents = get_session_documents(api_client)
if documents:
    document_names = ", ".join(document["name"] for document in documents)
    st.caption(f"Attached: {document_names}")
    with st.expander("Document summaries"):
        for document in documents:
            st.markdown(f"**{document['name']}**")
            if document.get("summary"):
                st.write(document["summary"])
            for section in document.get("sections", []):
                st.caption(section.get("heading", "Section"))
                st.write(section.get("summary") or "")

    if st.button("Clear attached files"):
        api_client.delete_documents(st.session_state.session_id)
        logger.info("Cleared documents for session_id=%s", st.session_state.session_id)
        st.rerun()

if "web_search_enabled" not in st.session_state:
    st.session_state.web_search_enabled = False

if "voice_transcript" not in st.session_state:
    st.session_state.voice_transcript = ""

with st.expander("Voice search"):
    voice_file = st.audio_input("Record a question")
    if voice_file:
        if st.button("Transcribe voice", use_container_width=True):
            with st.spinner("Transcribing with Groq Whisper..."):
                try:
                    st.session_state.voice_transcript = api_client.transcribe_audio(voice_file)
                except Exception as exc:
                    logger.exception("Voice transcription failed: %s", exc)
                    st.warning(f"Could not transcribe audio: {exc}")

    if st.session_state.voice_transcript:
        edited_voice_question = st.text_area(
            "Voice transcript",
            value=st.session_state.voice_transcript,
        )
        col_use_voice, col_clear_voice = st.columns(2)
        with col_use_voice:
            if st.button(
                "Use voice question",
                disabled=not edited_voice_question.strip(),
                use_container_width=True,
            ):
                st.session_state.pending_voice_question = edited_voice_question.strip()
                st.session_state.voice_transcript = ""
                st.rerun()
        with col_clear_voice:
            if st.button("Clear voice", use_container_width=True):
                st.session_state.voice_transcript = ""
                st.rerun()

chat_input = st.chat_input(
    "Ask anything or attach files",
    accept_file="multiple",
    file_type=["txt", "pdf", "md", "csv"],
)

st.toggle(
    "Search the web",
    key="web_search_enabled",
    help="Enable web search to retrieve real-time information.",
)

question = ""
uploaded_files = []
pending_voice_question = st.session_state.pop("pending_voice_question", "")
if pending_voice_question:
    question = pending_voice_question

if chat_input:
    if isinstance(chat_input, str):
        question = chat_input
    else:
        question = chat_input.text
        uploaded_files = chat_input.files

if uploaded_files:
    add_uploaded_documents(api_client, uploaded_files)

if uploaded_files and not question.strip():
    st.rerun()

if question.strip():
    logger.info("Received user question for session_id=%s", st.session_state.session_id)

    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        if st.session_state.get("web_search_enabled", False):
            with st.status("Searching the web...", expanded=False):
                st.write("Filtering sources")
                st.write("Scraping top results")
                st.write("Extracting relevant context")
                render_stream(stream_answer(api_client, question))
        else:
            render_stream(stream_answer(api_client, question))
        render_web_sources(api_client)

    st.rerun()
