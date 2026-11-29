"""Parse the GMDCSA-24 annotation CSVs (one ADL.csv and one Fall.csv per subject).

Each row describes one video. The ``Classes`` column is free text such as
``Falling (SW)[3.4 to 6]; Sitting[0 to 3.4]``: activity name and a [start to end] interval in SECONDS.
We keep the text exactly as written (``classes_raw``) and add parsed intervals next to it.
The meaning of the suffix in ``Falling (SW)`` is not documented in what we read, so we never interpret it.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Union

import pandas as pd

from .dataset_inspection import infer_group_from_path, list_files

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]

# "Label[a to b]". A missing "to" ("[2.3 6]", seen once in the real files) is accepted and flagged as repaired.
_INTERVAL_RE = re.compile(r"([A-Za-z][A-Za-z0-9 ()/&,.'\-]*?)\s*\[\s*(\d*\.?\d+)(?:\s*(to|-|\u2013|\u2014)\s*|\s+)(\d*\.?\d+)\s*\]")


@dataclass(frozen=True)
class Interval:
    label: str
    start_s: float
    end_s: float
    repaired: bool = False      # True when the text was not in the standard "[a to b]" form

    @property
    def valid(self) -> bool:
        return self.end_s >= self.start_s >= 0


def parse_classes(text: object) -> list[Interval]:
    """'Falling (SW)[3.4 to 6]; Sitting [0 to 3.4]' -> [Interval('Falling (SW)', 3.4, 6.0), ...].

    Tolerates stray characters seen in the real files (':;' , extra spaces, trailing ';').
    Returns an empty list for empty or unparseable text (the caller can then flag the row).
    """
    if not isinstance(text, str):
        return []
    return [Interval(m.group(1).strip(), float(m.group(2)), float(m.group(4)), repaired=(m.group(3) or "").lower() != "to")
            for m in _INTERVAL_RE.finditer(text)]


def fall_labels_without_interval(text: object) -> list[str]:
    """Fall labels written without any [start to end] part, e.g. 'Falling (FW); Sitting[0 to 1.7]' -> ['Falling (FW)'].

    We never invent a time for them: the video is known to contain a fall, but its onset is unknown.
    """
    if not isinstance(text, str):
        return []
    return [seg.strip() for seg in text.split(";") if seg.strip() and "[" not in seg and is_fall_label(seg)]


def is_fall_label(label: str) -> bool:
    return label.strip().lower().startswith("fall")


def load_annotations(root: PathLike) -> pd.DataFrame:
    """Read every ``ADL.csv`` / ``Fall.csv`` under ``root`` into one table (one row per video)."""
    root = Path(root)
    rows: list[dict] = []
    for csv_path in list_files(root, (".csv",)):
        kind = csv_path.stem.strip().lower()
        if kind not in ("adl", "fall"):
            continue
        df = pd.read_csv(csv_path)
        df.columns = [str(c).strip() for c in df.columns]         # the real files have ' Classes' with a leading space
        rel_dir = csv_path.parent.relative_to(root)
        for _, r in df.iterrows():
            name = str(r.get("File Name", "")).strip()
            if not name or name.lower() == "nan":
                continue
            intervals = parse_classes(r.get("Classes"))
            falls = [iv for iv in intervals if is_fall_label(iv.label)]
            rows.append({
                "video_path": f"{rel_dir.as_posix()}/{csv_path.stem.strip()}/{name}",
                "group": infer_group_from_path(rel_dir), "kind": kind, "file_name": name,
                "length_s": pd.to_numeric(r.get("Length (seconds)"), errors="coerce"),
                "time_of_recording": r.get("Time of Recording"), "attire": r.get("Attire"),
                "description": r.get("Description"), "classes_raw": r.get("Classes"),
                "intervals_json": json.dumps([[iv.label, iv.start_s, iv.end_s] for iv in intervals]),
                "n_intervals": len(intervals),
                "fall_start_s": falls[0].start_s if falls else float("nan"),
                "fall_end_s": falls[0].end_s if falls else float("nan"),
                "has_fall_interval": bool(falls),
                "fall_label_without_interval": bool(fall_labels_without_interval(r.get("Classes"))) and not falls,
                "n_repaired_intervals": sum(iv.repaired for iv in intervals),
            })
    return pd.DataFrame(rows)


def attach_annotations(meta: pd.DataFrame, ann: pd.DataFrame) -> pd.DataFrame:
    """Join annotations to the video metadata table by (case-insensitive) relative path."""
    meta = meta.copy()
    ann = ann.copy()
    meta["_key"] = meta["video_path"].str.lower().str.replace("\\", "/", regex=False)
    ann["_key"] = ann["video_path"].str.lower()
    # the zip adds a top-level folder: match on the path TAIL "subject n/adl|fall/file"
    ann_tail = ann.assign(_key=ann["_key"].str.extract(r"(subject[^/]*/[^/]+/[^/]+)$", expand=False))
    meta["_tail"] = meta["_key"].str.extract(r"(subject[^/]*/[^/]+/[^/]+)$", expand=False)
    cols = ["_key", "kind", "length_s", "time_of_recording", "attire", "description", "classes_raw", "intervals_json",
            "n_intervals", "fall_start_s", "fall_end_s", "has_fall_interval", "fall_label_without_interval",
            "n_repaired_intervals"]
    ann_tail = ann_tail[cols].rename(columns={"_key": "_tail"}).drop_duplicates("_tail")
    out = meta.merge(ann_tail, on="_tail", how="left").drop(columns=["_key", "_tail"])
    out["has_annotation"] = out["classes_raw"].notna()
    return out


def check_consistency(df: pd.DataFrame, max_length_diff_s: float = 1.5) -> dict:
    """Cross-checks between the folder-based label, the CSV and the real video length."""
    ann = df[df["has_annotation"]]
    return {
        "videos": len(df),
        "videos_without_annotation": int((~df["has_annotation"]).sum()),
        "label_vs_csv_kind_mismatch": int((ann["label"] != ann["kind"]).sum()),
        "fall_videos_without_fall_interval": int(((ann["kind"] == "fall") & (~ann["has_fall_interval"].astype(bool))).sum()),
        "fall_videos_with_fall_label_but_no_interval": int(ann["fall_label_without_interval"].astype(bool).sum()),
        "intervals_repaired_from_typos": int(ann["n_repaired_intervals"].sum()),
        "adl_videos_with_fall_interval": int(((ann["kind"] == "adl") & (ann["has_fall_interval"].astype(bool))).sum()),
        "videos_without_any_parsed_interval": int((ann["n_intervals"] == 0).sum()),
        "length_mismatch_over_threshold": int(((ann["length_s"] - ann["duration_s"]).abs() > max_length_diff_s).sum()),
    }


def interval_label_counts(ann: pd.DataFrame) -> pd.Series:
    """How often each activity label occurs (find every spelling used by the annotators)."""
    labels: list[str] = []
    for js in ann["intervals_json"]:
        labels += [x[0] for x in json.loads(js)]
    return pd.Series(labels).value_counts()
