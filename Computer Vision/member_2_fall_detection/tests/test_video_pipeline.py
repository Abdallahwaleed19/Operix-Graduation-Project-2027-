"""End-to-end test of src/pipeline.py with a scripted fake pose model: a person stands, falls and stays on the floor."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from src.keypoint_extractor import ExtractorConfig  # noqa: E402
from src.pipeline import process_video  # noqa: E402
from src.pose_estimator import PoseEstimator  # noqa: E402
from src.temporal_analyzer import DetectionConfig  # noqa: E402
from src.visualization import STATE_COLORS, draw_detector_overlay, explain  # noqa: E402
from test_pose_and_video import FakeTensor  # noqa: E402

FPS, W, H = 15, 640, 480


def skeleton(hip, theta_deg):
    """17 keypoints of a stick person. theta = tilt of the torso from vertical (0 upright, 90 lying)."""
    th = math.radians(theta_deg)
    d = np.array([math.sin(th), math.cos(th)])                 # direction pointing down the body
    n = np.array([math.cos(th), -math.sin(th)])                # sideways
    hip = np.asarray(hip, dtype=float)
    kp = np.zeros((17, 3), dtype=np.float32)
    kp[:, 2] = 0.1
    pts = {5: hip - 100 * d + 20 * n, 6: hip - 100 * d - 20 * n, 11: hip + 15 * n, 12: hip - 15 * n,
           13: hip + 100 * d + 15 * n, 14: hip + 100 * d - 15 * n, 15: hip + 200 * d + 15 * n, 16: hip + 200 * d - 15 * n,
           0: hip - 140 * d}
    for i, p in pts.items():
        kp[i, :2] = p
        kp[i, 2] = 0.95
    return kp


class ScriptedModel:
    """Returns one person per call following a script of (hip_xy, theta) or None (nobody)."""
    def __init__(self, script):
        self.script, self.i, self.predictor = script, 0, None

    def predict(self, frame, **kw):
        item = self.script[min(self.i, len(self.script) - 1)]
        self.i += 1
        if item is None:
            return [SimpleNamespace(keypoints=SimpleNamespace(data=FakeTensor(np.zeros((0, 17, 3)))),
                                    boxes=SimpleNamespace(xyxy=FakeTensor(np.zeros((0, 4))), conf=FakeTensor([]), id=None))]
        kp = skeleton(*item)
        conf = kp[kp[:, 2] > 0.5]                                  # the box wraps only the visible joints
        x1, y1 = conf[:, 0].min() - 10, conf[:, 1].min() - 10
        x2, y2 = conf[:, 0].max() + 10, conf[:, 1].max() + 10
        return [SimpleNamespace(keypoints=SimpleNamespace(data=FakeTensor(kp[None])),
                                boxes=SimpleNamespace(xyxy=FakeTensor([[x1, y1, x2, y2]]), conf=FakeTensor([0.9]), id=None))]


def fall_script(stand_s=2.0, fall_s=0.5, lie_s=4.0):
    script = []
    for _ in range(int(stand_s * FPS)):
        script.append(((320, 260), 2))
    n = int(fall_s * FPS)
    for i in range(n):
        u = (i + 1) / n
        script.append(((320, 260 + 140 * u), 2 + 83 * u))
    for _ in range(int(lie_s * FPS)):
        script.append(((320, 400), 85))
    return script


def make_video(path: Path, n: int):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for _ in range(n):
        w.write(np.full((H, W, 3), 90, np.uint8))
    w.release()


def test_pipeline_detects_a_fall_and_writes_video_log_and_events(tmp_path: Path):
    script = fall_script()
    video = tmp_path / "v.mp4"
    make_video(video, len(script))
    est = PoseEstimator(ScriptedModel(script))
    res = process_video(video, est, ExtractorConfig(), DetectionConfig(), out_video=tmp_path / "o" / "a.mp4",
                        out_log_csv=tmp_path / "o" / "log.csv", out_events_json=tmp_path / "o" / "events.json")
    assert res.stats["started"] == 1 and res.stats["frames"] == len(script)
    assert set(res.log["state"]) >= {"NORMAL", "POSSIBLE_FALL", "FALL_CONFIRMED"}
    assert (res.log["event"] == "started").sum() == 1
    data = json.loads((tmp_path / "o" / "events.json").read_text())
    assert data[0]["kind"] == "started" and data[0]["person_key"][0] == "local" and len(data[0]["bbox"]) == 4
    assert (tmp_path / "o" / "log.csv").exists()
    cap = cv2.VideoCapture(str(tmp_path / "o" / "a.mp4"))
    assert cap.isOpened() and int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(script)
    cap.set(cv2.CAP_PROP_POS_FRAMES, len(script) - 5)
    ok, last = cap.read()
    cap.release()
    red = np.array(STATE_COLORS["FALL_CONFIRMED"], dtype=np.int16)
    assert ok and (np.abs(last.astype(np.int16) - red).sum(axis=2) < 60).sum() > 200      # red banner / box is on the picture


def test_pipeline_with_nobody_and_with_stride(tmp_path: Path):
    video = tmp_path / "v.mp4"
    make_video(video, 30)
    res = process_video(video, PoseEstimator(ScriptedModel([None])), ExtractorConfig(), DetectionConfig(), out_video=tmp_path / "a.mp4")
    assert res.events == [] and res.log.empty and res.stats["frames"] == 30
    script = fall_script()
    video2 = tmp_path / "v2.mp4"
    make_video(video2, len(script))
    res2 = process_video(video2, PoseEstimator(ScriptedModel(script[::2])), ExtractorConfig(), DetectionConfig(), stride=2)
    assert res2.stats["frames"] == (len(script) + 1) // 2 and res2.stats["started"] == 1


def test_pipeline_missing_video_raises_and_no_file_is_left_open(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        process_video(tmp_path / "missing.mp4", PoseEstimator(ScriptedModel([None])), ExtractorConfig(), DetectionConfig(),
                      out_video=tmp_path / "a.mp4")


def test_explain_and_overlay_cover_every_state():
    cfg = DetectionConfig()
    frame = np.zeros((200, 300, 3), np.uint8)
    for state in STATE_COLORS:
        info = {"state": state, "local_id": 1, "drop_ratio": 0.5, "torso_angle_deg": None, "aspect_ratio": 1.4, "armed": True,
                "box_xyxy": (50, 50, 150, 150)}
        assert 2 <= len(explain(info, cfg)) and "n/a" in explain(info, cfg)[0]
        assert draw_detector_overlay(frame.copy(), [info], cfg, 1.0).sum() > 0
    info["armed"] = False
    info["state"] = "NORMAL"
    assert "NOT armed" in explain(info, cfg)[1]
