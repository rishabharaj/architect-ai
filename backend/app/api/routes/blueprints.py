from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.db.models import Blueprint, ChatMessage, User
from app.schemas.blueprint import (
    BlueprintCreate,
    BlueprintResponse,
    BlueprintSummary,
    BlueprintUpdate,
    ChatMessageCreate,
    ChatMessageResponse,
)

router = APIRouter(prefix="/api/blueprints", tags=["Blueprints"])


async def _get_owned_blueprint(
    db: AsyncSession,
    blueprint_id: str,
    user: User,
) -> Blueprint:
    result = await db.execute(
        select(Blueprint).where(Blueprint.id == blueprint_id, Blueprint.user_id == user.id)
    )
    blueprint = result.scalar_one_or_none()
    if blueprint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Blueprint not found",
        )
    return blueprint


@router.get("", response_model=list[BlueprintSummary])
async def list_blueprints(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[Blueprint]:
    result = await db.execute(
        select(Blueprint)
        .where(Blueprint.user_id == user.id)
        .order_by(Blueprint.created_at.desc())
    )
    return list(result.scalars().all())


@router.post("", response_model=BlueprintResponse, status_code=status.HTTP_201_CREATED)
async def create_blueprint(
    payload: BlueprintCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Blueprint:
    blueprint = Blueprint(
        user_id=user.id,
        name=(payload.name or payload.idea or "New Architecture")[:300],
        idea=payload.idea,
        architecture=payload.architecture,
        completed_categories=payload.completed_categories,
        remaining_categories=payload.remaining_categories,
        custom_categories=payload.custom_categories,
        current_question=payload.current_question,
        guide=payload.guide,
        phase=payload.phase,
    )
    db.add(blueprint)
    await db.commit()
    await db.refresh(blueprint)
    return blueprint


@router.post("/sync", response_model=BlueprintResponse, status_code=status.HTTP_201_CREATED)
async def sync_guest_blueprint(
    payload: BlueprintCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Blueprint:
    """Persist a guest browser session into the authenticated user's account."""
    return await create_blueprint(payload=payload, user=user, db=db)


@router.get("/{blueprint_id}", response_model=BlueprintResponse)
async def get_blueprint(
    blueprint_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Blueprint:
    return await _get_owned_blueprint(db, blueprint_id, user)


@router.patch("/{blueprint_id}", response_model=BlueprintResponse)
async def update_blueprint(
    blueprint_id: str,
    payload: BlueprintUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Blueprint:
    blueprint = await _get_owned_blueprint(db, blueprint_id, user)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if field == "name" and value is not None:
            value = value.strip() or blueprint.name
        setattr(blueprint, field, value)
    await db.commit()
    await db.refresh(blueprint)
    return blueprint


@router.delete("/{blueprint_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blueprint(
    blueprint_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    blueprint = await _get_owned_blueprint(db, blueprint_id, user)
    await db.delete(blueprint)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{blueprint_id}/messages", response_model=list[ChatMessageResponse])
async def list_messages(
    blueprint_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ChatMessage]:
    await _get_owned_blueprint(db, blueprint_id, user)
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.blueprint_id == blueprint_id)
        .order_by(ChatMessage.created_at.asc())
    )
    return list(result.scalars().all())


@router.post(
    "/{blueprint_id}/messages",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_message(
    blueprint_id: str,
    payload: ChatMessageCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ChatMessage:
    await _get_owned_blueprint(db, blueprint_id, user)
    msg = ChatMessage(
        blueprint_id=blueprint_id,
        role=payload.role,
        content=payload.content,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return msg


@router.delete("/{blueprint_id}/messages", status_code=status.HTTP_204_NO_CONTENT)
async def clear_messages(
    blueprint_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await _get_owned_blueprint(db, blueprint_id, user)
    await db.execute(delete(ChatMessage).where(ChatMessage.blueprint_id == blueprint_id))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
