"""Structured restaurant results reach the API as a 'restaurants' event."""

import json

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from agents.search import SearchAgent
from app.main import app, app_state
from tests.conftest import REAL_PLACE, FakeToolFactory, make_factory, scripted, structured_search

TOOL_CALL = AIMessage(
    content="",
    tool_calls=[{"name": "structured_search", "args": {"location": "Seattle"}, "id": "call_1"}],
)


async def test_restaurants_from_the_models_own_search():
    model = scripted(TOOL_CALL, AIMessage(content="Try Real Place."))
    agent = SearchAgent(model, FakeToolFactory([structured_search]))
    result = await agent.ainvoke([HumanMessage(content="food in Seattle")], {"location": "Seattle"})
    # The duplicate is dropped.
    assert result["restaurants"] == [REAL_PLACE]
    assert "Real Place" in result["tool_outputs"][0]["output"]
    assert result["trace"] == {
        "searched_by": "model",
        "model_tool_calls": [{"name": "structured_search", "args": {"location": "Seattle"}}],
        "model_answer": "Try Real Place.",
    }


async def test_restaurants_from_the_safeguard_search():
    model = scripted(AIMessage(content="Canlis, 4.5 stars"), AIMessage(content="Real Place it is."))
    agent = SearchAgent(model, FakeToolFactory([structured_search]))
    result = await agent.ainvoke([HumanMessage(content="food in Seattle")], {"location": "Seattle"})
    assert result["response"] == "Real Place it is."
    assert result["restaurants"] == [REAL_PLACE]


def test_stream_sends_restaurants_before_the_answer():
    model = scripted(
        AIMessage(content='{"intent": "search", "entities": {"location": "Seattle"}}'),
        TOOL_CALL,
        AIMessage(content="Try Real Place."),
    )
    app_state.initialize(make_factory(model, FakeToolFactory([structured_search])))
    try:
        with TestClient(app) as client:
            response = client.post("/agent/chat/stream", json={"message": "food in Seattle", "session_id": "r1"})
            events = [json.loads(line[6:]) for line in response.text.splitlines()
                      if line.startswith("data: {")]
    finally:
        app_state.graph = None

    types = [e["type"] for e in events]
    assert types.index("restaurants") < types.index("content")
    assert next(e for e in events if e["type"] == "restaurants")["data"] == [REAL_PLACE]
