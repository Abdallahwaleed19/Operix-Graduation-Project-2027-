"""
EdgeAgent/communication/live_overlay_publisher.py
Low-latency, best-effort publisher for real-time AI overlay frames.

Design:
- Latest-only slot per camera: if the network is slower than inference, stale
  frames are overwritten (never queued), so the dashboard always shows "now".
- Persistent keep-alive HTTP(S) connection (no TLS handshake per frame).
- Never persisted to the offline queue: overlays are visual telemetry only.
"""
from __future__ import annotations

import http.client
import json
import logging
import ssl
import threading
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from EdgeAgent.communication.authentication import build_agent_auth_headers

logger = logging.getLogger("optiwork.edge_agent.live_overlay")

LIVE_DETECTIONS_PATH = "/api/v1/edge/agent/detections"


class LiveOverlayPublisher:
    def __init__(
        self,
        backend_url: str,
        agent_id: str,
        agent_key: str,
        verify_tls: bool = True,
        timeout_s: float = 4.0,
    ) -> None:
        parsed = urlparse(backend_url.rstrip("/"))
        self._scheme = parsed.scheme or "https"
        self._host = parsed.hostname or "localhost"
        self._port = parsed.port
        self._base_path = parsed.path.rstrip("/")
        self._agent_id = agent_id
        self._agent_key = agent_key
        self._timeout_s = timeout_s
        self._ssl_ctx = ssl.create_default_context() if verify_tls else ssl._create_unverified_context()
        self._conn: Optional[http.client.HTTPConnection] = None

        self._lock = threading.Lock()
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._disabled_until: float = 0.0
        self._last_warn_at: float = 0.0
        self.sent_count: int = 0
        self.dropped_count: int = 0
        self.error_count: int = 0

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="edge-live-overlay", daemon=True)
        self._thread.start()

    def stop(self, timeout_s: float = 2.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
        self._close()

    # ------------------------------------------------------------------ producer
    def publish(self, camera_id: str, payload: Dict[str, Any]) -> None:
        with self._lock:
            if str(camera_id) in self._pending:
                self.dropped_count += 1
            self._pending[str(camera_id)] = payload
        self._wake.set()

    # ------------------------------------------------------------------ consumer
    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(timeout=0.5)
            self._wake.clear()
            while not self._stop.is_set():
                with self._lock:
                    if not self._pending:
                        break
                    cam_id = next(iter(self._pending))
                    payload = self._pending.pop(cam_id)
                if time.monotonic() < self._disabled_until:
                    continue  # backend temporarily refusing overlays: drop silently
                self._send(payload)

    def _connect(self) -> http.client.HTTPConnection:
        if self._conn is None:
            if self._scheme == "https":
                self._conn = http.client.HTTPSConnection(
                    self._host, self._port or 443, timeout=self._timeout_s, context=self._ssl_ctx
                )
            else:
                self._conn = http.client.HTTPConnection(self._host, self._port or 80, timeout=self._timeout_s)
        return self._conn

    def _close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    def _warn(self, msg: str, *args: Any) -> None:
        now = time.monotonic()
        if now - self._last_warn_at >= 30.0:
            self._last_warn_at = now
            logger.warning(msg, *args)

    def _send(self, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = build_agent_auth_headers(self._agent_id, self._agent_key)
        headers["Connection"] = "keep-alive"
        for attempt in range(2):
            try:
                conn = self._connect()
                conn.request("POST", f"{self._base_path}{LIVE_DETECTIONS_PATH}", body=body, headers=headers)
                resp = conn.getresponse()
                resp.read()
                if 200 <= resp.status < 300:
                    self.sent_count += 1
                    return
                self.error_count += 1
                if resp.status in (404, 405):
                    # Backend not yet upgraded with the overlay endpoint.
                    self._disabled_until = time.monotonic() + 60.0
                    self._warn("Live overlay endpoint unavailable (HTTP %s); retrying in 60s", resp.status)
                elif resp.status == 429:
                    retry = resp.getheader("Retry-After")
                    self._disabled_until = time.monotonic() + (float(retry) if retry and retry.isdigit() else 5.0)
                    self._warn("Live overlay rate limited (HTTP 429)")
                elif resp.status in (401, 403):
                    self._disabled_until = time.monotonic() + 30.0
                    self._warn("Live overlay rejected (HTTP %s)", resp.status)
                else:
                    self._warn("Live overlay HTTP %s", resp.status)
                return
            except (http.client.HTTPException, OSError, TimeoutError) as exc:
                self._close()
                if attempt == 1:
                    self.error_count += 1
                    self._warn("Live overlay delivery failed: %s", exc)
