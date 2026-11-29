"""Freezing the detector settings and the ONE-TIME evaluation on the untouched test subject (Checkpoint 8, part 2).

Protection against fooling ourselves:
* ``freeze_config`` writes the settings to a file and records its SHA-256. It refuses to overwrite an existing file.
* ``run_final_test`` works only on rows whose split is 'test', needs the frozen file, and writes a flag file with the
  checksum. A second run is refused (unless ``force=True``, which breaks the protocol and is recorded in the report).
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import hashlib
import json
from pathlib import Path
from typing import Mapping, Optional, Union

import pandas as pd
import yaml

from .dev_replay import tail
from .fall_detector import replay_video, started
from .metrics import MatchRules, evaluate_videos, summarize_events
from .person_association import AssociationConfig
from .temporal_analyzer import DetectionConfig
from .video_processor import stride_for_target_fps

PathLike = Union[str, Path]


def _sha256(path: PathLike) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze_config(cfg: DetectionConfig, assoc_cfg: AssociationConfig, path: PathLike, notes: Optional[Mapping] = None) -> str:
    """Write the frozen settings. Returns the SHA-256 of the written file. Refuses to overwrite."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} already exists: a frozen configuration is never overwritten")
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"frozen_at_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), "notes": dict(notes or {}),
           "detection": dataclasses.asdict(cfg), "association": dataclasses.asdict(assoc_cfg)}
    path.write_text(yaml.safe_dump(doc, sort_keys=True), encoding="utf-8")
    return _sha256(path)


def load_frozen(path: PathLike) -> tuple[DetectionConfig, AssociationConfig, str]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Frozen configuration not found: {path}")
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return DetectionConfig.from_dict(doc["detection"]), AssociationConfig.from_dict(doc["association"]), _sha256(path)


def replay_start_times(rows: pd.DataFrame, obs: Mapping[str, pd.DataFrame], cfg: DetectionConfig, assoc_cfg: AssociationConfig,
                       target_fps: Optional[float] = 15) -> pd.DataFrame:
    """Add a ``start_times`` list (seconds of every ``started`` event) to each video row. No split restriction here."""
    out = rows.copy()
    times = []
    for _, r in rows.iterrows():
        stride = stride_for_target_fps(r["fps"], target_fps)
        events, _ = replay_video(obs[r["video_path"]], float(r["fps"]), int(r["n_frames"]), stride, cfg, assoc_cfg)
        times.append([e.time_s for e in started(events)])
    out["start_times"] = times
    out["video"] = out["video_path"].map(tail)
    return out


def run_final_test(test_rows: pd.DataFrame, obs: Mapping[str, pd.DataFrame], frozen_path: PathLike, flag_path: PathLike,
                   target_fps: Optional[float] = 15, rules: MatchRules = MatchRules(), observable: Optional[Mapping[str, bool]] = None,
                   force: bool = False) -> tuple[pd.DataFrame, dict]:
    """The one-time test. Returns (per-video results, summary)."""
    if (test_rows["split"] != "test").any():
        raise ValueError("The final test accepts only videos of the test split")
    flag_path = Path(flag_path)
    if flag_path.exists() and not force:
        raise RuntimeError(f"The final test was already run ({flag_path}). Running it again would defeat its purpose.")
    cfg, assoc_cfg, sha = load_frozen(frozen_path)
    videos = replay_start_times(test_rows, obs, cfg, assoc_cfg, target_fps)
    videos["observable"] = videos["video"].map(lambda v: (observable or {}).get(v, float("nan")))
    per_video = evaluate_videos(videos, rules)
    summary = summarize_events(per_video)
    flag = {"run_at_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), "frozen_sha256": sha,
            "forced_rerun": bool(force and flag_path.exists()), "videos": len(per_video), "rules": dataclasses.asdict(rules),
            "summary": {k: (None if isinstance(v, float) and v != v else (v.item() if hasattr(v, "item") else v)) for k, v in summary.items()}}
    flag_path.parent.mkdir(parents=True, exist_ok=True)
    flag_path.write_text(json.dumps(flag, indent=2), encoding="utf-8")
    return per_video, summary


def fall_interval_coverage(df_obs: pd.DataFrame, fps: float, stride: int, fall_start: float, fall_end: float) -> float:
    """Share of the sampled frames inside the annotated fall interval in which a person was found (0..1).
    A fall is called 'observable' if this is at least 0.5. It depends only on detections, never on the fall rules."""
    if not (fall_start == fall_start and fall_end == fall_end) or fall_end <= fall_start or fps <= 0:
        return float("nan")
    seen = 0
    if len(df_obs):
        seen = df_obs[(df_obs["time_s"] >= fall_start) & (df_obs["time_s"] <= fall_end)]["frame_index"].nunique()
    need = max(int(round((fall_end - fall_start) * fps / max(stride, 1))), 1)
    return min(seen / need, 1.0)
