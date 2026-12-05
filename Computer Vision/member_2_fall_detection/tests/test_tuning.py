"""Tests for src/tuning.py and the diagnosis helper (synthetic movements)."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import test_temporal_logic as T  # noqa: E402
from src import tuning  # noqa: E402
from src.dev_replay import diagnose_video  # noqa: E402
from src.temporal_analyzer import DetectionConfig  # noqa: E402
from test_dev_replay import _dev_and_obs  # noqa: E402


def test_grid_skips_invalid_combinations():
    base = DetectionConfig()
    cfgs = tuning.grid_configs(base, {"drop_window_s": [0.5, 9.0], "posture_trigger": [False, True]})
    assert len(cfgs) == 2 and all(c.drop_window_s == 0.5 for _, c in cfgs)          # 9.0 > history_s is invalid
    assert tuning.grid_configs(base, {}) == [({}, base)]


def test_evaluate_configs_has_overall_and_per_subject_columns():
    dev, obs = _dev_and_obs()
    cfgs = tuning.grid_configs(DetectionConfig(), {"posture_trigger": [False, True]})
    df = tuning.evaluate_configs(dev, obs, cfgs, target_fps=15)
    assert len(df) == 2 and {"detected", "recall", "adl_fa_videos", "adl_fa_rate", "worst_subject_recall", "worst_subject_fa_rate",
                              "recall_subject_1", "fa_rate_subject_2"} <= set(df.columns)
    assert df["detected"].tolist() == [1, 1] and df["adl_fa_videos"].tolist() == [1, 1]        # synthetic: one false alarm either way


def test_pareto_and_pick():
    df = pd.DataFrame({"recall": [0.5, 0.6, 0.6, 0.9, 0.8], "adl_fa_rate": [0.0, 0.1, 0.0, 0.3, 0.1],
                       "adl_fa_videos": [0, 6, 0, 18, 6], "median_latency_s": [2.0, 1.5, 1.8, 1.4, 1.6]})
    front = tuning.pareto_front(df)
    assert set(front["recall"]) == {0.6, 0.8, 0.9} and (front["adl_fa_rate"] <= 0.3).all()
    best0 = tuning.pick_config(df, 0)
    assert best0["recall"] == 0.6 and best0["median_latency_s"] == 1.8
    assert tuning.pick_config(df, 6)["recall"] == 0.8
    assert tuning.pick_config(df, 100)["recall"] == 0.9
    assert tuning.pick_config(df[df["adl_fa_videos"] > 0], 0) is None


def test_test_subject_cannot_enter_tuning():
    dev, obs = _dev_and_obs()
    dev.loc[0, "group"] = "subject_4"
    with pytest.raises(ValueError):
        tuning.evaluate_configs(dev, obs, tuning.grid_configs(DetectionConfig(), {}))


def test_diagnose_video_shows_two_ids_when_a_person_is_lost_and_found_lying():
    """The walking person falls, is not detected for 0.7 s and reappears lying far away: a second local id is created."""
    walk = T.make_features([T.stand(2.0), T.seg(0.4, T.STAND, (400, 60, 0.9))], cx=300.0)
    lying = T.make_features([T.lie(3.0)], cx=700.0, t0=walk[-1].time_s + 0.7, frame0=walk[-1].frame_index + 11)
    rows = []
    for f in walk + lying:
        rows.append({"frame_index": f.frame_index, "time_s": f.time_s, "box_x1": f.box_xyxy[0], "box_y1": f.box_xyxy[1],
                     "box_x2": f.box_xyxy[2], "box_y2": f.box_xyxy[3], "body_cx": f.body_center[0], "body_cy": f.body_center[1],
                     "scale_px": f.scale_px, "torso_angle_deg": f.torso_angle_deg if f.torso_angle_deg is not None else float("nan"),
                     "aspect_ratio": f.aspect_ratio, "box_conf": 0.9, "quality": "good", "track_id": float("nan")})
    df = pd.DataFrame(rows)
    events, win, summary = diagnose_video(df, 15.0, int(df["frame_index"].max()) + 20, 1, DetectionConfig(), t_from=1.5, t_to=4.0)
    assert events == [] and len(summary) == 2
    assert bool(summary.iloc[0]["first_armed"]) and not bool(summary.iloc[1]["first_armed"])     # the reappearing person starts NOT armed
    assert win["time_s"].min() >= 1.5 and win["time_s"].max() <= 4.0
