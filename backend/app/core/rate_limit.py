"""
app/core/rate_limit.py
Distributed Redis-backed IP rate limiting for public authentication endpoints,
with safe trusted-proxy IP extraction and in-memory fallback for non-Redis tests.
"""
from __future__ import annotations

import ipaddress
import threading
import time
from typing import Dict, List, Optional, Sequence, Tuple

from fastapi import HTTPException, Request, status

from .config import settings
from .logging import logger

_LOCAL_LOCK = threading.Lock()
_LOCAL_BUCKETS: Dict[str, Tuple[int, float]] = {}


def reset_local_rate_limits() -> None:
    """Clear in-memory fallback buckets (used by isolated unit tests)."""
    with _LOCAL_LOCK:
        _LOCAL_BUCKETS.clear()


def _is_trusted_proxy(peer_ip: str, trusted_proxies: Sequence[str]) -> bool:
    if not peer_ip or not trusted_proxies:
        return False
    for entry in trusted_proxies:
        token = entry.strip()
        if not token:
            continue
        if token == "*":
            return True
        try:
            if "/" in token:
                if ipaddress.ip_address(peer_ip) in ipaddress.ip_network(token, strict=False):
                    return True
            elif ipaddress.ip_address(peer_ip) == ipaddress.ip_address(token):
                return True
        except ValueError:
            if peer_ip == token:
                return True
    return False


def extract_client_ip(
    request: Request,
    trusted_proxies: Optional[Sequence[str]] = None,
) -> str:
    """
    Extract client IP safely.
    Only honors X-Forwarded-For / Fly-Client-IP when the immediate peer IP
    is explicitly in `trusted_proxies`.
    """
    peer_ip = request.client.host if request.client and request.client.host else "unknown"
    proxies = settings.TRUSTED_PROXY_IPS if trusted_proxies is None else trusted_proxies
    if not _is_trusted_proxy(peer_ip, proxies):
        return peer_ip

    fly_ip = (request.headers.get("fly-client-ip") or "").strip()
    if fly_ip:
        try:
            ipaddress.ip_address(fly_ip)
            return fly_ip
        except ValueError:
            pass

    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        # Walk right-to-left skipping trusted proxy hops so spoofed left-most
        # client-supplied headers cannot bypass per-IP rate limiting.
        for raw_hop in reversed(xff.split(",")):
            candidate = raw_hop.strip()
            if not candidate:
                continue
            try:
                ipaddress.ip_address(candidate)
            except ValueError:
                continue
            if not _is_trusted_proxy(candidate, proxies):
                return candidate

    return peer_ip


async def _check_redis_limit(
    redis_client: object,
    key: str,
    max_requests: int,
    window_seconds: int,
) -> Tuple[bool, int]:
    count = await redis_client.incr(key)  # type: ignore[attr-defined]
    if int(count) == 1:
        await redis_client.expire(key, window_seconds)  # type: ignore[attr-defined]
        ttl = window_seconds
    else:
        ttl = await redis_client.ttl(key)  # type: ignore[attr-defined]
        if ttl is None or int(ttl) <= 0:
            await redis_client.expire(key, window_seconds)  # type: ignore[attr-defined]
            ttl = window_seconds
    return int(count) <= max_requests, max(1, int(ttl))


def _check_local_limit(
    key: str,
    max_requests: int,
    window_seconds: int,
) -> Tuple[bool, int]:
    now = time.monotonic()
    with _LOCAL_LOCK:
        count, expires_at = _LOCAL_BUCKETS.get(key, (0, now + window_seconds))
        if now >= expires_at:
            count = 0
            expires_at = now + window_seconds
        count += 1
        _LOCAL_BUCKETS[key] = (count, expires_at)
        retry_after = max(1, int(expires_at - now) + 1)
        return count <= max_requests, retry_after


async def enforce_auth_rate_limit(
    request: Request,
    *,
    action: str,
    max_requests: int,
    window_seconds: int,
) -> None:
    """Enforce per-IP rate limit and raise HTTP 429 with Retry-After when exceeded."""
    client_ip = extract_client_ip(request)
    redis_key = f"rl:auth:{action}:{client_ip}"
    redis_client = getattr(request.app.state, "redis", None)

    allowed = True
    retry_after = window_seconds
    if redis_client is not None:
        try:
            allowed, retry_after = await _check_redis_limit(
                redis_client, redis_key, max_requests, window_seconds
            )
        except Exception as exc:
            logger.warning(f"Auth rate-limit Redis fallback ({action}): {exc}")
            allowed, retry_after = _check_local_limit(redis_key, max_requests, window_seconds)
    else:
        allowed, retry_after = _check_local_limit(redis_key, max_requests, window_seconds)

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication requests. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def auth_rate_limiter(action: str):
    """FastAPI dependency factory resolving configurable limits from settings."""

    async def _dependency(request: Request) -> None:
        if action == "login":
            limit = settings.AUTH_LOGIN_RATE_LIMIT
            window = settings.AUTH_LOGIN_RATE_WINDOW_S
        elif action == "register":
            limit = settings.AUTH_REGISTER_RATE_LIMIT
            window = settings.AUTH_REGISTER_RATE_WINDOW_S
        elif action == "refresh":
            limit = settings.AUTH_REFRESH_RATE_LIMIT
            window = settings.AUTH_REFRESH_RATE_WINDOW_S
        elif action in ("forgot_password", "reset_password", "accept_invite"):
            limit = min(settings.AUTH_REGISTER_RATE_LIMIT, 10)
            window = settings.AUTH_REGISTER_RATE_WINDOW_S
        elif action == "validate_reset_token":
            limit = 20
            window = 300
        elif action == "ws_ticket":
            limit = settings.AUTH_REFRESH_RATE_LIMIT
            window = settings.AUTH_REFRESH_RATE_WINDOW_S
        else:
            limit = 30
            window = 60
        await enforce_auth_rate_limit(
            request,
            action=action,
            max_requests=limit,
            window_seconds=window,
        )

    return _dependency
