"""Search agent for restaurant search."""

from typing import Any, Dict, List, Optional, Sequence

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from tools.factory import ToolFactory

# Search agent system prompt
SEARCH_PROMPT = """You are a restaurant search specialist.

Your job is to help users find restaurants using the available tools.

Guidelines:
1. Always search with a tool before recommending places; never invent restaurants.
2. Put the cuisine, place and other preferences in the search query
   (e.g. "cheap ramen in Seattle").
3. Present results clearly with name, rating, price level and address.
4. If the search fails or finds nothing, say so and suggest how to refine it.
5. Ask a follow-up question if the user's preferences are unclear.

Be friendly and helpful!"""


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
        agent = await self._get_agent()
        messages = list(messages)
        hint = self._entity_hint(entities or {})
        if hint and messages:
            last = messages[-1]
            messages[-1] = last.model_copy(update={"content": f"{last.text}\n\n({hint})"})

        result = await agent.ainvoke({"messages": messages})
        new_messages: List[BaseMessage] = result["messages"][len(messages):]

        tool_outputs = [
            {"tool": m.name, "output": m.text}
            for m in new_messages
            if isinstance(m, ToolMessage)
        ]
        final = next(
            (m for m in reversed(new_messages) if isinstance(m, AIMessage) and m.text),
            None,
        )
        return {
            "response": final.text if final else "",
            "tool_outputs": tool_outputs,
        }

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
