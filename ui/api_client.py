"""HTTP client used by the Streamlit UI to talk to the FastAPI backend."""

import atexit
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlparse

import httpx


DEFAULT_API_BASE_URL = "http://127.0.0.1:8089"


class StreamMindApiClient:
    def __init__(self, base_url=None, timeout=120):
        self.base_url = (base_url or os.getenv("STREAMMIND_API_URL") or DEFAULT_API_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.last_web_sources = []
        self.server_process = None
        atexit.register(self.stop_local_server)

    def _url(self, path):
        return f"{self.base_url}{path}"

    def _request(self, method, path, **kwargs):
        with httpx.Client(timeout=self.timeout) as client:
            response = client.request(method, self._url(path), **kwargs)
            response.raise_for_status()
            if not response.content:
                return None
            return response.json()

    def is_available(self):
        try:
            self.list_sessions()
        except httpx.HTTPError:
            return False
        return True

    def can_start_local_server(self):
        parsed_url = urlparse(self.base_url)
        return parsed_url.hostname in {"127.0.0.1", "localhost", None}

    def start_local_server(self):
        if self.server_process and self.server_process.poll() is None:
            return self.server_process

        parsed_url = urlparse(self.base_url)
        host = parsed_url.hostname or "127.0.0.1"
        port = parsed_url.port or 8089
        project_dir = Path(__file__).resolve().parents[1]

        self.server_process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                host,
                "--port",
                str(port),
            ],
            cwd=project_dir,
            start_new_session=os.name != "nt",
        )
        return self.server_process

    def stop_local_server(self):
        if not self.server_process:
            return
        if self.server_process.poll() is not None:
            return

        try:
            if os.name == "nt":
                self.server_process.terminate()
            else:
                os.killpg(self.server_process.pid, signal.SIGTERM)
            self.server_process.wait(timeout=5)
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                self.server_process.kill()
            else:
                os.killpg(self.server_process.pid, signal.SIGKILL)
            self.server_process.wait(timeout=5)

    def wait_until_available(self, timeout_seconds=10):
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if self.is_available():
                return True
            time.sleep(0.5)
        return False

    def configure(self, model=None, temperature=None, max_tokens=None, max_history_messages=None):
        return self._request(
            "PATCH",
            "/settings",
            json={
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "max_history_messages": max_history_messages,
            },
        )

    def list_sessions(self, query=""):
        params = {"query": query} if query else None
        return self._request("GET", "/sessions", params=params)["sessions"]

    def get_history(self, session_id):
        try:
            return self._request("GET", f"/history/{session_id}")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise

    def delete_history(self, session_id):
        return self._request("DELETE", f"/history/{session_id}")

    def rename_session(self, session_id, title):
        return self._request(
            "PATCH",
            f"/history/{session_id}/title",
            json={"title": title},
        )

    def set_pinned(self, session_id, pinned):
        return self._request(
            "PATCH",
            f"/history/{session_id}/pin",
            json={"pinned": pinned},
        )

    def set_persona(self, session_id, persona):
        return self._request(
            "PATCH",
            f"/history/{session_id}/persona",
            json={"persona": persona},
        )

    def improve_titles(self):
        return self._request("POST", "/sessions/improve-titles")

    def cleanup_empty_sessions(self, active_session_id=None):
        params = {"active_session_id": active_session_id} if active_session_id else None
        return self._request("DELETE", "/sessions/cleanup-empty", params=params)

    def list_documents(self, session_id):
        return self._request("GET", f"/history/{session_id}/documents")

    def upload_document(self, session_id, uploaded_file):
        files = {
            "file": (
                uploaded_file.name,
                uploaded_file.getvalue(),
                getattr(uploaded_file, "type", None) or "application/octet-stream",
            )
        }
        return self._request("POST", f"/history/{session_id}/documents", files=files)

    def delete_documents(self, session_id):
        return self._request("DELETE", f"/history/{session_id}/documents")

    def transcribe_audio(self, audio_file):
        files = {
            "file": (
                audio_file.name,
                audio_file.getvalue(),
                getattr(audio_file, "type", None) or "audio/webm",
            )
        }
        return self._request("POST", "/voice/transcribe", files=files)["text"]

    def stream_answer(self, session_id, question, web_search=False, persona=None):
        payload = {
            "session_id": session_id,
            "question": question,
            "web_search": web_search,
            "persona": persona,
        }
        yield from self._stream("POST", "/ask/stream", json=payload)

    def regenerate_answer(self, session_id, web_search=False, persona=None):
        payload = {
            "web_search": web_search,
            "persona": persona,
        }
        yield from self._stream(
            "POST",
            f"/history/{session_id}/regenerate/stream",
            json=payload,
        )

    def edit_message_and_stream(self, session_id, message_id, question, web_search=False, persona=None):
        payload = {
            "question": question,
            "web_search": web_search,
            "persona": persona,
        }
        yield from self._stream(
            "PATCH",
            f"/history/{session_id}/messages/{message_id}/stream",
            json=payload,
        )

    def _stream(self, method, path, **kwargs):
        with httpx.Client(timeout=None) as client:
            with client.stream(method, self._url(path), **kwargs) as response:
                response.raise_for_status()
                self.last_web_sources = self._parse_sources_header(
                    response.headers.get("X-Web-Sources")
                )
                for text in response.iter_text():
                    if text:
                        yield text

    def _parse_sources_header(self, value):
        if not value:
            return []
        try:
            sources = json.loads(value)
        except json.JSONDecodeError:
            return []
        if not isinstance(sources, list):
            return []
        return [
            source
            for source in sources
            if isinstance(source, dict) and source.get("url")
        ]
