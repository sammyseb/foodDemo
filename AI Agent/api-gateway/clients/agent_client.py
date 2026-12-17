"""Agent client for communicating with the LangGraph agent service."""

import asyncio
import json
from typing import AsyncIterator, Optional

import aiohttp

from app.config import settings

class AgentError(Exception):
    """The agent service was unreachable or returned an error."""


class AgentRequestError(AgentError):
    """The agent rejected the request (e.g. an unknown place)."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class AgentTimeoutError(AgentError):
    """The agent took longer than the configured timeout to answer."""


class AgentClient:
    """Client for communicating with the LangGraph agent service."""

    def __init__(self, agent_url: Optional[str] = None, timeout_seconds: Optional[float] = None):
        self.agent_url = (agent_url or settings.agent_url).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.agent_timeout_seconds
        # An agent turn calls the model and the MCP server, and the answer only
        # arrives at the end, so the limit is on silence between data, not on
        # the whole request.
        self.timeout = aiohttp.ClientTimeout(total=None, sock_connect=5, sock_read=self.timeout_seconds)

    def _timed_out(self) -> AgentTimeoutError:
        return AgentTimeoutError(f"The agent did not answer within {self.timeout_seconds:g} seconds")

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
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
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
        except asyncio.TimeoutError as e:
            raise self._timed_out() from e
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
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.post(
                    f"{self.agent_url}/agent/chat",
                    json={"message": message, "session_id": session_id, "user_id": user_id},
                ) as response:
                    if response.status != 200:
                        raise AgentError(f"Agent returned HTTP {response.status}: {await response.text()}")
                    return await response.json()
        except asyncio.TimeoutError as e:
            raise self._timed_out() from e
        except aiohttp.ClientError as e:
            raise AgentError(f"Could not reach the agent service: {e}") from e


    async def search(self, **params) -> dict:
        """Run a direct restaurant search (no model) on the agent service."""
        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.post(f"{self.agent_url}/agent/search", json=params) as response:
                    if response.status == 422:
                        body = await response.json(content_type=None)
                        detail = body.get("detail") if isinstance(body, dict) else None
                        raise AgentRequestError(422, detail if isinstance(detail, str) else "Invalid search.")
                    if response.status != 200:
                        raise AgentError(f"Agent returned HTTP {response.status}: {await response.text()}")
                    return await response.json()
        except asyncio.TimeoutError as e:
            raise self._timed_out() from e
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
