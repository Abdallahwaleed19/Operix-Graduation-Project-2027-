"""Tests for Phase 3.0B Edge Agent + AI Inference Engine integration."""
import io
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from AI.inference.model_config import ModelConfig
from EdgeAgent.cv.ai_worker import EdgeAIWorker
from EdgeAgent.streaming.stream_manager import StreamManager
from EdgeAgent.streaming.whip_publisher import WHIPCameraPublisher, build_ffmpeg_whip_command


def test_build_ffmpeg_whip_command_single_rtsp_dual_output():
    cmd_plain = build_ffmpeg_whip_command(
        rtsp_url="rtsp://192.168.1.8:554/stream1",
        whip_url="http://127.0.0.1:8889/factory_1/cam_1/whip",
        bearer_token="tok",
    )
    assert cmd_plain.count("-i") == 1
    assert "pipe:1" not in cmd_plain

    cmd_ai = build_ffmpeg_whip_command(
        rtsp_url="rtsp://192.168.1.8:554/stream1",
        whip_url="http://127.0.0.1:8889/factory_1/cam_1/whip",
        bearer_token="tok",
        enable_ai_frames=True,
        ai_fps=12.0,
        ai_width=640,
        ai_height=360,
    )
    assert cmd_ai.count("-i") == 1  # Strictly single RTSP connection
    assert "whip" in cmd_ai
    assert "pipe:1" in cmd_ai
    assert "bgr24" in cmd_ai
    assert "fps=12.0,scale=640:360" in cmd_ai


def test_whip_publisher_discards_incomplete_frames():
    pub = WHIPCameraPublisher(
        camera_id="cam-1",
        rtsp_url="rtsp://127.0.0.1:554/s1",
        whip_url="http://127.0.0.1:8889/f/c/whip",
        ai_width=4,
        ai_height=2,
    )
    expected = 4 * 2 * 3  # 24 bytes
    full_plus_truncated = io.BytesIO(b"A" * expected + b"B" * 10)
    f1 = pub._read_exact_frame(full_plus_truncated, expected)
    f2 = pub._read_exact_frame(full_plus_truncated, expected)
    assert f1 == b"A" * expected
    assert f2 is None  # Incomplete frame discarded cleanly


def test_edge_ai_worker_drop_oldest_isolation_and_reset():
    np = pytest.importorskip("numpy")
    events_seen = []
    worker = EdgeAIWorker(
        model_configs=[
            ModelConfig(
                model_id="ppe_mock",
                task="ppe",
                provider="mock",
                extra={"canned_predictions": [{"label": "Hardhat_Not_Worn", "confidence": 0.91, "bbox": [1, 2, 3, 4]}]},
            )
        ],
        max_queue_size=4,
        cooldown_seconds=0.0,
        on_events=lambda cam_id, evs: events_seen.append((cam_id, evs)),
    )
    worker.model_manager.register_and_load(worker._model_configs[0])

    for i in range(6):
        frame = np.full((360, 640, 3), i, dtype=np.uint8)
        worker.enqueue_frame("cam-1", frame)

    assert worker.queue_size("cam-1") == 4
    assert worker.frames_dropped == 2

    worker.enqueue_frame("cam-2", np.zeros((360, 640, 3), dtype=np.uint8))
    assert worker.queue_size("cam-2") == 1

    processed = worker.process_once()
    assert processed == 2
    assert {cam for cam, _ in events_seen} == {"cam-1", "cam-2"}
    for cam, evs in events_seen:
        assert all(ev["camera_id"] == cam for ev in evs)
        assert all(ev["frame_size"] == [640, 360] for ev in evs)

    worker.reset_camera("cam-1")
    assert worker.queue_size("cam-1") == 0
    worker.stop()


def test_stream_manager_forwards_ai_callbacks_and_resets_on_disable():
    resets = []
    created = []

    class FakePub:
        def __init__(self, **kwargs):
            created.append(kwargs)
            self.stopped = False

        def start(self):
            pass

        def stop(self):
            self.stopped = True

    mgr = StreamManager(
        publisher_factory=FakePub,
        probe_fn=lambda _url: None,
        on_frame=lambda cam, frm: None,
        on_stream_reset=resets.append,
        ai_fps=12.0,
        ai_width=640,
        ai_height=360,
    )
    mgr.sync_streams([{
        "camera_id": "cam-99",
        "rtsp_url": "rtsp://192.168.1.8:554/stream1",
        "whip_url": "http://127.0.0.1:8889/factory_1/cam_99/whip",
        "publish_token": "tok",
    }])
    assert created[0]["ai_fps"] == 12.0
    assert created[0]["on_stream_reset"] is not None

    mgr.sync_streams([])  # Disabled
    assert resets == ["cam-99"]
