"""Stage 3 EdgeAgent streaming, queue prioritization, TLS/JSON guards, and config path tests."""
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sys
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from EdgeAgent.app.config import EdgeAgentConfig
from EdgeAgent.communication.backend_client import BackendClient
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult
from EdgeAgent.streaming.stream_manager import StreamManager
from EdgeAgent.streaming.whip_publisher import WHIPCameraPublisher


def test_config_resolves_weights_relative_to_repo_root(monkeypatch):
    monkeypatch.delenv("EDGE_AI_PPE_WEIGHTS", raising=False)
    monkeypatch.delenv("EDGE_AI_FALL_WEIGHTS", raising=False)
    cfg = EdgeAgentConfig.from_env()
    repo_root = Path(__file__).resolve().parents[2]
    assert Path(cfg.ai_ppe_weights) == (repo_root / "Computer Vision/operix-ppe-detection/models/best_repacked.pt").resolve()
    assert Path(cfg.ai_fall_weights) == (repo_root / "Computer Vision/member_2_fall_detection/yolo26n-pose.pt").resolve()


def test_stream_manager_token_refresh_does_not_restart_ffmpeg():
    starts = []
    stops = []
    tokens_updated = []

    class FakePub:
        def __init__(self, camera_id, rtsp_url, whip_url, bearer_token=None, probe=None):
            self.camera_id = camera_id
            self.bearer_token = bearer_token
            self.is_streaming = True
            self.last_exit_code = None

        def start(self):
            starts.append(self.bearer_token)

        def stop(self):
            stops.append(self.bearer_token)

        def update_publish_token(self, tok):
            self.bearer_token = tok
            tokens_updated.append(tok)

    mgr = StreamManager(
        publisher_factory=FakePub,
        probe_fn=lambda url: StreamProbeResult(video_codec="h264"),
        token_refresh_margin_s=45.0,
    )
    now = datetime.now(timezone.utc)
    mgr.sync_streams(
        [{
            "camera_id": "cam-1",
            "rtsp_url": "rtsp://127.0.0.1:8554/s1",
            "whip_url": "http://127.0.0.1:8889/f/c/whip",
            "publish_token": "tok-1",
            "expires_at": (now + timedelta(seconds=10)).isoformat(),
        }],
        now=now,
    )
    assert starts == ["tok-1"]
    assert stops == []

    # Next sync near expiration refreshes token in place without killing FFmpeg
    mgr.sync_streams(
        [{
            "camera_id": "cam-1",
            "rtsp_url": "rtsp://127.0.0.1:8554/s1",
            "whip_url": "http://127.0.0.1:8889/f/c/whip",
            "publish_token": "tok-2",
            "expires_at": (now + timedelta(seconds=180)).isoformat(),
        }],
        now=now,
    )
    assert starts == ["tok-1"]
    assert stops == []
    assert tokens_updated == ["tok-2"]


def test_whip_publisher_updates_token_and_stops_cleanly():
    pub = WHIPCameraPublisher(
        camera_id="cam-99",
        rtsp_url="rtsp://admin:secret@192.168.1.9:554/s1",
        whip_url="http://127.0.0.1:8889/f1/cam_99/whip",
        bearer_token="initial-tok",
    )
    pub.update_publish_token("refreshed-tok")
    assert pub.bearer_token == "refreshed-tok"
    pub.stop(timeout_s=0.1)


def test_heartbeat_dedup_and_events_priority_and_5xx_break(tmp_path):
    db_path = tmp_path / "prio_q.db"
    client = BackendClient("https://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=db_path, verify_tls=False)
    assert client.verify_tls is False
    assert client._ssl_context is not None

    # Simulate backend offline while sending multiple heartbeats + 1 AI event
    client._post_json = lambda path, payload: (_ for _ in ()).throw(urllib.error.URLError("offline"))
    client.send_heartbeat("online", "1.0.0", "h1", ["10.0.0.0/24"])
    client.send_heartbeat("online", "1.0.0", "h1", ["10.0.0.0/24"], active_cameras=2)
    client.submit_cv_event({"event_id": "ev-prio-1", "event_type": "potential_fall"})

    # Heartbeats collapsed to latest 1 + 1 event = 2 total queued (not 3)
    assert client.queued_count == 2

    # When backend recovers, AI event MUST flush before telemetry/heartbeat
    order = []
    client._post_json = lambda path, payload: order.append(path) or {"status": "success"}
    flushed = client.flush_queue(force=True)
    assert flushed == 2
    assert order == ["/api/v1/edge/agent/events", "/api/v1/edge/agent/heartbeat"]

    # 5xx error during flush stops remaining batch immediately
    client._post_json = lambda path, payload: (_ for _ in ()).throw(urllib.error.URLError("down"))
    client.submit_cv_event({"event_id": "ev-500-1"})
    client.submit_cv_event({"event_id": "ev-500-2"})

    attempts = []

    def fail_503(path, payload):
        attempts.append(payload["event_id"])
        raise urllib.error.HTTPError(url=path, code=503, msg="Service Unavailable", hdrs=None, fp=io.BytesIO(b""))

    client._post_json = fail_503
    client.flush_queue(force=True)
    assert attempts == ["ev-500-1"]  # broke on first 5xx instead of spamming ev-500-2
    client.close()


def test_backend_client_handles_malformed_json_gracefully(tmp_path, monkeypatch):
    client = BackendClient("http://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=tmp_path / "j.db")

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"not-valid-json{{"

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=10.0: _FakeResp())
    assert client._get_json("/api/v1/edge/agent/streams/desired") is None
    res = client.submit_cv_event({"event_id": "ev-bad-json"})
    assert res is None
    assert client.queued_count == 1
    client.close()


def test_config_ignores_stored_credentials_for_different_backend_url(monkeypatch):
    monkeypatch.setenv("OPERIX_BACKEND_URL", "https://new-backend.example.com")
    monkeypatch.delenv("EDGE_AGENT_ID", raising=False)
    monkeypatch.delenv("EDGE_AGENT_KEY", raising=False)
    monkeypatch.setattr(
        "EdgeAgent.app.config.load_credentials",
        lambda: {
            "agent_id": "68141c33-0000-0000-0000-000000000001",
            "agent_key": "stale-key",
            "backend_url": "https://operix-backend.fly.dev",
        },
    )
    cfg = EdgeAgentConfig.from_env()
    assert cfg.backend_url == "https://new-backend.example.com"
    assert cfg.agent_id == ""
    assert cfg.agent_key == ""


def test_backend_client_handles_http_401_without_wiping_streams(tmp_path, monkeypatch):
    client = BackendClient("https://127.0.0.1:8000", "agent-stale", "bad-key", queue_db_path=tmp_path / "u401.db")

    def fail_401(req, timeout=10.0, context=None):
        raise urllib.error.HTTPError(
            url=req.full_url, code=401, msg="Unauthorized", hdrs=None, fp=io.BytesIO(b'{"error":"INVALID_EDGE_AGENT"}')
        )

    monkeypatch.setattr("urllib.request.urlopen", fail_401)
    assert client.get_desired_streams() is None
    assert client.last_auth_error is not None and "HTTP 401" in client.last_auth_error
    assert client.send_heartbeat("online", "1.0.0", "h1", []) is None
    assert "heartbeat" in (client.last_auth_error or "") and "HTTP 401" in client.last_auth_error
    client.close()
