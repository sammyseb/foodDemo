"""Shared test fixtures: a scripted chat model and a fake MCP tool loader."""

import sys
from pathlib import Path
from typing import Any, List

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool, tool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.factory import AgentFactory  # noqa: E402
from app.config import Settings  # noqa: E402


class ScriptedChatModel(GenericFakeChatModel):
    """Fake chat model that replies with a fixed script and accepts tools."""

    calls: List[Any] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append(list(messages))
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def scripted(*replies: AIMessage) -> ScriptedChatModel:
    model = ScriptedChatModel(messages=iter(replies))
    model.calls = []
    return model


@tool
def google_places_search(query: str) -> str:
    """Search for places."""
    return f"Found 1 results:\n\nName  Test Trattoria\n   Address: 1 Main St\n   (query: {query})"


class FakeToolFactory:
    def __init__(self, tools: List[BaseTool] | None = None, error: Exception | None = None):
        self.tools = tools if tools is not None else [google_places_search]
        self.error = error

    async def get_tools(self) -> List[BaseTool]:
        if self.error:
            raise self.error
        return self.tools


def make_factory(model, tool_factory=None) -> AgentFactory:
    return AgentFactory(Settings(), llm=model, tool_factory=tool_factory or FakeToolFactory())


def search_turn_replies(intent_json: str = '{"intent": "search", "entities": {"cuisine": "italian", "location": "Boston"}}') -> List[AIMessage]:
    """Model replies for one search turn: router JSON, a tool call, then the answer."""
    return [
        AIMessage(content=intent_json),
        AIMessage(
            content="",
            tool_calls=[{"name": "google_places_search", "args": {"query": "italian in Boston"}, "id": "call_1"}],
        ),
        AIMessage(content="Try Test Trattoria at 1 Main St."),
    ]


@tool
def osm_restaurant_search(location: str, cuisine: str = "") -> str:
    """Find restaurants near a place."""
    return f"Found 1 results:\n\nName: Real Place\n   Address: 1 Real St, {location}\n   Cuisine: {cuisine}\n   Map: https://www.openstreetmap.org/node/1"


REAL_PLACE = {
    "id": "osm:node/1", "name": "Real Place", "address": "1 Real St, Seattle", "lat": 47.6, "lon": -122.3,
    "map_url": "https://www.openstreetmap.org/node/1", "source": "openstreetmap",
}


@tool(response_format="content_and_artifact")
def structured_search(location: str, cuisine: str = "") -> tuple:
    """Find restaurants near a place (returns structured results, like the MCP server)."""
    text = "Found 1 results:\n\nName: Real Place\n   Address: 1 Real St, Seattle"
    return text, {"structured_content": {"restaurants": [REAL_PLACE, dict(REAL_PLACE)], "source": "openstreetmap"}}
