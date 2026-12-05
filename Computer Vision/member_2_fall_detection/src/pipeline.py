"""End-to-end offline processing of one video: pose -> features -> fall logic -> annotated video + logs (Checkpoint 7).

This is the same chain the live module will run frame by frame; here it reads a file instead of a camera.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union

import cv2
import pandas as pd

from .fall_detector import FallDetector
from .keypoint_extractor import ExtractorConfig, extract_observation
from .person_association import AssociationConfig
from .pose_estimator import PoseEstimator
from .temporal_analyzer import DetectionConfig, FallEvent, Features
from .video_processor import VideoSink, iter_video_frames
from .visualization import draw_detector_overlay, draw_pose, put_label

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]


@dataclass
class PipelineResult:
    events: list[FallEvent]
    log: pd.DataFrame
    stats: dict


def event_to_dict(e: FallEvent) -> dict:
    d = dataclasses.asdict(e)
    d["person_key"] = [str(x) for x in e.person_key]      # JSON friendly, e.g. ["local", "1"]
    d["bbox"] = [round(float(v), 1) for v in e.bbox]
    return d


def process_video(video_path: PathLike, estimator: PoseEstimator, ext_cfg: ExtractorConfig, det_cfg: DetectionConfig,
                  assoc_cfg: Optional[AssociationConfig] = None, out_video: Optional[PathLike] = None,
                  out_log_csv: Optional[PathLike] = None, out_events_json: Optional[PathLike] = None,
                  stride: int = 1, max_frames: Optional[int] = None) -> PipelineResult:
    """Run the whole chain on a video file. Outputs are optional; the video is annotated only if ``out_video`` is set.

    Log: one row per person per frame (state, drop ratio, posture indicators, events in that frame).
    Events: JSON list of ``started`` / ``ended`` events. The video file is always closed, even if an error occurs.
    """
    estimator.reset()
    detector = FallDetector(det_cfg, assoc_cfg)
    events: list[FallEvent] = []
    rows: list[dict] = []
    sink: Optional[VideoSink] = None
    n_frames = 0
    t0 = time.perf_counter()
    try:
        for fi in iter_video_frames(video_path, stride=stride, max_frames=max_frames):
            n_frames += 1
            h, w = fi.frame.shape[:2]
            persons = estimator.infer(fi.frame)
            feats = []
            for i, p in enumerate(persons):
                o = extract_observation(p, fi.index, fi.time_s, (w, h), ext_cfg, person_idx=i)
                if o is not None:
                    feats.append(Features.from_observation(o))
            new_events = detector.update(feats, fi.time_s)
            events += new_events
            names = {e.local_id: e.kind for e in new_events}
            for info in detector.last_frame:
                rows.append({"time_s": round(fi.time_s, 3), "frame_index": fi.index, "local_id": info["local_id"],
                             "state": info["state"], "armed": info["armed"], "drop_ratio": info["drop_ratio"],
                             "torso_increase_deg": info["torso_increase_deg"], "aspect_increase": info["aspect_increase"],
                             "torso_angle_deg": info["torso_angle_deg"], "aspect_ratio": info["aspect_ratio"], "lying": info["lying"],
                             "event": names.get(info["local_id"], "")})
            if out_video is not None:
                if sink is None:
                    sink = VideoSink(out_video, 0, (w, h))
                    cap = cv2.VideoCapture(str(video_path))
                    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                    cap.release()
                    sink.fps = fps / stride if fps > 0 else 15.0
                    sink.__enter__()
                img = draw_pose(fi.frame.copy(), persons)
                draw_detector_overlay(img, detector.last_frame, det_cfg, fi.time_s)
                if not persons:
                    put_label(img, "no person detected", (10, 60))
                sink.write(img)
    finally:
        if sink is not None:
            sink.__exit__(None, None, None)
    log = pd.DataFrame(rows)
    if out_log_csv is not None:
        Path(out_log_csv).parent.mkdir(parents=True, exist_ok=True)
        log.to_csv(out_log_csv, index=False)
    if out_events_json is not None:
        Path(out_events_json).parent.mkdir(parents=True, exist_ok=True)
        Path(out_events_json).write_text(json.dumps([event_to_dict(e) for e in events], indent=2), encoding="utf-8")
    elapsed = time.perf_counter() - t0
    stats = {"frames": n_frames, "seconds": round(elapsed, 2), "fps": round(n_frames / elapsed, 1) if elapsed > 0 else 0.0,
             "started": sum(e.kind == "started" for e in events), "ended": sum(e.kind == "ended" for e in events)}
    return PipelineResult(events, log, stats)
