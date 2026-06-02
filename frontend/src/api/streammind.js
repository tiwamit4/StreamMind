
const API_BASE = "/api";

async function requestJson(path, init) {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}`);
  }
  if (response.status === 204) {
    return null;
  }
  return response.json();
}

function parseSources(value) {
  if (!value) return [];
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.filter((source) => source?.url) : [];
  } catch {
    return [];
  }
}

export async function configure(settings) {
  return requestJson("/settings", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
}

export async function listSessions(query = "") {
  const search = query.trim() ? `?query=${encodeURIComponent(query.trim())}` : "";
  const data = await requestJson(`/sessions${search}`);
  return data.sessions;
}

export async function cleanupEmptySessions(activeSessionId) {
  const search = activeSessionId ? `?active_session_id=${encodeURIComponent(activeSessionId)}` : "";
  return requestJson(`/sessions/cleanup-empty${search}`, {
    method: "DELETE",
  });
}

export async function getHistory(sessionId) {
  return requestJson(`/history/${sessionId}`);
}

export async function deleteHistory(sessionId) {
  return requestJson(`/history/${sessionId}`, {
    method: "DELETE",
  });
}

export async function renameSession(sessionId, title) {
  return requestJson(`/history/${sessionId}/title`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

export async function setPinned(sessionId, pinned) {
  return requestJson(`/history/${sessionId}/pin`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pinned }),
  });
}

export async function setPersona(sessionId, persona) {
  return requestJson(`/history/${sessionId}/persona`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ persona }),
  });
}

export async function listDocuments(sessionId) {
  return requestJson(`/history/${sessionId}/documents`);
}

export async function uploadDocument(sessionId, file) {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson(`/history/${sessionId}/documents`, {
    method: "POST",
    body: formData,
  });
}

export async function deleteDocuments(sessionId) {
  return requestJson(`/history/${sessionId}/documents`, {
    method: "DELETE",
  });
}

export async function transcribeAudio(file) {
  const formData = new FormData();
  formData.append("file", file);
  const data = await requestJson("/voice/transcribe", {
    method: "POST",
    body: formData,
  });
  return data.text;
}

async function readTextStream(response, onChunk) {
  if (!response.body) return;
  const reader = response.body.getReader();
  const decoder = new TextDecoder();

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    onChunk(decoder.decode(value, { stream: true }));
  }
}

export async function streamAnswer(params) {
  const response = await fetch(`${API_BASE}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal: params.signal,
    body: JSON.stringify({
      session_id: params.sessionId,
      question: params.question,
      web_search: params.webSearch,
      persona: params.persona,
    }),
  });

  if (!response.ok) {
    throw new Error(await response.text());
  }

  await readTextStream(response, params.onChunk);
  return {
    sessionId: response.headers.get("X-Session-ID"),
    sources: parseSources(response.headers.get("X-Web-Sources")),
  };
}

export async function regenerateAnswer(params) {
  if (!params.sessionId) throw new Error("No chat selected.");
  const response = await fetch(`${API_BASE}/history/${params.sessionId}/regenerate/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal: params.signal,
    body: JSON.stringify({
      web_search: params.webSearch,
      persona: params.persona,
    }),
  });

  if (!response.ok) {
    throw new Error(await response.text());
  }

  await readTextStream(response, params.onChunk);
  return {
    sessionId: response.headers.get("X-Session-ID"),
    sources: parseSources(response.headers.get("X-Web-Sources")),
  };
}

export async function editMessageAndStream(params) {
  if (!params.sessionId) throw new Error("No chat selected.");
  const response = await fetch(
    `${API_BASE}/history/${params.sessionId}/messages/${params.messageId}/stream`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      signal: params.signal,
      body: JSON.stringify({
        question: params.question,
        web_search: params.webSearch,
        persona: params.persona,
      }),
    },
  );

  if (!response.ok) {
    throw new Error(await response.text());
  }

  await readTextStream(response, params.onChunk);
  return {
    sessionId: response.headers.get("X-Session-ID"),
    sources: parseSources(response.headers.get("X-Web-Sources")),
  };
}
