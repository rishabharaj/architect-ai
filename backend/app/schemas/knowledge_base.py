from __future__ import annotations

from pydantic import BaseModel, Field


class TechOption(BaseModel):
    name: str
    description: str
    pros: list[str]
    cons: list[str]
    credentials: list[str]
    libraries: list[str]
    bestFor: str = Field(default="")


class KBCategory(BaseModel):
    name: str
    icon: str
    options: list[TechOption]
