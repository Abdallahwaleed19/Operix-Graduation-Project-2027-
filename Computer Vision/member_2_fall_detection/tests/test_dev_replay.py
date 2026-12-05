"""Tests for src/dev_replay.py with synthetic movements."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import test_temporal_logic as T  # noqa: E402
from src import dev_replay as dr  # noqa: E402
from src.temporal_analyzer import DetectionConfig  # noqa: E402


def _dev_and_obs():
    specs = [("a/Subject 1/Fall/01.mp4", "fall", [T.stand(2.0), T.fall(), T.lie(4.0)], 2.0, 6.5),
             ("a/Subject 1/Fall/02.mp4", "fall", [T.stand(2.0), T.seg(5.0, T.STAND, T.LYING), T.lie(2.0)], 2.0, 9.0),     # missed
             ("a/Subject 2/ADL/01.mp4", "adl", [T.stand(6.0)], np.nan, np.nan),
             ("a/Subject 2/ADL/02.mp4", "adl", [T.stand(2.0), T.fall(), T.lie(4.0)], np.nan, np.nan)]                       # false alarm
    rows, obs = [], {}
    for path, kind, prof, fs, fe in specs:
        df = T._rows(prof)
        obs[path] = df
        rows.append({"video_path": path, "group": "subject_" + path.split("Subject ")[1][0], "kind": kind, "split": "dev", "fps": 15.0,
                     "n_frames": len(df) + 15, "has_fall_interval": kind == "fall", "fall_start_s": fs, "fall_end_s": fe})
    return pd.DataFrame(rows), obs


def test_dev_replay_counts_detections_misses_and_false_alarms():
    dev, obs = _dev_and_obs()
    res = dr.run_dev_replay(dev, obs, DetectionConfig(), target_fps=15, observable={"Subject 1/Fall/01.mp4": True, "Subject 1/Fall/02.mp4": True})
    s = dr.summarize(res)
    assert s["fall videos"] == 2 and s["detected"] == 1 and s["missed"] == 1 and s["video recall"] == 0.5
    assert s["false alarm events"] == 1 and s["ADL videos with a false alarm"] == 1 and s["event precision"] == 0.5
    d = res[res["detected"]].iloc[0]
    assert 0.5 < d["latency_s"] < 3.0 and abs(d["onset_error_s"]) < 0.6
    assert s["recall (observable falls)"] == 0.5


def test_test_subject_is_refused():
    dev, obs = _dev_and_obs()
    bad = dev.copy()
    bad.loc[0, "group"] = "subject_4"
    with pytest.raises(ValueError):
        dr.run_dev_replay(bad, obs, DetectionConfig())
    bad2 = dev.copy()
    bad2.loc[0, "split"] = "test"
    with pytest.raises(ValueError):
        dr.run_dev_replay(bad2, obs, DetectionConfig())


def test_helpers():
    assert dr.tail("x/y/Subject 3/Fall/04.mp4") == "Subject 3/Fall/04.mp4"
    assert dr.categorize("Falling on the bed (forward)") == "on / from the bed"
    assert dr.categorize("Sitting on the chair to the left side fall") == "from sitting"
    assert dr.categorize("Walking then falling forward") == "from standing / walking"
    assert dr.categorize(float("nan")) == "other"
    assert dr.false_alarm_upper_bound_per_hour(0, 0.15) == pytest.approx(20.0)
    assert dr.false_alarm_upper_bound_per_hour(2, 1.0) == pytest.approx(5.0)
    with pytest.raises(ValueError):
        dr.false_alarm_upper_bound_per_hour(0, 0)
