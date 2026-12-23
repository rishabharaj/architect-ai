from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MCQOption(BaseModel):
    label: str
    description: str


class MCQuestion(BaseModel):
    id: str
    category: str
    question: str
    options: list[MCQOption] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class ArchitectureDetails(BaseModel):
    credentials: list[str] = Field(default_factory=list)
    apis: list[str] = Field(default_factory=list)
    libraries: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)


class ArchitectureEntry(BaseModel):
    category: str
    selection: str
    details: ArchitectureDetails | None = None


class ImplementationStep(BaseModel):
    step: int
    title: str
    description: str


class GuideData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    project_structure: list[str] = Field(default_factory=list, alias="projectStructure")
    implementation_steps: list[ImplementationStep] = Field(
        default_factory=list, alias="implementationSteps"
    )
    deployment_steps: list[str] = Field(default_factory=list, alias="deploymentSteps")
    env_vars: list[str] = Field(default_factory=list, alias="envVars")


class ChatTurn(BaseModel):
    role: str
    content: str


class AnalyzeRequest(BaseModel):
    idea: str = Field(..., min_length=1, max_length=5000)


class NextQuestionRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    idea: str = Field(..., min_length=1, max_length=5000)
    decisions: list[ArchitectureEntry] = Field(default_factory=list)
    completed_categories: list[str] = Field(default_factory=list, alias="completedCategories")
    remaining_categories: list[str] = Field(default_factory=list, alias="remainingCategories")


class GenerateGuideRequest(BaseModel):
    idea: str = Field(..., min_length=1, max_length=5000)
    decisions: list[ArchitectureEntry] = Field(default_factory=list)


class ChatRequest(BaseModel):
    idea: str = Field(default="", max_length=5000)
    decisions: list[ArchitectureEntry] = Field(default_factory=list)
    message: str = Field(..., min_length=1, max_length=10000)
    history: list[ChatTurn] = Field(default_factory=list)


class ArchitectAIRequest(BaseModel):
    """Unified payload for the backward-compatible `POST /api/architect-ai` endpoint."""

    model_config = ConfigDict(populate_by_name=True)

    action: Literal["analyze", "next_question", "generate_guide", "chat"] | str
    idea: str = ""
    decisions: list[ArchitectureEntry] = Field(default_factory=list)
    completed_categories: list[str] = Field(default_factory=list, alias="completedCategories")
    remaining_categories: list[str] = Field(default_factory=list, alias="remainingCategories")
    message: str | None = None
    history: list[ChatTurn] = Field(default_factory=list)
