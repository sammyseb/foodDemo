"""Chat router."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from clients.agent_client import AgentError, AgentTimeoutError
from dependencies.auth import CurrentUser
from dependencies.quota import use_daily_message
from dependencies.rate_limit import limiter
from models.request import ChatRequest
from models.response import ChatResponse
from services.chat_service import ChatService

logger = logging.getLogger(__name__)

UNAVAILABLE_MESSAGE = "The restaurant assistant is unavailable. Please try again."
TIMEOUT_MESSAGE = (
    "The restaurant assistant took too long to answer. Please try again; "
    "with a local model, the first answer is the slowest."
)


def _user_message(error: AgentError) -> str:
    return TIMEOUT_MESSAGE if isinstance(error, AgentTimeoutError) else UNAVAILABLE_MESSAGE

router = APIRouter()


def _scoped_session_id(user: CurrentUser, session_id: str) -> str:
    """Prefix session IDs with the user ID so users can't read each other's history."""
    return f"{user.id}:{session_id}"


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("60/minute")
async def chat(
    request: Request,
    chat_request: ChatRequest,
    current_user: CurrentUser = Depends(use_daily_message)  # noqa: B008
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
            status_code=status.HTTP_504_GATEWAY_TIMEOUT
            if isinstance(e, AgentTimeoutError)
            else status.HTTP_502_BAD_GATEWAY,
            detail=_user_message(e),
        ) from e

    return ChatResponse(
        message=result.get("message", ""),
        session_id=session_id,
        intent=result.get("intent"),
        entities=result.get("entities"),
        restaurants=result.get("restaurants") or [],
    )


@router.post("/chat/stream")
@limiter.limit("60/minute")
async def chat_stream(
    request: Request,
    chat_request: ChatRequest,
    current_user: CurrentUser = Depends(use_daily_message)  # noqa: B008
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
            error = {"type": "error", "error": _user_message(e)}
            yield f"data: {json.dumps(error)}\n\n"
        except Exception:
            # Never cut the stream off mid-response: the browser would only
            # see a broken connection.
            logger.exception("Chat stream failed unexpectedly")
            error = {"type": "error", "error": UNAVAILABLE_MESSAGE}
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
