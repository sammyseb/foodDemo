"""Gateway test fixtures: a fake agent service on a real local port."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import clients.agent_client as agent_client_module  # noqa: E402
from db import Database, set_database  # noqa: E402
from app.main import app  # noqa: E402
from dependencies.rate_limit import limiter  # noqa: E402


class FakeAgent:
    """Records requests and replays a scripted SSE stream, like the agent does."""

    def __init__(self):
        self.requests = []
        self.status = 200
        self.delay = 0.0  # seconds to wait before answering

    async def stream(self, request):
        body = await request.json()
        self.requests.append(body)
        if self.status != 200:
            return web.Response(status=self.status, text="agent exploded")
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await response.prepare(request)
        # Like the agent: the session ID first, then silence while it works.
        await response.write(f"data: {json.dumps({'type': 'session_id', 'session_id': body['session_id']})}\n\n".encode())
        await asyncio.sleep(self.delay)
        for event in [
            {"type": "intent", "data": {"intent": "search", "entities": {}}},
            {"type": "content", "text": f"echo: {body['message']}"},
        ]:
            await response.write(f"data: {json.dumps(event)}\n\n".encode())
        await response.write(b"data: [DONE]\n\n")
        return response

    async def search(self, request):
        body = await request.json()
        self.requests.append(body)
        if body["location"] == "Nowhere":
            return web.json_response({"detail": 'could not find a place called "Nowhere"'}, status=422)
        if self.status != 200:
            return web.Response(status=self.status, text="agent exploded")
        return web.json_response({"restaurants": [{"id": "osm:node/1", "name": "Real Place"}], "source": "openstreetmap"})

    async def chat(self, request):
        body = await request.json()
        self.requests.append(body)
        if self.status != 200:
            return web.Response(status=self.status, text="agent exploded")
        await asyncio.sleep(self.delay)
        return web.json_response({"message": f"echo: {body['message']}", "session_id": body["session_id"], "intent": "chat"})


@pytest.fixture
async def fake_agent(monkeypatch):
    agent = FakeAgent()
    aio_app = web.Application()
    aio_app.router.add_post("/agent/chat/stream", agent.stream)
    aio_app.router.add_post("/agent/chat", agent.chat)
    aio_app.router.add_post("/agent/search", agent.search)
    runner = web.AppRunner(aio_app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    agent.url = f"http://127.0.0.1:{port}"
    monkeypatch.setattr(agent_client_module, "_agent_client", agent_client_module.AgentClient(agent.url))
    yield agent
    await runner.cleanup()


@pytest.fixture(autouse=True)
def database():
    """A fresh in-memory database for every test."""
    db = Database(":memory:")
    set_database(db)
    yield db
    set_database(None)
    db.close()


@pytest.fixture
async def client():
    import httpx

    limiter.reset()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def register(client, email="ann@example.com", password="correct horse", name="Ann"):
    response = await client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": name})
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


@pytest.fixture
async def token(client):
    return await register(client)
