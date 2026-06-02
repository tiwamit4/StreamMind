"""Composed SQLite repository for StreamMind chat history."""

from StreamMind.db.base import BaseRepository
from StreamMind.db.documents import DocumentRepositoryMixin
from StreamMind.db.messages import MessageRepositoryMixin
from StreamMind.db.migration import JsonMigrationMixin
from StreamMind.db.schema import SchemaMixin
from StreamMind.db.sessions import SessionRepositoryMixin


class ChatHistoryRepository(
    JsonMigrationMixin,
    SchemaMixin,
    SessionRepositoryMixin,
    MessageRepositoryMixin,
    DocumentRepositoryMixin,
    BaseRepository,
):
    """SQLite repository composed from focused persistence mixins."""
