"""Multi-person fall detector: keeps one ``PersonState`` per person and never mixes people (Checkpoint 6).

Who is who
* If a ``Features`` object has a ``track_id`` (tracker of the pose estimator, later Member 1), that id is used.
* Otherwise the TEMPORARY ``GreedyIoUAssociator`` hands out local ids. They are valid only inside this object.
  No id from this file is ever global or stable across cameras.
``reset()`` clears everything (new video, stream reconnect after a long gap).
"""
from __future__ import annotations

import logging
import math
from typing import Iterable, Optional, Sequence

import pandas as pd

from .person_association import AssociationConfig, GreedyIoUAssociator, containment, iou
from .temporal_analyzer import DetectionConfig, FallEvent, Features, PersonState

logger = logging.getLogger(__name__)


class FallDetector:
    def __init__(self, cfg: Optional[DetectionConfig] = None, assoc_cfg: Optional[AssociationConfig] = None,
                 record_trace: bool = False) -> None:
        self.cfg = cfg or DetectionConfig()
        self.assoc = GreedyIoUAssociator(assoc_cfg)
        self._dedupe_iou = self.assoc.cfg.dedupe_iou
        self._dedupe_cont = self.assoc.cfg.dedupe_containment
        self.record_trace = record_trace
        self.trace: list[dict] = []
        self._states: dict = {}
        self._last_time: Optional[float] = None
        self.last_frame: list[dict] = []     # per person of the LAST update: id, state, box and indicators (for drawing)

    def _dedupe(self, features: Sequence[Features]) -> list[Features]:
        """Optional: the pose model sometimes returns several overlapping boxes for ONE person (typical during a fall).
        Keep the largest box of every group of strongly overlapping boxes. Off unless dedupe_iou/containment > 0."""
        if self._dedupe_iou <= 0 and self._dedupe_cont <= 0:
            return list(features)
        kept: list[Features] = []
        area = lambda f: (f.box_xyxy[2] - f.box_xyxy[0]) * (f.box_xyxy[3] - f.box_xyxy[1])
        for f in sorted(features, key=area, reverse=True):
            dup = any((self._dedupe_iou > 0 and iou(f.box_xyxy, k.box_xyxy) >= self._dedupe_iou) or
                      (self._dedupe_cont > 0 and containment(f.box_xyxy, k.box_xyxy) >= self._dedupe_cont) for k in kept)
            if not dup:
                kept.append(f)
        return kept

    def reset(self) -> None:
        self._states.clear()
        self.assoc.reset()
        self.trace.clear()
        self._last_time = None

    @property
    def n_people(self) -> int:
        return len(self._states)

    def update(self, features: Sequence[Features], time_s: float) -> list[FallEvent]:
        """Process one frame. ``features`` may be empty (nobody seen): time still advances, so lost people are handled.

        Returns the events (started / ended) produced in this frame, usually an empty list.
        """
        if time_s is None or not math.isfinite(time_s):
            logger.warning("Invalid timestamp %r: frame ignored", time_s)
            return []
        if self._last_time is not None and time_s < self._last_time - 1e-6:
            logger.warning("Time went backwards (%.3f < %.3f): detector reset", time_s, self._last_time)
            self.reset()
        self._last_time = time_s
        self.last_frame = []

        features = self._dedupe(features)
        untracked = [i for i, f in enumerate(features) if f.track_id is None]
        local = self.assoc.assign([features[i].box_xyxy for i in untracked], time_s)
        keyed: dict = {}
        for i, f in enumerate(features):
            if not math.isfinite(f.time_s):
                continue
            key = ("track", f.track_id) if f.track_id is not None else ("local", local[untracked.index(i)])
            old = keyed.get(key)
            area = (f.box_xyxy[2] - f.box_xyxy[0]) * (f.box_xyxy[3] - f.box_xyxy[1])
            if old is None or area > (old.box_xyxy[2] - old.box_xyxy[0]) * (old.box_xyxy[3] - old.box_xyxy[1]):
                keyed[key] = f

        events: list[FallEvent] = []
        for key, f in keyed.items():
            st = self._states.get(key)
            if st is None:
                st = self._states[key] = PersonState(key, int(key[1]), self.cfg)
            events += st.update(f)
            row = st.trace_row(f)
            self.last_frame.append({**row, "box_xyxy": f.box_xyxy, "track_id": f.track_id, "box_conf": f.box_conf, "quality": f.quality})
            if self.record_trace:
                self.trace.append(row)
        for key in [k for k in self._states if k not in keyed]:
            st = self._states[key]
            events += st.on_missing(time_s)
        for key in [k for k, st in self._states.items() if st.expired]:
            del self._states[key]
        return events


# --------------------------------------------------------------------------- offline replay
def features_by_frame(df: pd.DataFrame) -> dict[int, list[Features]]:
    """Group the saved observation table into ``frame_index -> [Features]``."""
    out: dict[int, list[Features]] = {}
    for row in df.to_dict("records"):
        f = Features.from_row(row)
        out.setdefault(f.frame_index, []).append(f)
    return out


def replay_video(df_obs: pd.DataFrame, fps: float, n_frames: int, stride: int, cfg: Optional[DetectionConfig] = None,
                 assoc_cfg: Optional[AssociationConfig] = None, trace: bool = False) -> tuple[list[FallEvent], pd.DataFrame]:
    """Run the fall logic over saved observations of ONE video, without any pose model.

    Frames where nobody was found are visited too (empty update), so the 'person disappeared' logic runs exactly
    as it would live. ``stride`` is the frame step used when the observations were extracted.
    """
    if fps <= 0 or n_frames <= 0 or stride < 1:
        raise ValueError("fps, n_frames must be > 0 and stride >= 1")
    detector = FallDetector(cfg, assoc_cfg, record_trace=trace)
    frames = features_by_frame(df_obs) if len(df_obs) else {}
    events: list[FallEvent] = []
    for fi in range(0, int(n_frames), stride):
        events += detector.update(frames.get(fi, []), fi / fps)
    return events, pd.DataFrame(detector.trace)


def started(events: Iterable[FallEvent]) -> list[FallEvent]:
    return [e for e in events if e.kind == "started"]
