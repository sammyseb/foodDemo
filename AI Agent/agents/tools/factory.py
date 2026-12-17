"""Load restaurant search tools from the MCP server."""

import logging

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

logger = logging.getLogger(__name__)


class ToolFactory:
    """
    Loads LangChain tools from the Google Places MCP server.

    Tool names and argument schemas come from the server itself (via the MCP
    `tools/list` call), so the agent always calls the tools the server really
    offers. Tools are cached after the first successful load; a failed load
    is retried on the next call, so the agent can start before the MCP server.
    """

    def __init__(self, mcp_server_url: str, mcp_api_key: str = ""):
        connection: dict = {"url": mcp_server_url, "transport": "streamable_http"}
        if mcp_api_key:
            connection["headers"] = {"Authorization": f"Bearer {mcp_api_key}"}
        self.mcp_server_url = mcp_server_url
        self._client = MultiServerMCPClient({"places": connection})
        self._tools: list[BaseTool] | None = None

    async def get_tools(self) -> list[BaseTool]:
        """Return the MCP tools, loading them from the server on first use."""
        if self._tools is None:
            tools = await self._client.get_tools()
            logger.info(
                "Loaded %d MCP tool(s) from %s: %s",
                len(tools),
                self.mcp_server_url,
                ", ".join(t.name for t in tools),
            )
            self._tools = tools
        return self._tools
