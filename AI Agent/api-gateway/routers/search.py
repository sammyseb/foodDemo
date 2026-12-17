"""Restaurant search router (for browsing; no AI involved)."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status

from clients.agent_client import AgentError, AgentRequestError, AgentTimeoutError, get_agent_client
from dependencies.auth import CurrentUser, get_current_user
from dependencies.rate_limit import limiter
from models.request import SearchRequest
from models.response import SearchResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/search", response_model=SearchResponse)
@limiter.limit("30/minute")
async def search(
    request: Request,
    search_request: SearchRequest,
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
):
    """Find restaurants near a place, optionally by cuisine and type."""
    try:
        result = await get_agent_client().search(**search_request.model_dump(exclude_none=True))
    except AgentRequestError as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from e
    except AgentTimeoutError as e:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="The search took too long.") from e
    except AgentError as e:
        logger.error("Search failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="The restaurant search is unavailable. Please try again."
        ) from e
    return SearchResponse(restaurants=result.get("restaurants", []), source=result.get("source"))
