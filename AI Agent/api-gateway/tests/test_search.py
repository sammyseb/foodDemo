async def test_search_returns_restaurants(client, token, fake_agent):
    response = await client.post(
        "/api/v1/search",
        json={"location": "Seattle", "cuisine": "thai", "limit": 5},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json() == {"restaurants": [{"id": "osm:node/1", "name": "Real Place"}], "source": "openstreetmap"}
    assert fake_agent.requests[-1] == {"location": "Seattle", "cuisine": "thai", "place_type": "", "limit": 5}


async def test_search_requires_login(client):
    response = await client.post("/api/v1/search", json={"location": "Seattle"})
    assert response.status_code in (401, 403)


async def test_unknown_place_is_passed_on(client, token, fake_agent):
    response = await client.post("/api/v1/search", json={"location": "Nowhere"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 422
    assert "Nowhere" in response.json()["detail"]


async def test_agent_failure_is_a_502(client, token, fake_agent):
    fake_agent.status = 500
    response = await client.post("/api/v1/search", json={"location": "Seattle"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 502
