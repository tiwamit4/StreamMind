# StreamMind

Groq-powered chat app with FastAPI, Streamlit, React/Vite frontend, streaming responses, personas, SQLite chat history, chat search, exports, regeneration, editable questions, voice search with Groq Whisper, web search with citations, persistent documents, lightweight document retrieval, and a Streamlit admin dashboard.

## Structure

```text
StreamMind/
├── .env                    # Local secrets, gitignored
├── .gitignore              # Project ignore rules
├── README.md               # Project documentation
├── main.py                 # FastAPI app startup/lifespan
├── streamlit_app.py        # Streamlit UI
├── admin_app.py            # Streamlit admin dashboard
├── router/
│   └── router.py           # API route registration
├── controller/
│   └── controller.py       # Request orchestration
├── core/
│   ├── document_loader.py  # File extraction, sectioning, document retrieval
│   ├── groq_service.py     # Groq calls, title generation, streaming
│   ├── web_search.py       # Serper web search and page scraping
│   └── utils.py            # Helper functions
├── prompt/
│   └── prompt.py           # System prompts, personas, title prompt
├── db/
│   ├── repository.py       # Composed SQLite repository
│   ├── sessions.py         # Chat session operations
│   ├── messages.py         # Message/history operations
│   └── documents.py        # Persistent uploaded documents
├── schemas/
│   └── chat.py             # Pydantic request/response models
├── ui/
│   ├── api_client.py       # Streamlit -> FastAPI HTTP client
│   └── streamlit_helpers.py
├── frontend/
│   ├── package.json        # React/Vite frontend scripts
│   ├── vite.config.js      # Dev proxy from /api to FastAPI
│   └── src/
│       ├── App.jsx         # Main React chat UI
│       ├── api/streammind.js
│       ├── config.js
│       └── styles.css
├── chat_history/
│   └── chat.db             # Generated SQLite DB, gitignored
├── uploads/                # Stored original uploaded documents, gitignored
├── tests/
│   ├── test_repository.py
│   ├── test_service.py
│   └── test_api_routes.py
├── config.py               # App/model settings
└── requirement.txt
```

## Setup

From the parent folder:

```bash
pip install -r StreamMind/requirement.txt
```

Create `StreamMind/.env`:

```bash
GROQ_API_KEY=your_key_here
SERPER_API_KEY=your_serper_key_here
```

## Run

### Streamlit UI

You can start only Streamlit. If the FastAPI backend is not running and the API URL is local, Streamlit starts it automatically on port `8089`.

From the parent folder:

```bash
streamlit run StreamMind/streamlit_app.py
```

Open:

```text
http://localhost:8501
```

When Streamlit auto-starts FastAPI, closing Streamlit also stops that backend process. If you started FastAPI manually, Streamlit will not stop it.

Optional manual backend start:

```bash
uvicorn StreamMind.main:app --host 0.0.0.0 --port 8089 --reload
```

Optional custom backend URL:

```bash
export STREAMMIND_API_URL=http://127.0.0.1:8089
```

From inside the `StreamMind` folder:

```bash
streamlit run streamlit_app.py
```

Optional manual backend start from inside `StreamMind`:

```bash
uvicorn main:app --host 0.0.0.0 --port 8089 --reload
```

### React/Vite UI

Start FastAPI first:

```bash
uvicorn StreamMind.main:app --host 127.0.0.1 --port 8089 --reload
```

Then start the React frontend:

```bash
cd StreamMind/frontend
npm install
npm run dev
```

Open:

```text
http://127.0.0.1:5173
```

The Vite dev server proxies browser requests from `/api` to `http://127.0.0.1:8089`, so no FastAPI CORS changes are required for local development.

## Admin Dashboard

Run the admin dashboard from the parent folder:

```bash
streamlit run StreamMind/admin_app.py
```

Or from inside `StreamMind`:

```bash
streamlit run admin_app.py
```

The admin dashboard shows:

- all chat sessions
- session metadata, pinned state, persona, timestamps, and message counts
- selected session messages
- chat summaries
- attached documents, document sections, and full extracted text
- runtime/default model settings
- raw JSON exports for sessions, selected session, and documents

## Document Storage

Uploaded documents are stored in two forms:

- original files are saved under `StreamMind/uploads/{session_id}/`
- extracted text, summaries, sections, and file metadata are saved in SQLite

The original files are removed when the chat documents or the whole chat session are deleted.

## API Routes

Core chat:

```text
POST /ask
POST /ask/stream
PATCH /settings
POST /voice/transcribe
```

Sessions:

```text
GET    /sessions
POST   /sessions/improve-titles
DELETE /sessions/cleanup-empty
GET    /history/{session_id}
DELETE /history/{session_id}
PATCH  /history/{session_id}/title
PATCH  /history/{session_id}/pin
PATCH  /history/{session_id}/persona
```

Messages:

```text
POST  /history/{session_id}/regenerate/stream
PATCH /history/{session_id}/messages/{message_id}/stream
```

Documents:

```text
GET    /history/{session_id}/documents
POST   /history/{session_id}/documents
DELETE /history/{session_id}/documents
```

## Test

From the parent folder:

```bash
python -m pytest StreamMind/tests/test_repository.py StreamMind/tests/test_service.py StreamMind/tests/test_api_routes.py StreamMind/tests/test_document_loader.py StreamMind/tests/test_web_search.py -q
```

From inside the `StreamMind` folder:

```bash
python -m pytest tests/test_repository.py tests/test_service.py tests/test_api_routes.py tests/test_document_loader.py tests/test_web_search.py -q
```
