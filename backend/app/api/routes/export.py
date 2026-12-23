from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.db.models import Blueprint, User
from app.schemas.architect import GuideData
from app.schemas.export import ExportRequest
from app.services.export_service import generate_markdown, generate_pdf

router = APIRouter(tags=["Export"])


@router.post("/api/export/markdown")
async def export_markdown(payload: ExportRequest) -> Response:
    arch = [entry.model_dump(exclude_none=True) for entry in payload.architecture]
    guide = (
        payload.guide.model_dump(by_alias=True, exclude_none=True)
        if isinstance(payload.guide, GuideData)
        else payload.guide
    )
    markdown = generate_markdown(payload.idea, arch, guide)
    return Response(
        content=markdown.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="architecture-blueprint.md"'},
    )


@router.post("/api/export/pdf")
async def export_pdf(payload: ExportRequest) -> Response:
    arch = [entry.model_dump(exclude_none=True) for entry in payload.architecture]
    guide = (
        payload.guide.model_dump(by_alias=True, exclude_none=True)
        if isinstance(payload.guide, GuideData)
        else payload.guide
    )
    pdf_bytes = generate_pdf(payload.idea, arch, guide)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="architecture-blueprint.pdf"'},
    )


@router.get("/api/blueprints/{blueprint_id}/export")
async def export_saved_blueprint(
    blueprint_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    format: Literal["md", "pdf"] = Query(default="md"),
) -> Response:
    result = await db.execute(
        select(Blueprint).where(Blueprint.id == blueprint_id, Blueprint.user_id == user.id)
    )
    blueprint = result.scalar_one_or_none()
    if blueprint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Blueprint not found",
        )

    if format == "pdf":
        pdf_bytes = generate_pdf(blueprint.idea, blueprint.architecture, blueprint.guide)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="architecture-blueprint.pdf"'},
        )

    markdown = generate_markdown(blueprint.idea, blueprint.architecture, blueprint.guide)
    return Response(
        content=markdown.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="architecture-blueprint.md"'},
    )
