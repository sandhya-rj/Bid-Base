"""AES-256-GCM authenticated encryption-at-rest for Evidence Vault binaries and PII."""

from __future__ import annotations

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

_ENVELOPE_MAGIC = b"BBENC1"  # 6-byte header + 12-byte nonce + ciphertext+tag


def _derive_key() -> bytes:
    settings = get_settings()
    raw = (settings.VAULT_ENCRYPTION_KEY or settings.JWT_SECRET_KEY).encode("utf-8")
    return hashlib.sha256(raw).digest()


def encrypt_bytes(plaintext: bytes, *, associated_data: bytes = b"") -> bytes:
    """Encrypt raw bytes using AES-256-GCM with a random 96-bit nonce."""
    nonce = os.urandom(12)
    aesgcm = AESGCM(_derive_key())
    ct = aesgcm.encrypt(nonce, plaintext, associated_data or None)
    return _ENVELOPE_MAGIC + nonce + ct


def decrypt_bytes(blob: bytes, *, associated_data: bytes = b"") -> bytes:
    """Decrypt AES-256-GCM envelope; passes through legacy unencrypted bytes if unprefixed."""
    if not blob.startswith(_ENVELOPE_MAGIC):
        return blob
    nonce = blob[len(_ENVELOPE_MAGIC) : len(_ENVELOPE_MAGIC) + 12]
    ct = blob[len(_ENVELOPE_MAGIC) + 12 :]
    aesgcm = AESGCM(_derive_key())
    return aesgcm.decrypt(nonce, ct, associated_data or None)


def is_encrypted_blob(blob: bytes) -> bool:
    """Return True if blob carries the Bid Base AES-GCM envelope header."""
    return blob.startswith(_ENVELOPE_MAGIC)


def encrypt_str(value: str) -> str:
    """Encrypt a UTF-8 string into a URL-safe base64 envelope."""
    token = encrypt_bytes(value.encode("utf-8"))
    return base64.urlsafe_b64encode(token).decode("ascii")


def decrypt_str(token: str) -> str:
    """Decrypt a base64-encoded AES-GCM string envelope."""
    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    return decrypt_bytes(raw).decode("utf-8")
