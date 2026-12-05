"""Thin, testable wrapper around an Ultralytics YOLO pose model.

The wrapper turns the library's result object into plain NumPy data (``PersonPose``) so the
rest of our code never depends on Ultralytics classes. The model object is injected, which lets
unit tests run with a fake model (no GPU, no download).
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

import numpy as np

from .coco_keypoints import NUM_KEYPOINTS

logger = logging.getLogger(__name__)

POSE_WEIGHTS_NAME = "yolo26n-pose.pt"      # verified in the official Ultralytics YOLO26 pose table


@dataclass
class PersonPose:
    """One detected person in one frame. All coordinates are pixels in the ORIGINAL frame."""
    box_xyxy: np.ndarray            # (4,)  x1, y1, x2, y2
    box_conf: float                 # detection confidence 0..1
    keypoints_xy: np.ndarray        # (17, 2)
    keypoints_conf: np.ndarray      # (17,) confidence 0..1 per keypoint
    track_id: Optional[int] = None  # only set when the tracker is enabled (local to this session)

    def n_confident(self, threshold: float = 0.5) -> int:
        return int((self.keypoints_conf >= threshold).sum())


def _to_numpy(x: Any) -> np.ndarray:
    """Torch tensor or array-like -> float32 NumPy array on the CPU."""
    if hasattr(x, "cpu"):
        x = x.cpu().numpy()
    return np.asarray(x, dtype=np.float32)


def load_pose_model(weights_dir: Union[str, Path], name: str = POSE_WEIGHTS_NAME) -> Any:
    """Load the pretrained pose model, keeping the weights file in ``weights_dir`` (Drive).

    First call: Ultralytics downloads the official weights. We run it inside ``weights_dir`` so the
    file lands there and is reused in later sessions. Weights are never committed to Git.
    """
    from ultralytics import YOLO          # imported here so tests do not need the package

    weights_dir = Path(weights_dir)
    weights_dir.mkdir(parents=True, exist_ok=True)
    target = weights_dir / name
    if target.exists():
        return YOLO(str(target))
    old_cwd = os.getcwd()
    try:
        os.chdir(weights_dir)
        model = YOLO(name)                # downloads into the current directory
    finally:
        os.chdir(old_cwd)
    return model


def validate_frame(frame: Any) -> bool:
    """A usable frame is a non-empty uint8 image array of shape (H, W, 3)."""
    return (isinstance(frame, np.ndarray) and frame.ndim == 3 and frame.shape[2] == 3
            and frame.shape[0] > 0 and frame.shape[1] > 0 and frame.dtype == np.uint8)


def validate_pose(person: PersonPose, frame_shape: tuple[int, int], tol: float = 5.0) -> list[str]:
    """Return a list of problems (empty list = valid). Used by tests and by the notebook."""
    problems: list[str] = []
    h, w = frame_shape[:2]
    if person.keypoints_xy.shape != (NUM_KEYPOINTS, 2):
        problems.append(f"keypoints_xy shape {person.keypoints_xy.shape}")
    if person.keypoints_conf.shape != (NUM_KEYPOINTS,):
        problems.append(f"keypoints_conf shape {person.keypoints_conf.shape}")
    if person.box_xyxy.shape != (4,):
        problems.append(f"box shape {person.box_xyxy.shape}")
    if problems:
        return problems
    if not np.isfinite(person.keypoints_xy).all():
        problems.append("non-finite keypoint coordinates")
    if not np.isfinite(person.keypoints_conf).all() or person.keypoints_conf.min() < -1e-6 \
            or person.keypoints_conf.max() > 1 + 1e-6:
        problems.append("keypoint confidence outside 0..1")
    confident = person.keypoints_conf > 0.5
    if confident.any():
        pts = person.keypoints_xy[confident]
        if pts[:, 0].min() < -tol or pts[:, 0].max() > w + tol or pts[:, 1].min() < -tol or pts[:, 1].max() > h + tol:
            problems.append("confident keypoint outside the frame")
    x1, y1, x2, y2 = person.box_xyxy
    if not (x2 > x1 and y2 > y1):
        problems.append("box has no area")
    return problems


class PoseEstimator:
    """Runs pose inference on single BGR frames and returns ``list[PersonPose]``."""

    def __init__(self, model: Any, conf: float = 0.25, imgsz: int = 640, device: Optional[str] = None,
                 tracker: Optional[str] = None) -> None:
        """``tracker=None`` -> plain detection every frame. ``tracker="bytetrack.yaml"`` -> IDs."""
        self.model = model
        self.conf = conf
        self.imgsz = imgsz
        self.device = device
        self.tracker = tracker

    def infer(self, frame: np.ndarray) -> list[PersonPose]:
        """Pose of every person in ``frame``. Invalid input or inference errors return ``[]``."""
        if not validate_frame(frame):
            logger.warning("Invalid frame passed to PoseEstimator.infer; returning no detections")
            return []
        kwargs: dict[str, Any] = dict(conf=self.conf, imgsz=self.imgsz, verbose=False)
        if self.device is not None:
            kwargs["device"] = self.device
        try:
            if self.tracker:
                results = self.model.track(frame, persist=True, tracker=self.tracker, **kwargs)
            else:
                results = self.model.predict(frame, **kwargs)
        except Exception:
            logger.exception("Pose inference failed on this frame")
            return []
        if not results:
            return []
        return self._parse_result(results[0])

    def reset(self) -> str:
        """Forget tracker state (call for a new video or after a long stream gap).

        Returns a short text saying what was done, so notebooks can report it.
        Strategy (NEEDS VERIFICATION in Colab, notebook 03 step 9, because it depends on Ultralytics internals):
        1. if the model's predictor has trackers, call ``tracker.reset()`` on each of them;
        2. otherwise drop the predictor so a fresh tracker is created on the next ``track`` call.
        """
        if not self.tracker:
            return "no tracker: nothing to reset"
        predictor = getattr(self.model, "predictor", None)
        trackers = getattr(predictor, "trackers", None)
        done = 0
        if trackers:
            for t in trackers:
                if hasattr(t, "reset"):
                    t.reset()
                    done += 1
        if done:
            return f"reset() called on {done} tracker(s)"
        if hasattr(self.model, "predictor"):
            self.model.predictor = None
            return "predictor dropped"
        return "nothing to reset"

    @staticmethod
    def _parse_result(result: Any) -> list[PersonPose]:
        kps = getattr(result, "keypoints", None)
        boxes = getattr(result, "boxes", None)
        if kps is None or boxes is None or getattr(kps, "data", None) is None:
            return []
        data = _to_numpy(kps.data)                       # (N, 17, 3): x, y, confidence
        if data.size == 0:
            return []
        if data.ndim != 3 or data.shape[1:] != (NUM_KEYPOINTS, 3):
            logger.warning("Unexpected keypoint tensor shape %s", data.shape)
            return []
        xyxy = _to_numpy(boxes.xyxy)
        confs = _to_numpy(boxes.conf)
        ids = getattr(boxes, "id", None)
        ids_np = None if ids is None else _to_numpy(ids).astype(int)
        n = data.shape[0]
        if len(xyxy) != n or len(confs) != n or (ids_np is not None and len(ids_np) != n):
            logger.warning("Boxes and keypoints disagree on the number of people; skipping frame")
            return []
        return [PersonPose(box_xyxy=xyxy[i], box_conf=float(confs[i]), keypoints_xy=data[i, :, :2],
                           keypoints_conf=data[i, :, 2],
                           track_id=None if ids_np is None else int(ids_np[i])) for i in range(n)]
