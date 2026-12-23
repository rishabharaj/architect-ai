from __future__ import annotations

from unittest.mock import patch

from sqlalchemy import select

from app.db.models import EmailVerificationToken, PasswordResetToken, User
from tests.conftest import build_test_app, make_settings


async def test_signup_signin_refresh_me_signout_flow() -> None:
    _app, client, cleanup = await build_test_app()
    try:
        # Sign up
        r_up = await client.post(
            "/api/auth/signup",
            json={"email": "dev@example.com", "password": "password123", "fullName": "Dev User"},
        )
        assert r_up.status_code == 201
        up_data = r_up.json()
        assert up_data["accessToken"]
        assert up_data["refreshToken"]
        assert up_data["user"]["email"] == "dev@example.com"
        assert up_data["user"]["displayName"] == "Dev User"

        # Duplicate signup rejected
        r_dup = await client.post(
            "/api/auth/signup",
            json={"email": "dev@example.com", "password": "password123"},
        )
        assert r_dup.status_code == 409

        # Wrong password rejected
        r_bad = await client.post(
            "/api/auth/signin",
            json={"email": "dev@example.com", "password": "wrong"},
        )
        assert r_bad.status_code == 401

        # /me requires valid token
        assert (await client.get("/api/auth/me")).status_code == 401
        r_me = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {up_data['accessToken']}"},
        )
        assert r_me.status_code == 200
        assert r_me.json()["email"] == "dev@example.com"

        # Refresh rotates token
        old_refresh = up_data["refreshToken"]
        r_ref = await client.post("/api/auth/refresh", json={"refreshToken": old_refresh})
        assert r_ref.status_code == 200
        new_refresh = r_ref.json()["refreshToken"]
        assert new_refresh != old_refresh
        assert (await client.post("/api/auth/refresh", json={"refreshToken": old_refresh})).status_code == 401

        # Sign out revokes active refresh token
        r_out = await client.post("/api/auth/signout", json={"refreshToken": new_refresh})
        assert r_out.status_code == 200
        assert (await client.post("/api/auth/refresh", json={"refreshToken": new_refresh})).status_code == 401
    finally:
        await cleanup()


async def test_email_verification_required_flow() -> None:
    captured_links: list[str] = []

    async def fake_send_email(_settings, _to, _subject, body) -> None:
        captured_links.append(body)

    settings = make_settings(require_email_verification=True)
    app, client, cleanup = await build_test_app(settings=settings)
    try:
        with patch("app.services.auth_service.send_email", side_effect=fake_send_email):
            r_up = await client.post(
                "/api/auth/signup",
                json={"email": "verify@example.com", "password": "password123"},
            )
            assert r_up.status_code == 201
            assert r_up.json()["requiresVerification"] is True
            assert r_up.json()["accessToken"] is None

        # Cannot sign in before verification
        r_login = await client.post(
            "/api/auth/signin",
            json={"email": "verify@example.com", "password": "password123"},
        )
        assert r_login.status_code == 403

        # Extract token from captured dev email
        assert captured_links
        token = captured_links[0].split("token=")[1].splitlines()[0].strip()

        r_ver = await client.post("/api/auth/verify-email", json={"token": token})
        assert r_ver.status_code == 200

        # Token cannot be reused
        assert (await client.post("/api/auth/verify-email", json={"token": token})).status_code == 400

        # Sign in succeeds now
        r_login2 = await client.post(
            "/api/auth/signin",
            json={"email": "verify@example.com", "password": "password123"},
        )
        assert r_login2.status_code == 200
        assert r_login2.json()["accessToken"]

        async with app.state.session_factory() as session:
            row = (await session.execute(select(EmailVerificationToken))).scalar_one()
            assert row.used_at is not None
    finally:
        await cleanup()


async def test_forgot_and_reset_password_flow() -> None:
    captured_bodies: list[str] = []

    async def fake_send_email(_settings, _to, _subject, body) -> None:
        captured_bodies.append(body)

    app, client, cleanup = await build_test_app()
    try:
        r_up = await client.post(
            "/api/auth/signup",
            json={"email": "reset@example.com", "password": "oldpassword"},
        )
        refresh_token = r_up.json()["refreshToken"]

        with patch("app.services.auth_service.send_email", side_effect=fake_send_email):
            # Anti-enumeration: identical response for unknown email
            r_missing = await client.post(
                "/api/auth/forgot-password", json={"email": "nobody@example.com"}
            )
            r_real = await client.post(
                "/api/auth/forgot-password", json={"email": "reset@example.com"}
            )
            assert r_missing.status_code == r_real.status_code == 200
            assert r_missing.json() == r_real.json()

        assert len(captured_bodies) == 1
        token = captured_bodies[0].split("token=")[1].splitlines()[0].strip()

        r_reset = await client.post(
            "/api/auth/reset-password",
            json={"token": token, "new_password": "newpassword123"},
        )
        assert r_reset.status_code == 200

        # Old refresh token is revoked and old password fails
        assert (await client.post("/api/auth/refresh", json={"refreshToken": refresh_token})).status_code == 401
        assert (
            await client.post(
                "/api/auth/signin", json={"email": "reset@example.com", "password": "oldpassword"}
            )
        ).status_code == 401
        assert (
            await client.post(
                "/api/auth/signin",
                json={"email": "reset@example.com", "password": "newpassword123"},
            )
        ).status_code == 200

        async with app.state.session_factory() as session:
            row = (await session.execute(select(PasswordResetToken))).scalar_one()
            assert row.used_at is not None
    finally:
        await cleanup()


async def test_google_signin_unconfigured_and_verified() -> None:
    # Unconfigured returns 501
    _app, client, cleanup = await build_test_app()
    try:
        r_unconf = await client.post("/api/auth/google", json={"idToken": "dummy-token-12345"})
        assert r_unconf.status_code == 501
    finally:
        await cleanup()

    # Configured verifies token and creates user
    settings = make_settings(google_client_id="client-id.apps.googleusercontent.com")
    app2, client2, cleanup2 = await build_test_app(settings=settings)
    try:
        fake_claims = {
            "sub": "google-sub-123",
            "email": "guser@example.com",
            "name": "Google User",
            "picture": "https://example.com/pic.png",
            "email_verified": True,
        }
        with patch("app.services.auth_service._verify_google_token_sync", return_value=fake_claims):
            r_g = await client2.post("/api/auth/google", json={"idToken": "valid-google-id-token"})
            assert r_g.status_code == 200
            data = r_g.json()
            assert data["user"]["authProvider"] == "google"
            assert data["user"]["email"] == "guser@example.com"

        async with app2.state.session_factory() as session:
            user = (await session.execute(select(User))).scalar_one()
            assert user.google_sub == "google-sub-123"
    finally:
        await cleanup2()
