"""Tests for MAC-based automatic camera IP rebinding across dynamic networks."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from EdgeAgent.discovery.mac_resolver import (
    extract_rtsp_host_port,
    parse_full_arp_table,
    replace_rtsp_host,
)
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult
from EdgeAgent.streaming.stream_manager import StreamManager


class MacAutoRebindTests(unittest.TestCase):
    def test_replace_rtsp_host_preserves_credentials_port_and_path(self):
        self.assertEqual(
            replace_rtsp_host("rtsp://192.168.1.9:554/stream2", "10.148.159.150"),
            "rtsp://10.148.159.150:554/stream2",
        )
        self.assertEqual(
            replace_rtsp_host("rtsp://admin:pass@192.168.1.9:554/h264?ch=1", "172.20.10.4"),
            "rtsp://admin:pass@172.20.10.4:554/h264?ch=1",
        )
        self.assertEqual(extract_rtsp_host_port("rtsp://10.148.159.150:554/stream2"), ("10.148.159.150", 554))

    def test_parse_full_arp_table_windows_and_linux(self):
        win_arp = """
Interface: 192.168.1.7 --- 0x19
  Internet Address      Physical Address      Type
  192.168.1.1           d4-6b-a6-76-35-79     dynamic
  192.168.1.9           44-87-63-26-4b-f7     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
"""
        table = parse_full_arp_table(win_arp)
        self.assertEqual(table, {"192.168.1.1": "D4:6B:A6:76:35:79", "192.168.1.9": "44:87:63:26:4B:F7"})

    def test_stream_manager_auto_rebinds_unreachable_camera_by_mac(self):
        started_urls = []
        reported_cameras = []

        class FakePub:
            def __init__(self, camera_id, rtsp_url, whip_url, bearer_token=None, probe=None):
                self.camera_id = camera_id
                self.rtsp_url = rtsp_url
                self.is_streaming = False
                self.last_exit_code = 1

            def start(self):
                started_urls.append(self.rtsp_url)
                self.is_streaming = True
                self.last_exit_code = None

            def stop(self):
                self.is_streaming = False

        class FakeBackend:
            def report_camera_statuses(self, items):
                reported_cameras.extend(items)

            def report_stream_statuses(self, items):
                pass

        mgr = StreamManager(
            backend_client=FakeBackend(),
            publisher_factory=FakePub,
            probe_fn=lambda url: StreamProbeResult(video_codec="h264"),
            port_check_fn=lambda ip, port, timeout: ip == "10.148.159.150",
            mac_finder_fn=lambda mac, port=554: "10.148.159.150" if mac == "44:87:63:26:4B:F7" else None,
            rebind_cooldown_s=0.0,
        )

        now = datetime.now(timezone.utc)
        mgr.sync_streams(
            [{
                "camera_id": "cam-operix",
                "rtsp_url": "rtsp://192.168.1.9:554/stream2",
                "whip_url": "https://mtx.example/f/c/whip",
                "publish_token": "tok",
                "expires_at": (now + timedelta(minutes=5)).isoformat(),
                "mac_address": "44-87-63-26-4b-f7",
            }],
            now=now,
        )

        self.assertEqual(started_urls, ["rtsp://10.148.159.150:554/stream2"])
        self.assertEqual(len(reported_cameras), 1)
        self.assertEqual(reported_cameras[0]["current_ip"], "10.148.159.150")
        self.assertEqual(reported_cameras[0]["mac_address"], "44:87:63:26:4B:F7")


if __name__ == "__main__":
    unittest.main()
