from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.core.errors import Unauthorized
from app.core.rate_limit import RateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_ip,
    hash_password,
    hash_refresh_token,
    validate_password_strength,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    password_hash = hash_password("CorrectHorse9")

    assert password_hash.startswith("$argon2id$")
    assert verify_password("CorrectHorse9", password_hash)
    assert not verify_password("WrongPassword9", password_hash)


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("short", "between 10 and 128"),
        ("1234567890123", "only numbers"),
        ("password123", "too common"),
    ],
)
def test_password_policy_rejects_weak_passwords(password: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        validate_password_strength(password)


def test_access_token_roundtrip() -> None:
    settings = Settings()
    user_id = uuid4()

    token, expires_in = create_access_token(user_id, settings)

    assert expires_in == 900
    assert decode_access_token(token, settings) == user_id


def test_expired_access_token_is_rejected() -> None:
    settings = Settings(access_token_ttl_minutes=-1)
    token, _ = create_access_token(uuid4(), settings)

    with pytest.raises(Unauthorized) as error:
        decode_access_token(token, settings)

    assert error.value.code == "token_expired"


def test_token_signed_with_another_secret_is_rejected() -> None:
    token, _ = create_access_token(uuid4(), Settings())
    other = Settings(jwt_secret="another-secret-that-is-long-enough-0123456789")

    with pytest.raises(Unauthorized):
        decode_access_token(token, other)


def test_refresh_tokens_are_random_and_stored_hashed() -> None:
    raw_a, hash_a = generate_refresh_token()
    raw_b, _unused = generate_refresh_token()

    assert raw_a != raw_b
    assert hash_a == hash_refresh_token(raw_a)
    assert len(hash_a) == 64
    assert raw_a not in hash_a


def test_ip_hashing_is_stable() -> None:
    assert hash_ip("203.0.113.7") == hash_ip("203.0.113.7")
    assert hash_ip("203.0.113.7") != hash_ip("203.0.113.8")


async def test_rate_limiter_blocks_after_the_limit() -> None:
    limiter = RateLimiter()
    for _ in range(3):
        await limiter.hit("k", limit=3, window_seconds=60)

    with pytest.raises(Exception) as error:
        await limiter.hit("k", limit=3, window_seconds=60)

    assert getattr(error.value, "status_code", None) == 429


async def test_rate_limiter_window_expires() -> None:
    now = 1000.0

    def clock() -> float:
        return now

    limiter = RateLimiter(clock=clock)
    await limiter.hit("k", limit=1, window_seconds=10)

    now += 11
    await limiter.hit("k", limit=1, window_seconds=10)


def test_production_settings_require_hardening() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(environment="production", cookie_secure=True)

    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(
            environment="production",
            jwt_secret="x" * 40,
            cookie_secure=False,
        )


def test_refresh_cookie_name_gets_secure_prefix() -> None:
    settings = Settings(cookie_secure=True)

    assert settings.effective_cookie_name == "__Secure-refresh_token"


def test_family_ttl_is_longer_than_token_ttl() -> None:
    settings = Settings()

    assert timedelta(days=settings.refresh_token_ttl_days) < timedelta(
        days=settings.refresh_family_ttl_days
    )
    assert datetime.now(UTC).tzinfo is not None
