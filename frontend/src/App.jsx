import {
  Download,
  FileText,
  Moon,
  Mic,
  Paperclip,
  Pencil,
  Pin,
  PinOff,
  Plus,
  RefreshCw,
  Search,
  Send,
  Settings,
  Square,
  Sun,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  cleanupEmptySessions,
  configure,
  deleteDocuments,
  deleteHistory,
  editMessageAndStream,
  getHistory,
  listDocuments,
  listSessions,
  regenerateAnswer,
  renameSession,
  setPersona,
  setPinned,
  streamAnswer,
  transcribeAudio,
  uploadDocument,
} from "./api/streammind";
import { DEFAULT_SETTINGS, MODEL_OPTIONS, PERSONA_OPTIONS } from "./config";

const DEFAULT_PERSONA = "Helpful assistant";
const INITIAL_VISIBLE_CHATS = 7;

function newSessionId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (character) => {
    const randomValue = Math.floor(Math.random() * 16);
    const value = character === "x" ? randomValue : (randomValue & 0x3) | 0x8;
    return value.toString(16);
  });
}

function exportText(session, format) {
  if (format === "json") return JSON.stringify(session, null, 2);

  const lines = [];
  if (format === "md") {
    lines.push(`# ${session.title}`, "", `Session ID: \`${session.session_id}\``, "");
    session.messages
      .filter((message) => message.role !== "system")
      .forEach((message) => lines.push(`## ${message.role}`, "", message.content, ""));
  } else {
    lines.push(session.title, `Session ID: ${session.session_id}`, "");
    session.messages
      .filter((message) => message.role !== "system")
      .forEach((message) => lines.push(`${message.role.toUpperCase()}:`, message.content, ""));
  }
  return `${lines.join("\n").trim()}\n`;
}

function downloadSession(session, format) {
  const safeTitle = session.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || session.session_id;
  const blob = new Blob([exportText(session, format)], {
    type: format === "json" ? "application/json" : "text/plain",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${safeTitle}.${format}`;
  link.click();
  URL.revokeObjectURL(url);
}

export default function App() {
  const [theme, setTheme] = useState(() => {
    const savedTheme = localStorage.getItem("streammind-theme");
    return savedTheme === "dark" ? "dark" : "light";
  });
  const [sessionId, setSessionId] = useState(() => newSessionId());
  const [sessions, setSessions] = useState([]);
  const [currentSession, setCurrentSession] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [persona, setPersonaState] = useState(DEFAULT_PERSONA);
  const [webSearch, setWebSearch] = useState(false);
  const [question, setQuestion] = useState("");
  const [pendingFiles, setPendingFiles] = useState([]);
  const [sources, setSources] = useState([]);
  const [streamingText, setStreamingText] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [editingMessageId, setEditingMessageId] = useState(null);
  const [editText, setEditText] = useState("");
  const [voiceFile, setVoiceFile] = useState(null);
  const [renameText, setRenameText] = useState("");
  const [showAllChats, setShowAllChats] = useState(false);
  const abortRef = useRef(null);
  const fileInputRef = useRef(null);
  const voiceInputRef = useRef(null);
  const endRef = useRef(null);

  const visibleMessages = useMemo(() => currentSession?.messages.filter((message) => message.role !== "system") ?? [], [currentSession]);
  const visibleSessions = useMemo(() => {
    if (searchQuery.trim() || showAllChats) {
      return sessions;
    }
    return sessions.slice(0, INITIAL_VISIBLE_CHATS);
  }, [searchQuery, sessions, showAllChats]);
  const hiddenSessionCount = Math.max(0, sessions.length - visibleSessions.length);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("streammind-theme", theme);
  }, [theme]);

  const refreshSessions = useCallback(async () => {
    const data = await listSessions(searchQuery);
    setSessions(data);
  }, [searchQuery]);

  const refreshHistory = useCallback(async () => {
    try {
      const history = await getHistory(sessionId);
      setCurrentSession(history);
      setRenameText(history.title);
      setPersonaState(history.persona || DEFAULT_PERSONA);
    } catch {
      setCurrentSession(null);
      setRenameText("New chat");
    }
  }, [sessionId]);

  const refreshDocuments = useCallback(async () => {
    try {
      setDocuments(await listDocuments(sessionId));
    } catch {
      setDocuments([]);
    }
  }, [sessionId]);

  useEffect(() => {
    configure(settings).catch((exc) => setError(String(exc)));
  }, [settings]);

  useEffect(() => {
    cleanupEmptySessions(sessionId).catch(() => undefined);
  }, [sessionId]);

  useEffect(() => {
    refreshSessions().catch((exc) => setError(String(exc)));
  }, [refreshSessions]);

  useEffect(() => {
    refreshHistory().catch(() => undefined);
    refreshDocuments().catch(() => undefined);
  }, [refreshHistory, refreshDocuments]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [visibleMessages, streamingText]);

  async function afterStream(resultSessionId, resultSources) {
    if (resultSessionId && resultSessionId !== sessionId) {
      setSessionId(resultSessionId);
    }
    setSources(resultSources);
    await refreshHistory();
    await refreshSessions();
    await refreshDocuments();
  }

  async function uploadPendingFiles() {
    if (!pendingFiles.length) return;
    setStatus("Uploading attachments...");
    for (const file of pendingFiles) {
      await uploadDocument(sessionId, file);
    }
    setPendingFiles([]);
    await refreshDocuments();
  }

  async function submitQuestion(event) {
    event?.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || isStreaming) return;

    setError("");
    setStatus(webSearch ? "Searching the web..." : "Thinking...");
    setSources([]);
    setStreamingText("");
    setIsStreaming(true);
    abortRef.current = new AbortController();

    const optimisticUser = {
      id: null,
      role: "user",
      content: trimmedQuestion,
    };
    setCurrentSession((existing) =>
      existing
        ? { ...existing, messages: [...existing.messages, optimisticUser] }
        : {
            session_id: sessionId,
            title: "New chat",
            pinned: false,
            messages: [optimisticUser],
          },
    );
    setQuestion("");

    try {
      await uploadPendingFiles();
      const result = await streamAnswer({
        sessionId,
        question: trimmedQuestion,
        webSearch,
        persona,
        signal: abortRef.current.signal,
        onChunk: (chunk) => setStreamingText((value) => value + chunk),
      });
      await afterStream(result.sessionId, result.sources);
    } catch (exc) {
      if (exc.name !== "AbortError") setError(String(exc));
    } finally {
      setIsStreaming(false);
      setStatus("");
      setStreamingText("");
      abortRef.current = null;
    }
  }

  async function regenerate() {
    if (!currentSession || isStreaming) return;
    setError("");
    setStatus(webSearch ? "Searching the web..." : "Regenerating...");
    setStreamingText("");
    setIsStreaming(true);
    abortRef.current = new AbortController();
    try {
      const result = await regenerateAnswer({
        sessionId,
        webSearch,
        persona,
        signal: abortRef.current.signal,
        onChunk: (chunk) => setStreamingText((value) => value + chunk),
      });
      await afterStream(result.sessionId, result.sources);
    } catch (exc) {
      if (exc.name !== "AbortError") setError(String(exc));
    } finally {
      setIsStreaming(false);
      setStatus("");
      setStreamingText("");
      abortRef.current = null;
    }
  }

  async function saveEditedMessage() {
    if (!editingMessageId || !editText.trim() || isStreaming) return;
    setError("");
    setStatus(webSearch ? "Searching the web..." : "Updating...");
    setStreamingText("");
    setIsStreaming(true);
    abortRef.current = new AbortController();
    try {
      const result = await editMessageAndStream({
        sessionId,
        messageId: editingMessageId,
        question: editText.trim(),
        webSearch,
        persona,
        signal: abortRef.current.signal,
        onChunk: (chunk) => setStreamingText((value) => value + chunk),
      });
      setEditingMessageId(null);
      setEditText("");
      await afterStream(result.sessionId, result.sources);
    } catch (exc) {
      if (exc.name !== "AbortError") setError(String(exc));
    } finally {
      setIsStreaming(false);
      setStatus("");
      setStreamingText("");
      abortRef.current = null;
    }
  }

  async function updatePersona(nextPersona) {
    setPersonaState(nextPersona);
    if (currentSession) {
      await setPersona(sessionId, nextPersona);
      await refreshHistory();
    }
  }

  async function handleVoiceTranscription() {
    if (!voiceFile) return;
    setStatus("Transcribing voice...");
    setError("");
    try {
      const text = await transcribeAudio(voiceFile);
      setQuestion(text);
      setVoiceFile(null);
    } catch (exc) {
      setError(String(exc));
    } finally {
      setStatus("");
    }
  }

  function stopStreaming() {
    abortRef.current?.abort();
    setIsStreaming(false);
    setStatus("");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <div>
            <p className="eyebrow">StreamMind</p>
            <h1>Groq Chat</h1>
          </div>
          <div className="brand-actions">
            <button
              className="icon-button"
              title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              onClick={() => setTheme((currentTheme) => currentTheme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <button className="icon-button" title="New chat" onClick={() => setSessionId(newSessionId())}>
              <Plus size={18} />
            </button>
          </div>
        </div>

        <details className="panel" open>
          <summary>
            <Settings size={16} />
            Model
          </summary>
          <label>
            Model
            <select value={settings.model} onChange={(event) => setSettings({ ...settings, model: event.target.value })}>
              {MODEL_OPTIONS.map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          </label>
          <label>
            Temperature
            <input
              type="range"
              min="0"
              max="1"
              step="0.1"
              value={settings.temperature}
              onChange={(event) => setSettings({ ...settings, temperature: Number(event.target.value) })}
            />
            <span className="small-value">{settings.temperature.toFixed(1)}</span>
          </label>
          <label>
            Max tokens
            <input
              type="number"
              min="64"
              max="8192"
              step="64"
              value={settings.max_tokens}
              onChange={(event) => setSettings({ ...settings, max_tokens: Number(event.target.value) })}
            />
          </label>
          <label>
            Persona
            <select value={persona} onChange={(event) => updatePersona(event.target.value).catch((exc) => setError(String(exc)))}>
              {PERSONA_OPTIONS.map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          </label>
        </details>

        <div className="search-box">
          <Search size={16} />
          <input
            value={searchQuery}
            onChange={(event) => {
              setSearchQuery(event.target.value);
              setShowAllChats(false);
            }}
            placeholder="Search chats"
          />
        </div>

        <div className="session-list">
          {visibleSessions.map((session) => (
            <button
              className={`session-item ${session.session_id === sessionId ? "active" : ""}`}
              key={session.session_id}
              onClick={() => setSessionId(session.session_id)}
            >
              <span>{session.pinned ? "Pinned - " : ""}{session.title}</span>
              <small>{session.message_count} messages</small>
            </button>
          ))}
          {!searchQuery.trim() && hiddenSessionCount > 0 && (
            <button className="more-chats-button" onClick={() => setShowAllChats(true)}>
              More
              <small>{hiddenSessionCount} more chats</small>
            </button>
          )}
        </div>
      </aside>

      <main className="chat-area">
        <header className="chat-header">
          <div>
            <h2>{currentSession?.title || "New chat"}</h2>
            <p>{currentSession?.session_id || sessionId}</p>
          </div>
          <div className="header-actions">
            {currentSession && (
              <>
                <button className="icon-button" title={currentSession.pinned ? "Unpin" : "Pin"} onClick={() => setPinned(sessionId, !currentSession.pinned).then(refreshHistory).then(refreshSessions)}>
                  {currentSession.pinned ? <PinOff size={18} /> : <Pin size={18} />}
                </button>
                <button className="icon-button" title="Regenerate" onClick={regenerate} disabled={isStreaming || !visibleMessages.length}>
                  <RefreshCw size={18} />
                </button>
                <button className="icon-button danger" title="Delete chat" onClick={() => deleteHistory(sessionId).then(() => setSessionId(newSessionId())).then(refreshSessions)}>
                  <Trash2 size={18} />
                </button>
              </>
            )}
          </div>
        </header>

        {currentSession && (
          <section className="tools-row">
            <input value={renameText} onChange={(event) => setRenameText(event.target.value)} />
            <button onClick={() => renameSession(sessionId, renameText).then(refreshHistory).then(refreshSessions)}>Save title</button>
            <button onClick={() => downloadSession(currentSession, "json")}>
              <Download size={16} />
              JSON
            </button>
            <button onClick={() => downloadSession(currentSession, "md")}>MD</button>
            <button onClick={() => downloadSession(currentSession, "txt")}>TXT</button>
          </section>
        )}

        {documents.length > 0 && (
          <section className="documents-strip">
            <FileText size={16} />
            <span>{documents.map((document) => document.name).join(", ")}</span>
            <button onClick={() => deleteDocuments(sessionId).then(refreshDocuments)}>Clear</button>
          </section>
        )}

        {error && (
          <div className="error-banner">
            <span>{error}</span>
            <button onClick={() => setError("")}>
              <X size={16} />
            </button>
          </div>
        )}

        <section className={`chat-content ${sources.length > 0 ? "with-sources" : ""}`}>
          <section className="messages">
            {currentSession?.chat_summary && (
              <details className="summary-panel">
                <summary>Earlier chat summary</summary>
                <p>{currentSession.chat_summary}</p>
              </details>
            )}

            {visibleMessages.map((message) => (
              <article key={`${message.id}-${message.created_at}`} className={`message ${message.role}`}>
                <div className="message-label">{message.role}</div>
                <div className="message-body">
                  <ReactMarkdown>{message.content}</ReactMarkdown>
                </div>
                {message.role === "user" && message.id && (
                  <button
                    className="edit-button"
                    onClick={() => {
                      setEditingMessageId(message.id);
                      setEditText(message.content);
                    }}
                  >
                    <Pencil size={14} />
                    Edit
                  </button>
                )}
              </article>
            ))}

            {isStreaming && (
              <article className="message assistant">
                <div className="message-label">assistant</div>
                <div className="message-body">
                  {streamingText ? <ReactMarkdown>{streamingText}</ReactMarkdown> : <p className="muted">{status}</p>}
                </div>
              </article>
            )}
            <div ref={endRef} />
          </section>

          {sources.length > 0 && (
            <aside className="sources">
              <h3>Sources</h3>
              {sources.map((source, index) => (
                <a key={`${source.url}-${index}`} href={source.url} target="_blank" rel="noreferrer">
                  <span>{index + 1}. {source.title || source.url}</span>
                  {source.published_date && <small>{source.published_date}</small>}
                </a>
              ))}
            </aside>
          )}
        </section>

        {editingMessageId && (
          <section className="edit-panel">
            <textarea value={editText} onChange={(event) => setEditText(event.target.value)} />
            <div>
              <button onClick={() => setEditingMessageId(null)}>Cancel</button>
              <button onClick={saveEditedMessage} disabled={isStreaming || !editText.trim()}>Save edit and regenerate</button>
            </div>
          </section>
        )}

        <form className="composer" onSubmit={submitQuestion}>
          <div className="composer-card">
            <div className="composer-options">
              {status && <span className="status-text">{status}</span>}
              {pendingFiles.length > 0 && <span className="status-text">{pendingFiles.length} file(s) ready</span>}
              {voiceFile && <span className="status-text">{voiceFile.name}</span>}
            </div>
            <div className="composer-input">
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) submitQuestion(event);
                }}
                placeholder="Ask anything"
                rows={1}
              />
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".txt,.pdf,.md,.csv"
                hidden
                onChange={(event) => setPendingFiles(Array.from(event.target.files ?? []))}
              />
              <input
                ref={voiceInputRef}
                type="file"
                accept="audio/*"
                hidden
                onChange={(event) => setVoiceFile(event.target.files?.[0] ?? null)}
              />
              <button type="button" className="icon-button" title="Attach files" onClick={() => fileInputRef.current?.click()}>
                <Paperclip size={18} />
              </button>
              <button type="button" className="icon-button" title="Voice file" onClick={() => voiceInputRef.current?.click()}>
                <Mic size={18} />
              </button>
              <button
                type="button"
                className={`icon-button ${webSearch ? "active-tool" : ""}`}
                title={webSearch ? "Web search on" : "Web search off"}
                aria-pressed={webSearch}
                onClick={() => setWebSearch((enabled) => !enabled)}
              >
              <Search size={18} />
              </button>
              {voiceFile && (
                <button type="button" onClick={handleVoiceTranscription}>Transcribe</button>
              )}
              {isStreaming ? (
                <button type="button" className="send-button" onClick={stopStreaming}>
                  <Square size={18} />
                </button>
              ) : (
                <button type="submit" className="send-button" disabled={!question.trim()}>
                  <Send size={18} />
                </button>
              )}
            </div>
          </div>
        </form>
      </main>
    </div>
  );
}
