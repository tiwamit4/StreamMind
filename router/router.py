"""API endpoints for the StreamMind feature."""

from fastapi import APIRouter

from StreamMind.controller.controller import (
    ask_response_model,
    ask_route,
    ask_stream_route,
    cleanup_empty_sessions_route,
    configure_route,
    delete_history_route,
    delete_documents_route,
    edit_message_stream_route,
    get_history_route,
    history_response_model,
    improve_titles_route,
    list_documents_route,
    list_sessions_route,
    rename_session_route,
    regenerate_stream_route,
    sessions_response_model,
    set_persona_route,
    set_pinned_route,
    transcribe_audio_route,
    transcription_response_model,
    upload_document_route,
)

router = APIRouter()

router.add_api_route(
    "/ask",
    ask_route,
    methods=["POST"],
    response_model=ask_response_model,
)

router.add_api_route(
    "/ask/stream",
    ask_stream_route,
    methods=["POST"],
)

router.add_api_route(
    "/settings",
    configure_route,
    methods=["PATCH"],
)

router.add_api_route(
    "/voice/transcribe",
    transcribe_audio_route,
    methods=["POST"],
    response_model=transcription_response_model,
)

router.add_api_route(
    "/sessions",
    list_sessions_route,
    methods=["GET"],
    response_model=sessions_response_model,
)

router.add_api_route(
    "/sessions/improve-titles",
    improve_titles_route,
    methods=["POST"],
)

router.add_api_route(
    "/sessions/cleanup-empty",
    cleanup_empty_sessions_route,
    methods=["DELETE"],
)

router.add_api_route(
    "/history/{session_id}",
    get_history_route,
    methods=["GET"],
    response_model=history_response_model,
)

router.add_api_route(
    "/history/{session_id}",
    delete_history_route,
    methods=["DELETE"],
)

router.add_api_route(
    "/history/{session_id}/title",
    rename_session_route,
    methods=["PATCH"],
    response_model=history_response_model,
)

router.add_api_route(
    "/history/{session_id}/pin",
    set_pinned_route,
    methods=["PATCH"],
    response_model=history_response_model,
)

router.add_api_route(
    "/history/{session_id}/persona",
    set_persona_route,
    methods=["PATCH"],
    response_model=history_response_model,
)

router.add_api_route(
    "/history/{session_id}/documents",
    list_documents_route,
    methods=["GET"],
)

router.add_api_route(
    "/history/{session_id}/documents",
    upload_document_route,
    methods=["POST"],
)

router.add_api_route(
    "/history/{session_id}/documents",
    delete_documents_route,
    methods=["DELETE"],
)

router.add_api_route(
    "/history/{session_id}/regenerate/stream",
    regenerate_stream_route,
    methods=["POST"],
)

router.add_api_route(
    "/history/{session_id}/messages/{message_id}/stream",
    edit_message_stream_route,
    methods=["PATCH"],
)
