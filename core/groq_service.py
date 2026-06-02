"""Business logic for the StreamMind feature."""

import logging
import os

from dotenv import load_dotenv
from groq import Groq

from StreamMind.config import (
    CHAT_SUMMARY_MAX_TOKENS,
    CHAT_SUMMARY_TEMPERATURE,
    MAX_HISTORY_MESSAGES,
    MAX_TOKENS,
    MODEL_NAME,
    TEMPERATURE,
    TITLE_MAX_TOKENS,
    TITLE_TEMPERATURE,
    TOP_P,
    VOICE_TRANSCRIPTION_MODEL,
    VOICE_TRANSCRIPTION_TEMPERATURE,
)
from StreamMind.db.repository import ChatHistoryRepository
from StreamMind.prompt.prompt import MAX_CHAT_TITLE_WORDS, TITLE_PROMPT

load_dotenv()

logger = logging.getLogger(__name__)

CHAT_SUMMARY_PROMPT = (
    "Summarize the older chat history for future context. "
    "Keep user goals, important facts, decisions, constraints, and unresolved tasks. "
    "Do not mention uploaded document contents unless the conversation itself discussed them. "
    "Write a concise but useful summary."
)


class GroqService:
    def __init__(
        self,
        model=MODEL_NAME,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        max_history_messages=MAX_HISTORY_MESSAGES,
    ):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY is not set. Add it to .env or export it in your shell."
            )

        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_history_messages = max_history_messages
        self.client = Groq(api_key=api_key)
        self.history = ChatHistoryRepository()
        logger.info("GroqService initialized with model=%s", self.model)

    def configure(
        self,
        model=None,
        temperature=None,
        max_tokens=None,
        max_history_messages=None,
    ):
        if model is not None:
            self.model = model
        if temperature is not None:
            self.temperature = temperature
        if max_tokens is not None:
            self.max_tokens = max_tokens
        if max_history_messages is not None:
            self.max_history_messages = max_history_messages

        logger.info(
            "GroqService configured model=%s temperature=%s max_tokens=%s history_limit=%s",
            self.model,
            self.temperature,
            self.max_tokens,
            self.max_history_messages,
        )

    def _clean_title(self, title):
        cleaned_title = title.strip().strip("\"'")
        if cleaned_title.lower().startswith("title:"):
            cleaned_title = cleaned_title.split(":", 1)[1].strip()
        cleaned_title = cleaned_title.rstrip(".!?;:")
        words = cleaned_title.split()
        return " ".join(words[:MAX_CHAT_TITLE_WORDS])

    def generate_title(self, question):
        logger.info("Generating chat title with LLM.")
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": TITLE_PROMPT},
                {"role": "user", "content": question},
            ],
            temperature=TITLE_TEMPERATURE,
            max_tokens=TITLE_MAX_TOKENS,
            top_p=TOP_P,
            stream=False,
        )

        title = completion.choices[0].message.content or ""
        cleaned_title = self._clean_title(title)
        logger.info("Generated chat title=%r", cleaned_title)
        return cleaned_title

    def summarize_chat_history(self, session_id):
        summary_data = self.history.get_old_messages_for_summary(
            session_id,
            keep_recent_messages=self.max_history_messages,
        )
        old_messages = summary_data["messages"]
        if not old_messages:
            return None

        existing_summary = summary_data.get("chat_summary")
        old_history_text = "\n".join(
            f"{message['role'].upper()}: {message['content']}"
            for message in old_messages
        )
        user_content = old_history_text
        if existing_summary:
            user_content = (
                f"Existing summary:\n{existing_summary}\n\n"
                f"New older messages to merge:\n{old_history_text}"
            )

        logger.info(
            "Summarizing %s older message(s) for session_id=%s",
            len(old_messages),
            session_id,
        )
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": CHAT_SUMMARY_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=CHAT_SUMMARY_TEMPERATURE,
            max_tokens=CHAT_SUMMARY_MAX_TOKENS,
            top_p=TOP_P,
            stream=False,
        )

        summary = (completion.choices[0].message.content or "").strip()
        if summary:
            deleted_count = self.history.set_chat_summary_and_prune(
                session_id,
                summary,
                keep_recent_messages=self.max_history_messages,
            )
            logger.info(
                "Saved chat summary and pruned %s older message(s) for session_id=%s",
                deleted_count,
                session_id,
            )
        return summary

    def _create_completion(self, session_id, document_context=None, web_context=None):
        messages = self.history.get_groq_messages(
            session_id,
            max_history_messages=self.max_history_messages,
        )
        context_messages = []
        if document_context:
            context_messages.append(
                {
                    "role": "system",
                    "content": (
                        "Use the uploaded document context below when it is relevant. "
                        "If the answer is not in the documents, say so clearly.\n\n"
                        f"{document_context}"
                    ),
                }
            )
        if web_context:
            context_messages.append(
                {
                    "role": "system",
                    "content": (
                        "Use the web search results below when they are relevant. "
                        "Prefer recent, dated, and source-backed information. Cite the source URLs "
                        "that directly support factual claims. If a page scrape failed, treat its "
                        "search snippet as weaker evidence than scraped page content.\n\n"
                        f"{web_context}"
                    ),
                }
            )
        if context_messages:
            messages = messages[:1] + context_messages + messages[1:]

        return self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            top_p=TOP_P,
            stream=True,
        )

    def _stream_completion_to_history(
        self,
        session_id,
        document_context=None,
        web_context=None,
    ):
        completion = self._create_completion(session_id, document_context, web_context)
        answer_parts = []

        for chunk in completion:
            token = chunk.choices[0].delta.content
            if token:
                answer_parts.append(token)
                yield token

        self.history.add_message(session_id, "assistant", "".join(answer_parts))
        try:
            self.summarize_chat_history(session_id)
        except Exception as exc:
            logger.exception(
                "Failed to summarize older chat history for session_id=%s: %s",
                session_id,
                exc,
            )
        logger.info("Finished answer stream for session_id=%s", session_id)

    def improve_session_title(self, session_id, question=None):
        question = question or self.history.get_first_user_message(session_id)
        if not question:
            logger.info("No first user message found for session_id=%s", session_id)
            return None

        logger.info("Improving title for session_id=%s", session_id)
        title = self.generate_title(question)
        if title:
            self.history.rename_session(session_id, title, title_source="llm")
        return title

    def improve_all_titles(self, force=False):
        updated_count = 0
        failed_count = 0
        for session in self.history.list_sessions():
            if session.get("title_source") == "llm" and not force:
                continue

            try:
                title = self.improve_session_title(session["session_id"])
                if title:
                    updated_count += 1
            except Exception as exc:
                logger.exception(
                    "Failed to improve title for session_id=%s: %s",
                    session["session_id"],
                    exc,
                )
                failed_count += 1

        return {
            "updated_count": updated_count,
            "failed_count": failed_count,
        }

    def transcribe_audio(
        self,
        filename,
        content,
        model=VOICE_TRANSCRIPTION_MODEL,
        temperature=VOICE_TRANSCRIPTION_TEMPERATURE,
    ):
        logger.info("Transcribing audio file=%s model=%s", filename, model)
        transcription = self.client.audio.transcriptions.create(
            file=(filename, content),
            model=model,
            temperature=temperature,
            response_format="verbose_json",
        )
        return (transcription.text or "").strip()

    def stream_answer(
        self,
        session_id,
        question,
        document_context=None,
        web_context=None,
    ):
        logger.info("Starting answer stream for session_id=%s", session_id)
        should_generate_title = self.history.should_generate_title(session_id)
        self.history.add_message(session_id, "user", question)

        if should_generate_title:
            try:
                self.improve_session_title(session_id, question)
            except Exception as exc:
                logger.exception(
                    "Failed to generate title for session_id=%s: %s",
                    session_id,
                    exc,
                )

        yield from self._stream_completion_to_history(
            session_id,
            document_context,
            web_context,
        )

    def ask(self, session_id, question, document_context=None, web_context=None):
        return "".join(
            self.stream_answer(session_id, question, document_context, web_context)
        )

    def continue_answer(self, session_id, document_context=None, web_context=None):
        logger.info("Continuing answer stream for session_id=%s", session_id)
        yield from self._stream_completion_to_history(
            session_id,
            document_context,
            web_context,
        )

    def regenerate_answer(self, session_id, document_context=None, web_context=None):
        question = self.history.get_last_user_message(session_id)
        if not question:
            return

        self.history.delete_last_assistant_message(session_id)
        logger.info("Regenerating answer for session_id=%s", session_id)
        yield from self._stream_completion_to_history(
            session_id,
            document_context,
            web_context,
        )

    def edit_last_user_and_stream(
        self,
        session_id,
        question,
        document_context=None,
        web_context=None,
    ):
        updated = self.history.update_last_user_message(session_id, question)
        if not updated:
            self.history.add_message(session_id, "user", question)

        logger.info("Regenerating after user edit for session_id=%s", session_id)
        yield from self._stream_completion_to_history(
            session_id,
            document_context,
            web_context,
        )

    def edit_user_and_stream(
        self,
        session_id,
        message_id,
        question,
        document_context=None,
        web_context=None,
    ):
        updated = self.history.update_user_message(session_id, message_id, question)
        if not updated:
            return

        logger.info(
            "Regenerating after user edit for session_id=%s message_id=%s",
            session_id,
            message_id,
        )
        yield from self._stream_completion_to_history(
            session_id,
            document_context,
            web_context,
        )
