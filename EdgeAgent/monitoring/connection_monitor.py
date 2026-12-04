"""Periodic camera connection monitor for Edge Agent."""
from typing import Any, Dict, List

from EdgeAgent.cameras.connection_checker import test_rtsp_endpoint
from EdgeAgent.monitoring.reconnect_manager import ReconnectManager


def check_cameras_health(
    cameras: List[Dict[str, Any]],
    reconnect_mgr: ReconnectManager,
) -> List[Dict[str, Any]]:
    reports: List[Dict[str, Any]] = []
    for cam in cameras:
        cam_id = str(cam["id"])
        ip = cam.get("current_ip")
        port = int(cam.get("port", 554))
        if not ip:
            continue
        ok, latency_ms = test_rtsp_endpoint(ip, port=port)
        if ok:
            reconnect_mgr.record_success(cam_id)
            reports.append(
                {
                    "camera_id": cam_id,
                    "status": "available",
                    "current_ip": ip,
                    "latency_ms": latency_ms,
                }
            )
        else:
            reconnect_mgr.record_failure(cam_id)
            reports.append(
                {
                    "camera_id": cam_id,
                    "status": "unavailable",
                    "current_ip": ip,
                    "latency_ms": None,
                }
            )
    return reports
