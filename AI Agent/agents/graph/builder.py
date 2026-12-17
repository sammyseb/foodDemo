"""Graph builder for LangGraph."""

from typing import Any, Dict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from agents.router import RouterAgent
from agents.search import SearchAgent
from models.state import AgentState

from .nodes import (
    make_classify_intent,
    make_execute_search,
    make_generate_response,
    route_by_intent,
)


def create_agent_graph(router_agent: RouterAgent, search_agent: SearchAgent, llm: BaseChatModel):
    """
    Build and compile the LangGraph workflow.

        START -> classify_intent -> (search_agent | generate_response) -> END

    The graph keeps each session's conversation in memory, keyed by the
    `thread_id` in the run config (see `session_config`). History is lost
    when the service restarts.
    """
    graph = StateGraph(AgentState)

    graph.add_node("classify_intent", make_classify_intent(router_agent))
    graph.add_node("search_agent", make_execute_search(search_agent))
    graph.add_node("generate_response", make_generate_response(llm))

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        route_by_intent,
        {"search_agent": "search_agent", "generate_response": "generate_response"},
    )
    graph.add_edge("search_agent", END)
    graph.add_edge("generate_response", END)

    return graph.compile(checkpointer=InMemorySaver())


def create_turn_input(message: str) -> Dict[str, Any]:
    """Input for one conversation turn: the new message plus reset per-turn fields."""
    return {
        "messages": [HumanMessage(content=message)],
        "intent": None,
        "entities": {},
        "tool_outputs": [],
        "restaurants": [],
        "search_trace": {},
        "final_response": "",
        "error": None,
    }


def session_config(session_id: str) -> Dict[str, Any]:
    """Run config that ties a graph run to a session's conversation history."""
    return {"configurable": {"thread_id": session_id}}
