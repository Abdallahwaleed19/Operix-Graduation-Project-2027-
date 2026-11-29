"""COCO-17 keypoint definitions used by Ultralytics YOLO pose models.

Order verified against the official Ultralytics Pose documentation (YOLO26 pose, COCO keypoints).
"""
from __future__ import annotations

KEYPOINT_NAMES = [
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
]
KP = {name: i for i, name in enumerate(KEYPOINT_NAMES)}
NUM_KEYPOINTS = len(KEYPOINT_NAMES)

# Pairs of keypoint indices that are drawn as bones.
SKELETON = [
    (15, 13), (13, 11), (16, 14), (14, 12), (11, 12),      # legs and pelvis
    (5, 11), (6, 12), (5, 6),                              # torso
    (5, 7), (7, 9), (6, 8), (8, 10),                       # arms
    (0, 1), (0, 2), (1, 3), (2, 4), (0, 5), (0, 6),        # head
]
# Keypoints that matter most for fall detection.
FALL_KEYPOINTS = [KP["left_shoulder"], KP["right_shoulder"], KP["left_hip"], KP["right_hip"],
                  KP["left_knee"], KP["right_knee"], KP["left_ankle"], KP["right_ankle"]]
