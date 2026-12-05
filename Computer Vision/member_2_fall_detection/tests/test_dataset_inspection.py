"""Tests for src/dataset_inspection.py. Run with:  python -m pytest member_2_fall_detection/tests -q

The tests create tiny synthetic videos, so no dataset download is needed.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import dataset_inspection as di  # noqa: E402
from src.project_paths import get_paths  # noqa: E402


def _write_video(path: Path, n_frames: int = 10, fps: int = 10, size=(64, 48)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    assert writer.isOpened(), "OpenCV could not create a test video"
    for i in range(n_frames):
        frame = np.full((size[1], size[0], 3), i * 20 % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()


@pytest.fixture()
def dataset(tmp_path: Path) -> Path:
    root = tmp_path / "ds"
    _write_video(root / "Subject_1" / "Fall" / "clip_a.mp4")
    _write_video(root / "Subject_1" / "ADL" / "clip_b.mp4")
    _write_video(root / "Subject_2" / "Fall" / "clip_c.mp4")
    _write_video(root / "misc" / "clip_d.mp4")
    (root / "Subject_1" / "Fall" / "clip_a.csv").write_text("class,start,end\nfall,1,2\n")
    return root


def test_probe_video_reads_properties(dataset: Path):
    info = di.probe_video(dataset / "Subject_1" / "Fall" / "clip_a.mp4")
    assert info["readable"] is True
    assert (info["width"], info["height"]) == (64, 48)
    assert info["fps"] == pytest.approx(10, abs=0.5)
    assert info["n_frames"] == 10


def test_probe_video_missing_and_corrupt_do_not_raise(tmp_path: Path):
    missing = di.probe_video(tmp_path / "nope.mp4")
    assert missing["readable"] is False and missing["error"]
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"this is not a video")
    assert di.probe_video(bad)["readable"] is False


def test_infer_label_handles_negative_words_before_fall():
    assert di.infer_label_from_path("Subject_1/Fall/a.mp4") == ("fall", "path_heuristic")
    assert di.infer_label_from_path("Subject_1/ADL/a.mp4") == ("adl", "path_heuristic")
    assert di.infer_label_from_path("x/no-fall/a.mp4")[0] == "adl"       # contains the word 'fall'
    assert di.infer_label_from_path("misc/a.mp4") == ("unknown", "none")


def test_infer_group():
    assert di.infer_group_from_path("Subject_3/Fall/a.mp4") == "subject_3"
    assert di.infer_group_from_path("sub02/a.mp4") == "subject_2"
    assert di.infer_group_from_path("misc/a.mp4") == "unknown"


def test_scan_videos_builds_table(dataset: Path):
    df = di.scan_videos(dataset, "synthetic")
    assert list(df.columns) == di.METADATA_COLUMNS
    assert len(df) == 4 and df["readable"].all()
    assert set(df["split"]) == {"unassigned"}
    row = df[df["video_path"].str.endswith("clip_a.mp4")].iloc[0]
    assert row["label"] == "fall" and row["group"] == "subject_1"
    assert row["annotation_csv"].endswith("clip_a.csv")
    assert df[df["video_path"].str.endswith("clip_d.mp4")].iloc[0]["label"] == "unknown"


def test_assign_split_by_group_and_leakage_guard(dataset: Path):
    df = di.scan_videos(dataset, "synthetic")
    out = di.assign_split(df, dev_groups=["subject_1"], test_groups=["subject_2"])
    assert set(out[out["group"] == "subject_1"]["split"]) == {"dev"}
    assert set(out[out["group"] == "subject_2"]["split"]) == {"test"}
    assert set(out[out["group"] == "unknown"]["split"]) == {"unassigned"}
    with pytest.raises(ValueError):
        di.assign_split(df, dev_groups=["subject_1"], test_groups=["subject_1"])


def test_montage_and_sample_frames(dataset: Path):
    frames = di.sample_frames(dataset / "Subject_1" / "Fall" / "clip_a.mp4", n=4)
    assert len(frames) == 4 and frames[0].shape == (48, 64, 3)
    montage = di.make_montage(frames, cols=2, width=32)
    assert montage is not None and montage.ndim == 3
    assert di.make_montage([]) is None
    assert di.sample_frames("does_not_exist.mp4") == []


def test_summarize_csv_and_tree_and_counts(dataset: Path):
    s = di.summarize_csv(dataset / "Subject_1" / "Fall" / "clip_a.csv")
    assert s["ok"] and s["columns"] == ["class", "start", "end"]
    assert di.summarize_csv(dataset / "missing.csv")["ok"] is False
    assert "Subject_1/" in di.tree_summary(dataset)
    assert di.extension_counts(dataset)[".mp4"] == 4
    with pytest.raises(FileNotFoundError):
        di.list_files(dataset / "nope")


def test_md5_and_metadata_report(dataset: Path, tmp_path: Path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"hello")
    assert di.file_md5(f) == "5d41402abc4b2a76b9719d911017c592"
    report = di.metadata_report(di.scan_videos(dataset, "synthetic"))
    assert "videos: 4" in report and "unreadable: 0" in report
    assert di.metadata_report(di.scan_videos(dataset / "Subject_2", "x")).startswith("videos: 1")


def test_project_paths(tmp_path: Path):
    p = get_paths(tmp_path / "drive", tmp_path / "local")
    p.make_dirs()
    assert p.code_dir == tmp_path / "drive" / "member_2_fall_detection"
    assert p.metadata_csv.parent.exists() and p.weights_dir.exists() and p.gmdcsa_zip.parent.exists()
