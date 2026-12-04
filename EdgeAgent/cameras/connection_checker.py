"""TCP/RTSP endpoint reachability checker for Edge Agent."""
import socket
import time
from typing import Optional, Tuple


def test_rtsp_endpoint(host: str, port: int = 554, timeout_s: float = 1.5) -> Tuple[bool, Optional[int]]:
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            latency_ms = max(1, int((time.monotonic() - t0) * 1000))
            return True, latency_ms
    except OSError:
        return False, None
