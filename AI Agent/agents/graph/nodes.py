"""Graph nodes for LangGraph orchestration."""

import logging
from typing import Any, Callable, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agents.router import RouterAgent
from agents.search import SearchAgent
from app.constants import INTENT_MAPPING
from app.errors import describe_error

logger = logging.getLogger(__name__)

SEARCH_FAILED_MESSAGE = (
    "Sorry, I couldn't search for restaurants right now. "
    "Please try again in a moment."
)

CHAT_PROMPT = """You are a friendly restaurant assistant.
Respond in a friendly, helpful way. You cannot look restaurants up in this
reply, so never name, list or describe specific restaurants. If the user seems
hungry or is looking for somewhere to eat, ask what and where they'd like to
eat so you can search for them."""


def _last_user_text(state: Dict[str, Any]) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return message.text
    return ""


def make_classify_intent(router: RouterAgent) -> Callable:
    async def classify_intent(state: Dict[str, Any]) -> Dict[str, Any]:
        """Classify the latest user message and extract entities."""
        try:
            result = await router.ainvoke(_last_user_text(state))
        except Exception:
            logger.exception("Intent classification failed")
            result = {"intent": "chat", "entities": {}}
        return {
            "intent": result.get("intent") or "chat",
            "entities": result.get("entities") or {},
        }

    return classify_intent


def route_by_intent(state: Dict[str, Any]) -> str:
    """Map the detected intent to the next node."""
    return INTENT_MAPPING.get(state.get("intent") or "chat", "generate_response")


def make_execute_search(search: SearchAgent) -> Callable:
    async def execute_search(state: Dict[str, Any]) -> Dict[str, Any]:
        """Run the search agent and record its answer."""
        try:
            result = await search.ainvoke(state["messages"], state.get("entities"))
        except Exception as e:
            logger.exception("Search agent failed")
            reason = describe_error(e)
            message = f"{SEARCH_FAILED_MESSAGE}\n\n{reason}"
            return {
                "error": reason,
                "tool_outputs": [],
                "restaurants": [],
                "final_response": message,
                "messages": [AIMessage(content=message)],
            }

        response = result["response"] or "I couldn't find any restaurants for that."
        return {
            "tool_outputs": result["tool_outputs"],
            "restaurants": result.get("restaurants", []),
            "search_trace": result.get("trace", {}),
            "final_response": response,
            "messages": [AIMessage(content=response)],
        }

    return execute_search


def make_generate_response(llm: BaseChatModel) -> Callable:
    async def generate_response(state: Dict[str, Any]) -> Dict[str, Any]:
        """Reply conversationally when no search is needed."""
        response = await llm.ainvoke(
            [SystemMessage(content=CHAT_PROMPT), *state.get("messages", [])]
        )
        return {
            "final_response": response.text,
            "messages": [AIMessage(content=response.text)],
        }

    return generate_response
