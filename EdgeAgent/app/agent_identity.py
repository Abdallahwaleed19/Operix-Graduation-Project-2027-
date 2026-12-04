"""Agent host identity and local subnet detection."""
import ipaddress
import socket
from typing import List


def get_hostname() -> str:
    return socket.gethostname()


def detect_local_cidrs() -> List[str]:
    """Detect local /24 IPv4 subnets for discovery defaults."""
    cidrs: List[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip_str = info[4][0]
            addr = ipaddress.IPv4Address(ip_str)
            if addr.is_loopback or addr.is_link_local:
                continue
            net = ipaddress.IPv4Network(f"{ip_str}/24", strict=False)
            cidr = str(net)
            if cidr not in cidrs:
                cidrs.append(cidr)
    except OSError:
        pass
    return cidrs
