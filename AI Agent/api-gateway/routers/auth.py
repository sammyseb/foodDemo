"""Authentication router: accounts with email and password."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from db import Database, EmailTakenError, get_database, hash_password, verify_password
from dependencies.auth import CurrentUser, create_access_token, get_current_user
from dependencies.quota import today
from dependencies.rate_limit import limiter
from models.request import LoginRequest, RegisterRequest
from models.response import TokenResponse

router = APIRouter()

# Compared against when the email is unknown, so a wrong email takes as long
# as a wrong password and doesn't reveal which accounts exist.
_DUMMY_HASH = hash_password("not-a-real-password")


def _token_response(user: dict) -> TokenResponse:
    current = CurrentUser(id=user["id"], email=user["email"], name=user["name"])
    return TokenResponse(
        access_token=create_access_token(current),
        expires_in=settings.jwt_expiration_minutes * 60,
        user=current.model_dump(),
    )


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(
    request: Request,
    account: RegisterRequest,
    db: Database = Depends(get_database),  # noqa: B008
):
    """Create an account and sign in. Returns a JWT like /auth/login."""
    email = account.email.strip().lower()
    # Hashing is deliberately slow, so keep it off the event loop.
    password_hash = await run_in_threadpool(hash_password, account.password)
    try:
        user = db.create_user(email=email, name=account.name.strip(), password_hash=password_hash)
    except EmailTakenError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists"
        ) from None
    return _token_response(user)


@router.post("/auth/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(
    request: Request,
    credentials: LoginRequest,
    db: Database = Depends(get_database),  # noqa: B008
):
    """Sign in with email and password. Returns a JWT to send as `Authorization: Bearer <token>`."""
    user = db.get_user_by_email(credentials.email.strip().lower())
    stored = user["password_hash"] if user else _DUMMY_HASH
    valid = await run_in_threadpool(verify_password, credentials.password, stored)
    if not user or not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    return _token_response(user)


@router.get("/auth/me")
async def me(
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    db: Database = Depends(get_database),  # noqa: B008
):
    """The signed-in account, with today's message usage."""
    return {
        **current_user.model_dump(),
        "messages_today": db.usage(current_user.id, today()),
        "daily_message_limit": settings.daily_message_limit,
    }


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout() -> Response:
    """Tokens are stateless, so logging out only means the client drops its token."""
    return Response(status_code=status.HTTP_204_NO_CONTENT)
