"""Daily message limit and saved conversations."""

from app.config import settings
from tests.conftest import register


def auth(token):
    return {"Authorization": f"Bearer {token}"}


async def test_daily_message_limit(client, token, fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "daily_message_limit", 2)
    for _ in range(2):
        ok = await client.post("/api/v1/chat/stream", json={"message": "pizza"}, headers=auth(token))
        assert ok.status_code == 200
    blocked = await client.post("/api/v1/chat/stream", json={"message": "pizza"}, headers=auth(token))
    assert blocked.status_code == 429
    assert "all 2 messages for today" in blocked.json()["detail"]
    assert len(fake_agent.requests) == 2  # the blocked message never reached the agent

    # Limits are per account.
    other = await register(client, email="bob@example.com")
    assert (await client.post("/api/v1/chat", json={"message": "hi"}, headers=auth(other))).status_code == 200

    me = (await client.get("/api/v1/auth/me", headers=auth(token))).json()
    assert me["messages_today"] == 2


def conversation(title="Pizza", updated="2026-12-17T10:00:00Z", messages=None):
    return {
        "title": title,
        "messages": messages
        if messages is not None
        else [
            {"id": "m1", "role": "user", "content": "pizza in Seattle", "timestamp": "2026-12-17T10:00:00Z"},
            {
                "id": "m2",
                "role": "assistant",
                "content": "Try **Real Place**.",
                "timestamp": "2026-12-17T10:00:05Z",
                "restaurants": [{"id": "osm:node/1", "name": "Real Place", "source": "openstreetmap"}],
            },
        ],
        "createdAt": "2026-12-17T10:00:00Z",
        "updatedAt": updated,
    }


async def test_save_list_update_delete(client, token):
    assert (await client.put("/api/v1/conversations/c-1", json=conversation(), headers=auth(token))).status_code == 204
    await client.put("/api/v1/conversations/c-2", json=conversation("Sushi", "2026-12-17T11:00:00Z"), headers=auth(token))

    listed = (await client.get("/api/v1/conversations", headers=auth(token))).json()["conversations"]
    assert [c["id"] for c in listed] == ["c-2", "c-1"]
    assert listed[1]["messages"][1]["restaurants"][0]["name"] == "Real Place"

    # Saving again replaces the conversation.
    await client.put("/api/v1/conversations/c-1", json=conversation("Pizza!", "2026-12-17T12:00:00Z"), headers=auth(token))
    listed = (await client.get("/api/v1/conversations", headers=auth(token))).json()["conversations"]
    assert [(c["id"], c["title"]) for c in listed] == [("c-1", "Pizza!"), ("c-2", "Sushi")]

    assert (await client.delete("/api/v1/conversations/c-1", headers=auth(token))).status_code == 204
    assert (await client.delete("/api/v1/conversations/c-1", headers=auth(token))).status_code == 404
    listed = (await client.get("/api/v1/conversations", headers=auth(token))).json()["conversations"]
    assert [c["id"] for c in listed] == ["c-2"]


async def test_conversations_are_private(client, token):
    await client.put("/api/v1/conversations/c-1", json=conversation(), headers=auth(token))
    bob = await register(client, email="bob@example.com")
    assert (await client.get("/api/v1/conversations", headers=auth(bob))).json()["conversations"] == []
    assert (await client.delete("/api/v1/conversations/c-1", headers=auth(bob))).status_code == 404
    # Bob can use the same id without touching Ann's conversation.
    await client.put("/api/v1/conversations/c-1", json=conversation("Bob's"), headers=auth(bob))
    ann = (await client.get("/api/v1/conversations", headers=auth(token))).json()["conversations"]
    assert ann[0]["title"] == "Pizza"
    assert (await client.get("/api/v1/conversations")).status_code in (401, 403)


async def test_only_the_most_recent_conversations_are_kept(client, token, monkeypatch):
    monkeypatch.setattr(settings, "max_conversations", 3)
    for i in range(5):
        await client.put(f"/api/v1/conversations/c-{i}", json=conversation(f"#{i}", f"2026-12-17T1{i}:00:00Z"), headers=auth(token))
    listed = (await client.get("/api/v1/conversations", headers=auth(token))).json()["conversations"]
    assert [c["id"] for c in listed] == ["c-4", "c-3", "c-2"]


async def test_conversation_input_is_validated(client, token):
    bad_id = await client.put("/api/v1/conversations/bad%20id!", json=conversation(), headers=auth(token))
    assert bad_id.status_code == 422
    bad_role = conversation(messages=[{"id": "m", "role": "hacker", "content": "x", "timestamp": "t"}])
    assert (await client.put("/api/v1/conversations/c-1", json=bad_role, headers=auth(token))).status_code == 422
