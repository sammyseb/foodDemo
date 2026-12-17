import json

import clients.agent_client as agent_client_module
from app.config import Settings


def sse_events(text):
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            data = line[len("data: "):]
            events.append(data if data == "[DONE]" else json.loads(data))
    return events


async def test_login_returns_token_and_user(client):
    response = await client.post("/api/v1/auth/login", json={"email": "Ann@Example.com", "password": "demo"})
    body = response.json()
    assert response.status_code == 200
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "ann@example.com"
    assert body["user"]["name"] == "ann"


async def test_login_rejects_wrong_password(client):
    response = await client.post("/api/v1/auth/login", json={"email": "ann@example.com", "password": "nope"})
    assert response.status_code == 401


async def test_chat_requires_token(client):
    response = await client.post("/api/v1/chat/stream", json={"message": "hi"})
    assert response.status_code in (401, 403)
    response = await client.post(
        "/api/v1/chat/stream", json={"message": "hi"}, headers={"Authorization": "Bearer not-a-jwt"}
    )
    assert response.status_code == 401


async def test_chat_stream_relays_agent_events(client, token, fake_agent):
    response = await client.post(
        "/api/v1/chat/stream",
        json={"message": "pizza", "session_id": "abc"},
        headers={"Authorization": f"Bearer {token}"},
    )
    events = sse_events(response.text)

    assert response.status_code == 200
    assert events == [
        {"type": "session_id", "session_id": "abc"},
        {"type": "intent", "data": {"intent": "search", "entities": {}}},
        {"type": "content", "text": "echo: pizza"},
        "[DONE]",
    ]
    # The agent sees a session ID scoped to the user, plus the user's ID.
    sent = fake_agent.requests[0]
    assert sent["session_id"].endswith(":abc") and sent["session_id"] != "abc"
    assert sent["session_id"].startswith(sent["user_id"])


async def test_chat_stream_reports_agent_failure(client, token, fake_agent):
    fake_agent.status = 500
    response = await client.post(
        "/api/v1/chat/stream", json={"message": "pizza"}, headers={"Authorization": f"Bearer {token}"}
    )
    events = sse_events(response.text)
    assert events[0]["type"] == "session_id"
    assert events[1]["type"] == "error"
    assert events[-1] == "[DONE]"


async def test_chat_stream_reports_unreachable_agent(client, token, monkeypatch):
    monkeypatch.setattr(agent_client_module, "_agent_client", agent_client_module.AgentClient("http://127.0.0.1:1"))
    response = await client.post(
        "/api/v1/chat/stream", json={"message": "pizza"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert [e if e == "[DONE]" else e["type"] for e in sse_events(response.text)] == ["session_id", "error", "[DONE]"]


async def test_chat_non_streaming(client, token, fake_agent):
    response = await client.post(
        "/api/v1/chat", json={"message": "hello", "session_id": "s1"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert response.json()["message"] == "echo: hello"
    assert response.json()["session_id"] == "s1"


async def test_chat_non_streaming_agent_failure_is_502(client, token, fake_agent):
    fake_agent.status = 500
    response = await client.post("/api/v1/chat", json={"message": "hello"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 502


def test_cors_origins_accepts_comma_separated_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")
    assert Settings().cors_origins == ["http://a.test", "http://b.test"]


async def test_slow_agent_gets_a_clear_timeout_message(client, token, fake_agent, monkeypatch):
    fake_agent.delay = 1.0
    monkeypatch.setattr(
        agent_client_module, "_agent_client", agent_client_module.AgentClient(fake_agent.url, timeout_seconds=0.2)
    )
    response = await client.post(
        "/api/v1/chat/stream", json={"message": "pizza"}, headers={"Authorization": f"Bearer {token}"}
    )
    events = sse_events(response.text)
    assert response.status_code == 200
    assert events[-2]["type"] == "error" and "took too long" in events[-2]["error"]
    assert events[-1] == "[DONE]"

    response = await client.post("/api/v1/chat", json={"message": "pizza"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 504
    assert "took too long" in response.json()["detail"]


async def test_slow_agent_within_the_limit_still_answers(client, token, fake_agent, monkeypatch):
    # The limit is on silence, and a 0.5 s pause fits within 2 s.
    fake_agent.delay = 0.5
    monkeypatch.setattr(
        agent_client_module, "_agent_client", agent_client_module.AgentClient(fake_agent.url, timeout_seconds=2)
    )
    response = await client.post(
        "/api/v1/chat/stream", json={"message": "pizza"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert {"type": "content", "text": "echo: pizza"} in sse_events(response.text)


async def test_unexpected_agent_client_failure_still_ends_the_stream(client, token, monkeypatch):
    class Broken:
        async def chat(self, **kwargs):
            raise RuntimeError("boom")
            yield  # makes this an async generator

    monkeypatch.setattr(agent_client_module, "_agent_client", Broken())
    response = await client.post(
        "/api/v1/chat/stream", json={"message": "pizza"}, headers={"Authorization": f"Bearer {token}"}
    )
    events = sse_events(response.text)
    assert events[-2]["type"] == "error" and events[-1] == "[DONE]"
