"""Reading video frames, running the pose estimator over a video, and writing annotated output."""
from __future__ import annotations

import logging
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional, Union

import cv2
import numpy as np
import pandas as pd

from .coco_keypoints import FALL_KEYPOINTS, KEYPOINT_NAMES
from .pose_estimator import PoseEstimator
from .visualization import draw_pose, put_label

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]


@dataclass
class FrameInfo:
    index: int          # 0-based frame number in the original video
    time_s: float       # index / fps (NaN if the file reports no fps)
    frame: np.ndarray   # BGR image, shape (H, W, 3)


def iter_video_frames(path: PathLike, stride: int = 1, max_frames: Optional[int] = None) -> Iterator[FrameInfo]:
    """Yield frames one by one. Always releases the file, even if the caller stops early.

    Raises FileNotFoundError / ValueError for a missing or unreadable file (the caller decides what to do).
    A read failure in the middle of the file simply ends the iteration (with a log message).
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    if stride < 1:
        raise ValueError("stride must be >= 1")
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError(f"Cannot open video: {path}")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        index, yielded = 0, 0
        while True:
            if max_frames is not None and yielded >= max_frames:
                break
            if index % stride != 0:
                if not cap.grab():
                    break
                index += 1
                continue
            ok, frame = cap.read()
            if not ok or frame is None:
                if index == 0:
                    logger.warning("No frame could be read from %s", path)
                break
            yield FrameInfo(index, index / fps if fps > 0 else float("nan"), frame)
            yielded += 1
            index += 1
    finally:
        cap.release()


def stride_for_target_fps(source_fps: float, target_fps: Optional[float]) -> int:
    """Frame stride that brings ``source_fps`` close to ``target_fps`` (1 = use every frame)."""
    if not target_fps or target_fps <= 0 or not source_fps or source_fps <= 0:
        return 1
    return max(1, int(round(source_fps / target_fps)))


class VideoSink:
    """Context manager that writes BGR frames to an mp4 file and always closes it."""

    def __init__(self, path: PathLike, fps: float, size: tuple[int, int]) -> None:
        self.path, self.fps, self.size = Path(path), float(fps) if fps and fps > 0 else 25.0, size
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._writer: Optional[cv2.VideoWriter] = None

    def __enter__(self) -> "VideoSink":
        self._writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, self.size)
        if not self._writer.isOpened():
            raise RuntimeError(f"Cannot create output video {self.path}")
        return self

    def write(self, frame: np.ndarray) -> None:
        if self._writer is not None:
            self._writer.write(frame)

    def __exit__(self, *exc) -> None:
        if self._writer is not None:
            self._writer.release()


def to_h264(src: PathLike, dst: PathLike) -> bool:
    """Re-encode to H.264 so the video plays inside a browser/Colab. Returns True on success."""
    try:
        out = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vcodec", "libx264",
                              "-pix_fmt", "yuv420p", str(dst)], capture_output=True, text=True)
    except FileNotFoundError:
        logger.warning("ffmpeg not found")
        return False
    if out.returncode != 0:
        logger.warning("ffmpeg failed: %s", out.stderr[:300])
    return out.returncode == 0 and Path(dst).exists()


def run_pose_on_video(path: PathLike, estimator: PoseEstimator, out_path: Optional[PathLike] = None, stride: int = 1,
                      max_frames: Optional[int] = None, show_conf: bool = False) -> tuple[pd.DataFrame, dict]:
    """Run pose estimation over a video.

    Returns ``(rows, stats)``. ``rows`` has one line per detected person per frame (useful for debugging
    and for the next checkpoints). ``stats`` has speed and coverage numbers. If ``out_path`` is given, an
    annotated video is written. Note: the speed measured here is OFFLINE video processing speed
    (inference + drawing + writing), not real-time camera performance.
    """
    estimator.reset()
    rows: list[dict] = []
    frames_done = frames_with_person = 0
    sink: Optional[VideoSink] = None
    t0 = time.perf_counter()
    try:
        for fi in iter_video_frames(path, stride=stride, max_frames=max_frames):
            persons = estimator.infer(fi.frame)
            frames_done += 1
            frames_with_person += int(len(persons) > 0)
            for j, p in enumerate(persons):
                row = {"frame_index": fi.index, "time_s": fi.time_s, "person_idx": j, "track_id": p.track_id,
                       "box_conf": p.box_conf, "x1": float(p.box_xyxy[0]), "y1": float(p.box_xyxy[1]),
                       "x2": float(p.box_xyxy[2]), "y2": float(p.box_xyxy[3]), "n_conf_kp": p.n_confident(0.5)}
                for k in FALL_KEYPOINTS:
                    row[f"conf_{KEYPOINT_NAMES[k]}"] = float(p.keypoints_conf[k])
                rows.append(row)
            if out_path is not None:
                if sink is None:
                    h, w = fi.frame.shape[:2]
                    cap = cv2.VideoCapture(str(path))
                    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                    cap.release()
                    sink = VideoSink(out_path, (src_fps / stride) if src_fps > 0 else 25.0, (w, h)).__enter__()
                annotated = draw_pose(fi.frame.copy(), persons, show_conf=show_conf)
                put_label(annotated, f"frame {fi.index}  t={fi.time_s:.2f}s  people={len(persons)}", (8, 22))
                sink.write(annotated)
    finally:
        if sink is not None:
            sink.__exit__(None, None, None)
    elapsed = time.perf_counter() - t0
    stats = {"frames_processed": frames_done, "frames_with_person": frames_with_person,
             "elapsed_s": round(elapsed, 3), "processing_fps": round(frames_done / elapsed, 2) if elapsed > 0 else 0.0,
             "out_path": str(out_path) if out_path else ""}
    return pd.DataFrame(rows), stats
