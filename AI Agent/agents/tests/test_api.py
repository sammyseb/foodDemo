import json

import pytest
from fastapi.testclient import TestClient

from app.main import app, app_state
from tests.conftest import make_factory, scripted, search_turn_replies


@pytest.fixture
def client():
    def use(model):
        app_state.initialize(make_factory(model))
        return TestClient(app)

    yield use
    app_state.graph = None
    app_state.factory = None


def read_events(response):
    events = []
    for line in response.text.splitlines():
        if line.startswith("data: "):
            data = line[len("data: "):]
            events.append(data if data == "[DONE]" else json.loads(data))
    return events


def test_chat_stream_emits_events_in_order(client):
    with client(scripted(*search_turn_replies())) as c:
        response = c.post("/agent/chat/stream", json={"message": "italian in Boston", "session_id": "abc"})

    assert response.status_code == 200
    events = read_events(response)
    assert [e if e == "[DONE]" else e["type"] for e in events] == [
        "session_id", "intent", "actions", "content", "[DONE]",
    ]
    assert events[0]["session_id"] == "abc"
    assert events[1]["data"]["intent"] == "search"
    assert events[3]["text"] == "Try Test Trattoria at 1 Main St."


def test_chat_returns_message_and_new_session_id(client):
    with client(scripted(*search_turn_replies())) as c:
        response = c.post("/agent/chat", json={"message": "italian in Boston"})

    body = response.json()
    assert response.status_code == 200
    assert body["message"] == "Try Test Trattoria at 1 Main St."
    assert body["intent"] == "search"
    assert body["session_id"]


def test_empty_message_is_rejected(client):
    with client(scripted()) as c:
        assert c.post("/agent/chat", json={"message": ""}).status_code == 422
