"""Unit tests for passwords, tokens, MFA crypto and audit scrubbing."""

import uuid

import pytest

from app.core.security import (
    TokenError,
    TokenType,
    create_access_token,
    decode_token,
    decrypt_secret,
    encrypt_secret,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    verify_password,
)
from app.core.security.crypto import DecryptionError
from app.core.security.passwords import PasswordPolicyError, validate_password_policy
from app.services.audit_service import scrub


def test_argon2id_hash_roundtrip() -> None:
    h = hash_password("Thunder-Maple-77x")
    assert h.startswith("$argon2id$")
    assert verify_password("Thunder-Maple-77x", h)
    assert not verify_password("wrong", h)
    assert not needs_rehash(h)


def test_hash_is_salted_per_call() -> None:
    assert hash_password("Thunder-Maple-77x") != hash_password("Thunder-Maple-77x")


@pytest.mark.parametrize(
    "bad",
    ["short", "aaaaaaaaaaaaaaaa", "alllowercaseonly", "password123456"],
)
def test_password_policy_rejects(bad: str) -> None:
    with pytest.raises(PasswordPolicyError):
        validate_password_policy(bad)


def test_password_policy_rejects_email_derived() -> None:
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("morganblake-2024", email="morganblake@example.com")


def test_access_token_roundtrip() -> None:
    uid, sid = uuid.uuid4(), uuid.uuid4()
    token, _ = create_access_token(user_id=uid, user_type="customer", session_id=sid)
    payload = decode_token(token, expected_type=TokenType.ACCESS)
    assert payload["sub"] == str(uid)
    assert payload["ut"] == "customer"


def test_token_type_mismatch_rejected() -> None:
    token, _ = create_access_token(
        user_id=uuid.uuid4(), user_type="staff", session_id=uuid.uuid4()
    )
    with pytest.raises(TokenError):
        decode_token(token, expected_type=TokenType.MFA_CHALLENGE)


def test_tampered_token_rejected() -> None:
    token, _ = create_access_token(
        user_id=uuid.uuid4(), user_type="staff", session_id=uuid.uuid4()
    )
    with pytest.raises(TokenError):
        decode_token(token[:-3] + "abc", expected_type=TokenType.ACCESS)


def test_refresh_token_is_opaque_and_hashed() -> None:
    plain = generate_refresh_token()
    assert "." not in plain  # not a JWT
    assert len(plain) >= 43
    digest = hash_refresh_token(plain)
    assert len(digest) == 64
    assert digest == hash_refresh_token(plain)


def test_mfa_secret_encryption_roundtrip() -> None:
    blob = encrypt_secret("JBSWY3DPEHPK3PXP")
    assert b"JBSWY3DPEHPK3PXP" not in blob
    assert decrypt_secret(blob) == "JBSWY3DPEHPK3PXP"


def test_mfa_ciphertext_tampering_detected() -> None:
    blob = bytearray(encrypt_secret("JBSWY3DPEHPK3PXP"))
    blob[-1] ^= 0xFF
    with pytest.raises(DecryptionError):
        decrypt_secret(bytes(blob))


def test_audit_scrub_removes_credentials() -> None:
    cleaned = scrub({"email": "a@b.com", "password": "secret", "refresh_token": "abc"})
    assert cleaned == {
        "email": "a@b.com",
        "password": "[redacted]",
        "refresh_token": "[redacted]",
    }