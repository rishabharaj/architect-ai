from __future__ import annotations

import asyncio
import logging
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.models import (
    Blueprint,
    EmailVerificationToken,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.schemas.auth import AuthResponse, UserResponse

logger = logging.getLogger(__name__)


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _ensure_aware_utc(dt: datetime) -> datetime:
    """SQLite drops tzinfo on round-trip; normalize to UTC-aware for safe comparisons."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _send_email_sync(settings: Settings, to_email: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username and settings.smtp_password:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(msg)


async def send_email(settings: Settings, to_email: str, subject: str, body: str) -> None:
    if not settings.is_smtp_configured:
        logger.info("[DEV EMAIL] To: %s | Subject: %s\n%s", to_email, subject, body)
        return
    try:
        await asyncio.to_thread(_send_email_sync, settings, to_email, subject, body)
    except Exception:
        logger.exception("Failed to send email to %s", to_email)


async def build_user_response(session: AsyncSession, user: User) -> UserResponse:
    count_result = await session.execute(
        select(func.count(Blueprint.id)).where(Blueprint.user_id == user.id)
    )
    saved_count = int(count_result.scalar_one() or 0)
    return UserResponse(
        id=user.id,
        email=user.email,
        displayName=user.display_name,
        photoURL=user.photo_url,
        plan=user.plan,
        emailVerified=user.email_verified,
        authProvider=user.auth_provider,
        createdAt=user.created_at,
        savedBlueprintsCount=saved_count,
    )


async def _issue_session(
    session: AsyncSession,
    settings: Settings,
    user: User,
) -> AuthResponse:
    access_token, expires_in = create_access_token(
        subject=user.id,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expires_minutes=settings.access_token_expire_minutes,
        extra_claims={"email": user.email},
    )
    raw_refresh = generate_opaque_token(48)
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
    )
    session.add(refresh_row)
    await session.commit()

    return AuthResponse(
        accessToken=access_token,
        refreshToken=raw_refresh,
        tokenType="bearer",
        expiresIn=expires_in,
        requiresVerification=False,
        user=await build_user_response(session, user),
    )


async def _create_verification_token(
    session: AsyncSession,
    settings: Settings,
    user: User,
) -> str:
    raw = generate_opaque_token(32)
    token_row = EmailVerificationToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=settings.verify_token_expire_hours),
    )
    session.add(token_row)
    await session.commit()
    return raw


async def _send_verification_email(settings: Settings, email: str, token: str) -> None:
    link = f"{settings.frontend_url.rstrip('/')}/auth/verify-email?token={token}"
    await send_email(
        settings,
        email,
        "Verify your Architect AI email",
        f"Welcome to Architect AI!\n\nVerify your email by opening:\n{link}\n\n"
        f"This link expires in {settings.verify_token_expire_hours} hours.",
    )


async def signup_with_email(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
    full_name: str,
) -> AuthResponse:
    normalized = email.strip().lower()
    existing = await session.execute(select(User).where(User.email == normalized))
    if existing.scalar_one_or_none() is not None:
        raise AuthError("User already exists. Please sign in", status_code=409)

    user = User(
        email=normalized,
        password_hash=hash_password(password),
        display_name=full_name.strip() or normalized.split("@")[0],
        plan="free",
        auth_provider="password",
        email_verified=not settings.require_email_verification,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)

    if settings.require_email_verification:
        token = await _create_verification_token(session, settings, user)
        await _send_verification_email(settings, user.email, token)
        return AuthResponse(
            requiresVerification=True,
            message="Account created! Please verify your email address before signing in.",
            user=await build_user_response(session, user),
        )

    return await _issue_session(session, settings, user)


async def signin_with_email(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
) -> AuthResponse:
    normalized = email.strip().lower()
    result = await session.execute(select(User).where(User.email == normalized))
    user = result.scalar_one_or_none()

    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        raise AuthError("Email or password is incorrect", status_code=401)

    if settings.require_email_verification and not user.email_verified:
        raise AuthError(
            "Please verify your email address before logging in. Check your inbox.",
            status_code=403,
        )

    return await _issue_session(session, settings, user)


def _verify_google_token_sync(token: str, client_id: str) -> dict[str, object]:
    claims: dict[str, object] = google_id_token.verify_oauth2_token(
        token,
        google_requests.Request(),
        client_id,
    )
    return claims


async def signin_with_google(
    session: AsyncSession,
    settings: Settings,
    *,
    token: str,
) -> AuthResponse:
    if not settings.google_client_id:
        raise AuthError(
            "Google OAuth is not configured. Set GOOGLE_CLIENT_ID on the backend.",
            status_code=501,
        )

    try:
        claims = await asyncio.to_thread(
            _verify_google_token_sync, token, settings.google_client_id
        )
    except Exception as exc:
        raise AuthError("Invalid Google ID token", status_code=401) from exc

    email = str(claims.get("email") or "").strip().lower()
    sub = str(claims.get("sub") or "").strip()
    if not email or not sub or not claims.get("email_verified"):
        raise AuthError("Google account email is missing or unverified", status_code=401)

    result = await session.execute(select(User).where((User.google_sub == sub) | (User.email == email)))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            password_hash=None,
            display_name=str(claims.get("name") or email.split("@")[0]),
            photo_url=str(claims["picture"]) if claims.get("picture") else None,
            plan="free",
            auth_provider="google",
            google_sub=sub,
            email_verified=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
    else:
        if not user.google_sub:
            user.google_sub = sub
        if not user.photo_url and claims.get("picture"):
            user.photo_url = str(claims["picture"])
        user.email_verified = True
        await session.commit()
        await session.refresh(user)

    return await _issue_session(session, settings, user)


async def refresh_session(
    session: AsyncSession,
    settings: Settings,
    *,
    raw_refresh_token: str,
) -> AuthResponse:
    hashed = hash_token(raw_refresh_token)
    result = await session.execute(select(RefreshToken).where(RefreshToken.token_hash == hashed))
    row = result.scalar_one_or_none()
    now = datetime.now(UTC)

    if row is None or row.revoked_at is not None or _ensure_aware_utc(row.expires_at) <= now:
        raise AuthError("Invalid or expired refresh token", status_code=401)

    user_result = await session.execute(select(User).where(User.id == row.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise AuthError("User not found", status_code=401)

    # Rotate refresh token
    row.revoked_at = now
    await session.flush()
    return await _issue_session(session, settings, user)


async def signout_session(
    session: AsyncSession,
    *,
    raw_refresh_token: str | None,
) -> None:
    if not raw_refresh_token:
        return
    hashed = hash_token(raw_refresh_token)
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hashed, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


async def request_password_reset(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
) -> None:
    normalized = email.strip().lower()
    result = await session.execute(select(User).where(User.email == normalized))
    user = result.scalar_one_or_none()
    if user is None:
        return

    raw_token = generate_opaque_token(32)
    reset_row = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(minutes=settings.reset_token_expire_minutes),
    )
    session.add(reset_row)
    await session.commit()

    link = f"{settings.frontend_url.rstrip('/')}/auth/reset-password?token={raw_token}"
    await send_email(
        settings,
        user.email,
        "Reset your Architect AI password",
        f"You requested a password reset for Architect AI.\n\nReset link:\n{link}\n\n"
        f"This link expires in {settings.reset_token_expire_minutes} minutes.",
    )


async def reset_password(
    session: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
) -> None:
    hashed = hash_token(raw_token)
    result = await session.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hashed)
    )
    row = result.scalar_one_or_none()
    now = datetime.now(UTC)

    if row is None or row.used_at is not None or _ensure_aware_utc(row.expires_at) <= now:
        raise AuthError("Invalid or expired password reset token", status_code=400)

    user_result = await session.execute(select(User).where(User.id == row.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise AuthError("User not found", status_code=404)

    user.password_hash = hash_password(new_password)
    row.used_at = now
    # Revoke all active refresh tokens on password change
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.commit()


async def verify_email(
    session: AsyncSession,
    *,
    raw_token: str,
) -> None:
    hashed = hash_token(raw_token)
    result = await session.execute(
        select(EmailVerificationToken).where(EmailVerificationToken.token_hash == hashed)
    )
    row = result.scalar_one_or_none()
    now = datetime.now(UTC)

    if row is None or row.used_at is not None or _ensure_aware_utc(row.expires_at) <= now:
        raise AuthError("Invalid or expired verification token", status_code=400)

    user_result = await session.execute(select(User).where(User.id == row.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise AuthError("User not found", status_code=404)

    user.email_verified = True
    row.used_at = now
    await session.commit()


async def resend_verification(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
) -> None:
    normalized = email.strip().lower()
    result = await session.execute(select(User).where(User.email == normalized))
    user = result.scalar_one_or_none()
    if user is None or user.email_verified:
        return
    token = await _create_verification_token(session, settings, user)
    await _send_verification_email(settings, user.email, token)
