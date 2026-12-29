"""
EdgeAgent/cv/live_overlay.py
Builds real-time bounding-box overlays (green = PPE compliant, red = PPE violation
or fall) from raw multi-model predictions.

Overlays are *visual telemetry only*: they are broadcast to dashboards for instant
feedback and are never persisted as events/incidents. Real violations still flow
through the cooldown-filtered event pipeline (`/api/v1/edge/agent/events`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

# normalized label -> (item, compliant?)
_PPE_LABELS: Dict[str, Tuple[str, bool]] = {
    "hardhat_worn": ("helmet", True),
    "hardhat": ("helmet", True),
    "helmet": ("helmet", True),
    "with_helmet": ("helmet", True),
    "hardhat_not_worn": ("helmet", False),
    "no_hardhat": ("helmet", False),
    "no_helmet": ("helmet", False),
    "without_helmet": ("helmet", False),
    "safety_vest_worn": ("vest", True),
    "safety_vest": ("vest", True),
    "vest": ("vest", True),
    "with_vest": ("vest", True),
    "safety_vest_not_worn": ("vest", False),
    "no_safety_vest": ("vest", False),
    "no_vest": ("vest", False),
    "without_vest": ("vest", False),
}

_ITEM_TEXT = {
    ("helmet", True): "Helmet",
    ("helmet", False): "No Helmet",
    ("vest", True): "Vest",
    ("vest", False): "No Vest",
}

_FALL_STATES = {"POSSIBLE_FALL", "FALL_CONFIRMED"}


def normalize_label(label: Any) -> str:
    return str(label or "").strip().lower().replace("-", "_").replace(" ", "_")


def _valid_box(box: Any) -> Optional[List[float]]:
    if not isinstance(box, (list, tuple)) or len(box) < 4:
        return None
    try:
        x1, y1, x2, y2 = (float(v) for v in box[:4])
    except (TypeError, ValueError):
        return None
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1, y1, x2, y2]


def _center_inside(item: List[float], person: List[float], pad_frac: float = 0.12) -> bool:
    cx = (item[0] + item[2]) / 2.0
    cy = (item[1] + item[3]) / 2.0
    pw = person[2] - person[0]
    ph = person[3] - person[1]
    return (
        person[0] - pw * pad_frac <= cx <= person[2] + pw * pad_frac
        and person[1] - ph * pad_frac <= cy <= person[3] + ph * pad_frac
    )


@dataclass
class _CameraOverlayState:
    ppe: List[Dict[str, Any]] = field(default_factory=list)
    ppe_at: float = 0.0
    pose: List[Dict[str, Any]] = field(default_factory=list)
    pose_at: float = 0.0
    custom: List[Dict[str, Any]] = field(default_factory=list)
    custom_at: float = 0.0
    frame_size: Optional[List[int]] = None
    last_sent_at: float = 0.0
    last_sent_empty: bool = True


class LiveOverlayComposer:
    """Keeps the latest PPE + pose observations per camera and composes overlay payloads."""

    def __init__(
        self,
        ppe_min_confidence: float = 0.40,
        person_min_confidence: float = 0.35,
        stale_after_s: float = 1.2,
        min_interval_s: float = 0.12,
        empty_heartbeat_s: float = 1.0,
    ) -> None:
        self.ppe_min_confidence = ppe_min_confidence
        self.person_min_confidence = person_min_confidence
        self.stale_after_s = stale_after_s
        self.min_interval_s = min_interval_s
        self.empty_heartbeat_s = empty_heartbeat_s
        self._cams: Dict[str, _CameraOverlayState] = {}

    def reset_camera(self, camera_id: str) -> None:
        self._cams.pop(str(camera_id), None)

    # ------------------------------------------------------------------ ingest
    def ingest(
        self,
        camera_id: str,
        raw_by_model: Dict[str, Dict[str, Any]],
        frame_size: Optional[List[int]],
        now: Optional[float] = None,
    ) -> bool:
        """Store fresh raw predictions. Returns True if anything was updated."""
        now = time.monotonic() if now is None else now
        st = self._cams.setdefault(str(camera_id), _CameraOverlayState())
        if frame_size:
            st.frame_size = [int(frame_size[0]), int(frame_size[1])]
        updated = False
        for entry in (raw_by_model or {}).values():
            task = str(entry.get("task") or "").lower()
            preds = entry.get("predictions") or []
            if task == "ppe":
                st.ppe = self._parse_ppe(preds)
                st.ppe_at = now
                updated = True
            elif task == "fall":
                st.pose = self._parse_pose(preds)
                st.pose_at = now
                updated = True
            elif task in ("generic_custom", "open_vocab", "product_quality", "detect", "fire"):
                st.custom = self._parse_custom(preds)
                st.custom_at = now
                updated = True
            if not st.frame_size and entry.get("frame_size"):
                fs = entry["frame_size"]
                st.frame_size = [int(fs[0]), int(fs[1])]
        return updated

    def _parse_ppe(self, preds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for p in preds:
            key = _PPE_LABELS.get(normalize_label(p.get("label")))
            if key is None:
                continue
            conf = float(p.get("confidence") or 0.0)
            if conf < self.ppe_min_confidence:
                continue
            box = _valid_box(p.get("bbox"))
            if box is None:
                continue
            out.append({"item": key[0], "ok": key[1], "confidence": conf, "bbox": box})
        return out

    def _parse_custom(self, preds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for p in preds:
            raw_label = str(p.get("label") or "").strip()
            if not raw_label:
                continue
            conf = float(p.get("confidence") or 0.0)
            if conf < self.person_min_confidence:
                continue
            box = _valid_box(p.get("bbox"))
            if box is None:
                continue
            norm = normalize_label(raw_label)
            is_safe = norm.endswith(("_ok", "_worn", "_safe", "_pass", "_good")) or norm in {"ok", "safe", "pass"}
            out.append(
                {
                    "label": raw_label.replace("_", " ").title(),
                    "ok": is_safe,
                    "confidence": conf,
                    "bbox": box,
                }
            )
        return out

    def _parse_pose(self, preds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for p in preds:
            label = normalize_label(p.get("label"))
            meta = dict(p.get("metadata") or {})
            box = _valid_box(p.get("bbox"))
            if box is None:
                continue
            conf = float(p.get("confidence") or 0.0)
            if label == "person_pose":
                if conf < self.person_min_confidence:
                    continue
                fall_state = str(meta.get("fall_state") or "").upper()
                posture = str(meta.get("state") or "").lower()
                out.append(
                    {
                        "bbox": box,
                        "confidence": conf,
                        "track_id": p.get("track_id") if p.get("track_id") is not None else meta.get("local_track_id"),
                        "fall": fall_state in _FALL_STATES or posture == "lying",
                        "fall_confirmed": fall_state == "FALL_CONFIRMED",
                    }
                )
            elif label == "fall" and str(meta.get("event_state") or "started") != "ended":
                # Confirmed fall event: guarantee a red box even if no pose row matched.
                out.append(
                    {
                        "bbox": box,
                        "confidence": conf,
                        "track_id": p.get("track_id"),
                        "fall": True,
                        "fall_confirmed": True,
                        "event_only": True,
                    }
                )
        # Drop event-only boxes that duplicate a pose row (same person).
        persons = [o for o in out if not o.get("event_only")]
        for ev in [o for o in out if o.get("event_only")]:
            if not any(_center_inside(ev["bbox"], p["bbox"], 0.0) for p in persons):
                persons.append(ev)
            else:
                for p in persons:
                    if _center_inside(ev["bbox"], p["bbox"], 0.0):
                        p["fall"] = True
                        p["fall_confirmed"] = True
        return persons

    # ------------------------------------------------------------------ compose
    def compose(self, camera_id: str, now: Optional[float] = None, force: bool = False) -> Optional[Dict[str, Any]]:
        """Return an overlay payload, or None when throttled / nothing changed."""
        now = time.monotonic() if now is None else now
        st = self._cams.get(str(camera_id))
        if st is None or not st.frame_size:
            return None
        if not force and (now - st.last_sent_at) < self.min_interval_s:
            return None

        w, h = st.frame_size
        if w <= 0 or h <= 0:
            return None
        ppe = st.ppe if (now - st.ppe_at) <= self.stale_after_s else []
        pose = st.pose if (now - st.pose_at) <= self.stale_after_s else []
        custom = st.custom if (now - st.custom_at) <= self.stale_after_s else []

        detections: List[Dict[str, Any]] = []
        used_items = set()
        summary = {"persons": 0, "compliant": 0, "violations": 0, "falls": 0}

        def _norm(box: List[float]) -> Dict[str, float]:
            x1 = max(0.0, min(float(w), box[0]))
            y1 = max(0.0, min(float(h), box[1]))
            x2 = max(0.0, min(float(w), box[2]))
            y2 = max(0.0, min(float(h), box[3]))
            return {
                "bbox_x": round(x1 / w, 4),
                "bbox_y": round(y1 / h, 4),
                "bbox_w": round(max(0.0, x2 - x1) / w, 4),
                "bbox_h": round(max(0.0, y2 - y1) / h, 4),
            }

        for idx, person in enumerate(pose):
            items = [i for i, it in enumerate(ppe) if _center_inside(it["bbox"], person["bbox"])]
            used_items.update(items)
            # Per PPE item (helmet / vest), let the highest-confidence prediction decide
            # so a weak stray detection does not flicker a compliant worker's box red.
            best_by_item: Dict[str, Dict[str, Any]] = {}
            for i in items:
                it = ppe[i]
                prev = best_by_item.get(it["item"])
                if prev is None or it["confidence"] > prev["confidence"]:
                    best_by_item[it["item"]] = it
            bad = sorted(k for k, v in best_by_item.items() if not v["ok"])
            good = sorted(k for k, v in best_by_item.items() if v["ok"])
            summary["persons"] += 1
            if person["fall"]:
                status = "fall"
                label = "FALL DETECTED" if person.get("fall_confirmed") else "FALL"
                summary["falls"] += 1
            elif bad:
                status = "violation"
                label = " · ".join(_ITEM_TEXT[(b, False)] for b in bad)
                summary["violations"] += 1
            elif good:
                status = "ok"
                label = "PPE OK · " + " · ".join(_ITEM_TEXT[(g, True)] for g in good)
                summary["compliant"] += 1
            else:
                status = "neutral"
                label = "Person"
            detections.append(
                {
                    "id": f"p{person.get('track_id') if person.get('track_id') is not None else idx}",
                    "kind": "person",
                    "status": status,
                    "label": label,
                    "confidence": round(float(person["confidence"]), 3),
                    **_norm(person["bbox"]),
                }
            )

        for i, it in enumerate(ppe):
            if not pose:
                # No pose data: PPE item boxes carry the per-worker status on their own.
                if it["ok"]:
                    summary["compliant"] += 1
                else:
                    summary["violations"] += 1
            detections.append(
                {
                    "id": f"i{i}",
                    "kind": "ppe",
                    "status": "ok" if it["ok"] else "violation",
                    "label": _ITEM_TEXT[(it["item"], it["ok"])],
                    "confidence": round(float(it["confidence"]), 3),
                    "attached": i in used_items,
                    **_norm(it["bbox"]),
                }
            )

        for ci, cust in enumerate(custom):
            if cust["ok"]:
                summary["compliant"] += 1
            else:
                summary["violations"] += 1
            detections.append(
                {
                    "id": f"c{ci}",
                    "kind": "custom",
                    "status": "ok" if cust["ok"] else "violation",
                    "label": cust["label"],
                    "confidence": round(float(cust["confidence"]), 3),
                    **_norm(cust["bbox"]),
                }
            )

        is_empty = not detections
        if is_empty and st.last_sent_empty and not force and (now - st.last_sent_at) < self.empty_heartbeat_s:
            return None

        st.last_sent_at = now
        st.last_sent_empty = is_empty
        return {
            "camera_id": str(camera_id),
            "frame_size": [int(w), int(h)],
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "detections": detections[:60],
            "summary": summary,
        }
