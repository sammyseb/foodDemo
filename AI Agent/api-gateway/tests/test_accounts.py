"""Accounts: sign-up, sign-in, tokens and password storage."""

from datetime import datetime, timedelta, timezone

from jose import jwt

from app.config import settings
from db import hash_password, verify_password
from tests.conftest import register


async def test_register_signs_in_and_me_works(client):
    token = await register(client, email="Ann@Example.com", name=" Ann ")
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    body = response.json()
    assert response.status_code == 200
    assert body["email"] == "ann@example.com" and body["name"] == "Ann"
    assert body["messages_today"] == 0 and body["daily_message_limit"] == settings.daily_message_limit


async def test_register_rejects_duplicates_and_weak_input(client):
    await register(client, email="ann@example.com")
    duplicate = await client.post(
        "/api/v1/auth/register", json={"email": "ANN@example.com", "password": "another one", "name": "A"}
    )
    assert duplicate.status_code == 409
    short = await client.post("/api/v1/auth/register", json={"email": "b@example.com", "password": "short", "name": "B"})
    assert short.status_code == 422
    bad_email = await client.post("/api/v1/auth/register", json={"email": "nope", "password": "long enough", "name": "B"})
    assert bad_email.status_code == 422


async def test_login(client):
    await register(client, email="ann@example.com", password="correct horse")
    ok = await client.post("/api/v1/auth/login", json={"email": "Ann@example.com", "password": "correct horse"})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == "ann@example.com"

    wrong = await client.post("/api/v1/auth/login", json={"email": "ann@example.com", "password": "wrong horse"})
    unknown = await client.post("/api/v1/auth/login", json={"email": "who@example.com", "password": "correct horse"})
    # The same answer either way, so sign-in doesn't reveal which emails have accounts.
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_passwords_are_stored_hashed(client, database):
    await register(client, email="ann@example.com", password="correct horse")
    stored = database.get_user_by_email("ann@example.com")["password_hash"]
    assert "correct horse" not in stored and stored.startswith("scrypt$")
    assert verify_password("correct horse", stored)
    assert not verify_password("correct horsE", stored)
    # Each hash has its own salt.
    assert hash_password("same") != hash_password("same")
    assert not verify_password("x", "garbage")


async def test_tokens_must_be_valid_unexpired_and_for_an_existing_account(client, database):
    token = await register(client)
    user_id = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])["sub"]

    def headers(t):
        return {"Authorization": f"Bearer {t}"}

    forged = jwt.encode({"sub": user_id}, "not-the-secret", algorithm="HS256")
    expired = jwt.encode(
        {"sub": user_id, "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    ghost = jwt.encode({"sub": "no-such-user"}, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    for bad in (forged, expired, ghost):
        assert (await client.get("/api/v1/auth/me", headers=headers(bad))).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=headers(token))).status_code == 200
