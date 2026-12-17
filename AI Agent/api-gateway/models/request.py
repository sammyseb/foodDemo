"""Request models."""

from typing import Optional
from pydantic import BaseModel, Field, EmailStr


class ChatRequest(BaseModel):
    """Chat request model."""
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None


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
    password: str = Field(..., min_length=1)


class RegisterRequest(BaseModel):
    """Registration request."""
    email: EmailStr
    password: str
    name: str
