"""Camera metadata sanitizer for Edge Agent reports."""
import re
from typing import Any, Dict

_URL_CREDENTIALS_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s]+)@")


def sanitize_camera_report(cam: Dict[str, Any]) -> Dict[str, Any]:
    urls = cam.get("rtsp_urls") or []
    masked_urls = [_URL_CREDENTIALS_RE.sub(r"\1***:***@", u) for u in urls]
    return {
        "ip_address": cam["ip_address"],
        "mac_address": cam.get("mac_address"),
        "mac_confidence": cam.get("mac_confidence", "unknown"),
        "manufacturer": cam.get("manufacturer"),
        "model": cam.get("model"),
        "onvif_supported": bool(cam.get("onvif_supported", False)),
        "rtsp_available": bool(cam.get("rtsp_available", False)),
        "rtsp_urls": masked_urls,
    }
