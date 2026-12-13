"""Video inference. Writes an annotated .mp4 (+ optional per-frame JSON lines).
python scripts/infer_video.py --weights best.pt --source clip.mp4 --out results/predictions/clip_annotated.mp4 --conf 0.25
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import *


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--weights", required=True); ap.add_argument("--source", required=True)
    ap.add_argument("--out", default="results/predictions/annotated.mp4"); ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5); ap.add_argument("--imgsz", type=int, default=640); ap.add_argument("--jsonl", action="store_true")
    a = ap.parse_args()
    import cv2
    from ultralytics import YOLO
    m = YOLO(a.weights); assert {int(k): v for k, v in m.names.items()} == CLASS_NAMES, "model is not the 4-class PPE model"
    cap = cv2.VideoCapture(a.source)
    if not cap.isOpened(): sys.exit(f"cannot open {a.source}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25; W, H = int(cap.get(3)), int(cap.get(4)); cap.release()
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    vw = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H)); jl = open(out.with_suffix(".jsonl"), "w") if a.jsonl else None; n = 0
    for i, r in enumerate(m.predict(a.source, conf=a.conf, iou=a.iou, imgsz=a.imgsz, stream=True, verbose=False)):
        vw.write(r.plot()); n += 1
        if jl: jl.write(json.dumps({"frame": i, "detections": [{"class_name": CLASS_NAMES[int(c)], "confidence": round(float(s), 4), "xyxy": [round(v, 1) for v in b]}
                                                               for b, s, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]}) + "\n")
    vw.release(); jl and jl.close(); print(f"{n} frames -> {out}")


if __name__ == "__main__":
    main()
