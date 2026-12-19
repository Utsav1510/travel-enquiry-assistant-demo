import pytest

from app.security import AuthError, check_bearer_token, check_signature, compute_signature

SECRET = "secret"
NOW = 1_800_000_000
BODY = b'{"email_text": "hi"}'


def test_signature_round_trip():
    signature = compute_signature(SECRET, str(NOW), BODY)
    check_signature(BODY, str(NOW), signature, SECRET, now=NOW)  # no exception


def test_signature_covers_the_timestamp():
    signature = compute_signature(SECRET, str(NOW), BODY)
    with pytest.raises(AuthError, match="Invalid signature"):
        check_signature(BODY, str(NOW + 1), signature, SECRET, now=NOW)


def test_exactly_five_minutes_old_is_still_accepted():
    ts = str(NOW - 300)
    check_signature(BODY, ts, compute_signature(SECRET, ts, BODY), SECRET, now=NOW)


def test_bearer_token_ok():
    check_bearer_token("Bearer abc", "abc")


def test_empty_expected_token_rejects_everything():
    with pytest.raises(AuthError):
        check_bearer_token("Bearer ", "")
