"""Response models."""

from typing import Any, Optional
from pydantic import BaseModel


class ChatResponse(BaseModel):
    """Chat response."""
    message: str
    session_id: str
    intent: Optional[str] = None
    entities: Optional[dict] = None
    restaurants: list[dict] = []


class SearchResponse(BaseModel):
    """Restaurant search results."""
    restaurants: list[dict]
    source: Optional[str] = None


class TokenResponse(BaseModel):
    """Login response."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


class ErrorResponse(BaseModel):
    """Error response."""
    error: str
    message: str
    details: Optional[Any] = None


class SuccessResponse(BaseModel):
    """Generic success response."""
    message: str
    data: Optional[dict] = None
