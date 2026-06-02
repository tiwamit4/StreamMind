"""Configuration for the StreamMind feature."""

MODEL_NAME = "llama-3.1-8b-instant"
MODEL_OPTIONS = [
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
    "qwen/qwen3-32b"
]
MAX_TOKENS = 1024
TEMPERATURE = 1
TOP_P = 1
MAX_HISTORY_MESSAGES = 10
CHAT_SUMMARY_MAX_TOKENS = 300
CHAT_SUMMARY_TEMPERATURE = 0.2
TITLE_MAX_TOKENS = 20
TITLE_TEMPERATURE = 0.2
VOICE_TRANSCRIPTION_MODEL = "whisper-large-v3-turbo"
VOICE_TRANSCRIPTION_TEMPERATURE = 0
DOCUMENT_UPLOAD_DIR = "uploads"
