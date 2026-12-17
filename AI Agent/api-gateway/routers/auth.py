"""Authentication router (demo login)."""

import hashlib
import hmac

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.config import settings
from dependencies.auth import CurrentUser, create_access_token
from dependencies.rate_limit import limiter
from models.request import LoginRequest
from models.response import TokenResponse

router = APIRouter()


@router.post("/auth/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(request: Request, credentials: LoginRequest):
    """
    Demo login: any email signs in with the configured DEMO_PASSWORD.

    Returns a JWT to send as `Authorization: Bearer <token>`.
    """
    if not hmac.compare_digest(credentials.password, settings.demo_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    email = credentials.email.strip().lower()
    user = CurrentUser(
        # A stable ID per email, so a user's sessions stay theirs across logins.
        id=hashlib.sha256(email.encode()).hexdigest()[:16],
        email=email,
        name=email.split("@")[0],
    )
    return TokenResponse(
        access_token=create_access_token(user),
        expires_in=settings.jwt_expiration_minutes * 60,
        user=user.model_dump(),
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout() -> Response:
    """Tokens are stateless, so logging out only means the client drops its token."""
    return Response(status_code=status.HTTP_204_NO_CONTENT)
