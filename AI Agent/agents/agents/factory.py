"""Agent factory for creating configured agents."""

from typing import Optional

from langchain_anthropic import ChatAnthropic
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
        """Get or create the LLM instance for the configured provider."""
        if self._llm is None:
            self._llm = create_llm(self.settings)
        return self._llm

    def create_router(self) -> RouterAgent:
        """Create the router agent."""
        return RouterAgent(self.llm)

    def create_search(self) -> SearchAgent:
        """Create the search agent, which loads its tools from the MCP server."""
        return SearchAgent(self.llm, self.tool_factory)


LLM_PROVIDERS = ("anthropic", "ollama", "openai")

# Claude can decline a request on safety grounds (stop reason "refusal").
# With server-side fallbacks the API retries such a request on another model.
CLAUDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def create_llm(settings: Settings) -> BaseChatModel:
    """Create the chat model for settings.llm_provider."""
    provider = settings.llm_provider.strip().lower()

    if provider == "anthropic":
        return ChatAnthropic(
            model=settings.anthropic_model,
            max_tokens=settings.anthropic_max_tokens,
            # Current Claude models think adaptively and reject sampling
            # settings such as temperature; effort sets how hard they think.
            output_config={"effort": settings.anthropic_effort},
            betas=[CLAUDE_FALLBACK_BETA],
            model_kwargs={"fallbacks": "default"},
        )

    if provider == "ollama":
        return ChatOpenAI(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            api_key="ollama",  # Ollama ignores the key, but the client needs one
            temperature=settings.openai_temperature,
            max_tokens=settings.openai_max_tokens,
        )

    if provider == "openai":
        return ChatOpenAI(
            model=settings.openai_model,
            temperature=settings.openai_temperature,
            max_tokens=settings.openai_max_tokens,
            api_key=settings.openai_api_key or None,
        )

    raise ValueError(
        f"Unknown LLM_PROVIDER {settings.llm_provider!r}: use one of {', '.join(LLM_PROVIDERS)}"
    )
