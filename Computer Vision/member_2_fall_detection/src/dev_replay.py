"""Replay saved features of the DEVELOPMENT videos through the fall logic and summarise the outcome.

PREVIEW ONLY (Checkpoint 7): the matching rules here are simple. Checkpoint 8 defines the final event matching and the
final metrics. The test subject must never be passed in here (the callers assert it).
"""
from __future__ import annotations

from typing import Mapping, Optional

import numpy as np
import pandas as pd

from .fall_detector import replay_video, started
from .person_association import AssociationConfig
from .temporal_analyzer import DetectionConfig
from .video_processor import stride_for_target_fps


def tail(path: str) -> str:
    """'top/Subject 1/Fall/01.mp4' -> 'Subject 1/Fall/01.mp4'."""
    return "/".join(str(path).replace("\\", "/").split("/")[-3:])


def categorize(description: object) -> str:
    """Rough scenario class from the free-text description (for reporting only, never used by the detector)."""
    d = str(description).lower()
    if "bed" in d:
        return "on / from the bed"
    if any(w in d for w in ("sitting", "chair", "reading", "writing")):
        return "from sitting"
    if any(w in d for w in ("standing", "walking", "drinking", "eating", "removing", "trying", "seeing")):
        return "from standing / walking"
    return "other"


def run_dev_replay(dev: pd.DataFrame, obs: Mapping[str, pd.DataFrame], cfg: DetectionConfig,
                   assoc_cfg: Optional[AssociationConfig] = None, target_fps: Optional[float] = 15,
                   observable: Optional[Mapping[str, bool]] = None, tol_before: float = 1.0, tol_after: float = 3.0) -> pd.DataFrame:
    """One row per video. A fall video is DETECTED if a ``started`` event lies between ``fall_start - tol_before`` and
    ``fall_end + tol_after``. Every other ``started`` event (any event in a daily-activity video) is a false alarm."""
    if (dev["group"] == "subject_4").any() or (dev["split"] != "dev").any():
        raise ValueError("Only development videos may be replayed here (the test subject must stay untouched)")
    observable = observable or {}
    rows = []
    for _, r in dev.iterrows():
        stride = stride_for_target_fps(r["fps"], target_fps)
        events, _ = replay_video(obs[r["video_path"]], float(r["fps"]), int(r["n_frames"]), stride, cfg, assoc_cfg)
        starts = started(events)
        rec = {"video": tail(r["video_path"]), "kind": r["kind"], "n_started": len(starts), "detected": False,
               "latency_s": np.nan, "onset_error_s": np.nan, "false_events": len(starts), "observable": np.nan,
               "first_event_s": starts[0].time_s if starts else np.nan}
        if r["kind"] == "fall" and bool(r["has_fall_interval"]):
            fs, fe = float(r["fall_start_s"]), float(r["fall_end_s"])
            hits = [e for e in starts if fs - tol_before <= e.time_s <= fe + tol_after]
            rec.update(detected=bool(hits), latency_s=(hits[0].time_s - fs) if hits else np.nan,
                       onset_error_s=(hits[0].onset_time_s - fs) if hits else np.nan,
                       false_events=len(starts) - len(hits[:1]), observable=observable.get(tail(r["video_path"]), np.nan))
        rows.append(rec)
    return pd.DataFrame(rows)


def summarize(res: pd.DataFrame) -> dict:
    falls, adl = res[res["kind"] == "fall"], res[res["kind"] == "adl"]
    tp = int(falls["detected"].sum())
    fp = int(res["false_events"].sum())
    obs_mask = falls["observable"].astype(float) == 1.0
    return {"fall videos": len(falls), "detected": tp, "missed": len(falls) - tp,
            "video recall": round(tp / max(len(falls), 1), 3),
            "recall (observable falls)": round(float(falls[obs_mask]["detected"].mean()), 3) if obs_mask.any() else np.nan,
            "false alarm events": fp, "ADL videos with a false alarm": int((adl["false_events"] > 0).sum()), "ADL videos": len(adl),
            "event precision": round(tp / max(tp + fp, 1), 3),
            "median latency (s)": round(float(falls["latency_s"].median()), 2) if tp else np.nan,
            "p90 latency (s)": round(float(falls["latency_s"].quantile(0.9)), 2) if tp else np.nan}


def false_alarm_upper_bound_per_hour(false_alarms: int, hours: float) -> float:
    """Rough 95% upper bound of the false-alarm rate. For 0 events it is the 'rule of three': 3 / hours.
    For k > 0 events the simple approximation (k + 3) / hours is used (a safe, slightly generous bound)."""
    if hours <= 0:
        raise ValueError("hours must be > 0")
    return (3.0 if false_alarms == 0 else false_alarms + 3.0) / hours


def diagnose_video(df_obs: pd.DataFrame, fps: float, n_frames: int, stride: int, cfg: DetectionConfig,
                   assoc_cfg: Optional[AssociationConfig] = None, t_from: Optional[float] = None, t_to: Optional[float] = None):
    """Replay ONE video with the full decision trace. Returns ``(events, trace_window, per_person_summary)``.

    The per-person summary shows every local id the detector created (first/last time seen, number of frames, whether the
    person started 'armed'). Two ids around the same moment usually mean the person was lost and re-detected.
    """
    events, trace = replay_video(df_obs, fps, n_frames, stride, cfg, assoc_cfg, trace=True)
    if trace.empty:
        return events, trace, pd.DataFrame(columns=["local_id", "first_seen_s", "last_seen_s", "frames", "first_armed", "states"])
    summary = trace.groupby("local_id").agg(first_seen_s=("time_s", "min"), last_seen_s=("time_s", "max"), frames=("time_s", "size"),
                                            first_armed=("armed", "first"), states=("state", lambda s: ",".join(dict.fromkeys(s)))).reset_index()
    win = trace
    if t_from is not None:
        win = win[win["time_s"] >= t_from]
    if t_to is not None:
        win = win[win["time_s"] <= t_to]
    return events, win, summary
