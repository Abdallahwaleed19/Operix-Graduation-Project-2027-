"""TEMPORARY person association for development (used only when no tracker IDs are available).

Matches the boxes of the current frame to the boxes of known people by overlap (IoU), falling back to centre
distance. It hands out LOCAL ids (1, 2, 3 ...) that are valid only inside one ``GreedyIoUAssociator`` object.
They are NOT global ids and are never shared across cameras or sessions.

When Member 1's tracking is integrated (or when the pose estimator runs with a tracker), its ids replace this class:
``FallDetector`` already prefers ``Features.track_id`` whenever it is not None.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class AssociationConfig:
    iou_thr: float = 0.2
    center_gate: float = 0.6
    max_missing_s: float = 2.0
    dedupe_iou: float = 0.0            # 0 = off. Two boxes overlapping at least this much are treated as ONE person
    dedupe_containment: float = 0.0    # 0 = off. A box mostly inside a larger box (share of its own area) is a duplicate

    def __post_init__(self) -> None:
        if not 0.0 <= self.dedupe_iou <= 1.0 or not 0.0 <= self.dedupe_containment <= 1.0:
            raise ValueError("dedupe_iou and dedupe_containment must be in [0, 1]")
        if not 0.0 < self.iou_thr <= 1.0:
            raise ValueError("iou_thr must be in (0, 1]")
        if self.center_gate < 0 or self.max_missing_s <= 0:
            raise ValueError("center_gate must be >= 0 and max_missing_s > 0")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssociationConfig":
        unknown = set(data) - {"iou_thr", "center_gate", "max_missing_s", "dedupe_iou", "dedupe_containment"}
        if unknown:
            raise ValueError(f"Unknown association settings: {sorted(unknown)}")
        return cls(**data)


def iou(a: Box, b: Box) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def containment(small: Box, big: Box) -> float:
    """Share of ``small``'s area that lies inside ``big``."""
    x1, y1, x2, y2 = max(small[0], big[0]), max(small[1], big[1]), min(small[2], big[2]), min(small[3], big[3])
    area = (small[2] - small[0]) * (small[3] - small[1])
    return max(0.0, x2 - x1) * max(0.0, y2 - y1) / area if area > 0 else 0.0


def _center(b: Box) -> tuple[float, float]:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


class GreedyIoUAssociator:
    def __init__(self, cfg: Optional[AssociationConfig] = None) -> None:
        self.cfg = cfg or AssociationConfig()
        self._tracks: dict[int, tuple[Box, float]] = {}      # local id -> (last box, last time)
        self._next_id = 1

    def reset(self) -> None:
        self._tracks.clear()
        self._next_id = 1

    def assign(self, boxes: Sequence[Box], time_s: float) -> list[int]:
        """Local id for every box (same order). Always call it once per frame, even with no boxes."""
        for tid in [t for t, (_, last) in self._tracks.items() if time_s - last > self.cfg.max_missing_s]:
            del self._tracks[tid]
        pairs = []
        for i, b in enumerate(boxes):
            for tid, (prev, _) in self._tracks.items():
                score = iou(b, prev)
                if score < self.cfg.iou_thr:
                    diag = math.hypot(prev[2] - prev[0], prev[3] - prev[1])
                    (cx, cy), (px, py) = _center(b), _center(prev)
                    dist = math.hypot(cx - px, cy - py)
                    score = 0.1 * (1 - dist / (self.cfg.center_gate * diag)) if diag > 0 and dist < self.cfg.center_gate * diag else 0.0
                if score > 0:
                    pairs.append((score, i, tid))
        ids: list[Optional[int]] = [None] * len(boxes)
        used: set[int] = set()
        for _, i, tid in sorted(pairs, key=lambda p: -p[0]):
            if ids[i] is None and tid not in used:
                ids[i] = tid
                used.add(tid)
        for i, b in enumerate(boxes):
            if ids[i] is None:
                ids[i] = self._next_id
                self._next_id += 1
            self._tracks[ids[i]] = (tuple(b), time_s)          # type: ignore[arg-type]
        return [int(i) for i in ids]                              # type: ignore[arg-type]
