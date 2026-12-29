"""Outbound HTTPS client with SQLite-backed persistent offline queue."""
from email.utils import parsedate_to_datetime
import json
import logging
from pathlib import Path
import ssl
import threading
import time
from typing import Any, Dict, List, Optional, Union
import urllib.error
import urllib.request

from EdgeAgent.communication.authentication import build_agent_auth_headers
from EdgeAgent.communication.offline_queue import SQLiteOfflineQueue

logger = logging.getLogger("optiwork.edge_agent.backend_client")

_MIN_BACKOFF_S = 2.0
_MAX_BACKOFF_S = 60.0
_MAX_RETRY_AFTER_S = 120.0


def _parse_retry_after(headers: Any) -> Optional[float]:
    if not headers:
        return None
    raw = headers.get("Retry-After") if hasattr(headers, "get") else None
    if not raw:
        return None
    raw_str = str(raw).strip()
    try:
        return max(1.0, min(_MAX_RETRY_AFTER_S, float(raw_str)))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw_str)
        delta = dt.timestamp() - time.time()
        return max(1.0, min(_MAX_RETRY_AFTER_S, delta))
    except Exception:
        return None


def _compute_backoff(attempts: int, retry_after_s: Optional[float] = None) -> float:
    if retry_after_s is not None:
        return retry_after_s
    exp = _MIN_BACKOFF_S * (2 ** max(0, min(attempts, 5)))
    return float(min(_MAX_BACKOFF_S, exp))


class BackendClient:
    """Sends outbound-only HTTPS/HTTP requests to Operix backend with durable offline queuing."""

    def __init__(
        self,
        backend_url: str,
        agent_id: str,
        agent_key: str,
        max_offline_queue: int = 2000,
        timeout_s: float = 10.0,
        queue_db_path: Optional[Union[str, Path]] = None,
        verify_tls: bool = True,
    ) -> None:
        self.backend_url = backend_url.rstrip("/")
        self.agent_id = agent_id
        self.agent_key = agent_key
        self.timeout_s = timeout_s
        self.verify_tls = verify_tls
        self._ssl_context = None if verify_tls else ssl._create_unverified_context()
        self._queue = SQLiteOfflineQueue(db_path=queue_db_path, max_size=max_offline_queue)
        self._state_lock = threading.Lock()
        self._backoff_s: float = 0.0
        self._next_retry_at: float = 0.0
        self.last_auth_error: Optional[str] = None

    def _record_http_auth_error(self, method: str, path: str, code: int) -> None:
        if code in (401, 403):
            msg = (
                f"HTTP {code} on {method} {path}: Edge Agent credentials rejected by {self.backend_url} "
                "(agent_id missing/revoked in DB or stale EdgeAgent/.agent_credentials.json; re-pair or update credentials)."
            )
            self.last_auth_error = msg
            logger.error(msg)

    def _open_url(self, req: urllib.request.Request):
        if self._ssl_context is not None:
            return urllib.request.urlopen(req, timeout=self.timeout_s, context=self._ssl_context)
        return urllib.request.urlopen(req, timeout=self.timeout_s)

    def _get_json(self, path: str) -> Optional[Dict[str, Any]]:
        url = f"{self.backend_url}{path}"
        headers = build_agent_auth_headers(self.agent_id, self.agent_key)
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self._open_url(req) as resp:
                raw = resp.read().decode("utf-8")
                self.last_auth_error = None
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            self._record_http_auth_error("GET", path, exc.code)
            logger.warning("GET %s failed: HTTP %s (%s)", path, exc.code, exc.reason)
            return None
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            logger.warning("GET %s failed: %s", path, exc)
            return None

    def _post_json(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.backend_url}{path}"
        headers = build_agent_auth_headers(self.agent_id, self.agent_key)
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with self._open_url(req) as resp:
            raw = resp.read().decode("utf-8")
            self.last_auth_error = None
            try:
                return json.loads(raw) if raw else {}
            except json.JSONDecodeError as exc:
                logger.warning("POST %s returned malformed JSON: %s", path, exc)
                raise urllib.error.URLError(f"Malformed JSON response from {path}") from exc

    def _record_transient_backoff(self, delay_s: float) -> None:
        with self._state_lock:
            self._backoff_s = delay_s
            self._next_retry_at = time.time() + delay_s

    def _reset_backoff(self) -> None:
        with self._state_lock:
            self._backoff_s = 0.0
            self._next_retry_at = 0.0

    def post_with_queue(
        self,
        path: str,
        payload: Dict[str, Any],
        respect_backoff: bool = False,
        replace_existing: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Flush due queued items first, then send payload; persist retryable failures to SQLite."""
        self.flush_queue(force=not respect_backoff)
        if respect_backoff:
            with self._state_lock:
                in_backoff = time.time() < self._next_retry_at
                next_retry = self._next_retry_at
            if in_backoff:
                self._queue.enqueue(
                    path,
                    payload,
                    next_retry_at=next_retry,
                    last_error="backoff_window",
                    replace_existing=replace_existing,
                )
                return None

        try:
            res = self._post_json(path, payload)
            self._reset_backoff()
            return res
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500 and exc.code != 429:
                self._record_http_auth_error("POST", path, exc.code)
                self._queue.record_permanent_failure(path, payload, exc.code, str(exc.reason or exc))
                return None
            retry_after = _parse_retry_after(getattr(exc, "headers", None)) if exc.code == 429 else None
            delay = _compute_backoff(0, retry_after_s=retry_after)
            self._record_transient_backoff(delay)
            self._queue.enqueue(
                path,
                payload,
                next_retry_at=time.time() + delay,
                attempts=1,
                last_error=f"HTTP {exc.code}",
                replace_existing=replace_existing,
            )
            return None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            delay = _compute_backoff(0)
            self._record_transient_backoff(delay)
            self._queue.enqueue(
                path,
                payload,
                next_retry_at=time.time() + delay,
                attempts=1,
                last_error=str(exc),
                replace_existing=replace_existing,
            )
            return None

    def flush_queue(self, force: bool = False, limit: int = 100) -> int:
        """Deliver due queued items without holding locks across network I/O."""
        flushed = 0
        now = time.time()
        due_items = self._queue.fetch_due(now=now, force=force, limit=limit)
        for item in due_items:
            try:
                self._post_json(item.path, item.payload)
                self._queue.ack(item.seq)
                self._reset_backoff()
                flushed += 1
            except urllib.error.HTTPError as exc:
                if 400 <= exc.code < 500 and exc.code != 429:
                    self._record_http_auth_error("POST", item.path, exc.code)
                    self._queue.move_to_dead_letter(item.seq, exc.code, str(exc.reason or exc))
                    continue
                retry_after = _parse_retry_after(getattr(exc, "headers", None)) if exc.code == 429 else None
                delay = _compute_backoff(item.attempts, retry_after_s=retry_after)
                self._record_transient_backoff(delay)
                self._queue.reschedule(
                    item.seq,
                    attempts=item.attempts + 1,
                    next_retry_at=time.time() + delay,
                    last_error=f"HTTP {exc.code}",
                )
                # Stop batch on global rate-limit or 5xx backend outages
                if exc.code == 429 or exc.code >= 500:
                    break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                delay = _compute_backoff(item.attempts)
                self._record_transient_backoff(delay)
                self._queue.reschedule(
                    item.seq,
                    attempts=item.attempts + 1,
                    next_retry_at=time.time() + delay,
                    last_error=str(exc),
                )
                break
        return flushed

    @property
    def queued_count(self) -> int:
        return self._queue.count()

    @property
    def dead_letter_count(self) -> int:
        return self._queue.dead_letter_count()

    @property
    def overflow_count(self) -> int:
        return self._queue.overflow_count

    @property
    def last_permanent_error(self) -> Optional[str]:
        return self._queue.last_permanent_error

    def close(self) -> None:
        self._queue.close()

    def send_heartbeat(
        self,
        status: str,
        version: str,
        hostname: str,
        network_cidrs: List[str],
        active_cameras: int = 0,
    ) -> Optional[Dict[str, Any]]:
        return self.post_with_queue(
            "/api/v1/edge/agent/heartbeat",
            {
                "status": status,
                "version": version,
                "hostname": hostname,
                "network_cidrs": network_cidrs,
                "active_cameras": active_cameras,
            },
            replace_existing=True,
        )

    def poll_discovery_commands(self) -> List[Dict[str, Any]]:
        resp = self._get_json("/api/v1/edge/agent/commands/discovery")
        if not resp:
            return []
        data = resp.get("data") or {}
        return list(data.get("commands") or [])

    def submit_discovery_results(
        self,
        session_id: str,
        cameras: List[Dict[str, Any]],
        status: str = "completed",
        error_message: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        return self.post_with_queue(
            f"/api/v1/edge/agent/discovery/{session_id}/results",
            {
                "status": status,
                "error_message": error_message,
                "cameras": cameras,
            },
        )

    def report_camera_statuses(self, items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return self.post_with_queue("/api/v1/edge/agent/cameras/status", {"items": items})

    def get_desired_streams(self) -> Optional[List[Dict[str, Any]]]:
        """Return desired stream list, or None when backend request fails (401/network)."""
        resp = self._get_json("/api/v1/edge/agent/streams/desired")
        if resp is None:
            return None
        data = resp.get("data") or {}
        return list(data.get("items") or [])

    def report_stream_statuses(self, items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return self.post_with_queue("/api/v1/edge/agent/streams/status", {"items": items})

    def submit_cv_event(self, event_payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self.post_with_queue(
            "/api/v1/edge/agent/events",
            event_payload,
            respect_backoff=True,
        )

    def get_synced_models(self) -> Optional[Dict[str, Any]]:
        """Fetch active factory AI models & per-camera assignments for Edge OTA Hot-Swap."""
        resp = self._get_json("/api/v1/edge/models/sync")
        if resp is None:
            return None
        return dict(resp.get("data") or {})

    def download_file(self, url_or_path: str, dest_path: Union[str, Path]) -> Path:
        """Download weights file (either relative backend path with agent auth, or external HTTPS URL)."""
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if url_or_path.startswith(("http://", "https://")):
            url = url_or_path
            headers = {}
            if url.startswith(self.backend_url):
                headers = build_agent_auth_headers(self.agent_id, self.agent_key)
        else:
            path = url_or_path if url_or_path.startswith("/") else f"/{url_or_path}"
            url = f"{self.backend_url}{path}"
            headers = build_agent_auth_headers(self.agent_id, self.agent_key)

        req = urllib.request.Request(url, headers=headers, method="GET")
        tmp_path = dest.with_suffix(dest.suffix + ".part")
        with self._open_url(req) as resp, open(tmp_path, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        tmp_path.replace(dest)
        return dest
