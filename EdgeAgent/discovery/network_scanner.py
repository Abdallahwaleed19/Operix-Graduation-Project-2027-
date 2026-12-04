"""Bounded local subnet RTSP/ONVIF scanner combining WS-Discovery and MAC resolution."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import ipaddress
import socket
from typing import Any, Dict, List, Optional

from EdgeAgent.discovery.mac_resolver import resolve_mac_for_ip
from EdgeAgent.discovery.onvif_discovery import probe_onvif_metadata
from EdgeAgent.discovery.ws_discovery import discover_ws_onvif


def check_tcp_port(ip: str, port: int, timeout_s: float = 0.4) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def scan_network(
    cidrs: Optional[List[str]] = None,
    timeout_s: float = 1.5,
    max_hosts_per_cidr: int = 256,
) -> List[Dict[str, Any]]:
    """
    Discover cameras on local LAN via WS-Discovery + bounded RTSP (554) TCP scan.
    """
    discovered_map: Dict[str, Dict[str, Any]] = {}

    # 1. WS-Discovery multicast
    for ws in discover_ws_onvif(timeout_s=timeout_s):
        ip = ws["ip_address"]
        meta = probe_onvif_metadata(ip, ws.get("xaddrs", ""))
        rtsp_ok = check_tcp_port(ip, 554, timeout_s=0.4)
        mac, conf = resolve_mac_for_ip(ip)
        discovered_map[ip] = {
            "ip_address": ip,
            "mac_address": mac,
            "mac_confidence": conf,
            "manufacturer": meta["manufacturer"],
            "model": meta["model"],
            "onvif_supported": True,
            "rtsp_available": rtsp_ok,
            "rtsp_urls": [f"rtsp://{ip}:554/stream1"] if rtsp_ok else [],
        }

    # 2. Bounded TCP 554 scan on target CIDRs
    hosts: List[str] = []
    for cidr in cidrs or []:
        try:
            net = ipaddress.IPv4Network(cidr, strict=False)
            for idx, host in enumerate(net.hosts()):
                if idx >= max_hosts_per_cidr:
                    break
                ip_str = str(host)
                if ip_str not in discovered_map:
                    hosts.append(ip_str)
        except ValueError:
            continue

    if hosts:
        with ThreadPoolExecutor(max_workers=32) as pool:
            futs = {pool.submit(check_tcp_port, ip, 554, 0.35): ip for ip in hosts}
            for fut in as_completed(futs):
                ip = futs[fut]
                if fut.result():
                    mac, conf = resolve_mac_for_ip(ip)
                    discovered_map[ip] = {
                        "ip_address": ip,
                        "mac_address": mac,
                        "mac_confidence": conf,
                        "manufacturer": None,
                        "model": None,
                        "onvif_supported": False,
                        "rtsp_available": True,
                        "rtsp_urls": [f"rtsp://{ip}:554/stream1"],
                    }

    return list(discovered_map.values())
