"""Local adapter: frames of the existing ``CameraStream`` -> ``FallDetectionModule`` (Checkpoint 10).

The existing RTSP ingestion module is NOT changed. This adapter only USES its public interface
(``start()``, ``stop()``, ``get_frame()``, ``is_connected``) and adds what a live system needs:

* **pacing**: the camera delivers about 19.9 frames/s; the fall logic was evaluated at about 15 frames/s, so frames are
  taken at most ``target_fps`` times per second (the others are skipped, never queued, so the delay cannot grow);
* **duplicate protection**: ``get_frame()`` normally returns the LATEST frame, so polling faster than the camera would
  process the same picture twice; identical consecutive frames are skipped;
* **reconnect handling**: while the camera is disconnected nothing is processed; after a long outage
  (``reset_after_gap_s``) the module is reset so no stale person/state survives;
* **warm-up**: the first model call is slow (seconds); it is done before the live loop starts;
* **safe errors**: a failing frame is counted and skipped, the loop keeps running;
* **outputs**: events as JSON lines, one snapshot per ``started`` event, a summary with speed and counts.

The RTSP URL is never handled here (the stream object owns it) and is never printed.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import json
import time
from pathlib import Path
from typing import Any, Callable, Optional

import cv2
import numpy as np

_STATE_COLORS = {"NORMAL": (60, 200, 60), "POSSIBLE_FALL": (0, 165, 255), "FALL_CONFIRMED": (40, 40, 230), "RECOVERY": (230, 120, 40)}


def _default_utcnow() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def as_frame(obj: Any) -> Optional[np.ndarray]:
    """Normalise what ``get_frame()`` returned into a BGR image or None.

    Accepts an array, ``None``, ``(ok, frame)``, ``(frame, timestamp)`` or an object with a ``.frame`` attribute.
    """
    if obj is None:
        return None
    if isinstance(obj, np.ndarray):
        return obj if obj.ndim == 3 and obj.size else None
    if isinstance(obj, (tuple, list)):
        if len(obj) >= 1 and isinstance(obj[0], (bool, np.bool_)) and not obj[0]:
            return None
        for item in obj:
            if isinstance(item, np.ndarray) and item.ndim == 3 and item.size:
                return item
        return None
    inner = getattr(obj, "frame", None)
    return inner if isinstance(inner, np.ndarray) and inner.ndim == 3 and inner.size else None


def frame_signature(frame: np.ndarray) -> int:
    """Cheap fingerprint of a frame (a sparse sample of its pixels) to recognise 'the same picture again'."""
    return hash(frame[:: max(frame.shape[0] // 24, 1), :: max(frame.shape[1] // 24, 1)].tobytes())


def draw_overlay(frame: np.ndarray, result: Any, max_width: int = 960) -> np.ndarray:
    """Boxes, local ids, fall state and a banner, drawn from the module's output (for the live window and snapshots)."""
    s = min(1.0, max_width / frame.shape[1])
    img = cv2.resize(frame, (int(frame.shape[1] * s), int(frame.shape[0] * s))) if s < 1.0 else frame.copy()
    fall = False
    for d in result.detections:
        state = d.attributes.get("fall_state", "NORMAL")
        fall = fall or state == "FALL_CONFIRMED"
        col = _STATE_COLORS.get(state, (150, 150, 150))
        x1, y1, x2, y2 = [int(v * s) for v in d.bbox]
        cv2.rectangle(img, (x1, y1), (x2, y2), col, 4 if state in ("POSSIBLE_FALL", "FALL_CONFIRMED") else 2)
        pid = d.track_id if d.track_id is not None else d.attributes.get("local_track_id")
        cv2.putText(img, f"ID {pid} {state}", (x1, max(y1 - 8, 40)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2, cv2.LINE_AA)
    if fall:
        cv2.rectangle(img, (0, 0), (img.shape[1], 32), (40, 40, 230), -1)
        cv2.putText(img, "POTENTIAL FALL", (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    return img


class CameraRunner:
    """Runs the fall-detection module on a live (or simulated) stream."""

    def __init__(self, stream: Any, module: Any, target_fps: float = 15.0, reset_after_gap_s: float = 5.0, poll_s: float = 0.005,
                 save_dir: Optional[str] = None, on_event: Optional[Callable] = None, on_result: Optional[Callable] = None,
                 show: bool = False, manage_stream: bool = True, status_every_s: float = 10.0, max_consecutive_errors: int = 100,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
                 utcnow: Callable[[], _dt.datetime] = _default_utcnow, log: Callable[[str], None] = print) -> None:
        if target_fps <= 0 or poll_s <= 0 or reset_after_gap_s < 0:
            raise ValueError("target_fps and poll_s must be > 0, reset_after_gap_s >= 0")
        self.stream, self.module = stream, module
        self.min_interval = 1.0 / target_fps
        self.target_fps, self.reset_after_gap_s, self.poll_s = target_fps, reset_after_gap_s, poll_s
        self.save_dir = Path(save_dir) if save_dir else None
        self.on_event, self.on_result, self.show, self.manage_stream = on_event, on_result, show, manage_stream
        self.status_every_s, self.max_consecutive_errors = status_every_s, max_consecutive_errors
        self.clock, self.sleep, self.utcnow, self.log = clock, sleep, utcnow, log
        self.stats: dict[str, Any] = {}
        self._times_ms: list[float] = []

    # ------------------------------------------------------------------ helpers
    def warm_up(self, shape: tuple[int, int, int] = (1296, 2304, 3)) -> float:
        """One throw-away model call (the first call is slow), then reset the module. Returns the seconds it took."""
        t0 = self.clock()
        self.module.process_frame(np.zeros(shape, np.uint8), self.utcnow())
        self.module.reset()
        return self.clock() - t0

    def _connected(self) -> bool:
        v = getattr(self.stream, "is_connected", True)
        try:
            return bool(v() if callable(v) else v)
        except Exception:
            return False

    def _fetch(self) -> Optional[np.ndarray]:
        try:
            return as_frame(self.stream.get_frame())
        except Exception as exc:  # a broken read must not stop the loop
            self.stats["errors"] += 1
            self.log(f"get_frame() failed: {type(exc).__name__}")
            return None

    def _write_event(self, event: Any, frame: np.ndarray, result: Any) -> None:
        if self.save_dir is None:
            return
        self.save_dir.mkdir(parents=True, exist_ok=True)
        record = {"wall_time_utc": self.utcnow().isoformat(timespec="milliseconds"), **dataclasses.asdict(event)}
        if event.event_state == "started":
            (self.save_dir / "snapshots").mkdir(exist_ok=True)
            snap = self.save_dir / "snapshots" / f"{event.event_id}.jpg"
            if cv2.imwrite(str(snap), draw_overlay(frame, result)):
                record["snapshot"] = str(snap)
        with open(self.save_dir / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")

    # ------------------------------------------------------------------ main loop
    def run(self, max_seconds: Optional[float] = None, stop_flag: Optional[Callable[[], bool]] = None) -> dict:
        s = self.stats = {"received": 0, "processed": 0, "duplicates": 0, "no_frame": 0, "errors": 0, "reconnects": 0, "resets": 0,
                          "disconnected_s": 0.0, "events_started": 0, "events_ended": 0}
        self._times_ms = []
        t_begin = self.clock()
        last_proc, last_sig, disc_since, last_status, consecutive_errors = -1e9, None, None, t_begin, 0
        if self.manage_stream:
            self.stream.start()
        try:
            while True:
                now = self.clock()
                if max_seconds is not None and now - t_begin >= max_seconds:
                    break
                if stop_flag is not None and stop_flag():
                    break
                if not self._connected():
                    if disc_since is None:
                        disc_since = now
                        self.log("camera disconnected - waiting")
                    self.sleep(0.1)
                    continue
                if disc_since is not None:
                    gap = now - disc_since
                    s["disconnected_s"] += gap
                    s["reconnects"] += 1
                    if gap >= self.reset_after_gap_s:
                        self.module.reset()
                        s["resets"] += 1
                        last_sig = None
                    self.log(f"camera reconnected after {gap:.1f} s" + (" - module reset" if gap >= self.reset_after_gap_s else ""))
                    disc_since = None
                if now - last_proc < self.min_interval - 1e-9:
                    self.sleep(min(self.poll_s, self.min_interval - (now - last_proc)))
                    continue
                frame = self._fetch()
                if frame is None:
                    s["no_frame"] += 1
                    self.sleep(self.poll_s)
                    continue
                s["received"] += 1
                sig = frame_signature(frame)
                if sig == last_sig:
                    s["duplicates"] += 1
                    self.sleep(self.poll_s)
                    continue
                last_sig, last_proc = sig, now
                try:
                    t0 = self.clock()
                    result = self.module.process_frame(frame, self.utcnow())
                    self._times_ms.append(1000.0 * (self.clock() - t0))
                    consecutive_errors = 0
                except Exception as exc:
                    s["errors"] += 1
                    consecutive_errors += 1
                    self.log(f"processing failed: {type(exc).__name__}: {exc}")
                    if consecutive_errors >= self.max_consecutive_errors:
                        raise RuntimeError("Too many consecutive processing errors: stopping") from exc
                    continue
                s["processed"] += 1
                if self.on_result:
                    self.on_result(result)
                for e in result.events:
                    s["events_started" if e.event_state == "started" else "events_ended"] += 1
                    self.log(f"EVENT {e.event_state.upper()} potential_fall | person {e.attributes.get('local_track_id')} | confidence {e.confidence:.2f}")
                    self._write_event(e, frame, result)
                    if self.on_event:
                        self.on_event(e)
                if self.show:
                    try:
                        cv2.imshow("Operix fall detection (press q to quit)", draw_overlay(frame, result))
                        if cv2.waitKey(1) & 0xFF == ord("q"):
                            break
                    except cv2.error:
                        self.show = False
                        self.log("no display available: the window is disabled")
                if self.status_every_s and now - last_status >= self.status_every_s:
                    last_status = now
                    active = max(now - t_begin - s["disconnected_s"], 1e-6)
                    self.log(f"[{now - t_begin:6.0f} s] processed {s['processed']} frames ({s['processed'] / active:.1f}/s) | events {s['events_started']} started")
        finally:
            if self.manage_stream:
                try:
                    self.stream.stop()
                except Exception:
                    pass
            if self.show:
                try:
                    cv2.destroyAllWindows()
                except cv2.error:
                    pass
        return self._summary(self.clock() - t_begin)

    def _summary(self, elapsed: float) -> dict:
        s = dict(self.stats)
        ms = np.asarray(self._times_ms) if self._times_ms else np.zeros(1)
        active = max(elapsed - s["disconnected_s"], 1e-6)
        s.update(elapsed_s=round(elapsed, 2), achieved_fps=round(s["processed"] / active, 2), mean_ms=round(float(ms.mean()), 1),
                 p95_ms=round(float(np.percentile(ms, 95)), 1), max_ms=round(float(ms.max()), 1), target_fps=self.target_fps)
        warnings = []
        if s["processed"] and s["achieved_fps"] < 0.8 * self.target_fps:
            warnings.append(f"achieved {s['achieved_fps']} frames/s, below the {self.target_fps} used in the evaluation: the machine is too slow "
                            "or the camera too slow; the fall rules were NOT evaluated at this rate")
        if s["processed"] and s["achieved_fps"] < 8:
            warnings.append("below 8 frames/s the time windows of the fall rules contain too few observations: results are unreliable")
        s["warnings"] = warnings
        if self.save_dir is not None:
            self.save_dir.mkdir(parents=True, exist_ok=True)
            (self.save_dir / "summary.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
        return s


# --------------------------------------------------------------------------- tools for testing without the camera
class FileStreamSimulator:
    """Behaves like ``CameraStream`` (start, stop, get_frame, is_connected) but plays a video file in real time.

    ``get_frame()`` returns the picture that belongs to the CURRENT time (the same picture if called twice quickly, like a
    live camera that returns its latest frame). ``outages`` = list of (start_s, duration_s) during which
    ``is_connected`` is False and ``get_frame()`` returns None.
    """

    def __init__(self, path: str, loop: bool = True, outages=(), clock: Callable[[], float] = time.monotonic) -> None:
        self.path, self.loop, self.outages, self.clock = str(path), loop, list(outages), clock
        self._cap: Optional[cv2.VideoCapture] = None
        self._t0 = 0.0
        self._cached: tuple[int, Optional[np.ndarray]] = (-1, None)
        probe = cv2.VideoCapture(self.path)
        if not probe.isOpened():
            raise FileNotFoundError(f"Cannot open video: {path}")
        self.fps = float(probe.get(cv2.CAP_PROP_FPS) or 25.0)
        self.n_frames = int(probe.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        probe.release()

    def start(self) -> None:
        self._cap = cv2.VideoCapture(self.path)
        self._t0 = self.clock()
        self._cached = (-1, None)

    def stop(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    @property
    def is_connected(self) -> bool:
        if self._cap is None:
            return False
        t = self.clock() - self._t0
        return not any(a <= t < a + d for a, d in self.outages)

    def get_frame(self):
        if not self.is_connected:
            return None
        idx = int((self.clock() - self._t0) * self.fps)
        if self.n_frames:
            idx = idx % self.n_frames if self.loop else min(idx, self.n_frames - 1)
        if idx == self._cached[0]:
            return self._cached[1]
        if idx != self._cached[0] + 1:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = self._cap.read()
        self._cached = (idx, frame if ok else None)
        return self._cached[1]


def check_stream(stream: Any, seconds: float = 5.0, poll_s: float = 0.01, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, manage_stream: bool = True) -> dict:
    """Look at what the stream really returns, before running the module (answers: what does get_frame() give? how many
    DIFFERENT frames per second does the camera deliver?)."""
    if manage_stream:
        stream.start()
    kinds: dict[str, int] = {}
    shapes: set = set()
    distinct, last, calls, slowest = 0, None, 0, 0.0
    connected_seen = False
    t0 = clock()
    try:
        while clock() - t0 < seconds:
            connected = getattr(stream, "is_connected", True)
            connected_seen = connected_seen or bool(connected() if callable(connected) else connected)
            c0 = clock()
            try:
                raw = stream.get_frame()
            except Exception as exc:
                kinds[f"raises {type(exc).__name__}"] = kinds.get(f"raises {type(exc).__name__}", 0) + 1
                raw = None
            slowest = max(slowest, clock() - c0)
            calls += 1
            kinds[type(raw).__name__] = kinds.get(type(raw).__name__, 0) + 1
            frame = as_frame(raw)
            if frame is not None:
                shapes.add(tuple(frame.shape))
                sig = frame_signature(frame)
                distinct += int(sig != last)
                last = sig
            sleep(poll_s)
    finally:
        if manage_stream:
            try:
                stream.stop()
            except Exception:
                pass
    elapsed = max(clock() - t0, 1e-6)
    return {"seconds": round(elapsed, 1), "calls": calls, "get_frame returned": kinds, "frame shapes": sorted(shapes),
            "was_connected": connected_seen, "distinct frames": distinct, "camera frames per second (distinct)": round(distinct / elapsed, 1),
            "slowest get_frame call (s)": round(slowest, 3)}
