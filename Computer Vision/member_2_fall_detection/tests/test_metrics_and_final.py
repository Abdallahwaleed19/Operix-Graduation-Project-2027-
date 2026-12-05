"""Tests for src/metrics.py and src/final_evaluation.py."""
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
from src import final_evaluation as fe  # noqa: E402
from src import metrics as mt  # noqa: E402
from src.person_association import AssociationConfig  # noqa: E402
from src.temporal_analyzer import DetectionConfig  # noqa: E402

NAN = float("nan")


def test_match_rules_for_one_video():
    r = mt.MatchRules()
    tp = mt.match_video("fall", True, 2.0, 6.0, [2.5], r)
    assert (tp["tp"], tp["fn"], tp["fp"]) == (1, 0, 0) and tp["latency_s"] == pytest.approx(0.5)
    early = mt.match_video("fall", True, 2.0, 6.0, [1.2], r)                      # 0.8 s early: still a match
    assert early["tp"] == 1 and early["latency_s"] == pytest.approx(-0.8)
    too_early = mt.match_video("fall", True, 2.0, 6.0, [0.5], r)
    assert (too_early["tp"], too_early["fn"], too_early["fp_outside"]) == (0, 1, 1)
    dup = mt.match_video("fall", True, 2.0, 6.0, [2.5, 3.5, 9.0], r)
    assert (dup["tp"], dup["fp_duplicates"], dup["fp_outside"], dup["fp"]) == (1, 1, 1, 2)
    miss = mt.match_video("fall", True, 2.0, 6.0, [], r)
    assert (miss["tp"], miss["fn"], miss["fp"]) == (0, 1, 0) and miss["latency_s"] != miss["latency_s"]
    unknown = mt.match_video("fall", False, NAN, NAN, [3.0, 4.0], r)               # a fall without annotated interval
    assert (unknown["tp"], unknown["fp"], unknown["unknown_onset"]) == (1, 1, True) and unknown["latency_s"] != unknown["latency_s"]
    assert mt.match_video("fall", False, NAN, NAN, [], r)["fn"] == 1
    adl = mt.match_video("adl", False, NAN, NAN, [1.0, 2.0], r)
    assert (adl["tp"], adl["fn"], adl["fp"]) == (0, 0, 2)


def _videos():
    rows = [("a/Subject 4/Fall/01.mp4", "fall", True, 2.0, 6.0, [2.6], 7.0, 1.0),
            ("a/Subject 4/Fall/02.mp4", "fall", True, 2.0, 6.0, [], 7.0, 1.0),
            ("a/Subject 4/Fall/03.mp4", "fall", True, 1.0, 5.0, [], 6.0, 0.0),
            ("a/Subject 4/Fall/04.mp4", "fall", False, NAN, NAN, [2.0], 5.0, NAN),
            ("a/Subject 4/ADL/01.mp4", "adl", False, NAN, NAN, [], 600.0, NAN),
            ("a/Subject 4/ADL/02.mp4", "adl", False, NAN, NAN, [3.0], 600.0, NAN)]
    return pd.DataFrame([{"video": v, "kind": k, "has_fall_interval": h, "fall_start_s": s, "fall_end_s": e, "start_times": t, "duration_s": d,
                          "observable": o, "classes_raw": "Sitting[0 to 2]; Sleeping[2 to 8]", "description": "x", "group": "subject_4"}
                         for v, k, h, s, e, t, d, o in rows])


def test_summary_confusion_and_breakdowns():
    pv = mt.evaluate_videos(_videos())
    s = mt.summarize_events(pv)
    assert (s["TP"], s["FN"], s["FP"]) == (2, 2, 1)
    assert s["precision"] == pytest.approx(2 / 3, abs=1e-3) and s["recall"] == 0.5 and s["falls with unknown onset"] == 1
    assert s["false alarms per hour (daily activities)"] == pytest.approx(1 / (1200 / 3600), abs=0.1)
    assert s["95% upper bound per hour"] == pytest.approx(4 / (1200 / 3600), abs=0.1)
    assert s["latency n"] == 1 and s["latency median (s)"] == pytest.approx(0.6)
    assert s["recall observable falls"] == 0.5 and s["recall not observable falls"] == 0.0
    cm = mt.confusion_table(pv)
    assert cm.loc["real fall video"].tolist() == [2, 2] and cm.loc["daily-activity video"].tolist() == [1, 1]
    assert mt.breakdown(pv, "group").iloc[0]["detected"] == 2
    act = mt.activity_breakdown(pv)
    assert set(act["activity"]) == {"Sitting", "Sleeping"} and act["videos with a false alarm"].tolist() == [1, 1]
    assert "TP" in mt.to_jsonable(s)
    with pytest.raises(ValueError):
        mt.false_alarm_upper_bound_per_hour(0, 0)


def test_freeze_is_never_overwritten_and_loads_back(tmp_path: Path):
    path = tmp_path / "f" / "frozen.yaml"
    cfg = DetectionConfig(posture_trigger=True, confirm_on_loss=True, min_torso_increase_deg=70.0)
    sha = fe.freeze_config(cfg, AssociationConfig(dedupe_iou=0.5), path, notes={"rule": "budget 2"})
    c2, a2, sha2 = fe.load_frozen(path)
    assert c2 == cfg and a2.dedupe_iou == 0.5 and sha == sha2
    with pytest.raises(FileExistsError):
        fe.freeze_config(cfg, AssociationConfig(), path)
    with pytest.raises(FileNotFoundError):
        fe.load_frozen(tmp_path / "none.yaml")


def _test_rows_and_obs():
    specs = [("a/Subject 4/Fall/01.mp4", "fall", [T.stand(2.0), T.fall(), T.lie(4.0)], 2.0, 6.5),
             ("a/Subject 4/ADL/01.mp4", "adl", [T.stand(6.0)], NAN, NAN)]
    rows, obs = [], {}
    for path, kind, prof, s, e in specs:
        df = T._rows(prof)
        obs[path] = df
        rows.append({"video_path": path, "group": "subject_4", "kind": kind, "split": "test", "fps": 15.0, "n_frames": len(df) + 15, "duration_s": (len(df) + 15) / 15,
                     "has_fall_interval": kind == "fall", "fall_start_s": s, "fall_end_s": e, "classes_raw": "Sitting[0 to 2]", "description": "x"})
    return pd.DataFrame(rows), obs


def test_final_test_runs_once_and_only_on_test_rows(tmp_path: Path):
    rows, obs = _test_rows_and_obs()
    frozen, flag = tmp_path / "frozen.yaml", tmp_path / "flag.json"
    fe.freeze_config(DetectionConfig(), AssociationConfig(), frozen)
    dev_rows = rows.copy()
    dev_rows["split"] = "dev"
    with pytest.raises(ValueError):
        fe.run_final_test(dev_rows, obs, frozen, flag)
    pv, summary = fe.run_final_test(rows, obs, frozen, flag, observable={"Subject 4/Fall/01.mp4": True})
    assert summary["TP"] == 1 and summary["FP"] == 0 and flag.exists()
    assert pv.loc[pv["kind"] == "fall", "latency_s"].iloc[0] > 0
    with pytest.raises(RuntimeError):
        fe.run_final_test(rows, obs, frozen, flag)                                    # a second run is refused
    pv2, _ = fe.run_final_test(rows, obs, frozen, flag, force=True)
    import json
    assert json.loads(flag.read_text())["forced_rerun"] is True and len(pv2) == 2
    with pytest.raises(FileNotFoundError):
        fe.run_final_test(rows, obs, tmp_path / "missing.yaml", tmp_path / "other.json")


def test_fall_interval_coverage():
    df = pd.DataFrame({"time_s": [2.0, 2.1, 2.2, 2.3, 5.0], "frame_index": [30, 31, 32, 33, 75]})
    assert fe.fall_interval_coverage(df, 15.0, 1, 2.0, 4.0) == pytest.approx(4 / 30)
    assert fe.fall_interval_coverage(df.iloc[0:0], 15.0, 1, 2.0, 4.0) == 0.0
    assert fe.fall_interval_coverage(df, 15.0, 2, 2.0, 4.0) == pytest.approx(4 / 15)
    assert fe.fall_interval_coverage(df, 15.0, 1, NAN, NAN) != fe.fall_interval_coverage(df, 15.0, 1, NAN, NAN)    # NaN
