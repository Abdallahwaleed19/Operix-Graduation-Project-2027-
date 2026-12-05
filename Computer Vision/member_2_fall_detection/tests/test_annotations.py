"""Tests for src/annotations.py using real example strings from the GMDCSA-24 CSV files."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import annotations as an  # noqa: E402
from src import dataset_inspection as di  # noqa: E402


def test_parse_real_strings():
    iv = an.parse_classes("Falling (SW)[3.4 to 6]; Sitting[0 to 3.4]")
    assert [(i.label, i.start_s, i.end_s) for i in iv] == [("Falling (SW)", 3.4, 6.0), ("Sitting", 0.0, 3.4)]
    iv = an.parse_classes("Falling (SW)[1.8 to 5]:; Walking[0 to 1.8]")              # stray ':' in the real file
    assert [i.label for i in iv] == ["Falling (SW)", "Walking"]
    iv = an.parse_classes("Sitting [0 to 7]; Standing [7.3 to 8.1]; Walking[8.1 to 11]")   # spaces before '['
    assert [(i.label, i.start_s, i.end_s) for i in iv] == [("Sitting", 0, 7), ("Standing", 7.3, 8.1), ("Walking", 8.1, 11)]
    assert [i.label for i in an.parse_classes("Drinking[10.5 to 11]; Sitting [0 to 11];")] == ["Drinking", "Sitting"]


def test_parse_bad_input():
    assert an.parse_classes(None) == [] and an.parse_classes(float("nan")) == [] and an.parse_classes("") == []
    assert an.parse_classes("no intervals here") == []
    assert not an.Interval("x", 5, 2).valid and an.Interval("x", 0, 2).valid


def test_is_fall_label():
    assert an.is_fall_label("Falling (SW)") and an.is_fall_label("fall") and not an.is_fall_label("Sleeping")


def _make_dataset(root: Path) -> Path:
    top = root / "ekramalam-GMDCSA24-5abac76"
    for kind, rows in (("Fall", [("01.mp4", 6, "Falling (SW)[3.4 to 6]; Sitting[0 to 3.4]"), ("02.mp4", 6, "Falling (SW)[1.9 to 6]; Sitting[0 to 1.9]")]),
                       ("ADL", [("01.mp4", 8, "Sitting[0 to 1]; Sleeping[2 to 8]")])):
        d = top / "Subject 1"
        (d / kind).mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"File Name": [r[0] for r in rows], "Length (seconds)": [r[1] for r in rows], "Time of Recording": "Day",
                      "Attire": "x", "Description": "d", " Classes": [r[2] for r in rows]}).to_csv(d / f"{kind}.csv", index=False)
    return top


def test_load_annotations_handles_leading_space_header(tmp_path: Path):
    top = _make_dataset(tmp_path)
    ann = an.load_annotations(tmp_path)
    assert len(ann) == 3 and set(ann["kind"]) == {"fall", "adl"}
    fall1 = ann[(ann["kind"] == "fall") & (ann["file_name"] == "01.mp4")].iloc[0]
    assert fall1["fall_start_s"] == 3.4 and fall1["fall_end_s"] == 6.0 and fall1["has_fall_interval"]
    assert fall1["video_path"] == "ekramalam-GMDCSA24-5abac76/Subject 1/Fall/01.mp4"
    adl = ann[ann["kind"] == "adl"].iloc[0]
    assert not adl["has_fall_interval"] and adl["fall_start_s"] != adl["fall_start_s"]      # NaN
    counts = an.interval_label_counts(ann)
    assert counts["Falling (SW)"] == 2 and counts["Sitting"] == 3
    assert top.exists()


def test_attach_and_consistency(tmp_path: Path):
    _make_dataset(tmp_path)
    ann = an.load_annotations(tmp_path)
    meta = pd.DataFrame({
        "video_path": ["ekramalam-GMDCSA24-5abac76/Subject 1/Fall/01.mp4", "ekramalam-GMDCSA24-5abac76/Subject 1/ADL/01.mp4",
                       "ekramalam-GMDCSA24-5abac76/Subject 1/ADL/99.mp4"],
        "label": ["fall", "adl", "adl"], "duration_s": [6.1, 8.3, 5.0]})
    out = an.attach_annotations(meta, ann)
    assert out["has_annotation"].tolist() == [True, True, False]
    report = an.check_consistency(out)
    assert report["videos_without_annotation"] == 1 and report["label_vs_csv_kind_mismatch"] == 0
    assert report["fall_videos_without_fall_interval"] == 0 and report["length_mismatch_over_threshold"] == 0


def test_missing_to_is_repaired_and_flagged():
    iv = an.parse_classes("Falling (BW)[2.3 6]; Sitting[0 to 2]")            # real typo in Subject 4/Fall/09
    assert [(i.label, i.start_s, i.end_s, i.repaired) for i in iv] == [("Falling (BW)", 2.3, 6.0, True), ("Sitting", 0.0, 2.0, False)]
    assert an.parse_classes("Falling[1-3]")[0].repaired and not an.parse_classes("Falling[1 to 3]")[0].repaired
    assert an.parse_classes("Sitting[23]") == []                                # one number is not an interval


def test_fall_label_without_interval_is_flagged_not_invented():
    assert an.fall_labels_without_interval("Falling (FW); Sitting[0 to 1.7]") == ["Falling (FW)"]    # real: Subject 4/Fall/15
    assert an.fall_labels_without_interval("Falling (SW)[3.4 to 6]; Sitting[0 to 3.4]") == []
    assert an.fall_labels_without_interval(None) == [] and an.fall_labels_without_interval("Sitting[0 to 1]") == []
    assert [i.label for i in an.parse_classes("Falling (FW); Sitting[0 to 1.7]")] == ["Sitting"]


def test_load_annotations_flags_unusual_rows(tmp_path: Path):
    d = tmp_path / "top" / "Subject 4"
    (d / "Fall").mkdir(parents=True)
    pd.DataFrame({"File Name": ["09.mp4", "15.mp4"], "Length (seconds)": [6, 5], " Classes": ["Falling (BW)[2.3 6]; Sitting[0 to 2]", "Falling (FW); Sitting[0 to 1.7]"]}
                 ).to_csv(d / "Fall.csv", index=False)
    ann = an.load_annotations(tmp_path)
    r9, r15 = ann[ann["file_name"] == "09.mp4"].iloc[0], ann[ann["file_name"] == "15.mp4"].iloc[0]
    assert r9["has_fall_interval"] and r9["fall_start_s"] == 2.3 and r9["n_repaired_intervals"] == 1 and not r9["fall_label_without_interval"]
    assert not r15["has_fall_interval"] and r15["fall_label_without_interval"] and r15["fall_start_s"] != r15["fall_start_s"]
