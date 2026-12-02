"""Unit tests for AES-256-GCM encryption-at-rest utility."""

from app.core.encryption import (
    decrypt_bytes,
    decrypt_str,
    encrypt_bytes,
    encrypt_str,
    is_encrypted_blob,
)


def test_encrypt_decrypt_bytes_roundtrip() -> None:
    payload = b"%PDF-1.4\nReva Federal Systems LLC UEI R7V4G8K2M9P3"
    aad = b"workspace-123"
    encrypted = encrypt_bytes(payload, associated_data=aad)
    assert encrypted != payload
    assert is_encrypted_blob(encrypted) is True
    assert decrypt_bytes(encrypted, associated_data=aad) == payload


def test_legacy_unencrypted_bytes_passthrough() -> None:
    raw = b"legacy-plaintext-bytes"
    assert is_encrypted_blob(raw) is False
    assert decrypt_bytes(raw) == raw


def test_encrypt_decrypt_str_roundtrip() -> None:
    secret = "EIN-94-3829104"
    token = encrypt_str(secret)
    assert secret not in token
    assert decrypt_str(token) == secret
