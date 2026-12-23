from __future__ import annotations

from httpx import AsyncClient


async def _register_and_headers(client: AsyncClient, email: str) -> dict[str, str]:
    resp = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "fullName": email.split("@")[0]},
    )
    assert resp.status_code == 201
    token = resp.json()["accessToken"]
    return {"Authorization": f"Bearer {token}"}


async def test_blueprint_crud_ownership_and_messages(test_client: AsyncClient) -> None:
    headers_a = await _register_and_headers(test_client, "alice@example.com")
    headers_b = await _register_and_headers(test_client, "bob@example.com")

    # Unauthenticated rejected
    assert (await test_client.get("/api/blueprints")).status_code == 401

    # Create blueprint for Alice
    r_create = await test_client.post(
        "/api/blueprints",
        headers=headers_a,
        json={
            "idea": "Food delivery app",
            "architecture": [{"category": "Backend", "selection": "FastAPI"}],
            "completedCategories": ["Backend"],
            "remainingCategories": ["Database"],
            "phase": "deciding",
        },
    )
    assert r_create.status_code == 201
    bp_id = r_create.json()["id"]
    assert r_create.json()["name"] == "Food delivery app"

    # Sync guest blueprint for Alice
    r_sync = await test_client.post(
        "/api/blueprints/sync",
        headers=headers_a,
        json={"idea": "Synced idea", "phase": "complete"},
    )
    assert r_sync.status_code == 201

    # List returns both
    r_list = await test_client.get("/api/blueprints", headers=headers_a)
    assert r_list.status_code == 200
    assert len(r_list.json()) == 2

    # Bob cannot access or modify Alice's blueprint
    assert (await test_client.get(f"/api/blueprints/{bp_id}", headers=headers_b)).status_code == 404
    assert (
        await test_client.patch(f"/api/blueprints/{bp_id}", headers=headers_b, json={"name": "Hack"})
    ).status_code == 404
    assert (await test_client.delete(f"/api/blueprints/{bp_id}", headers=headers_b)).status_code == 404

    # Alice can rename
    r_patch = await test_client.patch(
        f"/api/blueprints/{bp_id}",
        headers=headers_a,
        json={"name": "Local Eats Platform"},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["name"] == "Local Eats Platform"

    # Chat message persistence
    r_msg1 = await test_client.post(
        f"/api/blueprints/{bp_id}/messages",
        headers=headers_a,
        json={"role": "user", "content": "Should I use Postgres?"},
    )
    r_msg2 = await test_client.post(
        f"/api/blueprints/{bp_id}/messages",
        headers=headers_a,
        json={"role": "assistant", "content": "Yes, great fit for orders."},
    )
    assert r_msg1.status_code == 201
    assert r_msg2.status_code == 201

    # Bob cannot read messages
    assert (
        await test_client.get(f"/api/blueprints/{bp_id}/messages", headers=headers_b)
    ).status_code == 404

    r_msgs = await test_client.get(f"/api/blueprints/{bp_id}/messages", headers=headers_a)
    assert r_msgs.status_code == 200
    assert [m["role"] for m in r_msgs.json()] == ["user", "assistant"]

    # Clear messages
    assert (
        await test_client.delete(f"/api/blueprints/{bp_id}/messages", headers=headers_a)
    ).status_code == 204
    assert (
        await test_client.get(f"/api/blueprints/{bp_id}/messages", headers=headers_a)
    ).json() == []

    # Delete blueprint
    assert (await test_client.delete(f"/api/blueprints/{bp_id}", headers=headers_a)).status_code == 204
    assert (await test_client.get(f"/api/blueprints/{bp_id}", headers=headers_a)).status_code == 404
