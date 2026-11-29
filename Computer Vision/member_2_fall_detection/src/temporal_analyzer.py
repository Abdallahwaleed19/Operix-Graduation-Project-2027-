"""Temporal, rule-based fall logic for ONE person (Checkpoint 6).

Idea: a fall is a RAPID DROP of the body followed by STAYING LOW. Neither alone is enough:
  * posture alone is not enough: people sleep, sit and lie down on purpose (daily activities in the dev data
    already reach a torso angle of about 45 degrees at the median);
  * a quick drop alone is not enough: sitting down fast, kneeling or bending also lower the hips.

States (the simplest design that handles the cases we know)::

    NORMAL --(rapid drop AND low posture)--> POSSIBLE_FALL
    POSSIBLE_FALL --(stays lying long enough)--> FALL_CONFIRMED          (emits "started" once)
    POSSIBLE_FALL --(upright again quickly / timeout)--> NORMAL          (it was not a fall)
    FALL_CONFIRMED --(upright for a while / person lost)--> RECOVERY     (emits "ended" once)
    RECOVERY --(cooldown over)--> NORMAL

All durations are SECONDS taken from the frame time stamps, so the logic works at 15, 20 or 30 frames per second.
Nothing here depends on a pose model: the input is ``Features`` (see ``from_observation`` / ``from_row``).
All thresholds come from ``DetectionConfig`` (configs/thresholds.yaml); none is hard-coded below.
These are rules, not a medical device: the output is a POTENTIAL fall event.
"""
from __future__ import annotations

import logging
import math
import statistics
import uuid
from collections import deque
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Mapping, Optional, Union

from .config import load_yaml

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]

NORMAL, POSSIBLE, CONFIRMED, RECOVERY = "NORMAL", "POSSIBLE_FALL", "FALL_CONFIRMED", "RECOVERY"


# --------------------------------------------------------------------------- configuration
@dataclass(frozen=True)
class DetectionConfig:
    history_s: float = 4.0
    drop_window_s: float = 1.0
    min_drop_ratio: float = 0.30
    min_window_samples: int = 3
    possible_torso_angle_deg: float = 40.0
    possible_aspect_ratio: float = 0.9
    lying_torso_angle_deg: float = 60.0
    lying_aspect_ratio: float = 1.2
    upright_torso_angle_deg: float = 35.0
    upright_aspect_ratio: float = 1.0
    confirm_low_s: float = 1.0
    low_fraction: float = 0.7
    possible_timeout_s: float = 4.0
    cancel_upright_s: float = 0.7
    recover_confirm_s: float = 1.5
    cooldown_s: float = 5.0
    rearm_s: float = 1.0
    max_missing_s: float = 2.0
    lost_end_s: float = 3.0
    confirm_on_loss: bool = False
    loss_confirm_s: float = 1.0
    confirm_mode: str = "since_possible"      # "since_possible" (v1) | "sliding": lying share of the LAST confirm_low_s seconds
    posture_trigger: bool = False             # extra trigger: very fast change to a lying posture, even if the hips barely drop
    posture_window_s: float = 0.6
    min_torso_increase_deg: float = 45.0
    min_aspect_increase: float = 1.0
    posture_ignore_edge_cut: bool = False     # ignore the posture trigger while the box touches the left/right/top frame edge

    def __post_init__(self) -> None:
        positive = ["history_s", "drop_window_s", "min_drop_ratio", "confirm_low_s", "possible_timeout_s", "cancel_upright_s",
                    "recover_confirm_s", "max_missing_s", "lost_end_s", "loss_confirm_s", "possible_aspect_ratio",
                    "lying_aspect_ratio", "upright_aspect_ratio", "posture_window_s", "min_torso_increase_deg", "min_aspect_increase"]
        for name in positive:
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be > 0")
        for name in ("cooldown_s", "rearm_s"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")
        if self.min_window_samples < 2:
            raise ValueError("min_window_samples must be >= 2")
        if not 0.0 < self.low_fraction <= 1.0:
            raise ValueError("low_fraction must be in (0, 1]")
        for name in ("possible_torso_angle_deg", "lying_torso_angle_deg", "upright_torso_angle_deg"):
            if not 0.0 <= getattr(self, name) <= 90.0:
                raise ValueError(f"{name} must be in [0, 90]")
        if self.possible_torso_angle_deg > self.lying_torso_angle_deg or self.possible_aspect_ratio > self.lying_aspect_ratio:
            raise ValueError("'possible' thresholds must not be stricter than the 'lying' thresholds")
        if self.drop_window_s > self.history_s:
            raise ValueError("drop_window_s must be <= history_s")
        if self.loss_confirm_s > self.max_missing_s:
            raise ValueError("loss_confirm_s must be <= max_missing_s")
        if self.confirm_mode not in ("since_possible", "sliding"):
            raise ValueError("confirm_mode must be 'since_possible' or 'sliding'")
        if self.posture_window_s > self.history_s:
            raise ValueError("posture_window_s must be <= history_s")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DetectionConfig":
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Unknown detection settings: {sorted(unknown)}")
        return cls(**data)

    @classmethod
    def from_yaml(cls, path: PathLike, section: str = "detection") -> "DetectionConfig":
        return cls.from_dict(load_yaml(path).get(section, {}))


# --------------------------------------------------------------------------- data
@dataclass
class Features:
    """What the fall logic needs to know about one person in one frame."""
    frame_index: int
    time_s: float
    box_xyxy: tuple[float, float, float, float]
    body_center: tuple[float, float]
    scale_px: float
    torso_angle_deg: Optional[float]
    aspect_ratio: float
    box_conf: float = 1.0
    quality: str = "good"
    track_id: Optional[int] = None
    edge_cut: bool = False         # box touches the left, right or top border: the person is probably partly outside the picture

    @classmethod
    def from_observation(cls, o: Any) -> "Features":
        """From a ``PoseObservation`` (live pipeline)."""
        return cls(o.frame_index, o.time_s, tuple(o.box_xyxy), tuple(o.body_center), o.scale_px, o.torso_angle_deg,
                   o.aspect_ratio, o.box_conf, o.quality, o.track_id,
                   bool(o.cut_left or o.cut_right or o.cut_top) if hasattr(o, "cut_left") else False)

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Features":
        """From one row of the saved observation table (offline replay)."""
        def num(key: str) -> Optional[float]:
            v = row.get(key)
            return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)
        tid = num("track_id")
        return cls(int(row["frame_index"]), float(row["time_s"]),
                   (float(row["box_x1"]), float(row["box_y1"]), float(row["box_x2"]), float(row["box_y2"])),
                   (float(row["body_cx"]), float(row["body_cy"])), float(row["scale_px"]), num("torso_angle_deg"),
                   float(row["aspect_ratio"]), float(row.get("box_conf", 1.0)), str(row.get("quality", "good")),
                   None if tid is None else int(tid), bool(row.get("cut_left", False) or row.get("cut_right", False) or row.get("cut_top", False)))


@dataclass
class FallEvent:
    """Internal event. Checkpoint 9 maps it to the shared Operix event schema."""
    kind: str                      # "started" | "ended"
    event_id: str                  # same id for the started and ended message of one incident
    person_key: Any
    local_id: int                  # local to this detector instance, NOT a global track id
    time_s: float
    frame_index: int
    onset_time_s: float            # estimated start of the drop
    confidence: float              # heuristic score 0..1, not a calibrated probability
    bbox: tuple[float, float, float, float]
    reason: str                    # started: "drop_and_stay_low" | "lost_after_drop"; ended: "recovered" | "lost"
    attributes: dict = field(default_factory=dict)


@dataclass
class _Sample:
    t: float
    cy_raw: float
    cy: float                      # median of the last 3 raw values (removes single-frame jitter)
    scale: float
    torso: Optional[float]
    aspect: float
    lying: bool
    low: bool
    upright: bool


# --------------------------------------------------------------------------- one person
class PersonState:
    """State machine and short history for one person. Never sees data of another person."""

    def __init__(self, key: Any, local_id: int, cfg: DetectionConfig) -> None:
        self.key, self.local_id, self.cfg = key, local_id, cfg
        self.samples: deque[_Sample] = deque()
        self.state = NORMAL
        self.armed: Optional[bool] = None          # None until the first observation
        self.expired = False
        self.last_seen: Optional[float] = None
        self.last_feat: Optional[Features] = None
        self._notlying_since: Optional[float] = None
        self._since = self._onset = 0.0
        self._lying_n = self._total_n = 0
        self._max_drop = 0.0
        self._upright_since: Optional[float] = None
        self._event_id = ""
        self._confirmed_at = 0.0
        self._cooldown_until = 0.0
        self._start_conf = 0.0
        self.last_drop_ratio = 0.0
        self.last_torso_inc = self.last_aspect_inc = 0.0
        self._trigger = "drop"
        self._conf_lying_fraction: Optional[float] = None

    # -- classification of one observation
    def _classify(self, f: Features) -> tuple[bool, bool, bool]:
        c = self.cfg
        torso = f.torso_angle_deg
        lying = (torso is not None and torso >= c.lying_torso_angle_deg) or f.aspect_ratio >= c.lying_aspect_ratio
        low = (torso is not None and torso >= c.possible_torso_angle_deg) or f.aspect_ratio >= c.possible_aspect_ratio
        upright = f.aspect_ratio <= c.upright_aspect_ratio and (torso is None or torso <= c.upright_torso_angle_deg)
        return lying, low, upright

    def _drop(self, now: float) -> tuple[float, float]:
        """(drop ratio, time of the highest position) inside the drop window. Ratio = fall of the hip centre / body length."""
        window = [s for s in self.samples if s.t >= now - self.cfg.drop_window_s - 1e-9]
        if len(window) < self.cfg.min_window_samples:
            return 0.0, now
        scale = statistics.median(s.scale for s in window)
        cy_min = min(s.cy for s in window)                         # smallest y = highest position in the picture
        # onset = the LAST moment the body was still (almost) at its highest position, i.e. where the drop started
        t_high = max(s.t for s in window if s.cy <= cy_min + 0.02 * max(scale, 1.0))
        return max(0.0, (window[-1].cy - cy_min) / max(scale, 1.0)), t_high

    def _posture_change(self, now: float) -> tuple[float, float, float]:
        """(torso increase in degrees, aspect-ratio increase, time of the calmest posture) inside the posture window."""
        c = self.cfg
        window = [x for x in self.samples if x.t >= now - c.posture_window_s - 1e-9]
        last = window[-1]
        torsos = [x for x in window if x.torso is not None]
        t_inc, t_time = 0.0, now
        if last.torso is not None and torsos:
            low = min(x.torso for x in torsos)
            t_inc = max(0.0, last.torso - low)
            t_time = max(x.t for x in torsos if x.torso <= low + 2.0)
        a_low = min(x.aspect for x in window)
        a_inc = max(0.0, last.aspect - a_low)
        a_time = max(x.t for x in window if x.aspect <= a_low + 0.05)
        return t_inc, a_inc, (t_time if t_inc >= self.cfg.min_torso_increase_deg else a_time)

    # -- update with a new observation
    def update(self, f: Features) -> list[FallEvent]:
        c, t, events = self.cfg, f.time_s, []
        if self.last_seen is not None and t < self.last_seen - 1e-6:
            logger.warning("Time went backwards for person %s; its history was cleared", self.local_id)
            self.samples.clear()
        self.last_seen, self.last_feat = t, f
        lying, low, upright = self._classify(f)
        recent = [s.cy_raw for s in list(self.samples)[-2:]] + [f.body_center[1]]
        smp = _Sample(t, f.body_center[1], statistics.median(recent), max(f.scale_px, 1.0), f.torso_angle_deg,
                      f.aspect_ratio, lying, low, upright)
        self.samples.append(smp)
        while self.samples and t - self.samples[0].t > c.history_s:
            self.samples.popleft()
        self._update_arming(smp)
        ratio, t_high = self._drop(t)
        self.last_drop_ratio = ratio
        t_inc, a_inc, t_post = self._posture_change(t)
        self.last_torso_inc, self.last_aspect_inc = t_inc, a_inc

        if self.state == NORMAL:
            drop_trigger = ratio >= c.min_drop_ratio and smp.low
            posture_trigger = (c.posture_trigger and smp.lying and not (c.posture_ignore_edge_cut and f.edge_cut) and
                               (t_inc >= c.min_torso_increase_deg or a_inc >= c.min_aspect_increase))
            if self.armed and (drop_trigger or posture_trigger):
                self.state, self._since = POSSIBLE, t
                self._onset = t_high if drop_trigger else t_post
                self._trigger = "drop+posture" if (drop_trigger and posture_trigger) else ("drop" if drop_trigger else "posture")
                self._lying_n, self._total_n, self._max_drop, self._upright_since = int(smp.lying), 1, ratio, None
        elif self.state == POSSIBLE:
            self._total_n += 1
            self._lying_n += int(smp.lying)
            self._max_drop = max(self._max_drop, ratio)
            if smp.upright:
                self._upright_since = self._upright_since if self._upright_since is not None else t
                if t - self._upright_since >= c.cancel_upright_s:          # stood up quickly: not a fall
                    self.state = NORMAL
                    return events
            else:
                self._upright_since = None
            elapsed = t - self._since
            if c.confirm_mode == "sliding":
                win = [x for x in self.samples if x.t >= t - c.confirm_low_s - 1e-9]
                frac = sum(x.lying for x in win) / len(win)
                confirmed = len(win) >= 2 and win[-1].t - win[0].t >= 0.8 * c.confirm_low_s and frac >= c.low_fraction and smp.lying
                self._conf_lying_fraction = frac
            else:
                confirmed = elapsed >= c.confirm_low_s and self._lying_n / self._total_n >= c.low_fraction and smp.lying
            if confirmed:
                events.append(self._confirm(f, "drop_and_stay_low", 1.0))
            elif elapsed >= c.possible_timeout_s:
                self.state = NORMAL
                self.armed = not smp.lying
                self._notlying_since = None
        elif self.state == CONFIRMED:
            if smp.upright:
                self._upright_since = self._upright_since if self._upright_since is not None else t
                if t - self._upright_since >= c.recover_confirm_s:
                    events.append(self._end(f, t, "recovered"))
            else:
                self._upright_since = None
        elif self.state == RECOVERY and t >= self._cooldown_until:
            self.state = NORMAL
            self.armed = not smp.lying
            self._notlying_since = None
        return events

    def _update_arming(self, smp: _Sample) -> None:
        """A person who first appears already lying (sleeping, resting) must not trigger an event.
        They are 'armed' only after they have been seen NOT lying for ``rearm_s``."""
        if self.armed is None:
            self.armed = not smp.lying
            return
        if self.armed:
            return
        if smp.lying:
            self._notlying_since = None
        else:
            self._notlying_since = smp.t if self._notlying_since is None else self._notlying_since
            if smp.t - self._notlying_since >= self.cfg.rearm_s:
                self.armed = True

    def on_missing(self, now: float) -> list[FallEvent]:
        """Called when the person was NOT seen in the current frame."""
        c, events = self.cfg, []
        if self.last_seen is None or self.last_feat is None:
            return events
        gap = now - self.last_seen
        if self.state == POSSIBLE and c.confirm_on_loss and gap >= c.loss_confirm_s and self.samples and self.samples[-1].low:
            events.append(self._confirm(self.last_feat, "lost_after_drop", 0.7))
        if self.state == CONFIRMED and gap >= c.lost_end_s:
            events.append(self._end(self.last_feat, now, "lost"))
        if gap > c.max_missing_s and self.state != CONFIRMED:
            self.expired = True
        return events

    # -- transitions that emit events
    def _confirm(self, f: Features, reason: str, factor: float) -> FallEvent:
        n = max(self._total_n, 1)
        lying_fraction = self._conf_lying_fraction if (self.cfg.confirm_mode == "sliding" and self._conf_lying_fraction is not None) else self._lying_n / n
        torso_share = sum(s.torso is not None for s in self.samples) / max(len(self.samples), 1)
        drop_score = min(self._max_drop / (2 * self.cfg.min_drop_ratio), 1.0)
        self._start_conf = round(factor * (0.4 * drop_score + 0.4 * lying_fraction + 0.2 * torso_share), 3)
        self.state, self._event_id, self._confirmed_at, self._upright_since = CONFIRMED, uuid.uuid4().hex, f.time_s, None
        return FallEvent("started", self._event_id, self.key, self.local_id, f.time_s, f.frame_index, self._onset, self._start_conf,
                         f.box_xyxy, reason, {"drop_ratio": round(self._max_drop, 3), "lying_fraction": round(lying_fraction, 3), "trigger": self._trigger,
                                              "torso_angle_deg": f.torso_angle_deg, "aspect_ratio": round(f.aspect_ratio, 3),
                                              "delay_from_onset_s": round(f.time_s - self._onset, 3)})

    def _end(self, f: Features, now: float, reason: str) -> FallEvent:
        self.state, self._cooldown_until, self._upright_since = RECOVERY, now + self.cfg.cooldown_s, None
        if reason == "lost":
            self.expired = True
        else:
            self.armed = True
        return FallEvent("ended", self._event_id, self.key, self.local_id, now, f.frame_index, self._onset, self._start_conf,
                         f.box_xyxy, reason, {"duration_s": round(now - self._confirmed_at, 3)})

    def trace_row(self, f: Features) -> dict:
        lying, low, upright = self._classify(f)
        return {"time_s": f.time_s, "frame_index": f.frame_index, "local_id": self.local_id, "state": self.state,
                "armed": bool(self.armed), "drop_ratio": round(self.last_drop_ratio, 3), "torso_increase_deg": round(self.last_torso_inc, 1),
                "aspect_increase": round(self.last_aspect_inc, 2), "torso_angle_deg": f.torso_angle_deg,
                "aspect_ratio": round(f.aspect_ratio, 3), "lying": lying, "low": low, "upright": upright}
