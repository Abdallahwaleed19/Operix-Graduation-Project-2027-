"""Tests for src/keypoint_extractor.py and src/config.py (synthetic skeletons, no model needed)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from src import keypoint_extractor as ke  # noqa: E402
from src.coco_keypoints import KEYPOINT_NAMES, KP  # noqa: E402
from src.config import load_yaml  # noqa: E402
from src.pose_estimator import PersonPose, PoseEstimator  # noqa: E402
from test_pose_and_video import FakeModel, make_result  # noqa: E402

CFG = ke.ExtractorConfig()
FRAME_SIZE = (1000, 800)       # width, height


def person(points: dict, box=(80, 80, 160, 420), box_conf=0.9, track_id=None, conf=0.95) -> PersonPose:
    """Skeleton with only the named keypoints visible; all others have confidence 0."""
    xy = np.zeros((17, 2), dtype=np.float32)
    c = np.zeros(17, dtype=np.float32)
    for name, (x, y) in points.items():
        xy[KP[name]] = (x, y)
        c[KP[name]] = conf
    return PersonPose(np.array(box, dtype=np.float32), box_conf, xy, c, track_id)


STANDING = dict(left_shoulder=(100, 100), right_shoulder=(140, 100), left_hip=(105, 200), right_hip=(135, 200),
                left_knee=(105, 300), right_knee=(135, 300), left_ankle=(105, 400), right_ankle=(135, 400))
LYING = dict(left_shoulder=(100, 500), right_shoulder=(100, 540), left_hip=(200, 500), right_hip=(200, 540),
             left_knee=(300, 500), right_knee=(300, 540), left_ankle=(400, 500), right_ankle=(400, 540))


def obs(p, **kw):
    return ke.extract_observation(p, kw.get("frame_index", 0), kw.get("time_s", 0.0), FRAME_SIZE, kw.get("cfg", CFG))


def test_standing_person_features():
    o = obs(person(STANDING))
    assert o.torso_angle_deg == pytest.approx(0.0, abs=1e-6)
    assert o.body_axis_angle_deg == pytest.approx(0.0, abs=1e-6)
    assert o.shoulder_center == (120.0, 100.0) and o.hip_center == (120.0, 200.0)
    assert o.center_source == "hips" and o.body_center == (120.0, 200.0)
    assert o.torso_len_px == pytest.approx(100.0)
    assert o.aspect_ratio == pytest.approx(80 / 340)
    assert o.n_core_visible == 8 and o.n_conf_kp == 8 and o.quality == "good"
    assert o.body_center_norm == pytest.approx((120 / 1000, 200 / 800))
    assert o.scale_px == pytest.approx(math.hypot(80, 340))


def test_lying_and_tilted_angles():
    lying = obs(person(LYING, box=(90, 480, 410, 560)))
    assert lying.torso_angle_deg == pytest.approx(90.0, abs=1e-6)
    assert lying.aspect_ratio > 3
    tilted = person(dict(left_shoulder=(100, 100), right_shoulder=(100, 100), left_hip=(200, 200), right_hip=(200, 200)))
    assert obs(tilted).torso_angle_deg == pytest.approx(45.0, abs=1e-6)
    upside_down = person(dict(left_shoulder=(100, 200), right_shoulder=(100, 200), left_hip=(100, 100), right_hip=(100, 100)))
    assert obs(upside_down).torso_angle_deg == pytest.approx(0.0, abs=1e-6)          # measured from the vertical LINE


def test_angle_helper_edge_cases():
    assert ke.angle_from_vertical_deg((0, 0), (0, 0)) is None
    assert ke.angle_from_vertical_deg((0, 0), (3, 4), min_len_px=10) is None
    assert ke.angle_from_vertical_deg((0, 0), (10, 0)) == pytest.approx(90.0)


def test_missing_hips_falls_back_to_shoulders_then_box():
    no_hips = {k: v for k, v in STANDING.items() if "hip" not in k}
    o = obs(person(no_hips))
    assert o.hip_center is None and o.torso_angle_deg is None and o.torso_len_px is None
    assert o.center_source == "shoulders" and o.body_center == (120.0, 100.0)
    assert o.body_axis_angle_deg == pytest.approx(0.0, abs=1e-6)             # shoulders -> ankles still available
    assert o.quality == "partial"
    only_box = obs(person({}))
    assert only_box.center_source == "box" and only_box.body_center == (120.0, 250.0) and only_box.quality == "poor"
    assert only_box.shoulder_center is None and only_box.n_core_visible == 0


def test_one_confident_side_is_enough_and_low_confidence_is_ignored():
    one = obs(person(dict(left_shoulder=(100, 100), left_hip=(100, 200))))
    assert one.shoulder_center == (100.0, 100.0) and one.hip_center == (100.0, 200.0)
    low = obs(person(STANDING, conf=0.3))                      # below kp_conf_thr=0.5
    assert low.n_conf_kp == 0 and low.shoulder_center is None and low.center_source == "box"
    strict = obs(person(STANDING, conf=0.6), cfg=ke.ExtractorConfig(kp_conf_thr=0.7))
    assert strict.n_conf_kp == 0


def test_non_finite_and_short_torso_are_not_used():
    p = person(STANDING)
    p.keypoints_xy[KP["left_hip"]] = (np.nan, np.nan)
    p.keypoints_xy[KP["right_hip"]] = (np.inf, 200)
    o = obs(p)
    assert o.hip_center is None and not o.valid[KP["left_hip"]] and not o.valid[KP["right_hip"]]
    short = person(dict(left_shoulder=(100, 100), right_shoulder=(100, 100), left_hip=(103, 104), right_hip=(103, 104)))
    assert obs(short).torso_angle_deg is None                 # 5 px torso < min_torso_px


def test_unusable_detections_are_dropped():
    assert obs(person(STANDING, box_conf=0.1)) is None                       # below min_box_conf
    assert obs(person(STANDING, box=(10, 10, 15, 300))) is None              # 5 px wide
    assert obs(person(STANDING, box=(50, 50, 50, 50))) is None               # no area
    assert obs(person(STANDING, box=(np.nan, 0, 10, 10))) is None
    bad_shape = PersonPose(np.array([0, 0, 50, 50], np.float32), 0.9, np.zeros((16, 2), np.float32), np.zeros(16, np.float32))
    assert obs(bad_shape) is None


def test_edge_cut_flags():
    o = obs(person(STANDING, box=(500, 300, 700, 799)))
    assert o.cut_bottom and not (o.cut_top or o.cut_left or o.cut_right) and o.cut_any
    o2 = obs(person(STANDING, box=(0, 100, 150, 400)))
    assert o2.cut_left and not o2.cut_bottom
    assert not obs(person(STANDING)).cut_any


def test_touching_the_bottom_edge_is_not_the_same_as_being_cut_off():
    at_bottom = obs(person(STANDING, box=(500, 300, 700, 799)))              # feet visible, box touches the bottom edge
    assert at_bottom.cut_bottom and at_bottom.lower_body_visible and not at_bottom.likely_truncated_bottom
    no_ankles = {k: v for k, v in STANDING.items() if "ankle" not in k}
    truncated = obs(person(no_ankles, box=(500, 300, 700, 799)))
    assert truncated.cut_bottom and not truncated.lower_body_visible and truncated.likely_truncated_bottom
    assert not obs(person(no_ankles)).likely_truncated_bottom                 # ankles missing but box not at the border


def test_people_are_never_mixed():
    a = person(STANDING, box=(80, 80, 160, 420), track_id=1)
    shifted = {k: (v[0] + 500, v[1]) for k, v in LYING.items()}
    b = person(shifted, box=(590, 480, 910, 560), track_id=2)
    res = ke.extract_observations([a, b], 5, 0.2, FRAME_SIZE, CFG)
    assert [r.track_id for r in res] == [1, 2] and [r.person_idx for r in res] == [0, 1]
    assert res[0].torso_angle_deg == pytest.approx(0.0, abs=1e-6) and res[1].torso_angle_deg == pytest.approx(90.0, abs=1e-6)
    assert res[0].hip_center == (120.0, 200.0) and res[1].hip_center == (700.0, 520.0)
    # one unusable person must not drop or corrupt the other
    res2 = ke.extract_observations([person(STANDING, box_conf=0.01), b], 5, 0.2, FRAME_SIZE, CFG)
    assert len(res2) == 1 and res2[0].track_id == 2 and res2[0].person_idx == 1


def test_select_primary():
    small = obs(person(STANDING, box=(80, 80, 120, 150), box_conf=0.95))
    big = obs(person(STANDING, box=(80, 80, 200, 420), box_conf=0.5))
    assert ke.select_primary([small, big], "largest") is big
    assert ke.select_primary([small, big], "most_confident") is small
    assert ke.select_primary([]) is None


def test_dataframe_columns_and_roundtrip(tmp_path: Path):
    res = ke.extract_observations([person(STANDING, track_id=4), person(LYING, box=(90, 480, 410, 560))], 7, 0.5, FRAME_SIZE, CFG)
    df = ke.observations_to_dataframe(res)
    assert list(df.columns) == ke.OBSERVATION_COLUMNS and len(df) == 2
    assert len(ke.OBSERVATION_COLUMNS) == 38 + len(KEYPOINT_NAMES) * 3
    assert df.loc[0, "track_id"] == 4 and math.isnan(df.loc[1, "track_id"])
    assert df.loc[0, "kp_left_hip_x"] == 105 and df.loc[0, "kp_left_hip_c"] == pytest.approx(0.95, abs=1e-6)
    path = ke.save_observations(df, tmp_path / "x" / "obs.csv")
    back = ke.load_observations(path)
    assert len(back) == 2 and back.loc[0, "torso_angle_deg"] == pytest.approx(0.0, abs=1e-3)
    empty = ke.observations_to_dataframe([])
    assert empty.empty and list(empty.columns) == ke.OBSERVATION_COLUMNS


def test_config_defaults_yaml_and_validation(tmp_path: Path):
    assert ke.ExtractorConfig.from_dict({}).kp_conf_thr == 0.5
    assert ke.ExtractorConfig.from_dict({"kp_conf_thr": 0.6}).kp_conf_thr == 0.6
    for bad in ({"kp_conf_thr": 0}, {"kp_conf_thr": 1.5}, {"edge_margin_frac": 0.9}, {"primary_strategy": "x"},
                {"min_torso_px": -1}, {"nonsense": 1}):
        with pytest.raises(ValueError):
            ke.ExtractorConfig.from_dict(bad)
    f = tmp_path / "t.yaml"
    f.write_text("extraction:\n  kp_conf_thr: 0.4\n")
    assert ke.ExtractorConfig.from_yaml(f).kp_conf_thr == 0.4
    (tmp_path / "e.yaml").write_text("")
    assert load_yaml(tmp_path / "e.yaml") == {}
    with pytest.raises(FileNotFoundError):
        load_yaml(tmp_path / "nope.yaml")
    shipped = HERE.parent / "configs" / "thresholds.yaml"
    assert ke.ExtractorConfig.from_yaml(shipped).kp_conf_thr == 0.5          # the real project file is valid


def test_extract_video_observations_pipeline(tmp_path: Path):
    v = tmp_path / "a.mp4"
    w = cv2.VideoWriter(str(v), cv2.VideoWriter_fourcc(*"mp4v"), 10, (200, 100))
    for i in range(8):
        w.write(np.full((100, 200, 3), 10 * i, np.uint8))
    w.release()
    est = PoseEstimator(FakeModel(make_result(2)))
    df = ke.extract_video_observations(v, est, CFG)
    assert len(df) == 16 and set(df["person_idx"]) == {0, 1} and df["frame_index"].max() == 7
    none = ke.extract_video_observations(v, PoseEstimator(FakeModel(make_result(0))), CFG)
    assert none.empty and list(none.columns) == ke.OBSERVATION_COLUMNS
    with pytest.raises(FileNotFoundError):
        ke.extract_video_observations(tmp_path / "missing.mp4", est, CFG)
