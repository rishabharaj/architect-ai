from __future__ import annotations

from httpx import AsyncClient

SAMPLE_PAYLOAD = {
    "idea": "AI Resume Builder — smart & fast 🚀",
    "architecture": [
        {
            "category": "Frontend",
            "selection": "Next.js | React",
            "details": {"libraries": ["next", "react"]},
        },
        {
            "category": "Backend",
            "selection": "FastAPI",
            "details": {"credentials": ["FIREWORKS_API_KEY"], "libraries": ["fastapi"]},
        },
    ],
    "guide": {
        "projectStructure": ["backend/app/", "src/components/"],
        "implementationSteps": [
            {"step": 1, "title": "Setup", "description": "Install dependencies — verify env."}
        ],
        "envVars": ["FIREWORKS_API_KEY="],
        "deploymentSteps": ["Build Docker image", "Run uvicorn"],
    },
}


async def test_export_markdown_and_pdf(test_client: AsyncClient) -> None:
    r_md = await test_client.post("/api/export/markdown", json=SAMPLE_PAYLOAD)
    assert r_md.status_code == 200
    assert "text/markdown" in r_md.headers["content-type"]
    md_text = r_md.text
    assert "# Architecture Blueprint" in md_text
    assert "Next.js \\| React" in md_text  # pipe escaped cleanly
    assert "## Deployment" in md_text

    r_pdf = await test_client.post("/api/export/pdf", json=SAMPLE_PAYLOAD)
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF")
    assert len(r_pdf.content) > 500


async def test_export_saved_blueprint(test_client: AsyncClient) -> None:
    r_up = await test_client.post(
        "/api/auth/signup",
        json={"email": "exporter@example.com", "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {r_up.json()['accessToken']}"}
    r_bp = await test_client.post("/api/blueprints", headers=headers, json=SAMPLE_PAYLOAD)
    bp_id = r_bp.json()["id"]

    r_md = await test_client.get(f"/api/blueprints/{bp_id}/export?format=md", headers=headers)
    assert r_md.status_code == 200
    assert "Architecture Blueprint" in r_md.text

    r_pdf = await test_client.get(f"/api/blueprints/{bp_id}/export?format=pdf", headers=headers)
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF")
