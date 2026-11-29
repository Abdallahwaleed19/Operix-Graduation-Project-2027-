"""Tests for src/fall_detection_module.py with a scripted fake pose model (no GPU, no download)."""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from src._shared import validate_frame_result  # noqa: E402
from src.fall_detection_module import FallDetectionModule, format_timestamp, resolve_timestamp  # noqa: E402
from test_pose_and_video import FakeTensor  # noqa: E402
from test_video_pipeline import FPS, H, W, ScriptedModel, fall_script, make_video, skeleton  # noqa: E402

T0 = dt.datetime(2026, 11, 19, 10, 30, 0, tzinfo=dt.timezone.utc)
FRAME = np.full((H, W, 3), 90, np.uint8)


def new_module(script, **extra):
    return FallDetectionModule({"model": ScriptedModel(script), **extra})


def run_script(mod, n, start_index=0, camera_id=None, context=None):
    out = []
    for i in range(n):
        out.append(mod.process_frame(FRAME, T0 + dt.timedelta(seconds=(start_index + i) / FPS), camera_id=camera_id, context=context))
    return out


def recover_script():
    script = fall_script(2.0, 0.5, 3.0)
    for i in range(int(0.8 * FPS)):                                   # stand up again
        u = (i + 1) / int(0.8 * FPS)
        script.append(((320, 400 - 140 * u), 85 - 83 * u))
    script += [((320, 260), 2)] * int(4 * FPS)
    return script


def test_every_frame_follows_the_contract_and_one_fall_gives_one_started_event():
    script = fall_script()
    mod = new_module(script)
    results = run_script(mod, len(script))
    assert all(validate_frame_result(r) == [] for r in results)
    events = [e for r in results for e in r.events]
    assert [e.event_state for e in events] == ["started"]
    e = events[0]
    assert e.module == "fall_detection" and e.event_type == "potential_fall" and e.camera_id == "camera_01"
    assert e.track_id is None and isinstance(e.attributes["local_track_id"], int) and e.attributes["person_track_id"] is None
    assert e.attributes["rule_version"].startswith("frozen_v1:") and e.timestamp.endswith("Z") and 0 <= e.confidence <= 1
    assert e.frame_index == next(i for i, r in enumerate(results) if r.events)
    assert json.loads(results[e.frame_index].to_json())["events"][0]["event_state"] == "started"
    det = results[0].detections[0]
    assert det.label == "person_pose" and det.track_id is None and det.attributes["fall_state"] == "NORMAL" and det.attributes["state"] == "upright"
    assert results[0].frame_size == [W, H] and results[-1].detections[0].attributes["state"] == "lying"


def test_recovery_ends_the_event_with_the_same_id():
    script = recover_script()
    results = run_script(new_module(script), len(script))
    events = [e for r in results for e in r.events]
    assert [e.event_state for e in events] == ["started", "ended"] and events[0].event_id == events[1].event_id
    assert events[1].attributes["reason"] == "recovered" and events[1].attributes["duration_s"] > 1.0
    assert all(validate_frame_result(r) == [] for r in results)


def test_nobody_in_the_picture_and_invalid_input_never_crash():
    mod = new_module([None])
    r = mod.process_frame(FRAME, T0)
    assert r.detections == [] and r.events == [] and validate_frame_result(r) == []
    for bad in (None, np.zeros((10, 10), np.uint8), np.zeros((10, 10, 3), np.float32), np.zeros((0, 10, 3), np.uint8), "frame"):
        r = mod.process_frame(bad, T0)
        assert r.detections == [] and r.events == [] and r.frame_size == [0, 0] and validate_frame_result(r) == []


def test_timestamp_formats_and_fallbacks():
    assert format_timestamp(T0 + dt.timedelta(milliseconds=450)) == "2026-11-19T10:30:00.450Z"
    assert resolve_timestamp("2026-11-19T10:30:00.450Z") == T0 + dt.timedelta(milliseconds=450)
    assert resolve_timestamp("2026-11-19T12:30:00+02:00") == T0
    assert resolve_timestamp(dt.datetime(2026, 11, 19, 10, 30, 0)) == T0                    # naive = UTC
    assert resolve_timestamp(T0.timestamp()) == T0
    for bad in ("not a time", float("nan"), True, [1]):
        assert (dt.datetime.now(dt.timezone.utc) - resolve_timestamp(bad)).total_seconds() < 5
    r = new_module([((320, 260), 2)]).process_frame(FRAME, None)
    assert validate_frame_result(r) == []


def test_frame_index_counts_itself_or_takes_the_caller_value():
    mod = new_module([((320, 260), 2)])
    assert [mod.process_frame(FRAME, T0).frame_index for _ in range(3)] == [0, 1, 2]
    assert mod.process_frame(FRAME, T0, frame_index=100).frame_index == 100
    assert mod.process_frame(FRAME, T0).frame_index == 101
    assert mod.process_frame(FRAME, T0, frame_index=-5).frame_index == 102                # invalid value is ignored


def test_reset_forgets_everything_and_allows_a_new_event():
    script = fall_script()
    mod = new_module(script)
    first = [e for r in run_script(mod, len(script)) for e in r.events]
    assert len(first) == 1
    mod.reset()
    mod._estimator.model.i = 0
    second = [e for r in run_script(mod, len(script)) for e in r.events]
    assert len(second) == 1 and second[0].event_id != first[0].event_id and second[0].frame_index == first[0].frame_index


def test_camera_id_from_config_or_call():
    script = fall_script()
    assert run_script(new_module(script, camera_id="cam_7"), 3)[0].camera_id == "cam_7"
    assert run_script(new_module(script, camera_id="cam_7"), 3, camera_id="cam_9")[0].camera_id == "cam_9"
    results = run_script(new_module(script, camera_id="cam_7"), len(script))
    assert all(e.camera_id == "cam_7" for r in results for e in r.events)


class TwoPeopleModel:
    """One person stands still on the left; the other (right) falls."""
    def __init__(self, script):
        self.script, self.i, self.predictor = script, 0, None

    def predict(self, frame, **kw):
        item = self.script[min(self.i, len(self.script) - 1)]
        self.i += 1
        kps, boxes = [], []
        for hip, theta, dx in ((((100, 260), 2, 0)), (item[0], item[1], 300)):
            kp = skeleton((hip[0] + dx if dx == 300 else hip[0], hip[1]), theta)
            conf = kp[kp[:, 2] > 0.5]
            kps.append(kp)
            boxes.append([conf[:, 0].min() - 10, conf[:, 1].min() - 10, conf[:, 0].max() + 10, conf[:, 1].max() + 10])
        return [SimpleNamespace(keypoints=SimpleNamespace(data=FakeTensor(np.stack(kps))),
                                boxes=SimpleNamespace(xyxy=FakeTensor(boxes), conf=FakeTensor([0.9, 0.9]), id=None))]


def test_two_people_only_the_one_who_falls_raises_an_event():
    script = fall_script()
    mod = FallDetectionModule({"model": TwoPeopleModel(script)})
    results = run_script(mod, len(script))
    events = [e for r in results for e in r.events]
    assert len(events) == 1 and events[0].bbox[0] > 300                         # the person on the right
    assert max(len(r.detections) for r in results) == 2 and all(validate_frame_result(r) == [] for r in results)
    ids = {d.attributes["local_track_id"] for r in results for d in r.detections}
    assert len(ids) == 2


def test_context_from_member_1_supplies_track_ids():
    script = fall_script()
    mod = new_module(script)
    probe = ScriptedModel(script)
    boxes = []
    for i in range(len(script)):
        res = probe.predict(None)[0]
        boxes.append([float(v) for v in res.boxes.xyxy.a[0]])
    results = []
    for i, b in enumerate(boxes):
        ctx = {"persons": [{"bbox": b, "track_id": 7}]}
        results.append(mod.process_frame(FRAME, T0 + dt.timedelta(seconds=i / FPS), context=ctx))
    events = [e for r in results for e in r.events]
    assert len(events) == 1 and events[0].track_id == 7 and events[0].attributes["person_track_id"] == 7
    assert results[0].detections[0].track_id == 7
    mod2 = new_module(script)                                                   # malformed / non matching context is ignored
    r = mod2.process_frame(FRAME, T0, context={"persons": [{"bbox": "x"}, {"bbox": [0, 0, 5, 5], "track_id": 3}, 17]})
    assert r.detections[0].track_id is None and validate_frame_result(r) == []
    assert mod2.process_frame(FRAME, T0, context="nonsense").frame_index == 1


def test_configuration_errors_are_clear_and_inline_settings_work(tmp_path: Path):
    with pytest.raises(ValueError):
        FallDetectionModule({"model": ScriptedModel([None]), "bogus": 1})
    with pytest.raises(ValueError):
        FallDetectionModule({})                                                  # neither model nor weights_path
    with pytest.raises(FileNotFoundError):
        FallDetectionModule({"weights_path": str(tmp_path / "missing.pt")})
    with pytest.raises(FileNotFoundError):
        FallDetectionModule({"model": ScriptedModel([None]), "frozen_config_path": str(tmp_path / "none.yaml")})
    with pytest.raises(ValueError):
        FallDetectionModule({"model": ScriptedModel([None]), "context_iou_thr": 0})
    with pytest.raises(ValueError):
        FallDetectionModule({"model": ScriptedModel([None]), "detection": {"min_drop_ratio": -1}})
    mod = FallDetectionModule({"model": ScriptedModel([None]), "detection": {"min_drop_ratio": 0.25}, "association": {"dedupe_iou": 0.4}})
    assert mod.det_cfg.min_drop_ratio == 0.25 and mod.assoc_cfg.dedupe_iou == 0.4 and mod.info()["rule_version"] == "inline"
    assert new_module([None]).info()["rule_version"].startswith("frozen_v1:")


def test_module_matches_the_offline_pipeline_and_has_no_backend_dependency(tmp_path: Path):
    from src.keypoint_extractor import ExtractorConfig
    from src.pipeline import process_video
    from src.pose_estimator import PoseEstimator
    script = fall_script()
    video = tmp_path / "v.mp4"
    make_video(video, len(script))
    mod = new_module(script)
    results = run_script(mod, len(script))
    live = [r.frame_index for r in results if r.events]
    offline = process_video(video, PoseEstimator(ScriptedModel(script)), ExtractorConfig(), mod.det_cfg, mod.assoc_cfg)
    assert len(offline.events) == 1 and live == [int(round(offline.events[0].time_s * FPS))]
    for forbidden in ("fastapi", "sqlalchemy", "psycopg2", "asyncpg"):
        assert forbidden not in sys.modules
