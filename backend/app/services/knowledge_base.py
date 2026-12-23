from __future__ import annotations

from app.schemas.knowledge_base import KBCategory
from app.services.decision_graph import build_kb_categories

KNOWLEDGE_BASE: list[KBCategory] = build_kb_categories()


def list_categories() -> list[KBCategory]:
    return KNOWLEDGE_BASE


def get_category(name: str) -> KBCategory | None:
    target = name.strip().lower()
    for category in KNOWLEDGE_BASE:
        if category.name.lower() == target:
            return category
    return None
