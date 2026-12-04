"""ONVIF capability and RTSP URI enrichment (safe, optional)."""
from typing import Dict, Optional


def probe_onvif_metadata(ip_address: str, xaddrs: str = "") -> Dict[str, Optional[str]]:
    """
    Best-effort ONVIF metadata inspection without requiring hard-coded credentials.
    Returns manufacturer, model, and onvif_supported flag.
    """
    onvif_supported = bool(xaddrs)
    manufacturer = None
    model = None
    if "hikvision" in xaddrs.lower():
        manufacturer = "Hikvision"
    elif "dahua" in xaddrs.lower():
        manufacturer = "Dahua"
    elif "axis" in xaddrs.lower():
        manufacturer = "Axis"
    return {
        "onvif_supported": onvif_supported,
        "manufacturer": manufacturer,
        "model": model,
    }
