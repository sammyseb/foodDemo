"""Agent factory for creating configured agents."""

from typing import Optional

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from app.config import Settings
from tools.factory import ToolFactory

from .router import RouterAgent
from .search import SearchAgent


class AgentFactory:
    """
    Factory for creating and configuring agents.

    Owns the shared LLM and the MCP tool loader. Pass `llm` or `tool_factory`
    to substitute them (tests use this).
    """

    def __init__(
        self,
        settings: Settings,
        llm: Optional[BaseChatModel] = None,
        tool_factory: Optional[ToolFactory] = None,
    ):
        self.settings = settings
        self._llm = llm
        self.tool_factory = tool_factory or ToolFactory(
            mcp_server_url=settings.mcp_server_url,
            mcp_api_key=settings.mcp_api_key,
        )

    @property
    def llm(self) -> BaseChatModel:
        """Get or create the LLM instance."""
        if self._llm is None:
            self._llm = ChatOpenAI(
                model=self.settings.openai_model,
                temperature=self.settings.openai_temperature,
                max_tokens=self.settings.openai_max_tokens,
                api_key=self.settings.openai_api_key or None,
            )
        return self._llm

    def create_router(self) -> RouterAgent:
        """Create the router agent."""
        return RouterAgent(self.llm)

    def create_search(self) -> SearchAgent:
        """Create the search agent, which loads its tools from the MCP server."""
        return SearchAgent(self.llm, self.tool_factory)
