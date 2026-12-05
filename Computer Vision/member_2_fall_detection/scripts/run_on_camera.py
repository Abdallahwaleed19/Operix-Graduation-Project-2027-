"""Run the Operix fall-detection module on the live camera (or on a video file that plays like a camera).

Examples (Windows PowerShell, from the folder that contains member_2_fall_detection):

  # 1) look at what your CameraStream really returns (no model needed)
  python member_2_fall_detection\\scripts\\run_on_camera.py --check-stream --project-dir C:\\path\\to\\your\\ingestion --camera-class camera_stream:CameraStream

  # 2) rehearse everything WITHOUT the camera: a video file plays like a live stream
  python member_2_fall_detection\\scripts\\run_on_camera.py --video C:\\videos\\fall.mp4 --max-seconds 30 --show --save-dir out_sim

  # 3) the real camera (the URL comes from the environment variable, never from this file)
  python member_2_fall_detection\\scripts\\run_on_camera.py --project-dir C:\\path\\to\\your\\ingestion --camera-class camera_stream:CameraStream --show --save-dir out_live

Stop with Ctrl+C (or press q in the window). The RTSP URL is never printed.
"""
from __future__ import annotations

import argparse
import importlib
import inspect
import json
import os
import sys
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))                       # makes "member_2_fall_detection" importable
sys.path.insert(0, str(ROOT))                              # makes "src" importable

from src.camera_adapter import CameraRunner, FileStreamSimulator, check_stream  # noqa: E402


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fall detection on a live camera or a simulated stream")
    p.add_argument("--camera-class", default="camera_stream:CameraStream", help="'module:Class' of your existing CameraStream (the module must be importable)")
    p.add_argument("--project-dir", default=None, help="folder that contains your CameraStream module (added to the import path)")
    p.add_argument("--url-env", default="OPERIX_RTSP_URL", help="name of the environment variable that holds the RTSP URL")
    p.add_argument("--video", default=None, help="simulate the camera with this video file (no camera needed)")
    p.add_argument("--outage", action="append", default=[], help="simulate a disconnection: 'start_s:duration_s' (with --video), repeatable")
    p.add_argument("--check-stream", action="store_true", help="only look at what get_frame() returns for a few seconds, then exit")
    p.add_argument("--weights", default=str(ROOT / "weights" / "yolo26n-pose.pt"), help="pose weights file (yolo26n-pose.pt)")
    p.add_argument("--frozen", default=str(ROOT / "configs" / "frozen_v1.yaml"), help="the frozen configuration")
    p.add_argument("--camera-id", default="camera_01")
    p.add_argument("--device", default=None, help="'cpu', '0' (first GPU) ... default: automatic")
    p.add_argument("--target-fps", type=float, default=15.0)
    p.add_argument("--reset-after-gap", type=float, default=5.0, help="reset the module after a disconnection of at least this many seconds")
    p.add_argument("--max-seconds", type=float, default=None)
    p.add_argument("--save-dir", default=None, help="folder for events.jsonl, snapshots/ and summary.json")
    p.add_argument("--show", action="store_true", help="show a live window with boxes, ids and states")
    return p.parse_args(argv)


def build_stream(args: argparse.Namespace):
    if args.video:
        outages = []
        for o in args.outage:
            a, d = o.split(":")
            outages.append((float(a), float(d)))
        return FileStreamSimulator(args.video, outages=outages)
    if args.project_dir:
        sys.path.insert(0, args.project_dir)
    url = os.environ.get(args.url_env)
    if not url:
        raise SystemExit(f"The environment variable {args.url_env} is not set. PowerShell:  $env:{args.url_env} = \"rtsp://...\"")
    mod_name, cls_name = args.camera_class.split(":")
    cls = getattr(importlib.import_module(mod_name), cls_name)
    try:
        return cls(url)
    except TypeError:
        try:
            return cls(url=url)
        except TypeError as exc:
            raise SystemExit(f"Could not create {cls_name}(url): {exc}. Its signature is {inspect.signature(cls)}. Adapt build_stream() in this script.")


def build_module(args: argparse.Namespace):
    from src.fall_detection_module import FallDetectionModule
    if not Path(args.weights).exists():
        raise SystemExit(f"Weights not found: {args.weights}. Copy yolo26n-pose.pt from Drive (operix-cv/weights) to this path or use --weights.")
    cfg = {"weights_path": args.weights, "frozen_config_path": args.frozen, "camera_id": args.camera_id}
    if args.device:
        cfg["device"] = args.device
    return FallDetectionModule(cfg)


def main(argv=None, module_factory: Optional[Callable] = None) -> int:
    args = parse_args(argv)
    stream = build_stream(args)
    if args.check_stream:
        print(json.dumps(check_stream(stream, seconds=5.0), indent=2))
        return 0
    module = (module_factory or build_module)(args)
    runner = CameraRunner(stream, module, target_fps=args.target_fps, reset_after_gap_s=args.reset_after_gap, save_dir=args.save_dir, show=args.show)
    print(f"warming up the model ... done in {runner.warm_up():.1f} s")
    print("running (Ctrl+C to stop)")
    try:
        summary = runner.run(max_seconds=args.max_seconds)
    except KeyboardInterrupt:
        summary = runner._summary(0.0)
        print("stopped by the user")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
