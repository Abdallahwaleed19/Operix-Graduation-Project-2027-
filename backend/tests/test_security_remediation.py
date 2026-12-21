"""
tests/test_security_remediation.py
Phase 4.5A regression tests for SEC-01 (production secret validation)
and SEC-02 (strict JWT algorithm, expiration, claims, and token separation).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import uuid

from pydantic import ValidationError
import pytest

from app.core.config import (
    Settings,
    _INSECURE_DEFAULT_CV_API_KEY,
    _INSECURE_DEFAULT_SECRET_KEY,
    settings,
)
from app.core.security import (
    AuthenticationException,
    _b64_encode,
    _build_token,
    _sign_token,
    create_access_token,
    create_stream_token,
    decode_access_token,
    verify_stream_token,
)

_TEST_WS_KEY = "test-ws-ticket-key-at-least-32-bytes-long!"
_TEST_PROD_SECRET = "prod-secret-key-at-least-32-bytes-long!!"
_TEST_PROD_CV_KEY = "prod-cv-api-key-at-least-24-bytes!!"


def _forge_with_header(header: dict, payload: dict, key: str) -> str:
    h_b64 = _b64_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    s_b64 = _sign_token(h_b64, p_b64, key)
    return f"{h_b64}.{p_b64}.{s_b64}"


# ── SEC-01: Production Secret Validation ──────────────────────────────────────

def test_sec01_rejects_default_or_weak_secrets_in_production():
    # 1. Default SECRET_KEY in production
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            APP_ENV="production",
            WS_TICKET_KEY=_TEST_WS_KEY,
            SECRET_KEY=_INSECURE_DEFAULT_SECRET_KEY,
            DEFAULT_CV_API_KEY=_TEST_PROD_CV_KEY,
        )
    assert _INSECURE_DEFAULT_SECRET_KEY not in str(exc_info.value)

    # 2. Empty / short SECRET_KEY in production
    for bad_secret in ("", "   ", "too-short"):
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                APP_ENV="production",
                WS_TICKET_KEY=_TEST_WS_KEY,
                SECRET_KEY=bad_secret,
                DEFAULT_CV_API_KEY=_TEST_PROD_CV_KEY,
            )

    # 3. Default or weak DEFAULT_CV_API_KEY in production
    with pytest.raises(ValidationError) as exc_cv:
        Settings(
            _env_file=None,
            APP_ENV="production",
            WS_TICKET_KEY=_TEST_WS_KEY,
            SECRET_KEY=_TEST_PROD_SECRET,
            DEFAULT_CV_API_KEY=_INSECURE_DEFAULT_CV_API_KEY,
        )
    assert _INSECURE_DEFAULT_CV_API_KEY not in str(exc_cv.value)

    for bad_cv in ("", "short-cv-key"):
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                APP_ENV="production",
                WS_TICKET_KEY=_TEST_WS_KEY,
                SECRET_KEY=_TEST_PROD_SECRET,
                DEFAULT_CV_API_KEY=bad_cv,
            )


def test_sec01_accepts_valid_production_and_dev_configurations():
    prod = Settings(
        _env_file=None,
        APP_ENV="production",
        WS_TICKET_KEY=_TEST_WS_KEY,
        SECRET_KEY=_TEST_PROD_SECRET,
        DEFAULT_CV_API_KEY=_TEST_PROD_CV_KEY,
    )
    assert prod.APP_ENV == "production"

    dev = Settings(
        _env_file=None,
        APP_ENV="development",
        WS_TICKET_KEY=_TEST_WS_KEY,
    )
    assert dev.APP_ENV == "development"


# ── SEC-02: Strict JWT Validation & Token Separation ──────────────────────────

def test_sec02_valid_access_token():
    uid = str(uuid.uuid4())
    fid = str(uuid.uuid4())
    tok = create_access_token({"sub": uid, "factory_id": fid, "role": "factory_admin"})
    claims = decode_access_token(tok)
    assert claims["sub"] == uid
    assert claims["factory_id"] == fid
    assert claims["type"] == "access"


def test_sec02_rejects_missing_or_null_exp():
    now = int(datetime.now(timezone.utc).timestamp())
    tok_no_exp = _build_token({"sub": str(uuid.uuid4()), "iat": now, "type": "access"}, settings.SECRET_KEY)
    with pytest.raises(AuthenticationException):
        decode_access_token(tok_no_exp)

    tok_null_exp = _build_token({"sub": str(uuid.uuid4()), "exp": None, "type": "access"}, settings.SECRET_KEY)
    with pytest.raises(AuthenticationException):
        decode_access_token(tok_null_exp)


def test_sec02_rejects_expired_token():
    expired = create_access_token(
        {"sub": str(uuid.uuid4())},
        expires_delta=timedelta(seconds=-10),
    )
    with pytest.raises(AuthenticationException) as exc:
        decode_access_token(expired)
    assert exc.value.error_code == "TOKEN_EXPIRED"


def test_sec02_rejects_wrong_signing_algorithm():
    exp = int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp())
    for bad_alg in ("none", "RS256", "HS512", ""):
        tok = _forge_with_header(
            {"alg": bad_alg, "typ": "JWT"},
            {"sub": str(uuid.uuid4()), "exp": exp, "type": "access"},
            settings.SECRET_KEY,
        )
        with pytest.raises(AuthenticationException):
            decode_access_token(tok)


def test_sec02_rejects_invalid_signature():
    tok = create_access_token({"sub": str(uuid.uuid4())})
    parts = tok.split(".")
    tampered = f"{parts[0]}.{parts[1]}.tampered_sig"
    with pytest.raises(AuthenticationException):
        decode_access_token(tampered)

    wrong_key_tok = _build_token(
        {"sub": str(uuid.uuid4()), "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp())},
        "completely-different-signing-key-32bytes",
    )
    with pytest.raises(AuthenticationException):
        decode_access_token(wrong_key_tok)


def test_sec02_rejects_missing_required_claims_and_wrong_token_type():
    exp = int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp())

    # Missing sub
    no_sub = _build_token({"factory_id": str(uuid.uuid4()), "exp": exp, "type": "access"}, settings.SECRET_KEY)
    with pytest.raises(AuthenticationException):
        decode_access_token(no_sub)

    # Wrong token type / purpose
    wrong_type = _build_token({"sub": str(uuid.uuid4()), "exp": exp, "type": "refresh"}, settings.SECRET_KEY)
    with pytest.raises(AuthenticationException):
        decode_access_token(wrong_type)

    ws_purpose = _build_token({"sub": str(uuid.uuid4()), "exp": exp, "purpose": "ws_ticket"}, settings.SECRET_KEY)
    with pytest.raises(AuthenticationException):
        decode_access_token(ws_purpose)


def test_sec02_token_separation_between_api_access_and_webrtc_stream():
    fid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    stream_tok = create_stream_token(
        factory_id=fid,
        camera_id=cid,
        path=f"factory_{fid}/cam_{cid}",
        action="read",
    )
    # Valid as stream token
    stream_claims = verify_stream_token(stream_tok)
    assert stream_claims["type"] == "webrtc_stream"

    # Rejected as API access token
    with pytest.raises(AuthenticationException):
        decode_access_token(stream_tok)

    # API access token rejected as WebRTC stream token
    access_tok = create_access_token({"sub": str(uuid.uuid4()), "factory_id": fid})
    with pytest.raises(AuthenticationException):
        verify_stream_token(access_tok)
