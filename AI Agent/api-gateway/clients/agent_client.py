"""Agent client for communicating with the LangGraph agent service."""

import json
from typing import AsyncIterator, Optional

import aiohttp

from app.config import settings

# Agent turns call an LLM and the MCP server, so allow plenty of time.
AGENT_TIMEOUT = aiohttp.ClientTimeout(total=120, sock_connect=5)


class AgentError(Exception):
    """The agent service was unreachable or returned an error."""


class AgentClient:
    """Client for communicating with the LangGraph agent service."""

    def __init__(self, agent_url: Optional[str] = None):
        self.agent_url = (agent_url or settings.agent_url).rstrip("/")

    async def chat(
        self,
        message: str,
        session_id: str,
        user_id: str
    ) -> AsyncIterator[dict]:
        """
        Stream a chat turn from the agent.

        Yields each Server-Sent Event's JSON payload, stopping at `[DONE]`.
        Raises AgentError if the agent can't be reached or refuses the request.
        """
        try:
            async with aiohttp.ClientSession(timeout=AGENT_TIMEOUT) as session:
                async with session.post(
                    f"{self.agent_url}/agent/chat/stream",
                    json={"message": message, "session_id": session_id, "user_id": user_id},
                ) as response:
                    if response.status != 200:
                        raise AgentError(f"Agent returned HTTP {response.status}: {await response.text()}")

                    async for raw_line in response.content:
                        line = raw_line.decode("utf-8").strip()
                        if not line.startswith("data:"):
                            continue
                        data = line[len("data:"):].strip()
                        if data == "[DONE]":
                            return
                        try:
                            yield json.loads(data)
                        except json.JSONDecodeError:
                            continue
        except aiohttp.ClientError as e:
            raise AgentError(f"Could not reach the agent service: {e}") from e

    async def chat_simple(
        self,
        message: str,
        session_id: str,
        user_id: str
    ) -> dict:
        """Send a chat message and get a single response."""
        try:
            async with aiohttp.ClientSession(timeout=AGENT_TIMEOUT) as session:
                async with session.post(
                    f"{self.agent_url}/agent/chat",
                    json={"message": message, "session_id": session_id, "user_id": user_id},
                ) as response:
                    if response.status != 200:
                        raise AgentError(f"Agent returned HTTP {response.status}: {await response.text()}")
                    return await response.json()
        except aiohttp.ClientError as e:
            raise AgentError(f"Could not reach the agent service: {e}") from e


# Singleton instance
_agent_client: Optional[AgentClient] = None


def get_agent_client() -> AgentClient:
    """Get or create agent client singleton."""
    global _agent_client
    if _agent_client is None:
        _agent_client = AgentClient()
    return _agent_client
