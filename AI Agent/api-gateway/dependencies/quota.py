"""Daily message limit per account (each chat message spends AI credit)."""

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status

from app.config import settings
from db import Database, get_database
from dependencies.auth import CurrentUser, get_current_user


def today() -> str:
    """Today's date in UTC; limits reset at midnight UTC."""
    return datetime.now(timezone.utc).date().isoformat()


async def use_daily_message(
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    db: Database = Depends(get_database),  # noqa: B008
) -> CurrentUser:
    """Count one chat message for the user, or refuse with 429 when today's limit is used up."""
    if db.use_quota(current_user.id, today(), settings.daily_message_limit) is None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"You've used all {settings.daily_message_limit} messages for today. "
            "The limit resets at midnight UTC.",
        )
    return current_user
