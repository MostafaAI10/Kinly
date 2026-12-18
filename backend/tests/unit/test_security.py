"""Unit tests for Argon2id password hashing and JWT access token security."""

from __future__ import annotations

import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    generate_verification_code,
    hash_opaque_token,
    hash_password,
    verify_password,
)


def test_argon2id_hash_and_verify() -> None:
    pw = "KinlyStrongPass2026!"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert verify_password(pw, hashed) is True
    assert verify_password("WrongPassword123", hashed) is False
    assert verify_password(pw, "not-a-valid-hash") is False


def test_jwt_create_and_decode() -> None:
    uid = uuid.uuid4()
    token, jti, expires_in = create_access_token(user_id=uid, role="family", language="ar")
    assert expires_in > 0
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["role"] == "family"
    assert payload["lang"] == "ar"
    assert payload["jti"] == jti
    assert payload["type"] == "access"


def test_jwt_expired_rejected() -> None:
    uid = uuid.uuid4()
    token, _, _ = create_access_token(
        user_id=uid,
        role="caregiver",
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_opaque_token_and_verification_code() -> None:
    tok1 = generate_opaque_token()
    tok2 = generate_opaque_token()
    assert tok1 != tok2
    assert len(hash_opaque_token(tok1)) == 64

    code = generate_verification_code()
    assert len(code) == 6
    assert code.isdigit()
