"""Image / folder inference with the fine-tuned 4-class model. Saves annotated images + detections.json.
python scripts/infer_image.py --weights best.pt --source img.jpg|folder --out results/predictions --conf 0.25 --iou 0.5
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import *


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--weights", required=True); ap.add_argument("--source", required=True)
    ap.add_argument("--out", default="results/predictions"); ap.add_argument("--conf", type=float, default=0.25); ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--imgsz", type=int, default=640); a = ap.parse_args()
    from ultralytics import YOLO
    m = YOLO(a.weights); assert {int(k): v for k, v in m.names.items()} == CLASS_NAMES, "model is not the 4-class PPE model"
    src = Path(a.source); files = [p for p in (sorted(src.rglob("*")) if src.is_dir() else [src]) if p.suffix.lower() in IMG_EXTS]
    if not files: sys.exit(f"no images found in {src}")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); dets = {}
    for r in m.predict([str(f) for f in files], conf=a.conf, iou=a.iou, imgsz=a.imgsz, stream=True, verbose=False):
        name = Path(r.path).name; r.save(filename=str(out / name))
        dets[name] = [{"class_id": int(c), "class_name": CLASS_NAMES[int(c)], "confidence": round(float(s), 4), "xyxy": [round(v, 1) for v in b]}
                      for b, s, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]
    save_json(dets, out / "detections.json"); print(f"{len(files)} image(s) -> {out}")


if __name__ == "__main__":
    main()
