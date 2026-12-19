"""Webhook security checks. Each check raises AuthError, which the webhook turns into a 401.

Signature scheme (the sender does the same):
    signature = hex( HMAC-SHA256( secret, f"{timestamp}." + raw_body ) )
The timestamp is inside the signed text, so an attacker cannot reuse an old
request with a fresh timestamp. Requests older (or newer) than 5 minutes are rejected.
"""

import hashlib
import hmac
import time


class AuthError(Exception):
    """The request is not authenticated."""


def check_bearer_token(authorization_header: str | None, expected_token: str) -> None:
    if not authorization_header:
        raise AuthError("Missing Authorization header")
    scheme, _, token = authorization_header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AuthError("Authorization header must be 'Bearer <token>'")
    # compare_digest takes the same time whatever the input, so timing leaks nothing.
    if not expected_token or not hmac.compare_digest(token.encode(), expected_token.encode()):
        raise AuthError("Invalid bearer token")


def compute_signature(secret: str, timestamp: str, raw_body: bytes) -> str:
    signed_text = f"{timestamp}.".encode() + raw_body
    return hmac.new(secret.encode(), signed_text, hashlib.sha256).hexdigest()


def check_signature(
    raw_body: bytes,
    timestamp_header: str | None,
    signature_header: str | None,
    secret: str,
    max_age_seconds: int = 300,
    now: float | None = None,
) -> None:
    if not timestamp_header:
        raise AuthError("Missing X-Timestamp header")
    if not signature_header:
        raise AuthError("Missing X-Signature header")
    try:
        timestamp = int(timestamp_header)
    except ValueError:
        raise AuthError("X-Timestamp must be unix seconds") from None

    now = time.time() if now is None else now
    if abs(now - timestamp) > max_age_seconds:
        raise AuthError("Request timestamp is too old or too far in the future")

    expected = compute_signature(secret, timestamp_header, raw_body)
    if not secret or not hmac.compare_digest(signature_header, expected):
        raise AuthError("Invalid signature")
