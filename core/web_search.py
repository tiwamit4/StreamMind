"""Serper web search helpers."""

from dataclasses import dataclass
import http.client
import json
import logging
import os

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

SERPER_HOST = "google.serper.dev"
SERPER_SEARCH_PATH = "/search"
SERPER_GL = "in"
WEB_SEARCH_RESULT_COUNT = 5


@dataclass(frozen=True)
class WebSource:
    title: str
    url: str
    snippet: str = ""
    published_date: str | None = None

    def as_dict(self):
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "published_date": self.published_date,
        }


@dataclass(frozen=True)
class WebSearchData:
    context: str
    sources: list[WebSource]

    def as_dict(self):
        return {
            "context": self.context,
            "sources": [source.as_dict() for source in self.sources],
        }


def serper_search(query):
    """Runs Google Serper search and returns the raw JSON response."""
    api_key = os.getenv("SERPER_API_KEY")
    if not api_key:
        raise RuntimeError("SERPER_API_KEY is not set in StreamMind/.env.")

    payload = json.dumps(
        {
            "q": query,
            "gl": os.getenv("SERPER_GL", SERPER_GL),
        }
    )
    headers = {
        "X-API-KEY": api_key,
        "Content-Type": "application/json",
    }

    conn = http.client.HTTPSConnection(SERPER_HOST)
    try:
        conn.request("POST", SERPER_SEARCH_PATH, payload, headers)
        response = conn.getresponse()
        data = response.read()
    finally:
        conn.close()

    if response.status >= 400:
        message = data.decode("utf-8", errors="replace")
        raise RuntimeError(f"Serper search failed with status {response.status}: {message}")

    return json.loads(data.decode("utf-8"))


def parse_serper_results(payload):
    """Converts Serper organic results into StreamMind source objects."""
    sources = []
    for item in payload.get("organic", [])[:WEB_SEARCH_RESULT_COUNT]:
        title = item.get("title") or "Untitled"
        url = item.get("link") or ""
        if not url:
            continue
        sources.append(
            WebSource(
                title=title,
                url=url,
                snippet=item.get("snippet") or "",
                published_date=item.get("date"),
            )
        )
    return sources


def build_web_context(query, sources):
    sections = [
        "Use the following web search results as source-backed context.",
        f"Query: {query}",
    ]
    for index, source in enumerate(sources, start=1):
        parts = [
            f"[{index}] {source.title}",
            f"URL: {source.url}",
        ]
        if source.published_date:
            parts.append(f"Date: {source.published_date}")
        if source.snippet:
            parts.append(f"Snippet: {source.snippet}")
        sections.append("\n".join(parts))
    return "\n\n".join(sections)


def get_web_search_data(query, progress_callback=None):
    """Searches Serper and returns model-ready context plus structured sources."""
    query = query.strip()
    if not query:
        return None

    if progress_callback:
        progress_callback("Searching the web with Serper...")

    try:
        payload = serper_search(query)
    except Exception as exc:
        logger.exception("Serper search failed: %s", exc)
        return None

    sources = parse_serper_results(payload)
    if not sources:
        return None

    return WebSearchData(
        context=build_web_context(query, sources),
        sources=sources,
    )


def get_web_search_context(query, progress_callback=None):
    """Compatibility wrapper that returns only model-ready web context text."""
    search_data = get_web_search_data(query, progress_callback=progress_callback)
    if not search_data:
        return None
    return search_data.context
