"""Copy the team's downloaded Drive folder `PPE_Handover` into this repository layout.
  python scripts/import_handover.py --handover "C:/Users/me/Downloads/PPE_Handover" [--check]
Mapping:  01_model_weights -> models/ | 02_training_run_curves_and_matrices -> results/preliminary/training_run/ | 03_validation_evaluation -> results/preliminary/valid/
          04_preliminary_test_evaluation_NOT_FINAL -> results/preliminary/test_NOT_FINAL/ | 05_dataset_and_audit -> data/dataset_audit/
--check loads best.pt with ultralytics and verifies it is the 4-class PPE model.
"""
from __future__ import annotations
import argparse, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
MAP = {"01_model_weights": "models", "02_training_run_curves_and_matrices": "results/preliminary/training_run", "03_validation_evaluation": "results/preliminary/valid",
       "04_preliminary_test_evaluation_NOT_FINAL": "results/preliminary/test_NOT_FINAL", "05_dataset_and_audit": "data/dataset_audit"}
CLASSES = {0: "Hardhat_Worn", 1: "Hardhat_Not_Worn", 2: "Safety_Vest_Worn", 3: "Safety_Vest_Not_Worn"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--handover", required=True); ap.add_argument("--check", action="store_true"); a = ap.parse_args()
    base = Path(a.handover)
    if not (base / "01_model_weights").is_dir():                       # tolerate an extra nesting level created by unzipping
        hits = [p.parent for p in base.rglob("01_model_weights") if p.is_dir()]
        if not hits: sys.exit(f"Could not find 01_model_weights under {base}. Pass the PPE_Handover folder you downloaded from Drive.")
        base = hits[0]
    total = 0
    for src_name, dst_rel in MAP.items():
        src = base / src_name
        if not src.is_dir(): print(f"[skip] {src_name} not found"); continue
        dst = ROOT / dst_rel; dst.mkdir(parents=True, exist_ok=True); n = 0
        for f in sorted(src.iterdir()):
            if f.is_file(): shutil.copy2(f, dst / f.name); n += 1
        total += n; print(f"{src_name:45s} -> {dst_rel}  ({n} files)")
    best = ROOT / "models" / "best.pt"
    if not best.exists(): sys.exit("models/best.pt is missing: it was not in 01_model_weights. Re-download the Drive folder.")
    print(f"\nbest.pt: {best.stat().st_size:,} bytes | {total} files copied")
    if best.stat().st_size < 1_000_000: sys.exit("best.pt looks too small - the download may be incomplete (Drive sometimes splits big downloads into several zips).")
    if a.check:
        try:
            from ultralytics import YOLO
        except ImportError:
            sys.exit("--check needs `pip install ultralytics`")
        names = {int(k): v for k, v in YOLO(str(best)).names.items()}
        print("model classes:", names)
        if names != CLASSES: sys.exit("UNEXPECTED classes: this is not the 4-class PPE model.")
        print("OK: the model has exactly the 4 required classes.")


if __name__ == "__main__":
    main()
