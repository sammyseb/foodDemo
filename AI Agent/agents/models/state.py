"""State definitions for LangGraph."""

from typing import Annotated, Any, Dict, List, Optional, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    """
    State managed by the LangGraph workflow.

    `messages` accumulates across turns of a session (the graph is compiled
    with a checkpointer keyed by session ID). The other fields describe the
    current turn and are reset on each new message.
    """

    # Conversation history (add_messages appends instead of replacing)
    messages: Annotated[List[Any], add_messages]

    # Intent classification for the current turn
    intent: Optional[str]
    entities: Dict[str, Any]

    # Raw tool results from the search agent for the current turn
    tool_outputs: List[dict]

    # Restaurants the search found this turn (structured, for cards)
    restaurants: List[dict]

    # How the search went this turn: who searched ("model", "safeguard" or
    # None) and the tool calls the model made. Used by the evals.
    search_trace: Dict[str, Any]

    # Final response to the user for the current turn
    final_response: str

    # Error message, if the turn failed
    error: Optional[str]
