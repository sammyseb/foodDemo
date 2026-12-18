from langchain_core.messages import AIMessage

from agents.router import RouterAgent
from tests.conftest import scripted


async def test_router_parses_json_reply():
    router = RouterAgent(scripted(AIMessage(content='Sure: {"intent": "search", "entities": {"cuisine": "thai"}}')))
    assert await router.ainvoke("thai food please") == {"intent": "search", "entities": {"cuisine": "thai"}}


async def test_router_falls_back_to_keywords_on_users_message():
    router = RouterAgent(scripted(AIMessage(content="I am not sure what you mean.")))
    result = await router.ainvoke("Find italian restaurants in Boston")
    assert result["intent"] == "search"
    assert result["entities"]["cuisine"] == "italian"


async def test_router_defaults_missing_fields():
    router = RouterAgent(scripted(AIMessage(content='{"intent": null}')))
    assert await router.ainvoke("hi") == {"intent": "chat", "entities": {}}


def test_fallback_keeps_neighbourhood_with_its_city():
    router = RouterAgent(None)
    cases = {
        "Mexican food in the Mission District, San Francisco": "the Mission District, San Francisco",
        "pizza near Capitol Hill, Seattle": "Capitol Hill, Seattle",
        "food in Boston, please": "Boston",
        "thai in Boston, cheap ones": "Boston",
        "dinner in St. Louis tonight": "St. Louis",
        "Find italian restaurants in San Francisco for 2": "San Francisco",
    }
    for text, location in cases.items():
        assert router._fallback_parse(text)["entities"].get("location") == location, text


def test_router_prompt_asks_for_the_most_specific_place():
    from agents.router import ROUTER_PROMPT

    assert "Mission District, San Francisco" in ROUTER_PROMPT and "Never shorten it to just the city" in ROUTER_PROMPT
