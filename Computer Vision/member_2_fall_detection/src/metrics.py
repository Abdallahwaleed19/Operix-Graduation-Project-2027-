"""Formal event-level evaluation (Checkpoint 8, part 2).

Definitions (fixed BEFORE the test subject is looked at):

* A *predicted event* is a ``started`` event of the fall detector (one per incident, see the event lifecycle).
* A *ground-truth fall* is the annotated fall interval [fall_start, fall_end] of a fall video (seconds from the video start).
  ``fall_end`` is normally the end of the video, so it is NOT the end of the movement; ``fall_start`` is the reliable onset.
* A predicted event is a TRUE POSITIVE if it lies in [fall_start - tol_before, fall_end + tol_after]
  (tol_before = 1.0 s gives credit for a slightly early alert; tol_after = 0.5 s).
  Only the first matching event counts as the true positive; every further event in the same video is a FALSE POSITIVE
  ("duplicate" if inside the window, "outside" if not).
* A fall with no annotated interval (unknown onset) is matched by ANY event in its video, and is excluded from latency.
* Every event in a daily-activity video is a FALSE POSITIVE.
* A fall video without any matching event is a FALSE NEGATIVE (missed fall). It is split into "observable" and
  "not observable" falls (person visible in at least half of the sampled frames inside the fall interval).
* Latency = time of the first matching event minus ``fall_start`` (can be negative for an early alert).
* False alarms per hour = false positives in daily-activity videos / hours of daily-activity video.
  With very little footage the rate is a poor estimate, so a rough 95% upper bound is printed too.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from .annotations import parse_classes


@dataclass(frozen=True)
class MatchRules:
    tol_before_s: float = 1.0
    tol_after_s: float = 0.5


def match_video(kind: str, has_interval: bool, fall_start: float, fall_end: float, start_times: Sequence[float],
                rules: MatchRules = MatchRules()) -> dict:
    """Match the events of one video to its ground truth."""
    times = sorted(float(t) for t in start_times)
    out = {"tp": 0, "fn": 0, "fp": 0, "fp_duplicates": 0, "fp_outside": 0, "latency_s": np.nan, "first_match_s": np.nan, "unknown_onset": False}
    if kind != "fall":
        out["fp"] = out["fp_outside"] = len(times)
        return out
    if not has_interval or not (fall_start == fall_start):
        out["unknown_onset"] = True
        out["tp"], out["fn"] = (1, 0) if times else (0, 1)
        out["fp"] = out["fp_duplicates"] = max(len(times) - 1, 0)
        out["first_match_s"] = times[0] if times else np.nan
        return out
    hits = [t for t in times if fall_start - rules.tol_before_s <= t <= fall_end + rules.tol_after_s]
    out["tp"], out["fn"] = (1, 0) if hits else (0, 1)
    out["fp_duplicates"] = max(len(hits) - 1, 0)
    out["fp_outside"] = len(times) - len(hits)
    out["fp"] = out["fp_duplicates"] + out["fp_outside"]
    if hits:
        out["first_match_s"] = hits[0]
        out["latency_s"] = hits[0] - fall_start
    return out


def evaluate_videos(videos: pd.DataFrame, rules: MatchRules = MatchRules()) -> pd.DataFrame:
    """Per-video results. ``videos`` needs: video, kind, has_fall_interval, fall_start_s, fall_end_s, start_times, duration_s.
    Optional: observable, description, classes_raw, group."""
    rows = []
    for _, v in videos.iterrows():
        m = match_video(v["kind"], bool(v["has_fall_interval"]), v["fall_start_s"], v["fall_end_s"], v["start_times"], rules)
        row = {c: v[c] for c in ("video", "kind", "duration_s", "observable", "description", "classes_raw", "group") if c in v.index}
        row.update(m)
        row["n_events"] = len(v["start_times"])
        rows.append(row)
    return pd.DataFrame(rows)


def false_alarm_upper_bound_per_hour(false_alarms: int, hours: float) -> float:
    """Rough 95% upper bound: 3 / hours for zero events (rule of three), (k + 3) / hours otherwise."""
    if hours <= 0:
        raise ValueError("hours must be > 0")
    return (3.0 if false_alarms == 0 else false_alarms + 3.0) / hours


def summarize_events(pv: pd.DataFrame) -> dict:
    falls, adl = pv[pv["kind"] == "fall"], pv[pv["kind"] != "fall"]
    tp, fn, fp = int(pv["tp"].sum()), int(pv["fn"].sum()), int(pv["fp"].sum())
    precision = tp / (tp + fp) if tp + fp else np.nan
    recall = tp / (tp + fn) if tp + fn else np.nan
    f1 = 2 * precision * recall / (precision + recall) if tp and precision == precision and recall == recall else (0.0 if tp + fp + fn else np.nan)
    hours = float(adl["duration_s"].sum()) / 3600.0
    adl_fp = int(adl["fp"].sum())
    lat = falls["latency_s"].dropna()
    obs = falls["observable"].astype(float) if "observable" in falls else pd.Series(dtype=float)
    out = {"fall videos": len(falls), "daily-activity videos": len(adl), "TP": tp, "FN": fn, "FP": fp,
           "precision": round(precision, 3) if precision == precision else np.nan, "recall": round(recall, 3) if recall == recall else np.nan,
           "F1": round(f1, 3) if f1 == f1 else np.nan, "FP in daily-activity videos": adl_fp,
           "FP duplicates (same fall)": int(falls["fp_duplicates"].sum()), "FP outside the fall window": int(falls["fp_outside"].sum()),
           "daily-activity videos with a false alarm": int((adl["fp"] > 0).sum()), "daily-activity minutes": round(hours * 60, 1),
           "false alarms per hour (daily activities)": round(adl_fp / hours, 1) if hours > 0 else np.nan,
           "95% upper bound per hour": round(false_alarm_upper_bound_per_hour(adl_fp, hours), 1) if hours > 0 else np.nan,
           "falls with unknown onset": int(falls["unknown_onset"].sum()),
           "latency n": len(lat), "latency median (s)": round(float(lat.median()), 2) if len(lat) else np.nan,
           "latency p90 (s)": round(float(lat.quantile(0.9)), 2) if len(lat) else np.nan,
           "early alerts (latency < 0)": int((lat < 0).sum())}
    for flag, name in ((1.0, "observable"), (0.0, "not observable")):
        sel = falls[obs == flag]
        out[f"recall {name} falls"] = round(float(sel["tp"].mean()), 3) if len(sel) else np.nan
        out[f"{name} falls"] = len(sel)
    return out


def confusion_table(pv: pd.DataFrame) -> pd.DataFrame:
    """Video-level table: rows = what really happened, columns = what the detector did."""
    falls, adl = pv[pv["kind"] == "fall"], pv[pv["kind"] != "fall"]
    return pd.DataFrame({"alert": [int(falls["tp"].sum()), int((adl["fp"] > 0).sum())],
                         "no alert": [int(falls["fn"].sum()), int((adl["fp"] == 0).sum())]},
                        index=["real fall video", "daily-activity video"])


def breakdown(pv: pd.DataFrame, by: str) -> pd.DataFrame:
    """Detected / total fall videos and false-alarm videos per value of column ``by`` (for example group or scenario)."""
    rows = []
    for key, g in pv.groupby(by):
        f, a = g[g["kind"] == "fall"], g[g["kind"] != "fall"]
        rows.append({by: key, "fall videos": len(f), "detected": int(f["tp"].sum()), "daily videos": len(a), "daily videos with FA": int((a["fp"] > 0).sum())})
    return pd.DataFrame(rows)


def activity_breakdown(pv: pd.DataFrame) -> pd.DataFrame:
    """For daily-activity videos: which annotated activities appear in videos with / without a false alarm."""
    counts: dict[str, list[int]] = {}
    for _, r in pv[pv["kind"] != "fall"].iterrows():
        for label in {iv.label for iv in parse_classes(r.get("classes_raw"))}:
            c = counts.setdefault(label, [0, 0])
            c[0] += 1
            c[1] += int(r["fp"] > 0)
    return (pd.DataFrame([{"activity": k, "videos": v[0], "videos with a false alarm": v[1]} for k, v in counts.items()])
            .sort_values("videos with a false alarm", ascending=False).reset_index(drop=True))


def to_jsonable(summary: dict) -> str:
    return json.dumps({k: (None if isinstance(v, float) and v != v else (v.item() if hasattr(v, "item") else v)) for k, v in summary.items()}, indent=2)
