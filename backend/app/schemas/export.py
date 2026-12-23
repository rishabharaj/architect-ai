from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.architect import ArchitectureEntry, GuideData


class ExportRequest(BaseModel):
    idea: str = Field(default="", max_length=5000)
    architecture: list[ArchitectureEntry] = Field(default_factory=list)
    guide: GuideData | dict[str, Any] | None = None
