"""Tests for OptiWork EdgeAgent modules (ARP MAC parsing, offline queue, reconnect backoff, masking)."""
from pathlib import Path
import sys
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from EdgeAgent.app.credentials_store import load_credentials, save_credentials
from EdgeAgent.cameras.device_info import sanitize_camera_report
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult, redact_url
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
