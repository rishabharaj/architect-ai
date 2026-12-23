from __future__ import annotations

from httpx import AsyncClient


async def test_knowledge_base_endpoints(test_client: AsyncClient) -> None:
    r_all = await test_client.get("/api/knowledge-base")
    assert r_all.status_code == 200
    categories = r_all.json()
    names = [c["name"] for c in categories]
    assert names[:6] == [
        "Frontend",
        "Backend",
        "Database",
        "Authentication",
        "Payments",
        "Deployment",
    ]
    assert len(names) >= 15

    r_one = await test_client.get("/api/knowledge-base/database")
    assert r_one.status_code == 200
    assert r_one.json()["name"] == "Database"
    assert any(opt["name"] == "PostgreSQL" for opt in r_one.json()["options"])

    r_missing = await test_client.get("/api/knowledge-base/nonexistent")
    assert r_missing.status_code == 404
