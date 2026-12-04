"""
EdgeAgent/streaming/stream_manager.py
Manages automatic WHIP publisher lifecycles for active factory cameras:
- Auto-starts publishers for newly accepted/enabled cameras.
- Prevents duplicate publishers for the same camera_id.
- Restarts only affected publishers on RTSP/WHIP config change or token near-expiry.
- Stops publishers immediately when cameras are disabled or removed.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult, probe_rtsp_stream
from EdgeAgent.streaming.whip_publisher import WHIPCameraPublisher

logger = get_logger("optiwork.edge_agent.stream_manager")


@dataclass
class _ManagedPublisher:
    camera_id: str
    rtsp_url: str
    whip_url: str
    expires_at: Optional[datetime]
    publisher: Any


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class StreamManager:
    """Reconciles desired active camera streams with running WHIP publishers."""

    def __init__(
        self,
        backend_client: Any = None,
        publisher_factory: Optional[Callable[..., Any]] = None,
        probe_fn: Optional[Callable[[str], StreamProbeResult]] = None,
        token_refresh_margin_s: float = 45.0,
    ) -> None:
        self.backend_client = backend_client
        self._publisher_factory = publisher_factory or WHIPCameraPublisher
        self._probe_fn = probe_fn or probe_rtsp_stream
        self.token_refresh_margin_s = token_refresh_margin_s
        self._active: Dict[str, _ManagedPublisher] = {}

    @property
    def active_camera_ids(self) -> List[str]:
        return list(self._active.keys())

    def _needs_restart(self, managed: _ManagedPublisher, item: Dict[str, Any], now: datetime) -> bool:
        if managed.rtsp_url != item["rtsp_url"] or managed.whip_url != item["whip_url"]:
            return True
        if managed.expires_at is not None:
            remaining = (managed.expires_at - now).total_seconds()
            if remaining <= self.token_refresh_margin_s:
                return True
        return False

    def sync_streams(
        self,
        desired_items: List[Dict[str, Any]],
        now: Optional[datetime] = None,
    ) -> None:
        current_time = now or datetime.now(timezone.utc)
        desired_by_id = {str(item["camera_id"]): item for item in desired_items}
        status_updates: List[Dict[str, Any]] = []

        # 1. Stop publishers for disabled or removed cameras
        for cam_id in list(self._active.keys()):
            if cam_id not in desired_by_id:
                logger.info("Stopping WHIP publisher for disabled/removed camera=%s", cam_id)
                managed = self._active.pop(cam_id)
                managed.publisher.stop()
                status_updates.append({"camera_id": cam_id, "stream_status": "offline", "detail": "disabled"})

        # 2. Start or refresh desired publishers
        for cam_id, item in desired_by_id.items():
            existing = self._active.get(cam_id)
            if existing is not None:
                if not self._needs_restart(existing, item, current_time):
                    continue
                logger.info("Restarting WHIP publisher for camera=%s (config/token refresh)", cam_id)
                existing.publisher.stop()
                self._active.pop(cam_id, None)

            probe: Optional[StreamProbeResult] = None
            try:
                probe = self._probe_fn(item["rtsp_url"])
            except Exception:
                # Default to H.264 passthrough if probe fails transiently; WHIP publisher handles reconnect
                probe = None

            pub = self._publisher_factory(
                camera_id=cam_id,
                rtsp_url=item["rtsp_url"],
                whip_url=item["whip_url"],
                bearer_token=item.get("publish_token"),
                probe=probe,
            )
            pub.start()
            self._active[cam_id] = _ManagedPublisher(
                camera_id=cam_id,
                rtsp_url=item["rtsp_url"],
                whip_url=item["whip_url"],
                expires_at=_parse_iso(item.get("expires_at")),
                publisher=pub,
            )
            status_updates.append({"camera_id": cam_id, "stream_status": "publishing", "detail": "whip_started"})

        if status_updates and self.backend_client is not None:
            self.backend_client.report_stream_statuses(status_updates)

    def stop_all(self) -> None:
        for cam_id in list(self._active.keys()):
            managed = self._active.pop(cam_id)
            managed.publisher.stop()
