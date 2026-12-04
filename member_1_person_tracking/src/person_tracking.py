"""
Operix CV - Member 1: Person Detection + ByteTrack Tracking + Restricted Zone
=============================================================================
One consolidated file. Pipeline (README section 2.1):

  frame -> YOLO (class 0 = person) -> ByteTrack IDs -> foot point (bottom-center)
        -> point-in-polygon per zone -> debounced entry / exit events

Implements the CVModule contract from README section 6:
  PersonTrackingModule(config).process_frame(frame, timestamp, camera_id, context) -> FrameResult
  PersonTrackingModule.reset()

Colab usage (after Cell 1-3 of the README):
  !python person_tracking_module.py --selftest
  !python person_tracking_module.py --video /content/drive/MyDrive/operix-cv/test_clips/zone_cam01_001_20261120.mp4 \
        --zones zones.json --out-dir outputs/m1 --save-frames

Replace the fallback dataclasses with `from shared.schemas import ...` automatically
once the team's shared/schemas.py exists (the import below tries it first).
"""
from __future__ import annotations

import argparse
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

log = logging.getLogger("person_tracking")

# --------------------------------------------------------------------------- #
# 1. Schema (use the team's shared/schemas.py if it exists, else this fallback)
# --------------------------------------------------------------------------- #
try:
    from shared.schemas import Detection, Event, FrameResult  # type: ignore
except Exception:  # fallback = exact sketch from README 6.1

    @dataclass
    class Detection:
        label: str
        bbox: list
        confidence: float
        track_id: Optional[int] = None
        attributes: dict = field(default_factory=dict)

    @dataclass
    class Event:
        module: str
        event_type: str
        event_id: str
        event_state: str
        camera_id: str
        timestamp: str
        frame_index: int
        bbox: Optional[list] = None
        track_id: Optional[int] = None
        confidence: Optional[float] = None
        attributes: dict = field(default_factory=dict)

    @dataclass
    class FrameResult:
        module: str
        camera_id: str
        frame_index: int
        timestamp: str
        frame_size: list
        detections: list = field(default_factory=list)
        events: list = field(default_factory=list)
        schema_version: str = "1.0"


MODULE_NAME = "person_tracking"

# --------------------------------------------------------------------------- #
# 2. Config (no magic numbers in code: everything tunable lives here / in YAML)
# --------------------------------------------------------------------------- #
DEFAULT_CONFIG: dict[str, Any] = {
    "model_path": "yolo26n.pt",          # pretrained COCO, no training needed
    "tracker": "configs/bytetrack_custom.yaml",  # written automatically if missing
    "conf": 0.30,                        # detection threshold
    "imgsz": 640,                        # Ultralytics resizes internally; boxes come back in ORIGINAL pixels
    "device": None,                      # None = auto (GPU if available)
    "camera_id": "camera_01",
    "zones_path": "configs/zones.json",  # normalized polygons (0-1)
    "enter_frames": 5,                   # N consecutive frames inside before ENTRY
    "exit_frames": 10,                   # M consecutive frames visibly outside before EXIT
    "lost_frames": 40,                   # K consecutive occluded/missing frames before track_lost EXIT
    "cooldown_frames": 15,               # no re-trigger right after an exit
    "stale_after_frames": 300,           # forget idle (track, zone) state after this many frames
    "start_time": None,                  # ISO UTC for MP4 mode; None = now
    "fps": 19.9,                         # used only to build MP4 timestamps
}

# Ultralytics ByteTrack defaults. tracker_type MUST stay "bytetrack".
BYTETRACK_YAML = """\
tracker_type: bytetrack
track_high_thresh: 0.25
track_low_thresh: 0.1
new_track_thresh: 0.25
track_buffer: 45        # >= lost_frames so IDs survive temporary occlusions
match_thresh: 0.8
fuse_score: True
"""


def ensure_tracker_yaml(path: str) -> str:
    p = Path(path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(BYTETRACK_YAML)
        log.info("Wrote default ByteTrack config to %s", p)
    return str(p)


# --------------------------------------------------------------------------- #
# 3. Time helpers (timestamps must be ISO 8601 UTC with 'Z')
# --------------------------------------------------------------------------- #
def to_dt(ts: Any = None) -> datetime:
    if ts is None:
        return datetime.now(timezone.utc)
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(float(ts), tz=timezone.utc)
    if isinstance(ts, str):
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    raise TypeError(f"Unsupported timestamp type: {type(ts)}")


def iso_utc(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


# --------------------------------------------------------------------------- #
# 4. Zones (pure geometry)
# --------------------------------------------------------------------------- #
@dataclass
class Zone:
    zone_id: str
    polygon_norm: np.ndarray  # (K, 2) values in [0, 1]
    name: str = ""

    def to_pixels(self, width: int, height: int) -> np.ndarray:
        scale = np.array([width, height], dtype=np.float32)
        return (self.polygon_norm.astype(np.float32) * scale).astype(np.float32)


def load_zones(source: Any) -> list[Zone]:
    """source: path to zones.json, or an already-loaded dict.
    Format: {"zones": [{"zone_id": "zone_press_01", "name": "...", "polygon": [[x,y],...]}]}
    x, y are NORMALIZED (0-1) so the same file works at any resolution."""
    if isinstance(source, (str, Path)):
        data = json.loads(Path(source).read_text())
    else:
        data = source
    zones: list[Zone] = []
    for z in data.get("zones", []):
        poly = np.array(z["polygon"], dtype=np.float32)
        if poly.ndim != 2 or poly.shape[0] < 3 or poly.shape[1] != 2:
            raise ValueError(f"Zone {z.get('zone_id')}: polygon needs >= 3 [x, y] points")
        if poly.min() < 0.0 or poly.max() > 1.0:
            raise ValueError(f"Zone {z.get('zone_id')}: coordinates must be normalized (0-1)")
        zones.append(Zone(zone_id=z["zone_id"], polygon_norm=poly, name=z.get("name", "")))
    ids = [z.zone_id for z in zones]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate zone_id in zones config")
    return zones


def pixel_polygon_to_normalized(points_px: list, width: int, height: int) -> list:
    """Helper: read pixel coordinates off a frame, paste the result into zones.json."""
    return [[round(x / width, 4), round(y / height, 4)] for x, y in points_px]


def point_in_polygon(poly_px: np.ndarray, point) -> bool:
    return cv2.pointPolygonTest(poly_px.astype(np.float32), (float(point[0]), float(point[1])), False) >= 0


def foot_point(bbox) -> tuple:
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, y2)  # bottom-center, more accurate than the box center on the floor plane


# --------------------------------------------------------------------------- #
# 5. Debouncer: state per (track_id, zone_id)  (README 6.5)
# --------------------------------------------------------------------------- #
@dataclass
class _ZoneState:
    inside_count: int = 0
    outside_count: int = 0
    lost_count: int = 0
    active: bool = False
    event_id: Optional[str] = None
    started_at: Optional[datetime] = None
    cooldown_until: int = -1
    last_bbox: Optional[list] = None
    last_seen_frame: int = 0


class ZoneEventTracker:
    def __init__(
        self,
        enter_frames: int,
        exit_frames: int,
        lost_frames: int,
        cooldown_frames: int,
        stale_after_frames: int,
    ):
        self.n = enter_frames
        self.m = exit_frames
        self.k = lost_frames
        self.cooldown = cooldown_frames
        self.stale = stale_after_frames
        self.states: dict[tuple, _ZoneState] = {}

    def reset(self) -> None:
        self.states.clear()

    def update(self, frame_index: int, now: datetime, observed: dict) -> list[dict]:
        """observed: {(track_id, zone_id): (inside: bool, bbox)} for every visible track x zone.
        Keys missing this frame (occlusion / track lost) increment lost_count separately from outside_count."""
        out: list[dict] = []

        # 1. Visible tracks in current frame
        for key, (inside, bbox) in observed.items():
            st = self.states.get(key)
            if st is None:
                if not inside:
                    continue  # never entered: no state needed
                st = self.states[key] = _ZoneState()

            st.last_bbox, st.last_seen_frame = bbox, frame_index
            st.lost_count = 0  # track is visible again; clear temporary occlusion counter

            if inside:
                st.inside_count += 1
                st.outside_count = 0
                if not st.active and st.inside_count >= self.n and frame_index >= st.cooldown_until:
                    st.active, st.event_id, st.started_at = True, str(uuid.uuid4()), now
                    out.append(dict(kind="entry", key=key, event_id=st.event_id, bbox=bbox, extra={}))
            else:
                st.outside_count += 1
                st.inside_count = 0
                if st.active and st.outside_count >= self.m:
                    out.append(self._close(st, key, now, frame_index, bbox, "left_zone"))

        # 2. Occluded or lost tracks not present in current frame
        for key, st in list(self.states.items()):
            if key in observed:
                continue

            st.lost_count += 1
            st.inside_count = 0

            if st.active and st.lost_count >= self.k:
                out.append(self._close(st, key, now, frame_index, st.last_bbox, "track_lost"))
            elif not st.active and frame_index - st.last_seen_frame > self.stale:
                del self.states[key]

        return out

    def _close(self, st: _ZoneState, key, now, frame_index, bbox, reason) -> dict:
        dwell = (now - st.started_at).total_seconds() if st.started_at else None
        ev = dict(
            kind="exit",
            key=key,
            event_id=st.event_id,
            bbox=bbox,
            extra={"dwell_s": round(dwell, 2) if dwell is not None else None, "reason": reason},
        )
        st.active, st.event_id, st.started_at = False, None, None
        st.inside_count = st.outside_count = st.lost_count = 0
        st.cooldown_until = frame_index + self.cooldown
        return ev


# --------------------------------------------------------------------------- #
# 6. The module
# --------------------------------------------------------------------------- #
class PersonTrackingModule:
    def __init__(self, config: Optional[dict] = None, model: Any = None):
        self.cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.camera_id = self.cfg["camera_id"]
        self.tracker_cfg = ensure_tracker_yaml(self.cfg["tracker"])
        self.zones = self._load_zones()
        self.model = model if model is not None else self._load_model()
        self.events = ZoneEventTracker(
            self.cfg["enter_frames"],
            self.cfg["exit_frames"],
            self.cfg["lost_frames"],
            self.cfg["cooldown_frames"],
            self.cfg["stale_after_frames"],
        )
        self.frame_index = 0

    # -- setup ------------------------------------------------------------- #
    def _load_zones(self) -> list[Zone]:
        zp = self.cfg.get("zones")  # inline dict wins over file
        if zp is not None:
            return load_zones(zp)
        path = Path(self.cfg["zones_path"])
        if path.exists():
            return load_zones(path)
        log.warning("No zones file at %s: running detection + tracking only", path)
        return []

    def _load_model(self):
        from ultralytics import YOLO
        return YOLO(self.cfg["model_path"])

    # -- CVModule API ------------------------------------------------------ #
    def reset(self) -> None:
        """New video / reconnect after a long gap: fresh tracker + fresh zone state."""
        self.events.reset()
        self.frame_index = 0
        predictor = getattr(self.model, "predictor", None)
        for tr in getattr(predictor, "trackers", []) or []:
            try:
                tr.reset()
            except Exception as e:  # noqa: BLE001
                log.warning("Tracker reset failed: %s", e)
        try:
            from ultralytics.trackers.basetrack import BaseTrack
            BaseTrack.reset_id()  # ids start again from 1
        except Exception:  # noqa: BLE001
            pass

    def process_frame(self, frame, timestamp=None, camera_id: Optional[str] = None, context: Optional[dict] = None) -> FrameResult:
        cam = camera_id or self.camera_id
        idx = (context or {}).get("frame_index", self.frame_index)
        self.frame_index = idx + 1
        now = to_dt(timestamp)
        ts = iso_utc(now)

        if not (isinstance(frame, np.ndarray) and frame.ndim == 3 and frame.shape[2] == 3 and frame.size > 0):
            log.warning("Invalid frame at index %s: returning empty result", idx)
            return FrameResult(MODULE_NAME, cam, idx, ts, [0, 0], [], [])
        h, w = frame.shape[:2]

        try:
            persons = self._detect_and_track(frame)
        except Exception as e:  # noqa: BLE001  (a module never raises on bad input)
            log.exception("Inference failed at frame %s: %s", idx, e)
            return FrameResult(MODULE_NAME, cam, idx, ts, [w, h], [], [])

        zones_px = {z.zone_id: z.to_pixels(w, h) for z in self.zones}
        observed: dict = {}
        detections: list[Detection] = []
        for p in persons:
            fp = foot_point(p["bbox"])
            in_zones = [zid for zid, poly in zones_px.items() if point_in_polygon(poly, fp)]
            detections.append(Detection(
                label="person", bbox=[round(float(v), 1) for v in p["bbox"]],
                confidence=round(float(p["conf"]), 3), track_id=p["track_id"],
                attributes={"in_zones": in_zones}))
            if p["track_id"] is not None:  # never invent IDs: untracked boxes can't raise zone events
                for zid in zones_px:
                    observed[(p["track_id"], zid)] = (zid in in_zones, p["bbox"])

        events: list[Event] = []
        for ev in self.events.update(idx, now, observed):
            tid, zid = ev["key"]
            attrs = {"zone_id": zid, "point_used": "bottom_center", **ev["extra"]}
            events.append(Event(
                module=MODULE_NAME,
                event_type="restricted_zone_entry" if ev["kind"] == "entry" else "restricted_zone_exit",
                event_id=ev["event_id"],  # same id for the entry and its matching exit (one episode)
                event_state="started" if ev["kind"] == "entry" else "ended",
                camera_id=cam, timestamp=ts, frame_index=idx,
                bbox=[round(float(v), 1) for v in ev["bbox"]] if ev["bbox"] is not None else None,
                track_id=int(tid), confidence=1.0, attributes=attrs))
        return FrameResult(MODULE_NAME, cam, idx, ts, [w, h], detections, events)

    # -- inference --------------------------------------------------------- #
    def _detect_and_track(self, frame) -> list[dict]:
        kwargs = dict(persist=True, tracker=self.tracker_cfg, classes=[0],
                      conf=self.cfg["conf"], imgsz=self.cfg["imgsz"], verbose=False)
        if self.cfg["device"] is not None:
            kwargs["device"] = self.cfg["device"]
        r = self.model.track(frame, **kwargs)[0]  # do NOT resize the frame yourself
        boxes = r.boxes
        if boxes is None or len(boxes) == 0:
            return []
        xyxy = boxes.xyxy.cpu().numpy()
        conf = boxes.conf.cpu().numpy()
        ids = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else [None] * len(xyxy)
        return [{"bbox": xyxy[i].tolist(), "conf": conf[i], "track_id": (int(ids[i]) if ids[i] is not None else None)}
                for i in range(len(xyxy))]


# --------------------------------------------------------------------------- #
# 7. Visualization + MP4 runner
# --------------------------------------------------------------------------- #
def draw_result(frame, result: FrameResult, zones: list[Zone]):
    h, w = frame.shape[:2]
    out = frame.copy()
    overlay = out.copy()
    for z in zones:
        poly = z.to_pixels(w, h).astype(np.int32)
        cv2.fillPoly(overlay, [poly], (0, 0, 255))
        cv2.polylines(out, [poly], True, (0, 0, 255), 3)
        cv2.putText(out, z.zone_id, tuple(poly[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
    out = cv2.addWeighted(overlay, 0.2, out, 0.8, 0)
    for d in result.detections:
        x1, y1, x2, y2 = map(int, d.bbox)
        danger = bool(d.attributes.get("in_zones"))
        color = (0, 0, 255) if danger else (0, 200, 0)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        cv2.putText(out, f"ID {d.track_id} {d.confidence:.2f}", (x1, max(y1 - 8, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        cv2.circle(out, (int((x1 + x2) / 2), y2), 6, color, -1)  # the foot point used for zone tests
    for e in result.events:
        cv2.putText(out, f"{e.event_type} (ID {e.track_id})", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 255), 3)
    return out


def run_on_video(video_path: str, config: dict, out_dir: str, save_frames: bool = False, annotate: bool = True,
                 model: Any = None) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or config.get("fps", DEFAULT_CONFIG["fps"])
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    start = to_dt(config.get("start_time"))
    module = PersonTrackingModule(config, model=model)
    module.reset()

    writer = cv2.VideoWriter(str(out / "annotated.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H)) if annotate else None
    f_events = open(out / "events.jsonl", "w")
    f_frames = open(out / "frames.jsonl", "w") if save_frames else None
    ids_seen: set = set()
    n_events, n, t0 = 0, 0, time.time()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            ts = start + timedelta(seconds=n / fps)  # MP4 rule: start + frame_index / fps
            res = module.process_frame(frame, ts, context={"frame_index": n})
            ids_seen.update(d.track_id for d in res.detections if d.track_id is not None)
            for e in res.events:
                f_events.write(json.dumps(asdict(e)) + "\n")
                n_events += 1
            if f_frames:
                f_frames.write(json.dumps(asdict(res)) + "\n")
            if writer:
                writer.write(draw_result(frame, res, module.zones))
            n += 1
    finally:
        cap.release()
        f_events.close()
        if f_frames:
            f_frames.close()
        if writer:
            writer.release()
    elapsed = max(time.time() - t0, 1e-6)
    summary = {"frames": n, "processing_fps": round(n / elapsed, 1), "unique_track_ids": len(ids_seen),
               "events": n_events, "frame_size": [W, H], "out_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


# --------------------------------------------------------------------------- #
# 8. Self-test (no GPU, no weights: a fake model replays scripted people)
# --------------------------------------------------------------------------- #
class _T:  # tiny tensor stand-in
    def __init__(self, a): self.a = np.array(a)
    def cpu(self): return self
    def numpy(self): return self.a
    def __len__(self): return len(self.a)


class _Boxes:
    def __init__(self, xyxy, conf, ids):
        self.xyxy, self.conf = _T(xyxy), _T(conf)
        self.id = _T(ids) if ids is not None else None
    def __len__(self): return len(self.xyxy)


class _FakeModel:
    """script[frame] = list of (track_id, x_center, y_bottom)."""
    def __init__(self, script): self.script, self.i = script, 0
    def track(self, frame, **kw):
        people = self.script[self.i]; self.i += 1
        if not people:
            return [type("R", (), {"boxes": None})()]
        xyxy = [[x - 20, y - 100, x + 20, y] for _, x, y in people]
        return [type("R", (), {"boxes": _Boxes(xyxy, [0.9] * len(people), [t for t, _, _ in people])})()]


def selftest() -> None:
    zone = {"zones": [{"zone_id": "zone_test", "polygon": [[0.4, 0.4], [0.6, 0.4], [0.6, 0.6], [0.4, 0.6]]}]}
    # 1000x1000 frame: zone = x,y in [400, 600]
    outside, inside = (100, 900), (500, 500)
    script = []
    script += [[(1, *outside)]] * 3                       # id1 outside
    script += [[(1, *inside)]] * 8                        # id1 inside  -> ENTRY after N=3
    script += [[(1, *outside)]] * 6                       # id1 outside -> EXIT after M=3
    script += [[(2, *inside)]] * 6                        # id2 enters  -> ENTRY
    script += [[]] * 8                                    # id2 lost >= lost_frames(6) -> EXIT (track_lost)
    script += [[(3, *inside)]] * 2 + [[(3, *outside)]] * 3  # id3 flickers: too short -> NO entry

    # Temporary occlusion scenario (id4)
    script += [[(4, *inside)]] * 5                        # id4 inside  -> ENTRY (event_id_4)
    script += [[]] * 4                                    # id4 occluded 4 frames (< lost_frames=6) -> NO exit
    script += [[(4, *inside)]] * 4                        # id4 reappears -> SAME episode, NO duplicate entry
    script += [[(4, *outside)]] * 5                       # id4 leaves  -> EXIT (left_zone, same event_id_4)

    cfg = {
        "zones": zone,
        "enter_frames": 3,
        "exit_frames": 3,
        "lost_frames": 6,
        "cooldown_frames": 2,
        "tracker": "/tmp/bytetrack_selftest.yaml",
    }
    mod = PersonTrackingModule(cfg, model=_FakeModel(script))
    frame = np.zeros((1000, 1000, 3), np.uint8)
    t0 = datetime(2026, 11, 19, 10, 30, tzinfo=timezone.utc)
    evs = []
    for i in range(len(script)):
        r = mod.process_frame(frame, t0 + timedelta(seconds=i / 20))
        assert r.frame_size == [1000, 1000]
        evs += [(e.event_type, e.track_id, e.event_state, e.event_id, e.attributes) for e in r.events]

    kinds = [(k, t) for k, t, *_ in evs]
    assert kinds == [
        ("restricted_zone_entry", 1),
        ("restricted_zone_exit", 1),
        ("restricted_zone_entry", 2),
        ("restricted_zone_exit", 2),
        ("restricted_zone_entry", 4),
        ("restricted_zone_exit", 4),
    ], kinds

    # Verify same event_id per entry/exit episode (including id4 across occlusion)
    assert evs[0][3] == evs[1][3]
    assert evs[2][3] == evs[3][3]
    assert evs[4][3] == evs[5][3]
    assert len({evs[0][3], evs[2][3], evs[4][3]}) == 3

    # Verify exit reasons
    assert evs[1][4]["reason"] == "left_zone"
    assert evs[3][4]["reason"] == "track_lost"
    assert evs[5][4]["reason"] == "left_zone"

    # Verify flickering person triggered no events
    assert all(t != 3 for _, t in kinds)

    bad = mod.process_frame(None)                         # never raises on bad input
    assert bad.detections == [] and bad.events == []
    assert pixel_polygon_to_normalized([(1152, 648)], 2304, 1296) == [[0.5, 0.5]]
    ts = iso_utc(t0)
    assert ts.endswith("Z") and ts == "2026-11-19T10:30:00.000Z"
    print("SELFTEST PASSED:", len(evs), "events,", kinds)


# --------------------------------------------------------------------------- #
# 9. CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Operix Member 1: person tracking + restricted zones")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--video")
    ap.add_argument("--zones", default=DEFAULT_CONFIG["zones_path"])
    ap.add_argument("--model", default=DEFAULT_CONFIG["model_path"])
    ap.add_argument("--camera-id", default=DEFAULT_CONFIG["camera_id"])
    ap.add_argument("--start-time", default=None, help="ISO UTC, e.g. 2026-11-19T10:30:00Z")
    ap.add_argument("--conf", type=float, default=DEFAULT_CONFIG["conf"])
    ap.add_argument("--enter-frames", type=int, default=DEFAULT_CONFIG["enter_frames"])
    ap.add_argument("--exit-frames", type=int, default=DEFAULT_CONFIG["exit_frames"])
    ap.add_argument("--lost-frames", type=int, default=DEFAULT_CONFIG["lost_frames"])
    ap.add_argument("--out-dir", default="outputs/member_1")
    ap.add_argument("--save-frames", action="store_true", help="also write frames.jsonl (full FrameResult per frame)")
    ap.add_argument("--no-video", action="store_true", help="skip annotated.mp4")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if a.selftest:
        selftest()
        return
    if not a.video:
        ap.error("--video is required (or use --selftest)")
    cfg = {
        "model_path": a.model,
        "zones_path": a.zones,
        "camera_id": a.camera_id,
        "start_time": a.start_time,
        "conf": a.conf,
        "enter_frames": a.enter_frames,
        "exit_frames": a.exit_frames,
        "lost_frames": a.lost_frames,
    }
    print(json.dumps(run_on_video(a.video, cfg, a.out_dir, a.save_frames, not a.no_video), indent=2))


if __name__ == "__main__":
    main()