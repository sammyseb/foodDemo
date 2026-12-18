"""Request models."""

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, EmailStr


class ChatRequest(BaseModel):
    """Chat request model."""
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None


class ConversationMessage(BaseModel):
    """One message of a saved conversation."""
    id: str = Field(..., max_length=64)
    role: Literal["user", "assistant", "system"]
    content: str = Field(..., max_length=20000)
    timestamp: str = Field(..., max_length=40)
    restaurants: Optional[list[dict[str, Any]]] = Field(None, max_length=50)


class ConversationRequest(BaseModel):
    """A conversation to save (the whole conversation, replacing any earlier copy)."""
    title: str = Field(..., min_length=1, max_length=200)
    messages: list[ConversationMessage] = Field(..., max_length=200)
    createdAt: str = Field(..., max_length=40)
    updatedAt: str = Field(..., max_length=40)


class SearchRequest(BaseModel):
    """Restaurant search request (browsing, no AI)."""
    location: str = Field(..., min_length=1, max_length=200)
    cuisine: str = Field("", max_length=50)
    place_type: str = Field("", max_length=30)
    radius: Optional[int] = Field(None, ge=100, le=10000)
    limit: Optional[int] = Field(None, ge=1, le=25)


class ReservationRequest(BaseModel):
    """Reservation request."""
    restaurant_id: str
    date: str
    time: str
    party_size: int = Field(2, ge=1)
    customer_name: str
    email: EmailStr
    phone: str
    special_requests: Optional[str] = None


class LoginRequest(BaseModel):
    """Login request."""
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    """Registration request."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=200)
    name: str = Field(..., min_length=1, max_length=60)
