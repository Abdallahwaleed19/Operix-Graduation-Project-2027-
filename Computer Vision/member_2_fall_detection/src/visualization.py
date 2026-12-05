"""Drawing helpers: skeletons, boxes and labels on BGR frames (OpenCV)."""
from __future__ import annotations

from typing import Optional, Sequence

import cv2
import numpy as np

from .coco_keypoints import FALL_KEYPOINTS, SKELETON
from .pose_estimator import PersonPose

GREEN, ORANGE, RED, GRAY, WHITE, YELLOW = (60, 200, 60), (0, 140, 255), (40, 40, 230), (150, 150, 150), (255, 255, 255), (0, 220, 255)


def put_label(frame: np.ndarray, text: str, org: tuple[int, int], color=WHITE, bg=(0, 0, 0), scale: float = 0.55) -> None:
    """Text with a filled background so it stays readable on any image."""
    (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    x, y = int(org[0]), int(org[1])
    cv2.rectangle(frame, (x, y - th - base), (x + tw + 2, y + base), bg, -1)
    cv2.putText(frame, text, (x + 1, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def draw_pose(frame: np.ndarray, persons: Sequence[PersonPose], kp_thr: float = 0.5, show_conf: bool = False,
              box_color=GREEN, labels: Optional[Sequence[str]] = None) -> np.ndarray:
    """Draw boxes, bones and keypoints IN PLACE and return the frame.

    * a bone is drawn only if both of its keypoints have confidence >= ``kp_thr``
    * keypoints below ``kp_thr`` are drawn as small gray dots (they are unreliable)
    * ``show_conf`` prints each key body-joint confidence next to the joint
    """
    for i, p in enumerate(persons):
        x1, y1, x2, y2 = [int(v) for v in p.box_xyxy]
        cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
        tag = f"id {p.track_id}" if p.track_id is not None else f"person {i}"
        tag += f"  {p.box_conf:.2f}"
        if labels is not None and i < len(labels) and labels[i]:
            tag += f"  {labels[i]}"
        put_label(frame, tag, (x1, max(y1 - 4, 14)), color=WHITE, bg=(0, 90, 0))
        for a, b in SKELETON:
            if p.keypoints_conf[a] >= kp_thr and p.keypoints_conf[b] >= kp_thr:
                pa = tuple(int(v) for v in p.keypoints_xy[a])
                pb = tuple(int(v) for v in p.keypoints_xy[b])
                cv2.line(frame, pa, pb, ORANGE, 2, cv2.LINE_AA)
        for k, (pt, c) in enumerate(zip(p.keypoints_xy, p.keypoints_conf)):
            center = (int(pt[0]), int(pt[1]))
            if c >= kp_thr:
                cv2.circle(frame, center, 4, YELLOW, -1, cv2.LINE_AA)
                if show_conf and k in FALL_KEYPOINTS:
                    cv2.putText(frame, f"{c:.2f}", (center[0] + 5, center[1] - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.4, WHITE, 1, cv2.LINE_AA)
            elif c > 0:
                cv2.circle(frame, center, 2, GRAY, -1, cv2.LINE_AA)
    return frame


# --------------------------------------------------------------------------- fall-state overlay (Checkpoint 7)
from .temporal_analyzer import CONFIRMED, NORMAL, POSSIBLE, RECOVERY, DetectionConfig  # noqa: E402

BLUE = (230, 120, 40)
STATE_COLORS = {NORMAL: GREEN, POSSIBLE: (0, 165, 255), CONFIRMED: RED, RECOVERY: BLUE}      # BGR


def explain(info: dict, cfg: DetectionConfig) -> list[str]:
    """Short sentences saying WHY the person is in the current state (used on the video and in reports)."""
    state = info["state"]
    drop, torso, aspect = info["drop_ratio"], info.get("torso_angle_deg"), info["aspect_ratio"]
    torso_txt = "n/a" if torso is None or torso != torso else f"{torso:.0f}deg"
    lines = [f"drop {drop:.2f} (limit {cfg.min_drop_ratio:.2f})  torso {torso_txt}  aspect {aspect:.2f}"]
    if state == NORMAL:
        lines.append("armed: waiting for a rapid drop" if info.get("armed") else "NOT armed: appeared lying, must stand/sit first")
    elif state == POSSIBLE:
        lines.append("rapid change seen; is the person staying low?")
    elif state == CONFIRMED:
        lines.append("stayed low after the drop: POTENTIAL FALL")
    else:
        lines.append("event ended; cooldown")
    return lines


def draw_detector_overlay(frame: np.ndarray, infos: Sequence[dict], cfg: DetectionConfig, time_s: float) -> np.ndarray:
    """Colour the box of every tracked person by state and print the reason. Draws in place."""
    h, w = frame.shape[:2]
    any_fall = False
    for info in infos:
        color = STATE_COLORS.get(info["state"], GRAY)
        x1, y1, x2, y2 = [int(v) for v in info["box_xyxy"]]
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 4 if info["state"] in (POSSIBLE, CONFIRMED) else 2)
        put_label(frame, f"#{info['local_id']} {info['state']}", (x1, max(y1 - 22, 16)), color=WHITE, bg=color)
        for k, line in enumerate(explain(info, cfg)):
            put_label(frame, line, (x1, min(y2 + 18 + 20 * k, h - 4)), color=WHITE, bg=(40, 40, 40), scale=0.45)
        any_fall = any_fall or info["state"] == CONFIRMED
    if any_fall:
        cv2.rectangle(frame, (0, 0), (w, 34), RED, -1)
        cv2.putText(frame, "POTENTIAL FALL", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.9, WHITE, 2, cv2.LINE_AA)
    put_label(frame, f"t = {time_s:.2f} s", (w - 110, h - 8))
    return frame
