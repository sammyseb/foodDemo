"""FastAPI application for the Restaurant Agent."""

import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agents.factory import AgentFactory
from agents.search import search_restaurants
from app.config import get_settings
from app.errors import describe_error
from graph.builder import create_agent_graph, create_turn_input, session_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AppState:
    """Application state: the agent factory and the compiled graph."""

    def __init__(self):
        self.factory: Optional[AgentFactory] = None
        self.graph = None

    def initialize(self, factory: Optional[AgentFactory] = None):
        """Create the agents and compile the graph."""
        logger.info("Initializing Restaurant Agent...")
        self.factory = factory or AgentFactory(get_settings())
        self.graph = create_agent_graph(
            self.factory.create_router(),
            self.factory.create_search(),
            self.factory.llm,
        )
        logger.info("Restaurant Agent initialized!")


app_state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    if app_state.graph is None:
        app_state.initialize()
    yield
    logger.info("Shutting down Restaurant Agent...")


# Create FastAPI app
app = FastAPI(
    title="Restaurant Agent API",
    description="AI-powered restaurant assistant using LangGraph",
    version="1.0.0",
    lifespan=lifespan
)


# Request/Response models
class ChatRequest(BaseModel):
    """Chat request model."""

    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None
    user_id: Optional[str] = None


class ChatResponse(BaseModel):
    """Chat response model."""

    message: str
    session_id: str
    intent: Optional[str] = None
    entities: Optional[dict] = None
    restaurants: list[dict] = []


class SearchRequest(BaseModel):
    """Direct restaurant search (no model), for browsing pages."""

    location: str = Field(..., min_length=1, max_length=200)
    cuisine: str = Field("", max_length=50)
    place_type: str = Field("", max_length=30)
    radius: Optional[int] = Field(None, ge=100, le=10000)
    limit: Optional[int] = Field(None, ge=1, le=25)


class SearchResponse(BaseModel):
    restaurants: list[dict]
    source: Optional[str] = None


def _sse(payload) -> str:
    """Format one Server-Sent Events message."""
    return f"data: {json.dumps(payload)}\n\n"


# Health check
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "service": "restaurant-agent"
    }


@app.get("/ready")
async def readiness_check():
    """Readiness check endpoint."""
    return {"status": "ready"}


@app.post("/agent/search", response_model=SearchResponse)
async def search(request: SearchRequest):
    """Search restaurants directly with the MCP tools, without the model."""
    try:
        result = await search_restaurants(
            app_state.factory.tool_factory,
            location=request.location,
            cuisine=request.cuisine,
            place_type=request.place_type,
            radius=request.radius,
            limit=request.limit,
        )
    except Exception as e:
        logger.exception("Search failed")
        raise HTTPException(status_code=502, detail="The restaurant search is unavailable.") from e
    if result["error"]:
        raise HTTPException(status_code=422 if "could not find a place" in result["error"] else 502,
                            detail=result["error"])
    return SearchResponse(restaurants=result["restaurants"], source=result["source"])


# Chat endpoints
@app.post("/agent/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Non-streaming chat endpoint.

    Send a message and get a response. Reuse `session_id` to continue a
    conversation.
    """
    session_id = request.session_id or str(uuid.uuid4())

    try:
        result = await app_state.graph.ainvoke(
            create_turn_input(request.message), session_config(session_id)
        )
    except Exception as e:
        logger.exception("Error in chat")
        raise HTTPException(status_code=500, detail=describe_error(e)) from e

    return ChatResponse(
        message=result.get("final_response", ""),
        session_id=session_id,
        intent=result.get("intent"),
        entities=result.get("entities"),
        restaurants=result.get("restaurants") or [],
    )


@app.post("/agent/chat/stream")
async def chat_stream(request: ChatRequest):
    """
    Streaming chat endpoint (Server-Sent Events).

    Events, each a `data:` line holding JSON:
      {"type": "session_id", "session_id": ...}  first
      {"type": "intent", "data": {"intent": ..., "entities": {...}}}
      {"type": "actions", "data": [{"tool": ..., "output": ...}]}
      {"type": "restaurants", "data": [{"name": ..., "address": ..., ...}]}
      {"type": "content", "text": ...}
      {"type": "error", "error": ...}
    followed by a final `data: [DONE]`.
    """
    session_id = request.session_id or str(uuid.uuid4())

    async def event_generator():
        yield _sse({"type": "session_id", "session_id": session_id})

        try:
            async for chunk in app_state.graph.astream(
                create_turn_input(request.message),
                session_config(session_id),
                stream_mode="updates",
            ):
                for update in chunk.values():
                    if not update:
                        continue
                    if update.get("intent"):
                        yield _sse({
                            "type": "intent",
                            "data": {
                                "intent": update["intent"],
                                "entities": update.get("entities") or {},
                            },
                        })
                    if update.get("tool_outputs"):
                        yield _sse({"type": "actions", "data": update["tool_outputs"]})
                    if update.get("restaurants"):
                        yield _sse({"type": "restaurants", "data": update["restaurants"]})
                    if update.get("error"):
                        yield _sse({"type": "error", "error": update["error"]})
                    if update.get("final_response"):
                        yield _sse({"type": "content", "text": update["final_response"]})
        except Exception as e:
            logger.exception("Error in chat stream")
            yield _sse({"type": "error", "error": describe_error(e)})

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# Run the app
if __name__ == "__main__":
    import uvicorn
    
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
