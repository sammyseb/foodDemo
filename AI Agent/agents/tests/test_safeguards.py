"""The assistant must not present restaurants it didn't search for."""

from langchain_core.messages import AIMessage, HumanMessage

from agents.router import RouterAgent
from agents.search import ASK_LOCATION_MESSAGE, SearchAgent
from graph.builder import create_agent_graph, create_turn_input, session_config
from tests.conftest import FakeToolFactory, make_factory, osm_restaurant_search, scripted

INVENTED = AIMessage(content="Here are some places: 1. Canlis, rating 4.5, $$$")


async def test_router_sends_restaurant_questions_labelled_chat_to_search():
    router = RouterAgent(scripted(AIMessage(content='{"intent": "chat", "entities": {}}')))
    result = await router.ainvoke("resturants in seattle?")
    assert result == {"intent": "search", "entities": {"location": "seattle"}}


async def test_router_keeps_model_entities_when_overriding():
    router = RouterAgent(scripted(AIMessage(content='{"intent": "chat", "entities": {"location": "Seattle, WA"}}')))
    result = await router.ainvoke("any good food in seattle?")
    assert result["intent"] == "search"
    assert result["entities"]["location"] == "Seattle, WA"


async def test_answer_without_search_is_replaced_by_a_real_search():
    # The model skips the tool and invents places; the agent then searches
    # itself and has the model summarize only the real results.
    model = scripted(INVENTED, AIMessage(content="I found Real Place at 1 Real St."))
    agent = SearchAgent(model, FakeToolFactory([osm_restaurant_search]))

    result = await agent.ainvoke(
        [HumanMessage(content="italian in Seattle?")], {"location": "Seattle", "cuisine": "italian"}
    )

    assert result["response"] == "I found Real Place at 1 Real St."
    assert result["tool_outputs"][0]["tool"] == "osm_restaurant_search"
    assert "1 Real St, Seattle" in result["tool_outputs"][0]["output"]
    assert "Cuisine: italian" in result["tool_outputs"][0]["output"]
    assert result["trace"]["searched_by"] == "safeguard"
    assert result["trace"]["model_tool_calls"] == []
    summary_prompt = model.calls[-1][0].text
    assert "Real Place" in summary_prompt and "ONLY these" in summary_prompt
    assert "Canlis" not in result["response"]


async def test_query_style_tool_is_used_when_no_location_tool():
    from tests.conftest import google_places_search

    model = scripted(INVENTED, AIMessage(content="Test Trattoria it is."))
    agent = SearchAgent(model, FakeToolFactory([google_places_search]))
    result = await agent.ainvoke([HumanMessage(content="thai in Boston")], {"location": "Boston", "cuisine": "thai"})
    assert "(query: thai restaurants in Boston)" in result["tool_outputs"][0]["output"]


async def test_no_place_on_first_question_asks_where():
    model = scripted(INVENTED)
    agent = SearchAgent(model, FakeToolFactory([osm_restaurant_search]))
    result = await agent.ainvoke([HumanMessage(content="I'm hungry, recommend something")], {})
    assert result["response"] == ASK_LOCATION_MESSAGE
    assert result["tool_outputs"] == [] and result["restaurants"] == []
    assert result["trace"] == {
        "searched_by": None, "model_tool_calls": [], "model_answer": "Here are some places: 1. Canlis, rating 4.5, $$$",
    }


async def test_follow_up_without_place_keeps_models_answer():
    model = scripted(AIMessage(content="Of those, Real Place is cheapest."))
    agent = SearchAgent(model, FakeToolFactory([osm_restaurant_search]))
    history = [
        HumanMessage(content="italian in Seattle"),
        AIMessage(content="I found Real Place."),
        HumanMessage(content="which is cheapest?"),
    ]
    result = await agent.ainvoke(history, {})
    assert result["response"] == "Of those, Real Place is cheapest."


async def test_full_graph_never_shows_invented_answer():
    model = scripted(
        AIMessage(content='{"intent": "chat", "entities": {}}'),  # router mislabels
        INVENTED,  # search agent skips the tool
        AIMessage(content="Real Place is at 1 Real St."),  # summary of real results
    )
    factory = make_factory(model, FakeToolFactory([osm_restaurant_search]))
    graph = create_agent_graph(factory.create_router(), factory.create_search(), factory.llm)

    result = await graph.ainvoke(create_turn_input("resturants in seattle?"), session_config("s"))

    assert result["intent"] == "search"
    assert result["final_response"] == "Real Place is at 1 Real St."


def test_entity_hint_asks_for_a_search_only_when_the_place_is_known():
    assert SearchAgent._entity_hint({"location": "Seattle", "cuisine": "italian"}) == (
        'Call the restaurant search tool now with location="Seattle", cuisine="italian", '
        "then answer from its results."
    )
    assert SearchAgent._entity_hint({"location": "Denver"}) == (
        'Call the restaurant search tool now with location="Denver", then answer from its results.'
    )
    assert SearchAgent._entity_hint({"location": "Boston", "price_range": "cheap"}).endswith(
        "Preferences: price range: cheap."
    )

    without_place = SearchAgent._entity_hint({"cuisine": "sushi"})
    assert "search tool" not in without_place and "No place was given" in without_place

    assert SearchAgent._entity_hint({}) == ""
