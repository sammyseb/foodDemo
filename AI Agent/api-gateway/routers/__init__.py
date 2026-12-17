"""Routers package."""

from .auth import router as auth_router
from .chat import router as chat_router
from .search import router as search_router

__all__ = ["auth_router", "chat_router", "search_router"]
