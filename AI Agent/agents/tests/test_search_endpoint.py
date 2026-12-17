"""POST /agent/search: direct search for browsing pages."""

import pytest
from fastapi.testclient import TestClient
from langchain_core.tools import tool

from app.main import app, app_state
from tests.conftest import REAL_PLACE, FakeToolFactory, make_factory, scripted, structured_search


@tool(response_format="content_and_artifact")
def osm_restaurant_search(location: str, cuisine: str = "", place_type: str = "", radius: int = 0, limit: int = 0) -> tuple:
    """Find restaurants near a place."""
    if location == "Nowhere":
        return 'Search failed: could not find a place called "Nowhere"', None
    calls.append({"location": location, "cuisine": cuisine, "place_type": place_type, "radius": radius, "limit": limit})
    places = [dict(REAL_PLACE, id=f"osm:node/{i}", name=f"Place {i}") for i in range(5)]
    return "Found 5 results", {"structured_content": {"restaurants": places, "source": "openstreetmap"}}


calls: list = []


@pytest.fixture
def client():
    calls.clear()

    def use(tools):
        app_state.initialize(make_factory(scripted(), FakeToolFactory(tools)))
        return TestClient(app)

    yield use
    app_state.graph = None


def test_search_passes_filters_and_limits(client):
    with client([osm_restaurant_search]) as c:
        response = c.post("/agent/search", json={"location": "Seattle", "cuisine": "thai", "radius": 1500, "limit": 3})
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "openstreetmap"
    assert [r["name"] for r in body["restaurants"]] == ["Place 0", "Place 1", "Place 2"]
    assert calls == [{"location": "Seattle", "cuisine": "thai", "place_type": "", "radius": 1500, "limit": 3}]


def test_unknown_place_is_a_422(client):
    with client([osm_restaurant_search]) as c:
        response = c.post("/agent/search", json={"location": "Nowhere"})
    assert response.status_code == 422
    assert "Nowhere" in response.json()["detail"]


def test_any_structured_search_tool_works(client):
    renamed = structured_search.model_copy(update={"name": "osm_restaurant_search"})
    with client([renamed]) as c:
        response = c.post("/agent/search", json={"location": "Seattle"})
    assert response.json()["restaurants"] == [REAL_PLACE]


def test_location_is_required(client):
    with client([osm_restaurant_search]) as c:
        assert c.post("/agent/search", json={"location": ""}).status_code == 422
