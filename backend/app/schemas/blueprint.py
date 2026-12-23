from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Phase = Literal["input", "deciding", "complete"]


class BlueprintCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = Field(default=None, max_length=300)
    idea: str = Field(default="", max_length=5000)
    architecture: list[dict[str, Any]] = Field(default_factory=list)
    completed_categories: list[str] = Field(default_factory=list, alias="completedCategories")
    remaining_categories: list[str] = Field(default_factory=list, alias="remainingCategories")
    custom_categories: list[str] = Field(default_factory=list, alias="customCategories")
    current_question: dict[str, Any] | None = Field(default=None, alias="currentQuestion")
    guide: dict[str, Any] | None = None
    phase: Phase = "input"


class BlueprintUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = Field(default=None, max_length=300)
    idea: str | None = Field(default=None, max_length=5000)
    architecture: list[dict[str, Any]] | None = None
    completed_categories: list[str] | None = Field(default=None, alias="completedCategories")
    remaining_categories: list[str] | None = Field(default=None, alias="remainingCategories")
    custom_categories: list[str] | None = Field(default=None, alias="customCategories")
    current_question: dict[str, Any] | None = Field(default=None, alias="currentQuestion")
    guide: dict[str, Any] | None = None
    phase: Phase | None = None


class BlueprintSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    name: str
    idea: str
    phase: str
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class BlueprintResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    name: str
    idea: str
    architecture: list[dict[str, Any]]
    completed_categories: list[str]
    remaining_categories: list[str]
    custom_categories: list[str]
    current_question: dict[str, Any] | None = None
    guide: dict[str, Any] | None = None
    phase: str
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class ChatMessageCreate(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=20000)


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    blueprint_id: str = Field(alias="blueprintId")
    role: str
    content: str
    created_at: datetime = Field(alias="createdAt")
