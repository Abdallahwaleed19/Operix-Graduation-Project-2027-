"""Tests for pose_estimator, visualization and video_processor. No GPU or model download needed:
a fake model returns Ultralytics-shaped results."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pose_estimator import PersonPose, PoseEstimator, validate_frame, validate_pose  # noqa: E402
from src.video_processor import iter_video_frames, run_pose_on_video, stride_for_target_fps  # noqa: E402
from src.visualization import draw_pose  # noqa: E402


class FakeTensor:
    """Mimics a torch tensor: has .cpu().numpy()."""
    def __init__(self, a):
        self.a = np.array(a, dtype=np.float32)

    def cpu(self):
        return self

    def numpy(self):
        return self.a


def make_result(n=1, ids=None, kp_shape=None, conf=0.9):
    kp = np.zeros((n, 17, 3), dtype=np.float32)
    for i in range(n):
        kp[i, :, 0] = np.linspace(20 + 40 * i, 40 + 40 * i, 17)
        kp[i, :, 1] = np.linspace(10, 90, 17)
        kp[i, :, 2] = conf
    if kp_shape:
        kp = np.zeros(kp_shape, dtype=np.float32)
    boxes = SimpleNamespace(xyxy=FakeTensor([[15 + 40 * i, 5, 50 + 40 * i, 95] for i in range(n)]),
                            conf=FakeTensor([0.8] * n), id=None if ids is None else FakeTensor(ids))
    return SimpleNamespace(keypoints=SimpleNamespace(data=FakeTensor(kp)), boxes=boxes)


class FakeModel:
    def __init__(self, result=None, fail=False):
        self.result, self.fail, self.calls, self.predictor = result, fail, [], "state"

    def _run(self, kind, frame, **kw):
        self.calls.append((kind, kw))
        if self.fail:
            raise RuntimeError("boom")
        return [self.result]

    def predict(self, frame, **kw):
        return self._run("predict", frame, **kw)

    def track(self, frame, **kw):
        return self._run("track", frame, **kw)


FRAME = np.zeros((100, 200, 3), dtype=np.uint8)


def test_parse_two_people_shapes_and_values():
    persons = PoseEstimator(FakeModel(make_result(2))).infer(FRAME)
    assert len(persons) == 2
    p = persons[0]
    assert p.keypoints_xy.shape == (17, 2) and p.keypoints_conf.shape == (17,) and p.box_xyxy.shape == (4,)
    assert p.track_id is None and p.n_confident(0.5) == 17
    assert validate_pose(p, FRAME.shape) == []


def test_empty_and_malformed_results_return_no_people():
    for res in (make_result(0), SimpleNamespace(keypoints=None, boxes=None), make_result(kp_shape=(1, 17, 2)),
                make_result(kp_shape=(1, 16, 3))):
        assert PoseEstimator(FakeModel(res)).infer(FRAME) == []
    bad = make_result(2)
    bad.boxes.xyxy = FakeTensor([[0, 0, 10, 10]])        # 1 box but 2 skeletons
    assert PoseEstimator(FakeModel(bad)).infer(FRAME) == []


def test_track_ids_and_tracker_call():
    model = FakeModel(make_result(2, ids=[3, 7]))
    est = PoseEstimator(model, tracker="bytetrack.yaml", device="cpu")
    persons = est.infer(FRAME)
    assert [p.track_id for p in persons] == [3, 7]
    kind, kw = model.calls[0]
    assert kind == "track" and kw["persist"] is True and kw["tracker"] == "bytetrack.yaml" and kw["device"] == "cpu"


def test_reset_only_in_tracker_mode():
    m1, m2 = FakeModel(make_result(1)), FakeModel(make_result(1))
    PoseEstimator(m1).reset()
    PoseEstimator(m2, tracker="bytetrack.yaml").reset()
    assert m1.predictor == "state" and m2.predictor is None


def test_reset_prefers_tracker_reset_when_available():
    class T:
        resets = 0

        def reset(self):
            T.resets += 1

    model = FakeModel(make_result(1))
    model.predictor = SimpleNamespace(trackers=[T(), T()])
    msg = PoseEstimator(model, tracker="bytetrack.yaml").reset()
    assert T.resets == 2 and "2 tracker" in msg and model.predictor is not None
    assert PoseEstimator(FakeModel(make_result(1))).reset().startswith("no tracker")


def test_invalid_frames_never_reach_the_model():
    model = FakeModel(make_result(1))
    est = PoseEstimator(model)
    for bad in (None, np.zeros((10, 10), np.uint8), np.zeros((10, 10, 3), np.float32), np.zeros((0, 10, 3), np.uint8), "x"):
        assert est.infer(bad) == []
    assert model.calls == []
    assert validate_frame(FRAME) and not validate_frame(None)


def test_model_failure_is_contained():
    assert PoseEstimator(FakeModel(make_result(1), fail=True)).infer(FRAME) == []


def test_validate_pose_detects_problems():
    good = PoseEstimator(FakeModel(make_result(1))).infer(FRAME)[0]
    nan = PersonPose(good.box_xyxy, 0.5, good.keypoints_xy * np.nan, good.keypoints_conf)
    assert "non-finite keypoint coordinates" in validate_pose(nan, FRAME.shape)
    hi = PersonPose(good.box_xyxy, 0.5, good.keypoints_xy, good.keypoints_conf * 2)
    assert "keypoint confidence outside 0..1" in validate_pose(hi, FRAME.shape)
    far = PersonPose(good.box_xyxy, 0.5, good.keypoints_xy + 1000, good.keypoints_conf)
    assert "confident keypoint outside the frame" in validate_pose(far, FRAME.shape)
    flat = PersonPose(np.array([5, 5, 5, 9], dtype=np.float32), 0.5, good.keypoints_xy, good.keypoints_conf)
    assert "box has no area" in validate_pose(flat, FRAME.shape)
    wrong = PersonPose(good.box_xyxy, 0.5, np.zeros((16, 2), np.float32), good.keypoints_conf)
    assert any("shape" in p for p in validate_pose(wrong, FRAME.shape))


def test_draw_pose_draws_and_respects_confidence():
    person = PoseEstimator(FakeModel(make_result(1))).infer(FRAME)[0]
    img = draw_pose(FRAME.copy(), [person], show_conf=True)
    assert img.sum() > 0
    assert draw_pose(FRAME.copy(), []).sum() == 0
    low = PersonPose(person.box_xyxy, 0.8, person.keypoints_xy, person.keypoints_conf * 0.0)
    no_bones = draw_pose(FRAME.copy(), [low], box_color=(0, 0, 0))   # black box, no confident keypoints
    assert no_bones.sum() < img.sum()


def _video(path: Path, n=12, fps=10, size=(64, 48)):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(n):
        w.write(np.full((size[1], size[0], 3), 10 * i, np.uint8))
    w.release()


def test_iter_video_frames(tmp_path: Path):
    v = tmp_path / "a.mp4"
    _video(v)
    frames = list(iter_video_frames(v))
    assert len(frames) == 12 and frames[0].index == 0 and frames[3].time_s == pytest.approx(0.3, abs=0.02)
    assert [f.index for f in iter_video_frames(v, stride=5)] == [0, 5, 10]
    assert len(list(iter_video_frames(v, max_frames=4))) == 4
    with pytest.raises(FileNotFoundError):
        list(iter_video_frames(tmp_path / "missing.mp4"))
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(ValueError):
        list(iter_video_frames(bad))
    with pytest.raises(ValueError):
        list(iter_video_frames(v, stride=0))


def test_run_pose_on_video_rows_stats_and_output(tmp_path: Path):
    v, out = tmp_path / "a.mp4", tmp_path / "out" / "annotated.mp4"
    _video(v)
    est = PoseEstimator(FakeModel(make_result(2)))
    rows, stats = run_pose_on_video(v, est, out_path=out)
    assert stats["frames_processed"] == 12 and stats["frames_with_person"] == 12
    assert len(rows) == 24 and {"frame_index", "person_idx", "conf_left_hip", "n_conf_kp"} <= set(rows.columns)
    cap = cv2.VideoCapture(str(out))
    assert cap.isOpened() and int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == 12
    cap.release()
    empty_rows, empty_stats = run_pose_on_video(v, PoseEstimator(FakeModel(make_result(0))))
    assert len(empty_rows) == 0 and empty_stats["frames_with_person"] == 0


def test_stride_for_target_fps():
    assert stride_for_target_fps(30.0, 15.0) == 2 and stride_for_target_fps(29.8, 15.0) == 2
    assert stride_for_target_fps(15.0, 15.0) == 1 and stride_for_target_fps(19.9, 15.0) == 1
    assert stride_for_target_fps(30.0, None) == 1 and stride_for_target_fps(0.0, 15.0) == 1 and stride_for_target_fps(30.0, 0) == 1
