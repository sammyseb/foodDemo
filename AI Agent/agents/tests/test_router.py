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
