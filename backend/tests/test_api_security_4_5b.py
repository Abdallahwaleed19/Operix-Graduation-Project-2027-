"""
tests/test_api_security_4_5b.py
Phase 4.5B regression tests for SEC-03 (WebSocket URL token deprecation/rejection)
and SEC-04 (Distributed Redis-backed Auth IP Rate Limiting & Trusted Proxy IP extraction).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import time
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import extract_client_ip, reset_local_rate_limits
from app.core.security import (
    create_access_token,
    create_ws_ticket,
    get_ws_ticket_redis_key,
    hash_password,
)
from app.main import create_application
from app.models.base import Base
from app.models.enums import FactoryStatus, UserStatus
from app.models.tenant import AuthToken, Factory, FactoryMembership, Role, User


class _SharedAsyncRedis:
    """In-process async Redis double shared across multiple FastAPI app instances."""

    def __init__(self) -> None:
        self._kv: dict[str, tuple[bytes, float | None]] = {}
        self._counters: dict[str, tuple[int, float]] = {}

    async def set(self, key: str, value: bytes | str, ex: int | None = None) -> bool:
        raw = value.encode("utf-8") if isinstance(value, str) else value
        exp = (time.monotonic() + ex) if ex is not None else None
        self._kv[key] = (raw, exp)
        return True

    async def setex(self, key: str, ttl: int, value: bytes | str) -> bool:
        raw = value.encode("utf-8") if isinstance(value, str) else value
        self._kv[key] = (raw, time.monotonic() + ttl)
        return True

    async def getdel(self, key: str):
        item = self._kv.pop(key, None)
        if not item:
            return None
        val, exp = item
        if exp is not None and time.monotonic() > exp:
            return None
        return val

    async def incr(self, key: str) -> int:
        now = time.monotonic()
        val, exp = self._counters.get(key, (0, now + 60.0))
        if now >= exp:
            val = 0
        val += 1
        self._counters[key] = (val, exp)
        return val

    async def expire(self, key: str, ttl: int) -> bool:
        val, _ = self._counters.get(key, (0, time.monotonic() + ttl))
        self._counters[key] = (val, time.monotonic() + ttl)
        return True

    async def ttl(self, key: str) -> int:
        item = self._counters.get(key)
        if not item:
            return -2
        return max(1, int(item[1] - time.monotonic()))


@pytest.fixture()
def sec_45b_env(monkeypatch):
    reset_local_rate_limits()
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Factory.__table__,
            Role.__table__,
            User.__table__,
            FactoryMembership.__table__,
            AuthToken.__table__,
        ],
    )
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.uuid4()
    f2_id = uuid.uuid4()
    u1_id = uuid.uuid4()
    role_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    db = Session()
    try:
        db.add_all([
            Factory(id=f1_id, name="Sec F1", slug="sec-f1", status=FactoryStatus.ACTIVE),
            Factory(id=f2_id, name="Sec F2", slug="sec-f2", status=FactoryStatus.ACTIVE),
            Role(id=role_id, code="factory_admin", name="Admin"),
            Role(id=uuid.uuid4(), code="safety_supervisor", name="Supervisor"),
            User(
                id=u1_id,
                email="sec45b@operix.local",
                password_hash=hash_password("Pass123!"),
                full_name="Sec User",
                status=UserStatus.ACTIVE,
                activated_at=now,
            ),
        ])
        db.flush()
        db.add(FactoryMembership(factory_id=f1_id, user_id=u1_id, role_id=role_id, is_active=True))
        db.commit()
    finally:
        db.close()

    shared_redis = _SharedAsyncRedis()
    monkeypatch.setattr("app.api.v1.endpoints.auth.SessionLocal", Session)
    monkeypatch.setattr("app.api.v1.endpoints.websockets.SessionLocal", Session)

    def _make_app():
        app = create_application()
        app.state.redis = shared_redis

        def _override_db():
            s = Session()
            try:
                yield s
                s.commit()
            except Exception:
                s.rollback()
                raise
            finally:
                s.close()

        app.dependency_overrides[get_db] = _override_db
        return app

    app1 = _make_app()
    app2 = _make_app()
    yield {
        "client1": TestClient(app1),
        "client2": TestClient(app2),
        "redis": shared_redis,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "u1_id": u1_id,
        "email": "sec45b@operix.local",
    }
    reset_local_rate_limits()
    engine.dispose()


# ── SEC-03: WebSocket Security Tests ──────────────────────────────────────────

def test_sec03_ws_ticket_valid_expired_invalid_cross_factory_and_logs(sec_45b_env, caplog):
    c1 = sec_45b_env["client1"]
    f1_id = sec_45b_env["f1_id"]
    f2_id = sec_45b_env["f2_id"]
    u1_id = sec_45b_env["u1_id"]

    jwt_tok = create_access_token({"sub": str(u1_id), "factory_id": str(f1_id), "role": "factory_admin"})

    with caplog.at_level(logging.INFO):
        # 1. Acquire valid ticket and connect to /ws/v2/events
        r_tick = c1.post(
            "/api/v1/auth/ws-ticket",
            json={"factory_id": str(f1_id)},
            headers={"Authorization": f"Bearer {jwt_tok}"},
        )
        assert r_tick.status_code == 200
        ticket = r_tick.json()["data"]["ticket"]
        with c1.websocket_connect(f"/ws/v2/events?ticket={ticket}") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "connection_established"

        # 2. Invalid ticket rejected
        with pytest.raises((WebSocketDisconnect, Exception)):
            with c1.websocket_connect("/ws/v2/events?ticket=invalid.ticket.value"):
                pass

        # 3. Expired ticket rejected
        import asyncio
        exp_ticket, _ = create_ws_ticket(u1_id, f1_id)
        # Store expired TTL=0 in Redis double and backdate check via invalidation
        asyncio.run(sec_45b_env["redis"].setex(get_ws_ticket_redis_key(exp_ticket.split(".")[1]), -1, "1"))
        with pytest.raises((WebSocketDisconnect, Exception)):
            with c1.websocket_connect(f"/ws/v2/events?ticket={exp_ticket}") as ws:
                ws.receive_json()

        # 4. Cross-factory ticket request rejected
        r_cross = c1.post(
            "/api/v1/auth/ws-ticket",
            json={"factory_id": str(f2_id)},
            headers={"Authorization": f"Bearer {jwt_tok}"},
        )
        assert r_cross.status_code == 403

    # 5. Sensitive JWT / ticket strings never logged
    assert jwt_tok not in caplog.text
    assert ticket not in caplog.text


def test_sec03_legacy_ws_events_rejected_in_production_and_deprecated_in_dev(sec_45b_env, monkeypatch, caplog):
    c1 = sec_45b_env["client1"]
    f1_id = sec_45b_env["f1_id"]
    u1_id = sec_45b_env["u1_id"]
    jwt_tok = create_access_token({"sub": str(u1_id), "factory_id": str(f1_id), "role": "factory_admin"})

    # Production rejects legacy query-token endpoint
    monkeypatch.setattr(settings, "APP_ENV", "production")
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with c1.websocket_connect(
            f"/ws/events?token={jwt_tok}&factory_id={f1_id}",
            headers={"Origin": "http://localhost:3000"},
        ) as ws:
            ws.receive_json()
    assert exc_info.value.code == 4401

    # Development still allows with deprecation warning and no token in logs
    monkeypatch.setattr(settings, "APP_ENV", "development")
    with caplog.at_level(logging.WARNING):
        with c1.websocket_connect(f"/ws/events?token={jwt_tok}&factory_id={f1_id}") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "connection_established"
    assert "Deprecated legacy /ws/events?token= endpoint used" in caplog.text
    assert jwt_tok not in caplog.text


# ── SEC-04: Auth IP Rate Limiting & Trusted Proxy Tests ───────────────────────

def _make_request(peer_ip: str, headers: dict[str, str] | None = None) -> Request:
    raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": raw_headers,
        "client": (peer_ip, 12345),
    }
    return Request(scope)


def test_sec04_trusted_proxy_extraction_and_untrusted_spoof_rejection():
    # Untrusted peer cannot spoof X-Forwarded-For or Fly-Client-IP
    req_untrusted = _make_request(
        "203.0.113.50",
        {"X-Forwarded-For": "198.51.100.1", "Fly-Client-IP": "198.51.100.2"},
    )
    assert extract_client_ip(req_untrusted, trusted_proxies=["10.0.0.0/8", "127.0.0.1"]) == "203.0.113.50"

    # Trusted proxy honors Fly-Client-IP / X-Forwarded-For
    req_trusted_xff = _make_request("10.0.0.5", {"X-Forwarded-For": "198.51.100.9, 10.0.0.5"})
    assert extract_client_ip(req_trusted_xff, trusted_proxies=["10.0.0.0/8"]) == "198.51.100.9"

    req_trusted_fly = _make_request("127.0.0.1", {"Fly-Client-IP": "198.51.100.12"})
    assert extract_client_ip(req_trusted_fly, trusted_proxies=["127.0.0.1"]) == "198.51.100.12"


def test_sec04_distributed_login_register_refresh_rate_limits_and_lockout(sec_45b_env, monkeypatch):
    c1 = sec_45b_env["client1"]
    c2 = sec_45b_env["client2"]

    # 1. Distributed login rate limit across two worker app instances + account lockout compatibility
    monkeypatch.setattr(settings, "AUTH_LOGIN_RATE_LIMIT", 6)
    monkeypatch.setattr(settings, "AUTH_LOGIN_RATE_WINDOW_S", 60)

    for i in range(5):
        r = (c1 if i % 2 == 0 else c2).post(
            "/api/v1/auth/login",
            json={"email": sec_45b_env["email"], "password": "WrongPassword!"},
        )
        assert r.status_code == 401

    # 6th attempt hits existing 5-attempt account lockout (still within IP limit of 6)
    r_locked = c1.post(
        "/api/v1/auth/login",
        json={"email": sec_45b_env["email"], "password": "WrongPassword!"},
    )
    assert r_locked.status_code == 403
    assert r_locked.json()["error_code"] == "ACCOUNT_LOCKED"

    # 7th attempt across worker 2 triggers 429 with Retry-After and no account-existence leak
    r_429 = c2.post(
        "/api/v1/auth/login",
        json={"email": "unknown@operix.local", "password": "Pass123!"},
    )
    assert r_429.status_code == 429
    assert int(r_429.headers["Retry-After"]) >= 1
    assert "unknown@operix.local" not in r_429.text

    # 2. Register rate limit
    monkeypatch.setattr(settings, "AUTH_REGISTER_RATE_LIMIT", 2)
    monkeypatch.setattr(settings, "AUTH_REGISTER_RATE_WINDOW_S", 300)
    for idx in range(2):
        r_reg = c1.post(
            "/api/v1/auth/register",
            json={
                "email": f"newuser{idx}@operix.local",
                "password": "StrongPass123!",
                "full_name": f"New User {idx}",
                "factory_id": str(sec_45b_env["f1_id"]),
            },
        )
        assert r_reg.status_code == 201
    r_reg_429 = c2.post(
        "/api/v1/auth/register",
        json={
            "email": "newuser3@operix.local",
            "password": "StrongPass123!",
            "full_name": "New User 3",
            "factory_id": str(sec_45b_env["f1_id"]),
        },
    )
    assert r_reg_429.status_code == 429
    assert int(r_reg_429.headers["Retry-After"]) >= 1

    # 3. Refresh rate limit
    monkeypatch.setattr(settings, "AUTH_REFRESH_RATE_LIMIT", 2)
    monkeypatch.setattr(settings, "AUTH_REFRESH_RATE_WINDOW_S", 60)
    for _ in range(2):
        r_ref = c1.post("/api/v1/auth/refresh", json={"refresh_token": "bogus-refresh-token"})
        assert r_ref.status_code == 401
    r_ref_429 = c2.post("/api/v1/auth/refresh", json={"refresh_token": "bogus-refresh-token"})
    assert r_ref_429.status_code == 429
    assert int(r_ref_429.headers["Retry-After"]) >= 1
