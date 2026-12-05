"""Helpers to download-check, inspect and catalogue video datasets (Checkpoint 3).

Nothing in this file invents annotations. Labels inferred from file names are always marked
with ``label_source="path_heuristic"`` so they can be reviewed and corrected by a human.
"""
from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Iterable, Optional, Sequence, Union

import cv2
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]
VIDEO_EXTS = (".mp4", ".avi", ".mov", ".mkv", ".m4v")


# --------------------------------------------------------------------------- files
def file_md5(path: PathLike, chunk_size: int = 1 << 20) -> str:
    """MD5 of a file (used to confirm a big download is complete and not corrupted)."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def list_files(root: PathLike, exts: Optional[Iterable[str]] = None) -> list[Path]:
    """All files under ``root`` (sorted). ``exts`` e.g. ``(".mp4",)``; None means every file."""
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"Folder does not exist: {root}")
    wanted = {e.lower() for e in exts} if exts else None
    files = [p for p in root.rglob("*") if p.is_file() and (wanted is None or p.suffix.lower() in wanted)]
    return sorted(files)


def extension_counts(root: PathLike) -> dict[str, int]:
    """How many files of each extension exist under ``root``."""
    counts: dict[str, int] = {}
    for p in list_files(root):
        key = p.suffix.lower() or "<none>"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def tree_summary(root: PathLike, max_depth: int = 3, max_children: int = 12) -> str:
    """Printable folder tree. Long folders are truncated so the output stays readable."""
    root = Path(root)
    lines = [f"{root}/"]

    def walk(folder: Path, prefix: str, depth: int) -> None:
        if depth > max_depth:
            return
        children = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        shown = children[:max_children]
        for child in shown:
            suffix = "/" if child.is_dir() else ""
            lines.append(f"{prefix}|-- {child.name}{suffix}")
            if child.is_dir():
                walk(child, prefix + "|   ", depth + 1)
        if len(children) > len(shown):
            lines.append(f"{prefix}|-- ... (+{len(children) - len(shown)} more)")

    walk(root, "", 1)
    return "\n".join(lines)


# --------------------------------------------------------------------------- video
def probe_video(path: PathLike) -> dict:
    """Read basic properties of a video. Never raises: failures are reported in the result."""
    path = Path(path)
    info = {"path": str(path), "readable": False, "n_frames": 0, "fps": 0.0,
            "width": 0, "height": 0, "duration_s": 0.0, "error": ""}
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            info["error"] = "cannot open"
            return info
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        ok, frame = cap.read()                       # the first frame must really decode
        if not ok or frame is None:
            info["error"] = "cannot decode first frame"
            return info
        if w == 0 or h == 0:
            h, w = frame.shape[:2]
        info.update(readable=True, n_frames=n, fps=fps, width=w, height=h,
                    duration_s=(n / fps) if fps > 0 and n > 0 else 0.0)
        return info
    except Exception as exc:  # pragma: no cover - defensive
        info["error"] = f"{type(exc).__name__}: {exc}"
        return info
    finally:
        cap.release()


def sample_frames(path: PathLike, n: int = 6) -> list[np.ndarray]:
    """``n`` RGB frames evenly spread over the video (empty list if unreadable)."""
    cap = cv2.VideoCapture(str(path))
    frames: list[np.ndarray] = []
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if not cap.isOpened() or total <= 0 or n <= 0:
            return frames
        for idx in np.linspace(0, max(total - 1, 0), num=n).astype(int):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if ok and frame is not None:
                frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return frames
    finally:
        cap.release()


def make_montage(frames: Sequence[np.ndarray], cols: int = 3, width: int = 420) -> Optional[np.ndarray]:
    """Tile frames into one RGB image (for a quick look in a notebook)."""
    if not frames:
        return None
    tiles = []
    for fr in frames:
        h, w = fr.shape[:2]
        tiles.append(cv2.resize(fr, (width, max(1, int(h * width / w)))))
    th, tw = tiles[0].shape[:2]
    rows = []
    for i in range(0, len(tiles), cols):
        row = tiles[i:i + cols]
        while len(row) < cols:
            row.append(np.zeros((th, tw, 3), dtype=np.uint8))
        rows.append(np.hstack(row))
    return np.vstack(rows)


# --------------------------------------------------------------------------- label heuristics
_NEG_TOKENS = ("no-fall", "no_fall", "nofall", "non-fall", "non_fall", "adl", "normal", "daily")
_GROUP_RE = re.compile(r"(?:subject|subj|sub|person|participant)[ _\-]?0*(\d+)", re.IGNORECASE)


def infer_label_from_path(rel_path: PathLike) -> tuple[str, str]:
    """Guess ``fall`` / ``adl`` from folder or file names.

    Returns ``(label, source)``. If nothing matches, ``("unknown", "none")``.
    This is a HEURISTIC. A human must confirm it against the dataset documentation.
    """
    text = str(rel_path).lower().replace("\\", "/")
    if any(tok in text for tok in _NEG_TOKENS):
        return "adl", "path_heuristic"
    if "fall" in text:
        return "fall", "path_heuristic"
    return "unknown", "none"


def infer_group_from_path(rel_path: PathLike) -> str:
    """Guess the subject / recording group (needed to avoid leakage when splitting)."""
    m = _GROUP_RE.search(str(rel_path).replace("\\", "/"))
    return f"subject_{int(m.group(1))}" if m else "unknown"


def match_annotation_files(video_path: Path, csv_index: dict[str, list[Path]]) -> str:
    """Find an annotation CSV with the same file name stem as the video, if any."""
    matches = csv_index.get(video_path.stem.lower(), [])
    if not matches:
        return ""
    same_dir = [m for m in matches if m.parent == video_path.parent]
    return str((same_dir or matches)[0])


def summarize_csv(path: PathLike, n_rows: int = 5) -> dict:
    """Describe an annotation CSV without assuming its structure."""
    try:
        df = pd.read_csv(path)
    except Exception as exc:
        return {"path": str(path), "ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"path": str(path), "ok": True, "n_rows": len(df), "columns": list(df.columns),
            "head": df.head(n_rows).to_string(index=False)}


# --------------------------------------------------------------------------- metadata table
METADATA_COLUMNS = ["video_path", "source_dataset", "label", "label_source", "group", "split",
                    "annotation_csv", "duration_s", "fps", "width", "height", "n_frames", "readable"]


def scan_videos(root: PathLike, source_dataset: str, exts: Iterable[str] = VIDEO_EXTS) -> pd.DataFrame:
    """Build the metadata table of every video under ``root``.

    ``video_path`` is stored relative to ``root`` so the table stays valid on any machine.
    ``split`` starts as ``unassigned``; assign it deliberately with :func:`assign_split`.
    """
    root = Path(root)
    videos = list_files(root, exts)
    csvs = list_files(root, (".csv",))
    csv_index: dict[str, list[Path]] = {}
    for c in csvs:
        csv_index.setdefault(c.stem.lower(), []).append(c)

    rows = []
    for v in videos:
        rel = v.relative_to(root)
        label, label_source = infer_label_from_path(rel)
        info = probe_video(v)
        rows.append({
            "video_path": str(rel).replace("\\", "/"), "source_dataset": source_dataset,
            "label": label, "label_source": label_source, "group": infer_group_from_path(rel),
            "split": "unassigned", "annotation_csv": match_annotation_files(v, csv_index),
            "duration_s": round(info["duration_s"], 2), "fps": round(info["fps"], 2),
            "width": info["width"], "height": info["height"], "n_frames": info["n_frames"],
            "readable": info["readable"],
        })
    return pd.DataFrame(rows, columns=METADATA_COLUMNS)


def assign_split(df: pd.DataFrame, dev_groups: Sequence[str], test_groups: Sequence[str]) -> pd.DataFrame:
    """Assign ``dev`` / ``test`` by GROUP (subject/session), never by individual video or frame.

    Raises ValueError if a group is listed for both roles, so leakage cannot happen silently.
    Videos whose group is in neither list stay ``unassigned``.
    """
    overlap = set(dev_groups) & set(test_groups)
    if overlap:
        raise ValueError(f"Groups cannot be in both dev and test: {sorted(overlap)}")
    out = df.copy()
    out["split"] = "unassigned"
    out.loc[out["group"].isin(dev_groups), "split"] = "dev"
    out.loc[out["group"].isin(test_groups), "split"] = "test"
    unknown = out[(out["group"] == "unknown")]
    if len(unknown):
        logger.warning("%d videos have an unknown group and stay 'unassigned'", len(unknown))
    return out


def metadata_report(df: pd.DataFrame) -> str:
    """Human-readable summary used as the 'is the table sane?' check."""
    if df.empty:
        return "No videos found."
    lines = [f"videos: {len(df)}  | unreadable: {int((~df['readable']).sum())}",
             f"total duration: {df['duration_s'].sum() / 60:.1f} min",
             "labels:\n" + df["label"].value_counts().to_string(),
             "groups:\n" + df["group"].value_counts().to_string(),
             "resolutions:\n" + (df["width"].astype(str) + "x" + df["height"].astype(str)).value_counts().to_string(),
             "fps:\n" + df["fps"].round(1).value_counts().to_string()]
    return "\n".join(lines)
