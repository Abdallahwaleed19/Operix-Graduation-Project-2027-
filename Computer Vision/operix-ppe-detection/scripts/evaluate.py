"""Evaluate a fine-tuned checkpoint. Validation freely; the TEST split only ONCE (lock file) so it cannot be used for tuning.

python scripts/evaluate.py --weights best.pt --data data/processed/PPE_Dataset --split valid --out results/metrics/valid
python scripts/evaluate.py --weights best.pt --data ... --split test --out results/metrics/test --confirm-final
"""
from __future__ import annotations
import argparse, csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import *
from train import runtime_yaml, env_info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True); ap.add_argument("--data", required=True); ap.add_argument("--split", choices=["valid", "test"], default="valid")
    ap.add_argument("--out", required=True); ap.add_argument("--imgsz", type=int, default=640); ap.add_argument("--conf", type=float, default=0.001)
    ap.add_argument("--iou", type=float, default=0.6); ap.add_argument("--confirm-final", action="store_true"); ap.add_argument("--preliminary-test", action="store_true", help="allow the test split for a PRELIMINARY-stage model (output is labelled NOT FINAL)"); ap.add_argument("--per-source", action="store_true", help="also report metrics separately for each dataset source"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    info_p = Path(a.weights).resolve().parent.parent / "training_run_info.json"
    stage = json.loads(info_p.read_text()).get("stage") if info_p.exists() else None
    if a.split == "test" and stage != "final" and not (stage == "preliminary" and a.preliminary_test):
        sys.exit(f"Test split is reserved for FINAL-stage models (this checkpoint's stage: {stage}). A preliminary model may use it only with --preliminary-test. Otherwise use --split valid.")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); lock = out / "TEST_EVALUATED.lock"
    if a.split == "test":
        if stage == "final" and not a.confirm_final:
            sys.exit("Test split requires --confirm-final (it must be evaluated once, after model selection on validation).")
        if lock.exists() and not a.force:
            sys.exit(f"Test already evaluated ({lock}). Re-evaluating to tune is not allowed; --force only to reproduce.")
    from ultralytics import YOLO
    m = YOLO(a.weights); names = {int(k): v for k, v in m.names.items()}; assert names == CLASS_NAMES, f"unexpected classes {names}"
    y = runtime_yaml(Path(a.data), out)
    r = m.val(data=str(y), split="val" if a.split == "valid" else "test", imgsz=a.imgsz, conf=a.conf, iou=a.iou, plots=True,
              project=str(out.resolve()), name="ultralytics_plots", exist_ok=True, device=0 if env_info()["cuda_available"] else "cpu")
    b = r.box; rows = []
    for i, c in enumerate(b.ap_class_index):
        p, rc = float(b.p[i]), float(b.r[i]); rows.append({"class": CLASS_NAMES[int(c)], "precision": p, "recall": rc, "f1": float(b.f1[i]),
                                                            "mAP50": float(b.ap50[i]), "mAP50_95": float(b.ap[i])})
    mp, mr = float(b.mp), float(b.mr)
    allr = {"class": "ALL", "precision": mp, "recall": mr, "f1": 2 * mp * mr / (mp + mr + 1e-12), "mAP50": float(b.map50), "mAP50_95": float(b.map)}
    res = {"stage": stage, "split": a.split, "weights": a.weights, "weights_mb": round(Path(a.weights).stat().st_size / 1e6, 1), "imgsz": a.imgsz, "conf": a.conf, "iou": a.iou,
           "speed_ms_per_image": r.speed, "environment": env_info(), "overall": allr, "per_class": rows}
    save_json(res, out / "metrics.json")
    with open(out / "metrics.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(allr)); w.writeheader(); w.writerow(allr); w.writerows(rows)
    if stage != "final": (out / f"NOT_FINAL_{stage}.txt").write_text("metrics from a non-final model; do not report as final results\n")
    if a.per_source:
        import csv as _csv
        man = list(_csv.DictReader(open(Path(a.data) / "dataset_manifest.csv", encoding="utf-8"))); ps = {}
        split_dir = "valid" if a.split == "valid" else "test"
        for src in sorted({m["source"] for m in man}):
            lst = [str((Path(a.data) / split_dir / "images" / m["file"]).resolve()) for m in man if m["source"] == src and m["split"] == split_dir]
            if len(lst) < 5: continue
            lp = out / f"list_{src}.txt"; lp.write_text("\n".join(lst))
            import yaml as _y; yy = _y.safe_load(open(y)); yy["val"] = str(lp.resolve()); yy["test"] = str(lp.resolve()); yp = out / f"data_{src}.yaml"; yp.write_text(_y.safe_dump(yy))
            rs = m.val(data=str(yp), split="val", imgsz=a.imgsz, conf=a.conf, iou=a.iou, plots=False, verbose=False, project=str(out.resolve()), name=f"src_{src}", exist_ok=True, device=0 if env_info()["cuda_available"] else "cpu")
            ps[src] = {"images": len(lst), "mAP50": float(rs.box.map50), "mAP50_95": float(rs.box.map), "precision": float(rs.box.mp), "recall": float(rs.box.mr)}
        res["per_source"] = ps; save_json(res, out / "metrics.json"); print("per-source:", ps)
    if a.split == "test": lock.write_text("test split evaluated once\n")
    print(res["overall"]); [print(x) for x in rows]


if __name__ == "__main__":
    main()
