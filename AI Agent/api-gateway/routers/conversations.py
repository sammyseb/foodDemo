"""Saved conversations (the Inbox), stored per account."""

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status

from app.config import settings
from db import Database, get_database
from dependencies.auth import CurrentUser, get_current_user
from models.request import ConversationRequest

router = APIRouter()

ConversationId = Path(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


@router.get("/conversations")
async def list_conversations(
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    db: Database = Depends(get_database),  # noqa: B008
):
    """The account's saved conversations, most recent first, with their messages."""
    return {"conversations": db.list_conversations(current_user.id, settings.max_conversations)}


@router.put("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def save_conversation(
    conversation: ConversationRequest,
    conversation_id: str = ConversationId,
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    db: Database = Depends(get_database),  # noqa: B008
) -> Response:
    """Save a conversation, replacing any earlier copy. Only the most recent are kept."""
    db.save_conversation(
        current_user.id,
        {"id": conversation_id, **conversation.model_dump(exclude_none=True)},
        keep=settings.max_conversations,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: str = ConversationId,
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    db: Database = Depends(get_database),  # noqa: B008
) -> Response:
    """Delete one of the account's conversations."""
    if not db.delete_conversation(current_user.id, conversation_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
