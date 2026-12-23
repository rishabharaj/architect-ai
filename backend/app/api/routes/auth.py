from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_settings_dep
from app.config import Settings
from app.db.models import User
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    GoogleAuthRequest,
    MessageResponse,
    RefreshTokenRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SignInRequest,
    SignOutRequest,
    SignUpRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/signup", response_model=AuthResponse, status_code=201)
async def signup(
    payload: SignUpRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthResponse:
    return await auth_service.signup_with_email(
        db,
        settings,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )


@router.post("/signin", response_model=AuthResponse)
async def signin(
    payload: SignInRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthResponse:
    return await auth_service.signin_with_email(
        db,
        settings,
        email=payload.email,
        password=payload.password,
    )


@router.post("/google", response_model=AuthResponse)
async def google_signin(
    payload: GoogleAuthRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthResponse:
    return await auth_service.signin_with_google(
        db,
        settings,
        token=payload.id_token,
    )


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    payload: RefreshTokenRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthResponse:
    return await auth_service.refresh_session(
        db,
        settings,
        raw_refresh_token=payload.refresh_token,
    )


@router.post("/signout", response_model=MessageResponse)
async def signout(
    payload: SignOutRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await auth_service.signout_session(db, raw_refresh_token=payload.refresh_token)
    return MessageResponse(message="Signed out successfully")


@router.get("/me", response_model=UserResponse)
async def get_me(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    return await auth_service.build_user_response(db, user)


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> MessageResponse:
    await auth_service.request_password_reset(db, settings, email=payload.email)
    # Generic message prevents email enumeration
    return MessageResponse(
        message="If an account exists for that email, a password reset link has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await auth_service.reset_password(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
    )
    return MessageResponse(message="Password updated successfully. Please sign in.")


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    await auth_service.verify_email(db, raw_token=payload.token)
    return MessageResponse(message="Email verified successfully. You can now sign in.")


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    payload: ResendVerificationRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> MessageResponse:
    await auth_service.resend_verification(db, settings, email=payload.email)
    return MessageResponse(
        message="If an unverified account exists for that email, a verification link has been sent."
    )
