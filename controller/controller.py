"""Request orchestration for the StreamMind feature."""

import json
import logging
import uuid

from fastapi import HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

from StreamMind.core.document_loader import (
    build_document_context,
    extract_uploaded_file,
    save_original_uploaded_file,
)
from StreamMind.core.groq_service import GroqService
from StreamMind.core.web_search import get_web_search_data
from StreamMind.schemas.chat import (
    AskRequest,
    AskResponse,
    EditMessageRequest,
    HistoryResponse,
    PersonaRequest,
    PinSessionRequest,
    RenameSessionRequest,
    RegenerateRequest,
    SettingsRequest,
    SessionsResponse,
    TranscriptionResponse,
)

logger = logging.getLogger(__name__)

ask_response_model = AskResponse
history_response_model = HistoryResponse
sessions_response_model = SessionsResponse
transcription_response_model = TranscriptionResponse


class GroqController:
    def __init__(self):
        self.service = GroqService()

    def _get_web_context(self, request: AskRequest):
        if not request.web_search:
            return None
        return get_web_search_data(
            request.question,
            progress_callback=logger.info,
        )

    def _get_document_context(self, session_id, query=None):
        documents = self.service.history.list_documents(session_id)
        return build_document_context(documents)

    def _get_stream_headers(self, session_id, web_search_data):
        headers = {"X-Session-ID": session_id}
        if web_search_data:
            headers["X-Web-Sources"] = json.dumps(
                [
                    {
                        "title": source.title,
                        "url": source.url,
                        "published_date": source.published_date,
                    }
                    for source in web_search_data.sources
                ]
            )
        return headers

    def _history_response(self, session) -> HistoryResponse:
        return HistoryResponse(
            session_id=session["session_id"],
            title=session["title"],
            title_source=session.get("title_source"),
            persona=session.get("persona"),
            pinned=bool(session.get("pinned", False)),
            chat_summary=session.get("chat_summary"),
            created_at=session.get("created_at"),
            updated_at=session.get("updated_at"),
            messages=session["messages"],
        )

    def ask(self, request: AskRequest) -> AskResponse:
        session_id = request.session_id or str(uuid.uuid4())
        if request.persona:
            self.service.history.set_session_persona(session_id, request.persona)
        web_search_data = self._get_web_context(request)
        document_context = self._get_document_context(session_id, request.question)
        answer = self.service.ask(
            session_id,
            request.question,
            document_context=document_context,
            web_context=web_search_data.context if web_search_data else None,
        )
        return AskResponse(
            session_id=session_id,
            answer=answer,
            sources=[
                source.as_dict()
                for source in web_search_data.sources
            ] if web_search_data else [],
        )

    def ask_stream(self, request: AskRequest):
        session_id = request.session_id or str(uuid.uuid4())
        if request.persona:
            self.service.history.set_session_persona(session_id, request.persona)
        web_search_data = self._get_web_context(request)
        document_context = self._get_document_context(session_id, request.question)
        return StreamingResponse(
            self.service.stream_answer(
                session_id,
                request.question,
                document_context=document_context,
                web_context=web_search_data.context if web_search_data else None,
            ),
            media_type="text/plain",
            headers=self._get_stream_headers(session_id, web_search_data),
        )

    def list_sessions(self, query="") -> SessionsResponse:
        sessions = (
            self.service.history.search_sessions(query)
            if query
            else self.service.history.list_sessions()
        )
        return SessionsResponse(sessions=sessions)

    def get_history(self, session_id: str) -> HistoryResponse:
        if not self.service.history.session_exists(session_id):
            raise HTTPException(status_code=404, detail="Chat session not found.")

        session = self.service.history.get_session(session_id)
        return self._history_response(session)

    def delete_history(self, session_id: str):
        deleted = self.service.history.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Chat session not found.")

        return {"deleted": True, "session_id": session_id}

    def rename_session(self, session_id: str, request: RenameSessionRequest) -> HistoryResponse:
        if not self.service.history.session_exists(session_id):
            raise HTTPException(status_code=404, detail="Chat session not found.")

        session = self.service.history.rename_session(session_id, request.title)
        return self._history_response(session)

    def configure(self, request: SettingsRequest):
        self.service.configure(
            model=request.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            max_history_messages=request.max_history_messages,
        )
        return {
            "model": self.service.model,
            "temperature": self.service.temperature,
            "max_tokens": self.service.max_tokens,
            "max_history_messages": self.service.max_history_messages,
        }

    def set_pinned(self, session_id: str, request: PinSessionRequest) -> HistoryResponse:
        session = self.service.history.set_session_pinned(session_id, request.pinned)
        return self._history_response(session)

    def set_persona(self, session_id: str, request: PersonaRequest) -> HistoryResponse:
        session = self.service.history.set_session_persona(session_id, request.persona)
        return self._history_response(session)

    def improve_titles(self):
        return self.service.improve_all_titles()

    def cleanup_empty_sessions(self, active_session_id=None):
        deleted_count = self.service.history.cleanup_empty_sessions(active_session_id)
        return {"deleted_count": deleted_count}

    def list_documents(self, session_id: str):
        return self.service.history.list_documents(session_id)

    async def upload_document(self, session_id: str, file: UploadFile):
        content = await file.read()
        upload = UploadedFileAdapter(
            name=file.filename or "uploaded-file",
            content=content,
            content_type=file.content_type,
        )
        try:
            document = extract_uploaded_file(upload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        document.update(save_original_uploaded_file(session_id, upload))
        saved_document = self.service.history.add_document(session_id, document)
        return {"document": saved_document}

    async def transcribe_audio(self, file: UploadFile) -> TranscriptionResponse:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Audio file is empty.")

        filename = file.filename or "voice-search.webm"
        try:
            text = self.service.transcribe_audio(filename, content)
        except Exception as exc:
            logger.exception("Audio transcription failed: %s", exc)
            raise HTTPException(status_code=500, detail="Audio transcription failed.") from exc

        return TranscriptionResponse(text=text)

    def delete_documents(self, session_id: str):
        deleted_count = self.service.history.delete_session_documents(session_id)
        return {"deleted_count": deleted_count}

    def regenerate_stream(self, session_id: str, request: RegenerateRequest):
        if request.persona:
            self.service.history.set_session_persona(session_id, request.persona)
        web_search_data = None
        if request.web_search:
            question = self.service.history.get_last_user_message(session_id) or ""
            web_search_data = get_web_search_data(question, progress_callback=logger.info)
        document_context = self._get_document_context(session_id)
        return StreamingResponse(
            self.service.regenerate_answer(
                session_id,
                document_context=document_context,
                web_context=web_search_data.context if web_search_data else None,
            ),
            media_type="text/plain",
            headers=self._get_stream_headers(session_id, web_search_data),
        )

    def edit_message_stream(
        self,
        session_id: str,
        message_id: int,
        request: EditMessageRequest,
    ):
        if request.persona:
            self.service.history.set_session_persona(session_id, request.persona)
        web_search_data = None
        if request.web_search:
            web_search_data = get_web_search_data(request.question, progress_callback=logger.info)
        document_context = self._get_document_context(session_id, request.question)
        return StreamingResponse(
            self.service.edit_user_and_stream(
                session_id,
                message_id,
                request.question,
                document_context=document_context,
                web_context=web_search_data.context if web_search_data else None,
            ),
            media_type="text/plain",
            headers=self._get_stream_headers(session_id, web_search_data),
        )


class UploadedFileAdapter:
    def __init__(self, name, content, content_type=None):
        self.name = name
        self._content = content
        self.size = len(content)
        self.type = content_type

    def getvalue(self):
        return self._content


def ask_route(request_body: AskRequest, request: Request) -> AskResponse:
    controller = request.app.state.groq_controller
    try:
        return controller.ask(request_body)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Groq request failed.") from exc


def ask_stream_route(request_body: AskRequest, request: Request):
    controller = request.app.state.groq_controller
    try:
        return controller.ask_stream(request_body)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Groq request failed.") from exc


async def transcribe_audio_route(file: UploadFile, request: Request) -> TranscriptionResponse:
    controller = request.app.state.groq_controller
    return await controller.transcribe_audio(file)


def configure_route(request_body: SettingsRequest, request: Request):
    controller = request.app.state.groq_controller
    return controller.configure(request_body)


def list_sessions_route(request: Request, query: str = "") -> SessionsResponse:
    controller = request.app.state.groq_controller
    return controller.list_sessions(query)


def get_history_route(session_id: str, request: Request) -> HistoryResponse:
    controller = request.app.state.groq_controller
    return controller.get_history(session_id)


def delete_history_route(session_id: str, request: Request):
    controller = request.app.state.groq_controller
    return controller.delete_history(session_id)


def rename_session_route(
    session_id: str,
    request_body: RenameSessionRequest,
    request: Request,
) -> HistoryResponse:
    controller = request.app.state.groq_controller
    return controller.rename_session(session_id, request_body)


def set_pinned_route(
    session_id: str,
    request_body: PinSessionRequest,
    request: Request,
) -> HistoryResponse:
    controller = request.app.state.groq_controller
    return controller.set_pinned(session_id, request_body)


def set_persona_route(
    session_id: str,
    request_body: PersonaRequest,
    request: Request,
) -> HistoryResponse:
    controller = request.app.state.groq_controller
    return controller.set_persona(session_id, request_body)


def improve_titles_route(request: Request):
    controller = request.app.state.groq_controller
    return controller.improve_titles()


def cleanup_empty_sessions_route(request: Request, active_session_id: str | None = None):
    controller = request.app.state.groq_controller
    return controller.cleanup_empty_sessions(active_session_id)


def list_documents_route(session_id: str, request: Request):
    controller = request.app.state.groq_controller
    return controller.list_documents(session_id)


async def upload_document_route(session_id: str, file: UploadFile, request: Request):
    controller = request.app.state.groq_controller
    return await controller.upload_document(session_id, file)


def delete_documents_route(session_id: str, request: Request):
    controller = request.app.state.groq_controller
    return controller.delete_documents(session_id)


def regenerate_stream_route(
    session_id: str,
    request_body: RegenerateRequest,
    request: Request,
):
    controller = request.app.state.groq_controller
    return controller.regenerate_stream(session_id, request_body)


def edit_message_stream_route(
    session_id: str,
    message_id: int,
    request_body: EditMessageRequest,
    request: Request,
):
    controller = request.app.state.groq_controller
    return controller.edit_message_stream(session_id, message_id, request_body)
