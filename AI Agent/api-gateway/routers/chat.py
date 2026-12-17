"""Chat router."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from clients.agent_client import AgentError
from dependencies.auth import CurrentUser, get_current_user
from dependencies.rate_limit import limiter
from models.request import ChatRequest
from models.response import ChatResponse
from services.chat_service import ChatService

logger = logging.getLogger(__name__)

router = APIRouter()


def _scoped_session_id(user: CurrentUser, session_id: str) -> str:
    """Prefix session IDs with the user ID so users can't read each other's history."""
    return f"{user.id}:{session_id}"


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("60/minute")
async def chat(
    request: Request,
    chat_request: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user)  # noqa: B008
):
    """Non-streaming chat endpoint."""
    service = ChatService()
    session_id = chat_request.session_id or service.create_session_id()

    try:
        result = await service.process_message(
            message=chat_request.message,
            session_id=_scoped_session_id(current_user, session_id),
            user_id=current_user.id
        )
    except AgentError as e:
        logger.error("Chat failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The restaurant assistant is unavailable. Please try again.",
        ) from e

    return ChatResponse(
        message=result.get("message", ""),
        session_id=session_id,
        intent=result.get("intent"),
        entities=result.get("entities")
    )


@router.post("/chat/stream")
@limiter.limit("60/minute")
async def chat_stream(
    request: Request,
    chat_request: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user)  # noqa: B008
):
    """
    Streaming chat endpoint (Server-Sent Events).

    Sends `session_id` first, then relays the agent's `intent`, `actions`,
    `content` and `error` events, then `data: [DONE]`.
    """
    service = ChatService()
    session_id = chat_request.session_id or service.create_session_id()

    async def event_generator():
        yield f"data: {json.dumps({'type': 'session_id', 'session_id': session_id})}\n\n"

        try:
            async for chunk in service.process_message_stream(
                message=chat_request.message,
                session_id=_scoped_session_id(current_user, session_id),
                user_id=current_user.id
            ):
                # The agent's session ID is the scoped one; the client already has its own.
                if chunk.get("type") == "session_id":
                    continue
                yield f"data: {json.dumps(chunk)}\n\n"
        except AgentError as e:
            logger.error("Chat stream failed: %s", e)
            error = {"type": "error", "error": "The restaurant assistant is unavailable. Please try again."}
            yield f"data: {json.dumps(error)}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )
