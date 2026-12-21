"""Isolated MediaMTX + FFmpeg + WHIP/WHEP + EdgeAIWorker pipeline tests (Phase 4.3A)."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from AI.inference.model_config import ModelConfig
from EdgeAgent.cv.ai_worker import EdgeAIWorker
from EdgeAgent.streaming.whip_publisher import WHIPCameraPublisher

MEDIAMTX_BIN = Path(__file__).resolve().parents[2] / "infra" / "mediamtx" / "bin" / "mediamtx.exe"
FFMPEG_BIN = shutil.which("ffmpeg")


@pytest.mark.skipif(
    not MEDIAMTX_BIN.exists() or not FFMPEG_BIN,
    reason="Local MediaMTX binary or FFmpeg not available for live streaming pipeline test.",
)
def test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")

    cfg = tmp_path / "mtx_43a.yml"
    cfg.write_text(
        """logLevel: warn
api: yes
apiAddress: 127.0.0.1:19998
rtsp: yes
rtspAddress: 127.0.0.1:18555
rtmp: no
hls: no
srt: no
webrtc: yes
webrtcAddress: 127.0.0.1:18890
webrtcAllowOrigin: '*'
webrtcLocalUDPAddress: :18190
webrtcIPsFromInterfaces: yes
paths:
  all_others:
""",
        encoding="utf-8",
    )

    mtx = subprocess.Popen([str(MEDIAMTX_BIN), str(cfg)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rtsp_src_1 = None
    rtsp_src_2 = None
    pub1 = None
    pub2 = None
    worker = None

    def _get_path(name: str):
        with urllib.request.urlopen(f"http://127.0.0.1:19998/v3/paths/get/{name}", timeout=2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        time.sleep(1.5)
        rtsp_cmd_1 = [
            FFMPEG_BIN, "-hide_banner", "-loglevel", "error", "-re",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15",
            "-c:v", "libx264", "-profile:v", "baseline", "-bf", "0", "-g", "15",
            "-preset", "ultrafast", "-tune", "zerolatency", "-pix_fmt", "yuv420p",
            "-f", "rtsp", "-rtsp_transport", "tcp", "rtsp://127.0.0.1:18555/src_cam1",
        ]
        rtsp_cmd_2 = [
            FFMPEG_BIN, "-hide_banner", "-loglevel", "error", "-re",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15",
            "-c:v", "libx264", "-profile:v", "baseline", "-bf", "0", "-g", "15",
            "-preset", "ultrafast", "-tune", "zerolatency", "-pix_fmt", "yuv420p",
            "-f", "rtsp", "-rtsp_transport", "tcp", "rtsp://127.0.0.1:18555/src_cam2",
        ]
        rtsp_src_1 = subprocess.Popen(rtsp_cmd_1, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rtsp_src_2 = subprocess.Popen(rtsp_cmd_2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2.0)

        events_by_cam = {"cam-1": [], "cam-2": []}
        resets = []
        ev_lock = threading.Lock()

        def _on_events(cam_id: str, evs: list) -> None:
            with ev_lock:
                events_by_cam[cam_id].extend(evs)

        worker = EdgeAIWorker(
            model_configs=[
                ModelConfig(
                    model_id="ppe_mock",
                    task="ppe",
                    provider="mock",
                    extra={"canned_predictions": [{"label": "Hardhat_Not_Worn", "confidence": 0.92, "bbox": [20, 20, 120, 140]}]},
                )
            ],
            cooldown_seconds=0.0,
            on_events=_on_events,
        )
        worker.model_manager.register_and_load(worker._model_configs[0])
        worker.start()

        def _on_reset(cam_id: str) -> None:
            resets.append(cam_id)
            worker.reset_camera(cam_id)

        pub1 = WHIPCameraPublisher(
            camera_id="cam-1",
            rtsp_url="rtsp://127.0.0.1:18555/src_cam1",
            whip_url="http://127.0.0.1:18890/out_cam1/whip",
            on_frame=worker.enqueue_frame,
            on_stream_reset=_on_reset,
            ai_fps=5.0,
            ai_width=640,
            ai_height=360,
        )
        pub2 = WHIPCameraPublisher(
            camera_id="cam-2",
            rtsp_url="rtsp://127.0.0.1:18555/src_cam2",
            whip_url="http://127.0.0.1:18890/out_cam2/whip",
            on_frame=worker.enqueue_frame,
            on_stream_reset=_on_reset,
            ai_fps=5.0,
            ai_width=640,
            ai_height=360,
        )
        pub1.start()
        pub2.start()

        # 1. Wait for MediaMTX readiness + single RTSP reader per camera
        ready_both = False
        for _ in range(30):
            try:
                out1 = _get_path("out_cam1")
                out2 = _get_path("out_cam2")
                src1 = _get_path("src_cam1")
                src2 = _get_path("src_cam2")
                if (
                    out1.get("ready")
                    and out2.get("ready")
                    and len(src1.get("readers", [])) == 1
                    and len(src2.get("readers", [])) == 1
                ):
                    ready_both = True
                    break
            except Exception:
                pass
            time.sleep(0.5)

        assert ready_both is True
        assert pub1.is_streaming is True
        assert pub2.is_streaming is True
        assert pub1.frames_emitted > 0
        assert pub2.frames_emitted > 0

        # 2. Wait for AI worker to process frames & emit isolated per-camera events
        deadline = time.time() + 5.0
        while time.time() < deadline:
            with ev_lock:
                if len(events_by_cam["cam-1"]) >= 1 and len(events_by_cam["cam-2"]) >= 1:
                    break
            time.sleep(0.2)

        with ev_lock:
            assert len(events_by_cam["cam-1"]) >= 1
            assert len(events_by_cam["cam-2"]) >= 1
            assert all(ev["camera_id"] == "cam-1" for ev in events_by_cam["cam-1"])
            assert all(ev["camera_id"] == "cam-2" for ev in events_by_cam["cam-2"])

        # 3. Interrupt cam-1 RTSP source; cam-2 must stay uninterrupted
        cam2_frames_before = pub2.frames_emitted
        rtsp_src_1.terminate()
        rtsp_src_1.wait(timeout=5.0)

        # Wait for stream reset callback on cam-1
        reset_deadline = time.time() + 10.0
        while time.time() < reset_deadline and "cam-1" not in resets:
            time.sleep(0.2)
        assert "cam-1" in resets
        assert "cam-2" not in resets
        assert pub2.frames_emitted >= cam2_frames_before
        frames_after_reset = pub1.frames_emitted

        # 4. Restore cam-1 RTSP source and verify both streaming & AI recover
        t_restore = time.perf_counter()
        rtsp_src_1 = subprocess.Popen(rtsp_cmd_1, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        reconnected = False
        for _ in range(30):
            try:
                out1 = _get_path("out_cam1")
                if out1.get("ready") and pub1.frames_emitted > frames_after_reset:
                    reconnected = True
                    break
            except Exception:
                pass
            time.sleep(0.5)
        reconnect_s = time.perf_counter() - t_restore
        assert reconnected is True
        assert pub1.is_streaming is True
        print(
            f"\n[4.3A METRIC] cam1_frames={pub1.frames_emitted}, cam2_frames={pub2.frames_emitted}, "
            f"cam1_events={len(events_by_cam['cam-1'])}, cam2_events={len(events_by_cam['cam-2'])}, "
            f"reconnect_s={reconnect_s:.2f}"
        )
    finally:
        if pub1:
            pub1.stop()
            assert pub1._proc is None or pub1._proc.poll() is not None
            assert pub1._thread is None or not pub1._thread.is_alive()
        if pub2:
            pub2.stop()
            assert pub2._proc is None or pub2._proc.poll() is not None
            assert pub2._thread is None or not pub2._thread.is_alive()
        if worker:
            worker.stop()
        if rtsp_src_1 and rtsp_src_1.poll() is None:
            rtsp_src_1.terminate()
            rtsp_src_1.wait(timeout=3.0)
        if rtsp_src_2 and rtsp_src_2.poll() is None:
            rtsp_src_2.terminate()
            rtsp_src_2.wait(timeout=3.0)
        if mtx and mtx.poll() is None:
            mtx.terminate()
            mtx.wait(timeout=3.0)
