"""Outbound HTTPS client with bounded offline metadata queue."""
from collections import deque
from typing import Any, Deque, Dict, List, Optional
import urllib.error
import urllib.request
import json

from EdgeAgent.communication.authentication import build_agent_auth_headers


class BackendClient:
    """Sends outbound-only HTTPS/HTTP requests to Operix backend."""

    def __init__(
        self,
        backend_url: str,
        agent_id: str,
        agent_key: str,
        max_offline_queue: int = 200,
        timeout_s: float = 10.0,
    ) -> None:
        self.backend_url = backend_url.rstrip("/")
        self.agent_id = agent_id
        self.agent_key = agent_key
        self.timeout_s = timeout_s
        self._offline_queue: Deque[Dict[str, Any]] = deque(maxlen=max_offline_queue)

    def _get_json(self, path: str) -> Optional[Dict[str, Any]]:
        url = f"{self.backend_url}{path}"
        headers = build_agent_auth_headers(self.agent_id, self.agent_key)
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except (urllib.error.URLError, TimeoutError, OSError):
            return None

    def _post_json(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.backend_url}{path}"
        headers = build_agent_auth_headers(self.agent_id, self.agent_key)
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}

    def post_with_queue(self, path: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Flush queued items first, then send current payload; queue only on transient/5xx failures."""
        self.flush_queue()
        try:
            return self._post_json(path, payload)
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                return None
            self._offline_queue.append({"path": path, "payload": payload})
            return None
        except (urllib.error.URLError, TimeoutError, OSError):
            self._offline_queue.append({"path": path, "payload": payload})
            return None

    def flush_queue(self) -> int:
        flushed = 0
        while self._offline_queue:
            item = self._offline_queue[0]
            try:
                self._post_json(item["path"], item["payload"])
                self._offline_queue.popleft()
                flushed += 1
            except urllib.error.HTTPError as exc:
                if 400 <= exc.code < 500:
                    self._offline_queue.popleft()
                    continue
                break
            except (urllib.error.URLError, TimeoutError, OSError):
                break
        return flushed

    @property
    def queued_count(self) -> int:
        return len(self._offline_queue)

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
        )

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

    def get_desired_streams(self) -> List[Dict[str, Any]]:
        resp = self._get_json("/api/v1/edge/agent/streams/desired")
        if not resp:
            return []
        data = resp.get("data") or {}
        return list(data.get("items") or [])

    def report_stream_statuses(self, items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return self.post_with_queue("/api/v1/edge/agent/streams/status", {"items": items})
