"""Tests for OptiWork EdgeAgent modules (ARP MAC parsing, offline queue, reconnect backoff, masking)."""
from pathlib import Path
import sys
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from EdgeAgent.app.credentials_store import load_credentials, save_credentials
from EdgeAgent.cameras.device_info import sanitize_camera_report
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult, redact_url
from EdgeAgent.streaming.stream_manager import StreamManager
from EdgeAgent.streaming.whip_publisher import build_ffmpeg_whip_command
from EdgeAgent.communication.backend_client import BackendClient
from EdgeAgent.discovery.mac_resolver import normalize_mac, parse_arp_output
from EdgeAgent.monitoring.reconnect_manager import ReconnectManager


def test_parse_arp_output_and_normalize():
    sample = """
Interface: 192.168.1.5 --- 0x6
  Internet Address      Physical Address      Type
  192.168.1.1           aa-bb-cc-dd-ee-ff     dynamic
  192.168.1.50          11-22-33-44-55-66     dynamic
"""
    assert normalize_mac("aa-bb-cc-dd-ee-ff") == "AA:BB:CC:DD:EE:FF"
    assert parse_arp_output(sample, "192.168.1.50") == "11:22:33:44:55:66"
    assert parse_arp_output(sample, "192.168.1.99") is None


def test_backend_client_offline_queue_and_flush():
    client = BackendClient("http://127.0.0.1:8001", "agent-1", "secret-1", max_offline_queue=5)
    calls = []
    fail_mode = {"fail": True}

    def fake_post(path, payload):
        if fail_mode["fail"]:
            raise urllib.error.URLError("offline")
        calls.append((path, payload))
        return {"status": "success"}

    client._post_json = fake_post

    res1 = client.send_heartbeat("online", "1.0.0", "host-1", ["192.168.1.0/24"])
    assert res1 is None
    assert client.queued_count == 1

    fail_mode["fail"] = False
    res2 = client.report_camera_statuses([{"camera_id": "cam-1", "status": "available"}])
    assert res2 == {"status": "success"}
    assert client.queued_count == 0
    assert len(calls) == 2


def test_backend_client_does_not_queue_auth_errors():
    client = BackendClient("https://cloud.operix.example", "agent-1", "bad-key", max_offline_queue=5)

    def fake_auth_fail(path, payload):
        raise urllib.error.HTTPError(
            url=f"https://cloud.operix.example{path}",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=None,
        )

    client._post_json = fake_auth_fail
    res = client.send_heartbeat("online", "1.0.0", "host-1", ["192.168.1.0/24"])
    assert res is None
    assert client.queued_count == 0


def test_reconnect_manager_backoff():
    mgr = ReconnectManager(base_delay_s=2.0, max_delay_s=10.0)
    assert mgr.record_failure("c1") == 2.0
    assert mgr.record_failure("c1") == 4.0
    assert mgr.record_failure("c1") == 8.0
    assert mgr.record_failure("c1") == 10.0
    mgr.record_success("c1")
    assert mgr.failure_count("c1") == 0


def test_sanitize_camera_report_masks_credentials():
    sanitized = sanitize_camera_report(
        {
            "ip_address": "192.168.1.88",
            "mac_address": "AA:BB:CC:DD:EE:FF",
            "mac_confidence": "confirmed",
            "rtsp_urls": ["rtsp://admin:pass123@192.168.1.88:554/stream1"],
        }
    )
    assert "pass123" not in sanitized["rtsp_urls"][0]
    assert "***:***@" in sanitized["rtsp_urls"][0]


def test_credentials_store_roundtrip(tmp_path):
    creds_file = tmp_path / ".agent_credentials.json"
    assert load_credentials(creds_file) is None
    save_credentials("id-123", "opx_edge_abc", "https://operix-backend.fly.dev", creds_file)
    loaded = load_credentials(creds_file)
    assert loaded == {
        "agent_id": "id-123",
        "agent_key": "opx_edge_abc",
        "backend_url": "https://operix-backend.fly.dev",
    }


def test_whip_command_h264_passthrough_and_transcode_and_redaction():
    assert redact_url("rtsp://admin:secret@192.168.1.8:554/stream1") == "rtsp://***:***@192.168.1.8:554/stream1"

    h264_probe = StreamProbeResult(video_codec="h264", width=1920, height=1080, fps="25/1")
    cmd_copy = build_ffmpeg_whip_command(
        rtsp_url="rtsp://192.168.1.8:554/stream1",
        whip_url="http://127.0.0.1:8889/factory_1/cam_1/whip",
        bearer_token="tok-123",
        probe=h264_probe,
    )
    assert "-c:v" in cmd_copy and cmd_copy[cmd_copy.index("-c:v") + 1] == "copy"
    assert "whip" in cmd_copy

    hevc_probe = StreamProbeResult(video_codec="hevc", width=1920, height=1080, fps="25/1")
    cmd_transcode = build_ffmpeg_whip_command(
        rtsp_url="rtsp://192.168.1.8:554/stream1",
        whip_url="http://127.0.0.1:8889/factory_1/cam_1/whip",
        probe=hevc_probe,
    )
    assert cmd_transcode[cmd_transcode.index("-c:v") + 1] == "libx264"


def test_stream_manager_auto_start_refresh_and_stop():
    from datetime import datetime, timedelta, timezone

    events = []

    class FakePublisher:
        def __init__(self, camera_id, rtsp_url, whip_url, bearer_token=None, probe=None):
            self.camera_id = camera_id
            self.rtsp_url = rtsp_url
            self.whip_url = whip_url
            self.started = 0
            self.stopped = 0

        def start(self):
            self.started += 1
            events.append(("start", self.camera_id, self.rtsp_url))

        def stop(self):
            self.stopped += 1
            events.append(("stop", self.camera_id, self.rtsp_url))

    class FakeClient:
        def __init__(self):
            self.reported = []

        def report_stream_statuses(self, items):
            self.reported.extend(items)

    client = FakeClient()
    mgr = StreamManager(
        backend_client=client,
        publisher_factory=FakePublisher,
        probe_fn=lambda url: StreamProbeResult(video_codec="h264"),
        token_refresh_margin_s=30.0,
    )
    now = datetime.now(timezone.utc)
    far_exp = (now + timedelta(minutes=5)).isoformat()
    near_exp = (now + timedelta(seconds=10)).isoformat()

    # 1. Start newly desired camera
    mgr.sync_streams(
        [
            {
                "camera_id": "cam-1",
                "rtsp_url": "rtsp://192.168.1.8:554/s1",
                "whip_url": "http://127.0.0.1:8889/f1/cam_1/whip",
                "publish_token": "t1",
                "expires_at": far_exp,
            }
        ],
        now=now,
    )
    assert mgr.active_camera_ids == ["cam-1"]
    assert len(events) == 1

    # 2. Repeated sync with same config & valid token does NOT duplicate publisher
    mgr.sync_streams(
        [
            {
                "camera_id": "cam-1",
                "rtsp_url": "rtsp://192.168.1.8:554/s1",
                "whip_url": "http://127.0.0.1:8889/f1/cam_1/whip",
                "publish_token": "t1",
                "expires_at": far_exp,
            }
        ],
        now=now,
    )
    assert len(events) == 1

    # 3. Config change restarts only affected camera
    mgr.sync_streams(
        [
            {
                "camera_id": "cam-1",
                "rtsp_url": "rtsp://192.168.1.8:554/s2",
                "whip_url": "http://127.0.0.1:8889/f1/cam_1/whip",
                "publish_token": "t2",
                "expires_at": near_exp,
            }
        ],
        now=now,
    )
    assert ("stop", "cam-1", "rtsp://192.168.1.8:554/s1") in events
    assert ("start", "cam-1", "rtsp://192.168.1.8:554/s2") in events

    # 4. Disabling camera stops publisher cleanly
    mgr.sync_streams([], now=now)
    assert mgr.active_camera_ids == []
    assert events[-1] == ("stop", "cam-1", "rtsp://192.168.1.8:554/s2")


def test_credential_redacting_filter_masks_args_and_tokens():
    import logging
    from EdgeAgent.app.logging.logger import CredentialRedactingFilter

    flt = CredentialRedactingFilter()
    rec = logging.LogRecord(
        name="optiwork.edge_agent",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Connecting %s key=%s auth=%s",
        args=(
            "rtsp://admin:SuperSecretPass@192.168.1.50:554/stream1",
            "opx_edge_1234567890abcdef",
            "Bearer synthetic_token_header.payload_part.sig_part",
        ),
        exc_info=None,
    )
    assert flt.filter(rec) is True
    rendered = rec.getMessage()
    assert "SuperSecretPass" not in rendered
    assert "1234567890abcdef" not in rendered
    assert "synthetic_token_header" not in rendered
    assert "rtsp://***:***@192.168.1.50:554/stream1" in rendered
    assert "opx_edge_[REDACTED]" in rendered
    assert "Bearer [REDACTED]" in rendered
