"""FallDetectionModule: the Operix shared interface for Member 2 (Checkpoint 9).

Frame in -> ``FrameResult`` out, with temporal state kept between frames. The module does NOT depend on FastAPI,
PostgreSQL or any backend code; it only returns structured results.

Contract decisions (README section 6; the ones the README leaves open are marked PROPOSED and need team agreement):
* ``process_frame(frame, timestamp=None, camera_id=None, context=None, frame_index=None)``. The extra optional
  ``frame_index`` is PROPOSED (backward compatible): without it the module counts the calls itself.
* ``timestamp`` may be a ``datetime``, an ISO 8601 string, epoch seconds or ``None`` (= now, UTC). PROPOSED.
* Events are the potential-fall lifecycle ``started`` / ``ended`` with ``event_type = "potential_fall"``. One ``started``
  per incident (no repeated events); ``ongoing`` messages are not emitted.
* ``track_id`` stays ``None`` unless a tracker id exists: either Member 1's id (given through ``context["persons"]``,
  matched by IoU) or an id of the pose tracker. Our own temporary matcher only produces ``attributes.local_track_id``.
  Setting ``track_id`` from Member 1's id is PROPOSED (README 6.6 only mentions ``attributes.person_track_id``);
  both are filled, so the backend can use either.
"""
from __future__ import annotations

import datetime as _dt
import logging
import uuid
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np

from ._shared import CVModule, Detection, Event, FrameResult
from .fall_detector import FallDetector
from .keypoint_extractor import ExtractorConfig, extract_observation
from .person_association import AssociationConfig, iou
from .pose_estimator import PoseEstimator, validate_frame
from .temporal_analyzer import DetectionConfig, FallEvent, Features

logger = logging.getLogger(__name__)

MODULE_NAME = "fall_detection"
EVENT_TYPE = "potential_fall"
DEFAULT_FROZEN = Path(__file__).resolve().parents[1] / "configs" / "frozen_v1.yaml"
_KNOWN = {"weights_path", "model", "frozen_config_path", "detection", "association", "extraction", "camera_id", "conf", "imgsz",
          "device", "context_iou_thr"}


def format_timestamp(dt: _dt.datetime) -> str:
    """ISO 8601, UTC, millisecond precision, trailing Z (README 6.2)."""
    dt = dt.astimezone(_dt.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{dt.microsecond // 1000:03d}Z"


def resolve_timestamp(ts: Any) -> _dt.datetime:
    """Accept datetime / ISO string / epoch seconds / None. Anything invalid falls back to 'now' (with a warning)."""
    now = _dt.datetime.now(_dt.timezone.utc)
    if ts is None:
        return now
    try:
        if isinstance(ts, _dt.datetime):
            dt = ts
        elif isinstance(ts, str):
            dt = _dt.datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
        elif isinstance(ts, (int, float)) and not isinstance(ts, bool) and np.isfinite(ts):
            dt = _dt.datetime.fromtimestamp(float(ts), tz=_dt.timezone.utc)
        else:
            raise ValueError(type(ts).__name__)
        return dt.replace(tzinfo=_dt.timezone.utc) if dt.tzinfo is None else dt.astimezone(_dt.timezone.utc)
    except (ValueError, OverflowError, OSError):
        logger.warning("Invalid timestamp %r: the current time is used", ts)
        return now


def _posture(info: dict) -> str:
    return "lying" if info.get("lying") else ("upright" if info.get("upright") else "low" if info.get("low") else "other")


class FallDetectionModule(CVModule):
    """Potential-fall detection from a pretrained pose model and the frozen temporal rules."""

    def __init__(self, config: dict) -> None:
        cfg = dict(config or {})
        unknown = set(cfg) - _KNOWN
        if unknown:
            raise ValueError(f"Unknown configuration keys: {sorted(unknown)}")
        self.camera_id = str(cfg.get("camera_id", "camera_01"))
        self.context_iou_thr = float(cfg.get("context_iou_thr", 0.3))
        if not 0.0 < self.context_iou_thr <= 1.0:
            raise ValueError("context_iou_thr must be in (0, 1]")
        if "detection" in cfg:
            self.det_cfg = DetectionConfig.from_dict(cfg["detection"])
            self.assoc_cfg = AssociationConfig.from_dict(cfg.get("association", {}))
            self.rule_version = "inline"
        else:
            from .final_evaluation import load_frozen
            self.det_cfg, self.assoc_cfg, sha = load_frozen(cfg.get("frozen_config_path", DEFAULT_FROZEN))
            self.rule_version = f"frozen_v1:{sha[:12]}"
        self.ext_cfg = ExtractorConfig.from_dict(cfg.get("extraction", {}))
        model = cfg.get("model")
        if model is None:
            model = self._load_model(cfg.get("weights_path"))
        self._estimator = PoseEstimator(model, conf=float(cfg.get("conf", 0.25)), imgsz=int(cfg.get("imgsz", 640)), device=cfg.get("device"))
        self._detector = FallDetector(self.det_cfg, self.assoc_cfg)
        self._counter = 0
        self._t0: Optional[_dt.datetime] = None

    @staticmethod
    def _load_model(weights_path: Any) -> Any:
        if not weights_path:
            raise ValueError("Give 'weights_path' (the pose checkpoint, e.g. yolo26n-pose.pt) or an already loaded 'model'")
        path = Path(weights_path)
        if not path.exists():
            raise FileNotFoundError(f"Pose weights not found: {path}")
        from ultralytics import YOLO          # imported only when needed
        return YOLO(str(path))

    # ------------------------------------------------------------------ public interface
    def info(self) -> dict:
        return {"module": MODULE_NAME, "rule_version": self.rule_version, "camera_id": self.camera_id,
                "temporary_matcher": True, "detection_config": self.det_cfg.__dict__.copy()}

    def reset(self) -> None:
        """Forget every person and the time base (new video, or after a long stream gap)."""
        self._estimator.reset()
        self._detector.reset()
        self._counter = 0
        self._t0 = None

    def process_frame(self, frame, timestamp=None, camera_id=None, context=None, frame_index=None) -> FrameResult:
        cam = camera_id or self.camera_id
        idx = frame_index if isinstance(frame_index, int) and not isinstance(frame_index, bool) and frame_index >= 0 else self._counter
        self._counter = idx + 1
        ts_dt = resolve_timestamp(timestamp)
        ts_iso = format_timestamp(ts_dt)
        if not validate_frame(frame):
            logger.warning("Invalid frame (frame_index %s): empty result", idx)
            return FrameResult(MODULE_NAME, cam, idx, ts_iso, [0, 0])
        h, w = frame.shape[:2]
        if self._t0 is None:
            self._t0 = ts_dt
        time_s = (ts_dt - self._t0).total_seconds()

        feats: list[Features] = []
        for i, p in enumerate(self._estimator.infer(frame)):
            o = extract_observation(p, idx, time_s, (w, h), self.ext_cfg, person_idx=i)
            if o is not None:
                feats.append(Features.from_observation(o))
        self._apply_context(feats, context)
        fall_events = self._detector.update(feats, time_s)

        detections = [self._to_detection(info) for info in self._detector.last_frame]
        events = [self._to_event(e, cam, ts_iso, idx) for e in fall_events]
        return FrameResult(MODULE_NAME, cam, idx, ts_iso, [int(w), int(h)], detections, events)

    # ------------------------------------------------------------------ helpers
    def _apply_context(self, feats: list[Features], context: Any) -> None:
        """Use Member 1's tracker ids when ``context['persons']`` is given (matched by IoU). Otherwise do nothing."""
        persons = context.get("persons") if isinstance(context, dict) else None
        if not persons:
            return
        theirs = []
        for d in persons:
            try:
                box = d.bbox if hasattr(d, "bbox") else d["bbox"]
                tid = d.track_id if hasattr(d, "track_id") else d.get("track_id")
                if tid is not None and len(box) == 4:
                    theirs.append((tuple(float(v) for v in box), int(tid)))
            except (KeyError, TypeError, ValueError, AttributeError):
                logger.warning("Ignoring a malformed entry of context['persons']")
        pairs = sorted(((iou(f.box_xyxy, b), i, j) for i, f in enumerate(feats) for j, (b, _) in enumerate(theirs)), reverse=True)
        used_f, used_t = set(), set()
        for score, i, j in pairs:
            if score < self.context_iou_thr:
                break
            if i not in used_f and j not in used_t:
                feats[i].track_id = theirs[j][1]
                used_f.add(i)
                used_t.add(j)

    @staticmethod
    def _to_detection(info: dict) -> Detection:
        torso = info.get("torso_angle_deg")
        return Detection("person_pose", [round(float(v), 1) for v in info["box_xyxy"]], round(float(min(max(info["box_conf"], 0.0), 1.0)), 3),
                         info.get("track_id"),
                         {"local_track_id": int(info["local_id"]), "fall_state": info["state"], "state": _posture(info),
                          "torso_angle_deg": None if torso is None or torso != torso else round(float(torso), 1),
                          "aspect_ratio": round(float(info["aspect_ratio"]), 3), "drop_ratio": round(float(info["drop_ratio"]), 3)})

    def _to_event(self, e: FallEvent, cam: str, ts_iso: str, idx: int) -> Event:
        tracked = e.person_key[0] == "track"
        attrs = {"local_track_id": int(e.local_id), "person_track_id": int(e.person_key[1]) if tracked else None,
                 "reason": e.reason, "rule_version": self.rule_version, **e.attributes}
        if e.kind == "started":
            attrs["rapid_descent"] = str(e.attributes.get("trigger", "")).startswith("drop")
            if self._t0 is not None:
                attrs["onset_timestamp"] = format_timestamp(self._t0 + _dt.timedelta(seconds=e.onset_time_s))
        return Event(MODULE_NAME, EVENT_TYPE, e.event_id, e.kind, cam, ts_iso, idx, [round(float(v), 1) for v in e.bbox],
                     int(e.person_key[1]) if tracked else None, float(min(max(e.confidence, 0.0), 1.0)), attrs)
