"""WS-Discovery UDP multicast probe for ONVIF NetworkVideoTransmitter devices."""
import re
import socket
from typing import Dict, List
import uuid

_WS_MULTICAST_ADDR = "239.255.255.250"
_WS_MULTICAST_PORT = 3702

_PROBE_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
            xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
            xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
            xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
  <e:Header>
    <w:MessageID>uuid:{msg_id}</w:MessageID>
    <w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
    <w:Action a:mustUnderstand="true" xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
  </e:Header>
  <e:Body>
    <d:Probe>
      <d:Types>dn:NetworkVideoTransmitter</d:Types>
    </d:Probe>
  </e:Body>
</e:Envelope>"""

_XADDRS_RE = re.compile(r"<[^:>]*:?XAddrs>([^<]+)</[^:>]*:?XAddrs>", re.IGNORECASE)


def discover_ws_onvif(timeout_s: float = 2.0) -> List[Dict[str, str]]:
    """Send a WS-Discovery Probe and collect responding ONVIF camera endpoints."""
    results: List[Dict[str, str]] = []
    seen_ips = set()
    msg = _PROBE_TEMPLATE.format(msg_id=uuid.uuid4()).encode("utf-8")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.settimeout(timeout_s)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.sendto(msg, (_WS_MULTICAST_ADDR, _WS_MULTICAST_PORT))
        while True:
            try:
                data, addr = sock.recvfrom(8192)
            except socket.timeout:
                break
            ip = addr[0]
            if ip in seen_ips:
                continue
            seen_ips.add(ip)
            text = data.decode("utf-8", errors="ignore")
            m = _XADDRS_RE.search(text)
            xaddrs = m.group(1).strip() if m else ""
            results.append({"ip_address": ip, "xaddrs": xaddrs})
    except OSError:
        pass
    finally:
        sock.close()
    return results
