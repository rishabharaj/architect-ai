from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.deps import enforce_rate_limit, get_ai_engine
from app.schemas.architect import (
    AnalyzeRequest,
    ArchitectAIRequest,
    ChatRequest,
    GenerateGuideRequest,
    NextQuestionRequest,
)
from app.services.ai_engine import AIEngine

router = APIRouter(tags=["AI Architect"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _decisions_as_dicts(entries: list[Any]) -> list[dict[str, Any]]:
    return [entry.model_dump(by_alias=True, exclude_none=True) for entry in entries]


@router.options("/api/architect-ai", include_in_schema=False)
async def architect_ai_options() -> Response:
    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "content-type, authorization",
        },
    )


@router.post("/api/architect-ai", dependencies=[Depends(enforce_rate_limit)])
async def architect_ai_legacy(
    payload: ArchitectAIRequest,
    engine: Annotated[AIEngine, Depends(get_ai_engine)],
) -> Response:
    """Backward-compatible unified endpoint matching the original Next.js route."""
    action = payload.action

    if action == "analyze":
        result = await engine.analyze(payload.idea)
        return JSONResponse(result)

    if action == "next_question":
        result = await engine.next_question(
            idea=payload.idea,
            decisions=_decisions_as_dicts(payload.decisions),
            remaining_categories=payload.remaining_categories,
        )
        return JSONResponse(result)

    if action == "generate_guide":
        result = await engine.generate_guide(
            idea=payload.idea,
            decisions=_decisions_as_dicts(payload.decisions),
        )
        return JSONResponse(result)

    if action == "chat":
        if not payload.message:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Field 'message' is required for chat action.",
            )
        stream = await engine.open_chat_stream(
            idea=payload.idea,
            decisions=_decisions_as_dicts(payload.decisions),
            message=payload.message,
            history=[turn.model_dump() for turn in payload.history],
        )
        return StreamingResponse(stream, media_type="text/event-stream", headers=_SSE_HEADERS)

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown action")


@router.post("/api/architect/analyze", dependencies=[Depends(enforce_rate_limit)])
async def analyze_idea(
    payload: AnalyzeRequest,
    engine: Annotated[AIEngine, Depends(get_ai_engine)],
) -> dict[str, Any]:
    return await engine.analyze(payload.idea)


@router.post("/api/architect/next-question", dependencies=[Depends(enforce_rate_limit)])
async def next_question(
    payload: NextQuestionRequest,
    engine: Annotated[AIEngine, Depends(get_ai_engine)],
) -> dict[str, Any]:
    return await engine.next_question(
        idea=payload.idea,
        decisions=_decisions_as_dicts(payload.decisions),
        remaining_categories=payload.remaining_categories,
    )


@router.post("/api/architect/generate-guide", dependencies=[Depends(enforce_rate_limit)])
async def generate_guide(
    payload: GenerateGuideRequest,
    engine: Annotated[AIEngine, Depends(get_ai_engine)],
) -> dict[str, Any]:
    return await engine.generate_guide(
        idea=payload.idea,
        decisions=_decisions_as_dicts(payload.decisions),
    )


@router.post("/api/architect/chat", dependencies=[Depends(enforce_rate_limit)])
async def chat_stream(
    payload: ChatRequest,
    engine: Annotated[AIEngine, Depends(get_ai_engine)],
) -> StreamingResponse:
    stream = await engine.open_chat_stream(
        idea=payload.idea,
        decisions=_decisions_as_dicts(payload.decisions),
        message=payload.message,
        history=[turn.model_dump() for turn in payload.history],
    )
    return StreamingResponse(stream, media_type="text/event-stream", headers=_SSE_HEADERS)
