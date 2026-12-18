"""Search agent for restaurant search."""

from typing import Any, Dict, List, Optional, Sequence

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from tools.factory import ToolFactory

# Search agent system prompt
SEARCH_PROMPT = """You are a restaurant search specialist.

Your job is to help users find restaurants using the available search tools.

Rules:
1. Only recommend restaurants that a search tool returned in this conversation.
   Never invent restaurants, addresses, ratings, prices or other details.
2. Only state details the tool returned. If a result has no rating or price,
   leave it out; don't guess.
3. If a search fails or returns an error, tell the user the search didn't work
   and suggest trying again or rephrasing. Do not list restaurants from memory.
4. If a search finds nothing, say so and suggest a nearby area, a larger
   radius or a different cuisine.
5. Search with the user's place and cuisine, e.g. location "Seattle" with
   cuisine "italian". Ask a follow-up question if the place is missing.

The app shows every restaurant you found as a card with its address, hours,
phone, website, map link, and rating and photo when available. So don't list
those details again: write a short, friendly reply (two to four sentences)
that says what you found and mentions a few standouts by name, using only the
search results."""


SUMMARY_PROMPT = """You are a friendly restaurant assistant. Below are the results of a
restaurant search for the user's latest message. Answer using ONLY these
results: do not add restaurants, ratings, prices or other details that are not
in them. If the results are an error or empty, say the search found nothing and
suggest how to change it. The app shows each restaurant as a card with its
details, so keep it to two to four friendly sentences that mention a few
standouts by name.

Search results:
{results}"""

ASK_LOCATION_MESSAGE = (
    "Where would you like to eat? Tell me a city or neighborhood "
    "(and a cuisine, if you have one in mind) and I'll search for restaurants there."
)


def restaurants_from(tool_messages: Sequence[ToolMessage]) -> List[Dict[str, Any]]:
    """
    Collect the restaurants from search tools' structured results.

    The MCP server returns {"restaurants": [...]} as structured content, which
    the MCP adapter puts on the ToolMessage as artifact["structured_content"].
    """
    restaurants: List[Dict[str, Any]] = []
    seen: set = set()
    for message in tool_messages:
        artifact = message.artifact if isinstance(message.artifact, dict) else {}
        structured = artifact.get("structured_content") or {}
        for restaurant in structured.get("restaurants") or []:
            key = restaurant.get("id") or restaurant.get("name")
            if isinstance(restaurant, dict) and key not in seen:
                seen.add(key)
                restaurants.append(restaurant)
    return restaurants


class SearchAgent:
    """
    Search agent that helps users find restaurants.

    A tool-calling agent (LangChain `create_agent`) that uses the MCP search
    tools. The agent graph is built on first use, once the tools have been
    loaded from the MCP server.
    """

    def __init__(self, llm: BaseChatModel, tool_factory: ToolFactory):
        self.llm = llm
        self.tool_factory = tool_factory
        self.system_prompt = SEARCH_PROMPT
        self._agent = None

    async def _get_agent(self):
        if self._agent is None:
            tools = await self.tool_factory.get_tools()
            self._agent = create_agent(self.llm, tools, system_prompt=self.system_prompt)
        return self._agent

    async def ainvoke(
        self,
        messages: Sequence[BaseMessage],
        entities: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Search for restaurants for the latest user message.

        Args:
            messages: The conversation so far, ending with the user's message
            entities: Entities the router extracted (location, cuisine, ...)

        Returns:
            Dict with 'response' (the agent's answer) and 'tool_outputs'
            (the raw text each tool call returned)
        """
        entities = entities or {}
        agent = await self._get_agent()
        messages = list(messages)
        hint = self._entity_hint(entities)
        if hint and messages:
            last = messages[-1]
            messages[-1] = last.model_copy(update={"content": f"{last.text}\n\n({hint})"})

        result = await agent.ainvoke({"messages": messages})
        new_messages: List[BaseMessage] = result["messages"][len(messages):]

        tool_messages = [m for m in new_messages if isinstance(m, ToolMessage)]
        final = next(
            (m for m in reversed(new_messages) if isinstance(m, AIMessage) and m.text),
            None,
        )
        response = final.text if final else ""

        # What the model itself chose to do (evals score this, before the safeguard).
        model_tool_calls = [
            {"name": call["name"], "args": call["args"]}
            for m in new_messages
            if isinstance(m, AIMessage)
            for call in m.tool_calls
        ]
        searched_by = "model" if tool_messages else None
        # The model's own reply before any safeguard search (for diagnosing evals).
        model_answer = next(
            (m.text for m in new_messages if isinstance(m, AIMessage) and not m.tool_calls and m.text), ""
        )

        if not tool_messages:
            # The model answered without searching, so its answer may be
            # invented. Search directly with the router's entities instead.
            response, tool_messages = await self._search_without_model(messages, entities, response)
            if tool_messages:
                searched_by = "safeguard"

        return {
            "response": response,
            "tool_outputs": [{"tool": m.name, "output": m.text} for m in tool_messages],
            "restaurants": restaurants_from(tool_messages),
            "trace": {
                "searched_by": searched_by,
                "model_tool_calls": model_tool_calls,
                "model_answer": model_answer[:500],
            },
        }

    async def _search_without_model(
        self,
        messages: List[BaseMessage],
        entities: Dict[str, Any],
        model_response: str,
    ) -> tuple[str, List[ToolMessage]]:
        """Run the search tool directly, then have the model summarize only its results."""
        tools = await self.tool_factory.get_tools()
        location = (entities.get("location") or "").strip()
        tool, args = self._direct_search_call(tools, location, (entities.get("cuisine") or "").strip())

        if tool is None:
            # No place to search. A follow-up about earlier results can stand;
            # a first question gets asked where to search.
            if any(isinstance(m, AIMessage) for m in messages[:-1]) and model_response:
                return model_response, []
            return ASK_LOCATION_MESSAGE, []

        # Invoking with a tool call returns a ToolMessage, which carries the
        # tool's structured results (its artifact) as well as its text.
        tool_message = await tool.ainvoke(
            {"name": tool.name, "args": args, "id": "direct-search", "type": "tool_call"}
        )
        output_text = tool_message.text
        summary = await self.llm.ainvoke([
            SystemMessage(content=SUMMARY_PROMPT.format(results=output_text)),
            HumanMessage(content=messages[-1].text if messages else ""),
        ])
        return summary.text or output_text, [tool_message]

    @staticmethod
    def _direct_search_call(
        tools: Sequence[BaseTool], location: str, cuisine: str
    ) -> tuple[Optional[BaseTool], Dict[str, Any]]:
        """Pick a search tool and build its arguments from the place and cuisine."""
        if not location:
            return None, {}
        for tool in tools:
            props = tool.args or {}
            if "location" in props and "query" not in props:
                args = {"location": location}
                if cuisine and "cuisine" in props:
                    args["cuisine"] = cuisine
                return tool, args
        for tool in tools:
            if "query" in (tool.args or {}):
                return tool, {"query": f"{cuisine} restaurants in {location}".strip()}
        return None, {}

    @staticmethod
    def _entity_hint(entities: Dict[str, Any]) -> str:
        """Describe the router's extracted entities as a hint for the agent."""
        labels = {
            "location": "location",
            "cuisine": "cuisine",
            "price_range": "price range",
            "rating": "minimum rating",
        }
        parts = [f"{label}: {entities[key]}" for key, label in labels.items() if entities.get(key)]
        return "Detected preferences - " + ", ".join(parts) if parts else ""


async def search_restaurants(
    tool_factory: ToolFactory,
    location: str,
    cuisine: str = "",
    place_type: str = "",
    radius: Optional[int] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Run a restaurant search directly, without the model (for browsing pages).

    Uses Google when the MCP server offers it (photos and ratings), else
    OpenStreetMap. Returns {"restaurants": [...], "source": ..., "error": ...}.
    """
    tools = {t.name: t for t in await tool_factory.get_tools()}
    if "google_places_search" in tools:
        what = " ".join(filter(None, [cuisine, place_type.replace("_", " ") or "restaurants"]))
        tool, args = tools["google_places_search"], {"query": f"{what} in {location}"}
    elif "osm_restaurant_search" in tools:
        tool = tools["osm_restaurant_search"]
        args = {"location": location}
        for key, value in {"cuisine": cuisine, "place_type": place_type, "radius": radius, "limit": limit}.items():
            if value:
                args[key] = value
    else:
        return {"restaurants": [], "source": None, "error": "No restaurant search tool is available."}

    message = await tool.ainvoke({"name": tool.name, "args": args, "id": "browse", "type": "tool_call"})
    artifact = message.artifact if isinstance(message.artifact, dict) else {}
    structured = artifact.get("structured_content") or {}
    if getattr(message, "status", None) == "error" or not structured:
        return {"restaurants": [], "source": None, "error": message.text or "The search failed."}
    restaurants = restaurants_from([message])
    if limit:
        restaurants = restaurants[:limit]
    return {"restaurants": restaurants, "source": structured.get("source"), "error": None}
