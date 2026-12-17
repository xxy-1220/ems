from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.errors import BizError
from app.core.security import (
    create_token,
    decode_token,
    hash_password,
    password_version,
    verify_password,
)


def test_password_roundtrip() -> None:
    hashed = hash_password("A1234567")
    assert hashed != "A1234567"
    assert verify_password("A1234567", hashed)
    assert not verify_password("wrong", hashed)


def test_verify_password_with_broken_hash_returns_false() -> None:
    assert not verify_password("any", "not-a-bcrypt-hash")


def test_password_version_changes_with_hash() -> None:
    first = hash_password("A1234567")
    second = hash_password("B7654321")
    assert password_version(first) != password_version(second)


def test_access_token_roundtrip() -> None:
    pv = password_version(hash_password("A1234567"))
    token = create_token("7", "USER", pv, "access")
    payload = decode_token(token, "access")
    assert payload["sub"] == "7"
    assert payload["role"] == "USER"
    assert payload["pv"] == pv


def test_token_type_mismatch_is_rejected() -> None:
    pv = password_version(hash_password("A1234567"))
    token = create_token("7", "USER", pv, "refresh")
    with pytest.raises(BizError) as exc:
        decode_token(token, "access")
    assert exc.value.code == 40101


def test_expired_token_maps_to_40102() -> None:
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": "7",
            "role": "USER",
            "pv": "x",
            "typ": "access",
            "iat": datetime.now(UTC) - timedelta(hours=3),
            "exp": datetime.now(UTC) - timedelta(hours=1),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(BizError) as exc:
        decode_token(expired, "access")
    assert exc.value.code == 40102
