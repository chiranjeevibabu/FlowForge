from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "flowforge-backend"
    assert "version" in body


def test_register_login_refresh_and_me(client: TestClient) -> None:
    reg = register_user(client)
    assert reg["user"]["email"] == "alice@flowforge.dev"
    assert reg["workspace"]["name"] == "Alice Ops"
    assert "password_hash" not in reg["user"]

    # Duplicate email returns 409
    dup = client.post(
        "/api/auth/register",
        json={
            "email": "alice@flowforge.dev",
            "password": "AnotherStrongPassword!",
            "full_name": "Alice Two",
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@flowforge.dev", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login = client.post(
        "/api/auth/login",
        json={"email": "alice@flowforge.dev", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    tokens = login.json()

    # /me works with bearer token
    me = client.get("/api/auth/me", headers=auth_headers(tokens["access_token"]))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "alice@flowforge.dev"

    # Unauthenticated /me rejected
    assert client.get("/api/auth/me").status_code == 401

    # Refresh rotates token
    ref = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    new_tokens = ref.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # Old refresh token is now revoked
    reuse = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reuse.status_code == 401


def test_workspace_isolation(client: TestClient) -> None:
    alice = register_user(client, email="alice@example.com", workspace_name="Alice WS")
    bob = register_user(client, email="bob@example.com", workspace_name="Bob WS")

    wf_resp = client.post(
        "/api/workflows",
        headers=auth_headers(alice["access_token"]),
        json={"name": "Alice Private Flow"},
    )
    assert wf_resp.status_code == 201
    wf_id = wf_resp.json()["id"]

    cred_resp = client.post(
        "/api/credentials",
        headers=auth_headers(alice["access_token"]),
        json={
            "name": "Alice Secret Key",
            "credential_type": "api_key",
            "data": {"header_name": "X-API-Key", "api_key": "super-secret-value-9999"},
        },
    )
    assert cred_resp.status_code == 201
    cred_id = cred_resp.json()["id"]

    # Bob cannot read, modify, execute, or delete Alice's resources
    assert client.get(f"/api/workflows/{wf_id}", headers=auth_headers(bob["access_token"])).status_code == 404
    assert (
        client.put(
            f"/api/workflows/{wf_id}",
            headers=auth_headers(bob["access_token"]),
            json={"name": "Hacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/workflows/{wf_id}", headers=auth_headers(bob["access_token"])).status_code == 404
    assert client.delete(f"/api/credentials/{cred_id}", headers=auth_headers(bob["access_token"])).status_code == 404
    assert client.get("/api/workflows", headers=auth_headers(bob["access_token"])).json()["total"] == 0
    assert client.get("/api/credentials", headers=auth_headers(bob["access_token"])).json() == []
