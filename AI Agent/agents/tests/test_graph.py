from langchain_core.messages import AIMessage

from graph.builder import create_agent_graph, create_turn_input, session_config
from graph.nodes import SEARCH_FAILED_MESSAGE
from tests.conftest import FakeToolFactory, make_factory, scripted, search_turn_replies


def build(model, tool_factory=None):
    factory = make_factory(model, tool_factory)
    return create_agent_graph(factory.create_router(), factory.create_search(), factory.llm)


async def test_search_turn_calls_tool_and_returns_agent_answer():
    model = scripted(*search_turn_replies())
    graph = build(model)

    result = await graph.ainvoke(create_turn_input("italian food in Boston"), session_config("s1"))

    assert result["intent"] == "search"
    assert result["entities"] == {"cuisine": "italian", "location": "Boston"}
    assert result["final_response"] == "Try Test Trattoria at 1 Main St."
    assert result["tool_outputs"][0]["tool"] == "google_places_search"
    assert "Test Trattoria" in result["tool_outputs"][0]["output"]
    # The router's entities are passed on to the search agent as a hint.
    search_prompt = model.calls[1][-1].text
    assert 'location="Boston"' in search_prompt and 'cuisine="italian"' in search_prompt


async def test_chat_turn_skips_search():
    model = scripted(AIMessage(content='{"intent": "chat", "entities": {}}'), AIMessage(content="Hello! Hungry?"))
    graph = build(model, FakeToolFactory(error=AssertionError("tools must not load for chat")))

    result = await graph.ainvoke(create_turn_input("hi there"), session_config("s1"))

    assert result["intent"] == "chat"
    assert result["final_response"] == "Hello! Hungry?"


async def test_session_keeps_history_and_resets_turn_fields():
    model = scripted(
        *search_turn_replies(),
        AIMessage(content='{"intent": "chat", "entities": {}}'),
        AIMessage(content="You're welcome!"),
    )
    graph = build(model)

    await graph.ainvoke(create_turn_input("italian food in Boston"), session_config("s1"))
    result = await graph.ainvoke(create_turn_input("thanks"), session_config("s1"))

    assert result["final_response"] == "You're welcome!"
    assert result["tool_outputs"] == []
    assert [m.text for m in result["messages"]] == [
        "italian food in Boston",
        "Try Test Trattoria at 1 Main St.",
        "thanks",
        "You're welcome!",
    ]
    # A different session starts with no history.
    other = graph.get_state(session_config("s2"))
    assert not other.values


async def test_unreachable_mcp_server_gives_friendly_error():
    model = scripted(AIMessage(content='{"intent": "search", "entities": {}}'))
    graph = build(model, FakeToolFactory(error=ConnectionError("connection refused")))

    result = await graph.ainvoke(create_turn_input("pizza nearby"), session_config("s1"))

    assert result["final_response"].startswith(SEARCH_FAILED_MESSAGE)
    assert "connection refused" in result["final_response"]
    assert "connection refused" in result["error"]
