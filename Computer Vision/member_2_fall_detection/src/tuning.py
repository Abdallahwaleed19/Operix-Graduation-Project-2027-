"""Dev-only threshold search (Checkpoint 8, part 1).

* Only DEVELOPMENT videos are ever evaluated (``run_dev_replay`` refuses the test subject).
* Besides the overall result, every configuration gets per-subject numbers (recall and false-alarm rate for each dev
  subject). A setting that works for one subject only is not trusted: look at ``worst_subject_*``.
* Nothing is frozen here. The final choice is made by a person, with a stated false-alarm budget.
"""
from __future__ import annotations

import dataclasses
import itertools
from typing import Callable, Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from .dev_replay import run_dev_replay, summarize, tail
from .person_association import AssociationConfig
from .temporal_analyzer import DetectionConfig


def grid_configs(base: DetectionConfig, grid: Mapping[str, Sequence]) -> list[tuple[dict, DetectionConfig]]:
    """All combinations of ``grid`` applied to ``base``. Combinations that violate the config rules are skipped."""
    keys = list(grid)
    out = []
    for values in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, values))
        try:
            out.append((params, dataclasses.replace(base, **params)))
        except ValueError:
            continue
    return out


def evaluate_configs(dev: pd.DataFrame, obs: Mapping[str, pd.DataFrame], configs: Sequence[tuple[dict, DetectionConfig]],
                     assoc_cfg: Optional[AssociationConfig] = None, target_fps: Optional[float] = 15,
                     observable: Optional[Mapping[str, bool]] = None, progress: Optional[Callable] = None) -> pd.DataFrame:
    """One row per configuration: overall and per-subject results."""
    group_of = dict(zip(dev["video_path"].map(tail), dev["group"]))
    items = progress(configs) if progress else configs
    rows = []
    for params, cfg in items:
        res = run_dev_replay(dev, obs, cfg, assoc_cfg, target_fps, observable)
        s = summarize(res)
        res = res.assign(group=res["video"].map(group_of))
        row = dict(params)
        row.update(detected=s["detected"], recall=s["video recall"], recall_observable=s["recall (observable falls)"],
                   fa_events=s["false alarm events"], adl_fa_videos=s["ADL videos with a false alarm"],
                   adl_fa_rate=round(s["ADL videos with a false alarm"] / max(s["ADL videos"], 1), 3),
                   median_latency_s=s["median latency (s)"])
        rec, far = [], []
        for g in sorted(res["group"].dropna().unique()):
            fg, ag = res[(res["group"] == g) & (res["kind"] == "fall")], res[(res["group"] == g) & (res["kind"] == "adl")]
            if len(fg):
                row[f"recall_{g}"] = round(float(fg["detected"].mean()), 3)
                rec.append(row[f"recall_{g}"])
            if len(ag):
                row[f"fa_rate_{g}"] = round(float((ag["false_events"] > 0).mean()), 3)
                far.append(row[f"fa_rate_{g}"])
        row["worst_subject_recall"] = min(rec) if rec else np.nan
        row["worst_subject_fa_rate"] = max(far) if far else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def pareto_front(df: pd.DataFrame, maximize: str = "recall", minimize: str = "adl_fa_rate") -> pd.DataFrame:
    """Rows that no other row beats on both axes (higher ``maximize`` AND lower-or-equal ``minimize``)."""
    keep = []
    for i, r in df.iterrows():
        dominated = ((df[maximize] >= r[maximize]) & (df[minimize] <= r[minimize]) &
                     ((df[maximize] > r[maximize]) | (df[minimize] < r[minimize]))).any()
        if not dominated:
            keep.append(i)
    return df.loc[keep].sort_values([minimize, maximize], ascending=[True, False]).drop_duplicates([maximize, minimize])


def pick_config(df: pd.DataFrame, max_adl_fa_videos: int) -> Optional[pd.Series]:
    """Best configuration within a false-alarm budget (number of daily-activity videos with a false alarm).

    Order: highest recall, then fewest false-alarm videos, then lowest median latency. ``None`` if nothing fits.
    """
    ok = df[df["adl_fa_videos"] <= max_adl_fa_videos]
    if ok.empty:
        return None
    return ok.sort_values(["recall", "adl_fa_videos", "median_latency_s"], ascending=[False, True, True]).iloc[0]
