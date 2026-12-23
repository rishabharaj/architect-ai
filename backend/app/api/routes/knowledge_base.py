from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.schemas.knowledge_base import KBCategory
from app.services.knowledge_base import get_category, list_categories

router = APIRouter(prefix="/api/knowledge-base", tags=["Knowledge Base"])


@router.get("", response_model=list[KBCategory])
async def get_all_categories() -> list[KBCategory]:
    return list_categories()


@router.get("/{category_name}", response_model=KBCategory)
async def get_single_category(category_name: str) -> KBCategory:
    category = get_category(category_name)
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge base category '{category_name}' not found",
        )
    return category
