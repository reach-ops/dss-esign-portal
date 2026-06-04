from __future__ import annotations

import hashlib
import hmac
import secrets


def generate_signing_token(nbytes: int = 32) -> str:
    """Return a URL-safe, high-entropy token for a one-time signing link."""

    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token(token: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_token(token), expected_hash)
