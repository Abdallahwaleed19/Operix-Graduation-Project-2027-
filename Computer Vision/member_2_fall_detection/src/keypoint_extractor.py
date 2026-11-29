"""Turn raw pose keypoints into reliable per-person features (Checkpoint 5).

Input : ``PersonPose`` objects (pixel coordinates in the original frame, one per person).
Output: one ``PoseObservation`` per person with centers, angles, aspect ratio, visibility flags.

Rules that protect the later fall logic
* A keypoint is only used if its confidence >= ``kp_conf_thr`` and its coordinates are finite.
* Every derived value is ``None`` when its ingredients are missing. Nothing is guessed silently.
* People are processed independently, so keypoints of different people are never mixed.
* ``cut_bottom`` only says the box touches the frame border. It does NOT mean the body is cut off (a person standing at
  the bottom of the picture also touches it). ``likely_truncated_bottom`` adds the check that no ankle is visible.
* Angles are measured from the VERTICAL axis: 0 deg = upright, 90 deg = horizontal (lying).
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

import numpy as np
import pandas as pd

from .coco_keypoints import KEYPOINT_NAMES, KP
from .config import load_yaml
from .pose_estimator import PersonPose, PoseEstimator
from .video_processor import iter_video_frames

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]

SHOULDERS = (KP["left_shoulder"], KP["right_shoulder"])
HIPS = (KP["left_hip"], KP["right_hip"])
KNEES = (KP["left_knee"], KP["right_knee"])
ANKLES = (KP["left_ankle"], KP["right_ankle"])
CORE = SHOULDERS + HIPS + KNEES + ANKLES
Point = tuple[float, float]


# --------------------------------------------------------------------------- configuration
@dataclass(frozen=True)
class ExtractorConfig:
    kp_conf_thr: float = 0.5
    min_box_conf: float = 0.25
    min_box_size_px: float = 20.0
    min_torso_px: float = 8.0
    edge_margin_frac: float = 0.02
    primary_strategy: str = "largest"

    def __post_init__(self) -> None:
        if not 0.0 < self.kp_conf_thr <= 1.0:
            raise ValueError("kp_conf_thr must be in (0, 1]")
        if not 0.0 <= self.min_box_conf <= 1.0:
            raise ValueError("min_box_conf must be in [0, 1]")
        if self.min_box_size_px < 0 or self.min_torso_px < 0:
            raise ValueError("pixel thresholds must be >= 0")
        if not 0.0 <= self.edge_margin_frac < 0.5:
            raise ValueError("edge_margin_frac must be in [0, 0.5)")
        if self.primary_strategy not in ("largest", "most_confident"):
            raise ValueError("primary_strategy must be 'largest' or 'most_confident'")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExtractorConfig":
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown extraction settings: {sorted(unknown)}")
        return cls(**data)

    @classmethod
    def from_yaml(cls, path: PathLike, section: str = "extraction") -> "ExtractorConfig":
        return cls.from_dict(load_yaml(path).get(section, {}))


# --------------------------------------------------------------------------- observation
@dataclass
class PoseObservation:
    """Everything we know about ONE person in ONE frame. ``None`` means 'not reliably available'."""
    frame_index: int
    time_s: float
    person_idx: int                       # index inside this frame (NOT a track id)
    track_id: Optional[int]               # local tracker id if the estimator tracks, else None
    box_conf: float
    box_xyxy: tuple[float, float, float, float]
    box_w: float
    box_h: float
    aspect_ratio: float                   # box width / height (about 0.4 standing, > 1 lying)
    scale_px: float                       # box diagonal: similar for standing and lying bodies
    keypoints_xy: np.ndarray              # (17, 2) raw
    keypoints_conf: np.ndarray            # (17,) raw
    valid: np.ndarray                     # (17,) bool: confident AND finite
    n_conf_kp: int                        # confident keypoints out of 17
    n_core_visible: int                   # confident shoulders/hips/knees/ankles out of 8
    shoulder_center: Optional[Point]
    hip_center: Optional[Point]
    knee_center: Optional[Point]
    ankle_center: Optional[Point]
    body_center: Point                    # hips > shoulders > box center
    center_source: str                    # "hips" | "shoulders" | "box"
    body_center_norm: Point               # body_center / (frame_w, frame_h), 0..1
    torso_len_px: Optional[float]
    torso_angle_deg: Optional[float]      # shoulder_center -> hip_center, from vertical
    body_axis_angle_deg: Optional[float]  # shoulder_center -> ankles (or knees), from vertical
    cut_left: bool
    cut_right: bool
    cut_top: bool
    cut_bottom: bool
    lower_body_visible: bool              # at least one ankle is confident
    likely_truncated_bottom: bool         # box touches the bottom edge AND no ankle is visible
    quality: str                          # "good" | "partial" | "poor"

    @property
    def cut_any(self) -> bool:
        return self.cut_left or self.cut_right or self.cut_top or self.cut_bottom


# --------------------------------------------------------------------------- geometry helpers
def _mean_point(xy: np.ndarray, valid: np.ndarray, idxs: Sequence[int]) -> Optional[Point]:
    """Average of the valid keypoints among ``idxs`` (one valid side is enough), else None."""
    pts = [xy[i] for i in idxs if valid[i]]
    if not pts:
        return None
    m = np.mean(np.asarray(pts, dtype=np.float64), axis=0)
    return float(m[0]), float(m[1])


def angle_from_vertical_deg(top: Point, bottom: Point, min_len_px: float = 0.0) -> Optional[float]:
    """Angle between the line top->bottom and the vertical axis, in [0, 90].

    0 = perfectly upright (or upside down), 90 = horizontal. ``None`` if the segment is too short.
    """
    dx, dy = bottom[0] - top[0], bottom[1] - top[1]
    length = math.hypot(dx, dy)
    if length < max(min_len_px, 1e-6):
        return None
    return math.degrees(math.atan2(abs(dx), abs(dy)))


def _classify_quality(torso_angle: Optional[float], n_core: int, source: str) -> str:
    if torso_angle is not None and n_core >= 6:
        return "good"
    if source != "box" or n_core >= 3:
        return "partial"
    return "poor"


# --------------------------------------------------------------------------- extraction
def extract_observation(person: PersonPose, frame_index: int, time_s: float, frame_size: tuple[int, int],
                        cfg: ExtractorConfig, person_idx: int = 0) -> Optional[PoseObservation]:
    """Features for one person. Returns None if the detection is unusable (tiny box, low confidence, bad data)."""
    w_img, h_img = frame_size
    box = np.asarray(person.box_xyxy, dtype=np.float64)
    if box.shape != (4,) or not np.isfinite(box).all():
        return None
    x1, y1, x2, y2 = (float(v) for v in box)
    bw, bh = x2 - x1, y2 - y1
    if bw <= 0 or bh <= 0 or min(bw, bh) < cfg.min_box_size_px or person.box_conf < cfg.min_box_conf:
        return None
    xy = np.asarray(person.keypoints_xy, dtype=np.float64)
    conf = np.asarray(person.keypoints_conf, dtype=np.float64)
    if xy.shape != (len(KEYPOINT_NAMES), 2) or conf.shape != (len(KEYPOINT_NAMES),):
        logger.warning("Skipping a person with unexpected keypoint shapes %s %s", xy.shape, conf.shape)
        return None
    valid = np.isfinite(xy).all(axis=1) & np.isfinite(conf) & (conf >= cfg.kp_conf_thr)

    sh, hp = _mean_point(xy, valid, SHOULDERS), _mean_point(xy, valid, HIPS)
    kn, an = _mean_point(xy, valid, KNEES), _mean_point(xy, valid, ANKLES)
    box_center: Point = ((x1 + x2) / 2, (y1 + y2) / 2)
    if hp is not None:
        center, source = hp, "hips"
    elif sh is not None:
        center, source = sh, "shoulders"
    else:
        center, source = box_center, "box"

    torso_len = torso_angle = None
    if sh is not None and hp is not None:
        torso_len = math.hypot(hp[0] - sh[0], hp[1] - sh[1])
        torso_angle = angle_from_vertical_deg(sh, hp, cfg.min_torso_px)
    lower = an if an is not None else kn
    axis_angle = angle_from_vertical_deg(sh, lower, cfg.min_torso_px) if (sh is not None and lower is not None) else None

    mx, my = cfg.edge_margin_frac * w_img, cfg.edge_margin_frac * h_img
    n_core = int(sum(bool(valid[i]) for i in CORE))
    lower_visible = bool(any(valid[i] for i in ANKLES))
    return PoseObservation(
        frame_index=frame_index, time_s=time_s, person_idx=person_idx, track_id=person.track_id,
        box_conf=float(person.box_conf), box_xyxy=(x1, y1, x2, y2), box_w=bw, box_h=bh, aspect_ratio=bw / bh,
        scale_px=math.hypot(bw, bh), keypoints_xy=xy, keypoints_conf=conf, valid=valid, n_conf_kp=int(valid.sum()),
        n_core_visible=n_core, shoulder_center=sh, hip_center=hp, knee_center=kn, ankle_center=an,
        body_center=center, center_source=source, body_center_norm=(center[0] / w_img, center[1] / h_img),
        torso_len_px=torso_len, torso_angle_deg=torso_angle, body_axis_angle_deg=axis_angle,
        cut_left=x1 <= mx, cut_right=x2 >= w_img - mx, cut_top=y1 <= my, cut_bottom=y2 >= h_img - my,
        lower_body_visible=lower_visible, likely_truncated_bottom=(y2 >= h_img - my) and not lower_visible,
        quality=_classify_quality(torso_angle, n_core, source))


def extract_observations(persons: Sequence[PersonPose], frame_index: int, time_s: float,
                         frame_size: tuple[int, int], cfg: ExtractorConfig) -> list[PoseObservation]:
    """Features for every usable person in a frame. Each person is handled independently."""
    out = []
    for i, p in enumerate(persons):
        obs = extract_observation(p, frame_index, time_s, frame_size, cfg, person_idx=i)
        if obs is not None:
            out.append(obs)
    return out


def select_primary(observations: Sequence[PoseObservation], strategy: str = "largest") -> Optional[PoseObservation]:
    """DEVELOPMENT HELPER for single-subject videos: pick one person.

    The real module keeps all people separately (per track id, Checkpoint 6). Do not use this in production.
    """
    if not observations:
        return None
    if strategy == "most_confident":
        return max(observations, key=lambda o: o.box_conf)
    return max(observations, key=lambda o: o.box_w * o.box_h)


# --------------------------------------------------------------------------- tables
_SCALAR_COLUMNS = ["frame_index", "time_s", "person_idx", "track_id", "box_conf", "box_x1", "box_y1", "box_x2", "box_y2",
                   "box_w", "box_h", "aspect_ratio", "scale_px", "n_conf_kp", "n_core_visible",
                   "shoulder_cx", "shoulder_cy", "hip_cx", "hip_cy", "knee_cx", "knee_cy", "ankle_cx", "ankle_cy",
                   "body_cx", "body_cy", "center_source", "body_cx_norm", "body_cy_norm", "torso_len_px",
                   "torso_angle_deg", "body_axis_angle_deg", "cut_left", "cut_right", "cut_top", "cut_bottom", "lower_body_visible",
                   "likely_truncated_bottom", "quality"]
_KP_COLUMNS = [f"kp_{n}_{s}" for n in KEYPOINT_NAMES for s in ("x", "y", "c")]
OBSERVATION_COLUMNS = _SCALAR_COLUMNS + _KP_COLUMNS


def _xy(p: Optional[Point]) -> tuple[float, float]:
    return (float("nan"), float("nan")) if p is None else (p[0], p[1])


def observation_to_row(o: PoseObservation) -> dict:
    n = float("nan")
    row = {"frame_index": o.frame_index, "time_s": o.time_s, "person_idx": o.person_idx,
           "track_id": o.track_id if o.track_id is not None else n, "box_conf": o.box_conf,
           "box_x1": o.box_xyxy[0], "box_y1": o.box_xyxy[1], "box_x2": o.box_xyxy[2], "box_y2": o.box_xyxy[3],
           "box_w": o.box_w, "box_h": o.box_h, "aspect_ratio": o.aspect_ratio, "scale_px": o.scale_px,
           "n_conf_kp": o.n_conf_kp, "n_core_visible": o.n_core_visible,
           "body_cx": o.body_center[0], "body_cy": o.body_center[1], "center_source": o.center_source,
           "body_cx_norm": o.body_center_norm[0], "body_cy_norm": o.body_center_norm[1],
           "torso_len_px": o.torso_len_px if o.torso_len_px is not None else n,
           "torso_angle_deg": o.torso_angle_deg if o.torso_angle_deg is not None else n,
           "body_axis_angle_deg": o.body_axis_angle_deg if o.body_axis_angle_deg is not None else n,
           "cut_left": o.cut_left, "cut_right": o.cut_right, "cut_top": o.cut_top, "cut_bottom": o.cut_bottom,
           "lower_body_visible": o.lower_body_visible, "likely_truncated_bottom": o.likely_truncated_bottom,
           "quality": o.quality}
    for prefix, pt in (("shoulder", o.shoulder_center), ("hip", o.hip_center), ("knee", o.knee_center), ("ankle", o.ankle_center)):
        row[f"{prefix}_cx"], row[f"{prefix}_cy"] = _xy(pt)
    for i, name in enumerate(KEYPOINT_NAMES):
        row[f"kp_{name}_x"], row[f"kp_{name}_y"], row[f"kp_{name}_c"] = (float(o.keypoints_xy[i, 0]), float(o.keypoints_xy[i, 1]),
                                                                       float(o.keypoints_conf[i]))
    return row


def observations_to_dataframe(observations: Sequence[PoseObservation]) -> pd.DataFrame:
    """Flat table (one row per person per frame) for debugging, plots and evaluation."""
    rows = [observation_to_row(o) for o in observations]
    return pd.DataFrame(rows, columns=OBSERVATION_COLUMNS)


def extract_video_observations(video_path: PathLike, estimator: PoseEstimator, cfg: ExtractorConfig, stride: int = 1,
                               max_frames: Optional[int] = None) -> pd.DataFrame:
    """Run pose + feature extraction over a whole video. Returns the observation table (may be empty).

    One row per person per frame. Frames without any usable person produce no rows, so the
    timeline of 'person not seen' can be recovered from the missing frame indexes.
    """
    estimator.reset()
    observations: list[PoseObservation] = []
    for fi in iter_video_frames(video_path, stride=stride, max_frames=max_frames):
        h, w = fi.frame.shape[:2]
        persons = estimator.infer(fi.frame)
        observations += extract_observations(persons, fi.index, fi.time_s, (w, h), cfg)
    return observations_to_dataframe(observations)


def save_observations(df: pd.DataFrame, path: PathLike) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.round(3).to_csv(path, index=False)
    return path


def load_observations(path: PathLike) -> pd.DataFrame:
    return pd.read_csv(path)
