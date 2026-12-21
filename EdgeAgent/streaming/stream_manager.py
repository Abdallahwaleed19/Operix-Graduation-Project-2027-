"""
EdgeAgent/streaming/stream_manager.py
Manages automatic WHIP publisher lifecycles for active factory cameras:
- Auto-starts publishers for newly accepted/enabled cameras.
- Prevents duplicate publishers for the same camera_id.
- Restarts only affected publishers on RTSP/WHIP config change or token near-expiry.
- Stops publishers immediately when cameras are disabled or removed.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.discovery.mac_resolver import (
    extract_rtsp_host_port,
    find_ip_by_mac,
    normalize_mac,
    replace_rtsp_host,
    resolve_mac_for_ip,
)
from EdgeAgent.discovery.network_scanner import check_tcp_port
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
        restart_on_token_refresh: bool = False,
        on_frame: Optional[Callable[[str, Any], None]] = None,
        on_stream_reset: Optional[Callable[[str], None]] = None,
        ai_fps: float = 15.0,
        ai_width: int = 640,
        ai_height: int = 360,
        auto_rebind_by_mac: bool = True,
        rebind_cooldown_s: float = 10.0,
        port_check_fn: Optional[Callable[[str, int, float], bool]] = None,
        mac_finder_fn: Optional[Callable[..., Optional[str]]] = None,
        mac_resolver_fn: Optional[Callable[[str], Tuple[Optional[str], str]]] = None,
    ) -> None:
        self.backend_client = backend_client
        self._publisher_factory = publisher_factory or WHIPCameraPublisher
        self._probe_fn = probe_fn or probe_rtsp_stream
        self.token_refresh_margin_s = token_refresh_margin_s
        self.restart_on_token_refresh = restart_on_token_refresh
        self.on_frame = on_frame
        self.on_stream_reset = on_stream_reset
        self.ai_fps = float(ai_fps)
        self.ai_width = int(ai_width)
        self.ai_height = int(ai_height)
        self.auto_rebind_by_mac = auto_rebind_by_mac
        self.rebind_cooldown_s = float(rebind_cooldown_s)
        self._port_check_fn = port_check_fn or check_tcp_port
        self._mac_finder_fn = mac_finder_fn or find_ip_by_mac
        self._mac_resolver_fn = mac_resolver_fn or resolve_mac_for_ip
        self._active: Dict[str, _ManagedPublisher] = {}
        self._last_reported_status: Dict[str, str] = {}
        self._known_macs: Dict[str, str] = {}
        self._rebound_ips: Dict[str, str] = {}
        self._last_rebind_attempt: Dict[str, float] = {}

    @property
    def active_camera_ids(self) -> List[str]:
        return list(self._active.keys())

    def _needs_restart(self, managed: _ManagedPublisher, item: Dict[str, Any], now: datetime) -> bool:
        if managed.rtsp_url != item["rtsp_url"] or managed.whip_url != item["whip_url"]:
            return True
        if self.restart_on_token_refresh and managed.expires_at is not None:
            remaining = (managed.expires_at - now).total_seconds()
            if remaining <= self.token_refresh_margin_s:
                return True
        return False

    def _safe_probe(self, rtsp_url: str) -> Optional[StreamProbeResult]:
        try:
            return self._probe_fn(rtsp_url)
        except Exception:
            # Default to H.264 passthrough if probe fails transiently; WHIP publisher handles reconnect
            return None

    def _resolve_dynamic_ip(
        self,
        cam_id: str,
        item: Dict[str, Any],
        camera_status_updates: List[Dict[str, Any]],
        force_check: bool = False,
    ) -> Dict[str, Any]:
        """
        Auto-track cameras whose DHCP IP changed across Wi-Fi/hotspot networks using
        their permanent hardware MAC address. Rewrites RTSP host and syncs backend DB.
        """
        if not self.auto_rebind_by_mac:
            return item

        raw_mac = item.get("mac_address")
        if raw_mac:
            self._known_macs[cam_id] = normalize_mac(str(raw_mac))
        mac = self._known_macs.get(cam_id)

        rtsp_url = str(item.get("rtsp_url") or "")
        host, port = extract_rtsp_host_port(rtsp_url)
        if not host or host in ("127.0.0.1", "localhost", "::1"):
            return item

        # If we already rebound this camera to a working local IP, apply it until backend reflects it
        cached_ip = self._rebound_ips.get(cam_id)
        if cached_ip and cached_ip != host:
            if self._port_check_fn(cached_ip, port, 0.35):
                updated_item = dict(item)
                updated_item["rtsp_url"] = replace_rtsp_host(rtsp_url, cached_ip)
                return updated_item
            self._rebound_ips.pop(cam_id, None)

        if not mac:
            # Opportunistically learn camera MAC once it is reachable on the LAN
            if force_check and self._port_check_fn(host, port, 0.35):
                learned_mac, conf = self._mac_resolver_fn(host)
                if learned_mac and conf == "confirmed":
                    self._known_macs[cam_id] = learned_mac
                    camera_status_updates.append({
                        "camera_id": cam_id,
                        "status": "available",
                        "current_ip": host,
                        "mac_address": learned_mac,
                    })
            return item

        # Fast check: if current IP answers on RTSP port, nothing to rebind
        if self._port_check_fn(host, port, 0.45):
            return item

        now_mono = time.monotonic()
        last_try = self._last_rebind_attempt.get(cam_id, 0.0)
        if (now_mono - last_try) < self.rebind_cooldown_s:
            return item
        self._last_rebind_attempt[cam_id] = now_mono

        logger.info(
            "Camera=%s unreachable at %s:%d; searching local network for MAC %s...",
            cam_id,
            host,
            port,
            mac,
        )
        new_ip = self._mac_finder_fn(mac, port=port)
        if not new_ip or new_ip == host:
            return item

        new_rtsp = replace_rtsp_host(rtsp_url, new_ip)
        self._rebound_ips[cam_id] = new_ip
        logger.info(
            "Camera=%s auto-rebound IP %s -> %s (matched MAC %s)",
            cam_id,
            host,
            new_ip,
            mac,
        )
        camera_status_updates.append({
            "camera_id": cam_id,
            "status": "available",
            "current_ip": new_ip,
            "mac_address": mac,
        })
        updated_item = dict(item)
        updated_item["rtsp_url"] = new_rtsp
        return updated_item

    def sync_streams(
        self,
        desired_items: List[Dict[str, Any]],
        now: Optional[datetime] = None,
    ) -> None:
        current_time = now or datetime.now(timezone.utc)
        desired_by_id = {str(item["camera_id"]): item for item in desired_items}
        status_updates: List[Dict[str, Any]] = []
        camera_status_updates: List[Dict[str, Any]] = []

        # 1. Stop publishers for disabled or removed cameras
        for cam_id in list(self._active.keys()):
            if cam_id not in desired_by_id:
                logger.info("Stopping WHIP publisher for disabled/removed camera=%s", cam_id)
                managed = self._active.pop(cam_id)
                managed.publisher.stop()
                if self.on_stream_reset is not None:
                    self.on_stream_reset(cam_id)
                self._last_reported_status[cam_id] = "offline"
                status_updates.append({"camera_id": cam_id, "stream_status": "offline", "detail": "disabled"})

        # 2. Identify cameras to update in-place vs start/restart
        to_start: List[tuple[str, Dict[str, Any]]] = []
        for cam_id, raw_item in desired_by_id.items():
            existing = self._active.get(cam_id)
            if existing is not None:
                # If running stream is unhealthy/disconnected, check if camera moved IP by MAC
                is_streaming = getattr(existing.publisher, "is_streaming", None)
                last_exit = getattr(existing.publisher, "last_exit_code", None)
                item = (
                    self._resolve_dynamic_ip(cam_id, raw_item, camera_status_updates, force_check=False)
                    if is_streaming is False
                    else raw_item
                )
                if not self._needs_restart(existing, item, current_time):
                    # Update token in-place for future reconnects without interrupting live FFmpeg
                    new_token = item.get("publish_token")
                    if new_token is not None and hasattr(existing.publisher, "update_publish_token"):
                        existing.publisher.update_publish_token(new_token)
                    existing.expires_at = _parse_iso(item.get("expires_at"))

                    # Reflect actual publisher health if available
                    if is_streaming is True and self._last_reported_status.get(cam_id) != "publishing":
                        self._last_reported_status[cam_id] = "publishing"
                        status_updates.append({"camera_id": cam_id, "stream_status": "publishing", "detail": "streaming_active"})
                    elif is_streaming is False and last_exit not in (None, 0) and self._last_reported_status.get(cam_id) != "error":
                        self._last_reported_status[cam_id] = "error"
                        status_updates.append({"camera_id": cam_id, "stream_status": "error", "detail": f"ffmpeg_exit_{last_exit}"})
                    continue
                logger.info("Restarting WHIP publisher for camera=%s (RTSP/WHIP config changed)", cam_id)
                existing.publisher.stop()
                self._active.pop(cam_id, None)
            else:
                item = self._resolve_dynamic_ip(cam_id, raw_item, camera_status_updates, force_check=True)
            to_start.append((cam_id, item))

        # 3. Probe RTSP streams concurrently so multiple cameras do not block heartbeat sequentially
        probes: Dict[str, Optional[StreamProbeResult]] = {}
        if len(to_start) == 1:
            cam_id, item = to_start[0]
            probes[cam_id] = self._safe_probe(item["rtsp_url"])
        elif len(to_start) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(to_start))) as pool:
                futures = {pool.submit(self._safe_probe, item["rtsp_url"]): cam_id for cam_id, item in to_start}
                for fut, cam_id in futures.items():
                    try:
                        probes[cam_id] = fut.result()
                    except Exception:
                        probes[cam_id] = None

        for cam_id, item in to_start:
            probe = probes.get(cam_id)
            pub_kwargs: Dict[str, Any] = {
                "camera_id": cam_id,
                "rtsp_url": item["rtsp_url"],
                "whip_url": item["whip_url"],
                "bearer_token": item.get("publish_token"),
                "probe": probe,
            }
            if self.on_frame is not None:
                pub_kwargs.update({
                    "on_frame": self.on_frame,
                    "on_stream_reset": self.on_stream_reset,
                    "ai_fps": self.ai_fps,
                    "ai_width": self.ai_width,
                    "ai_height": self.ai_height,
                })
            pub = self._publisher_factory(**pub_kwargs)
            pub.start()
            self._active[cam_id] = _ManagedPublisher(
                camera_id=cam_id,
                rtsp_url=item["rtsp_url"],
                whip_url=item["whip_url"],
                expires_at=_parse_iso(item.get("expires_at")),
                publisher=pub,
            )
            self._last_reported_status[cam_id] = "publishing"
            status_updates.append({"camera_id": cam_id, "stream_status": "publishing", "detail": "whip_started"})

        if camera_status_updates and self.backend_client is not None and hasattr(self.backend_client, "report_camera_statuses"):
            self.backend_client.report_camera_statuses(camera_status_updates)
        if status_updates and self.backend_client is not None:
            self.backend_client.report_stream_statuses(status_updates)

    def stop_all(self) -> None:
        for cam_id in list(self._active.keys()):
            managed = self._active.pop(cam_id)
            managed.publisher.stop()
            if self.on_stream_reset is not None:
                self.on_stream_reset(cam_id)
