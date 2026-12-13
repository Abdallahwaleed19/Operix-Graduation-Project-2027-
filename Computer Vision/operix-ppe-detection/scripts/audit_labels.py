"""Label-quality audit of the FINAL dataset (heuristics only: nothing is deleted or edited; suspicious boxes go to a gallery for human review).
Flags per box: tiny (<8 px short side), huge (>50% of image area), odd aspect (head boxes w/h outside 0.4..2.5; vest boxes w/h outside 0.3..3),
and loosely-overlapping contradictions (worn vs not_worn on one region, 0.3 < IoU <= 0.5; > 0.5 is already excluded in prepare_dataset.py).
  python scripts/audit_labels.py --dataset data/processed/PPE_Dataset
"""
from __future__ import annotations
import argparse, csv, random, sys
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from common import *


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset", required=True); ap.add_argument("--sheet", type=int, default=24); a = ap.parse_args()
    ds = Path(a.dataset); rows = list(csv.DictReader(open(ds / "dataset_manifest.csv", encoding="utf-8")))
    flags = Counter(); per_src = defaultdict(Counter); boxes = Counter(); flagged = []
    for m in rows:
        rr = read_yolo(ds / m["split"] / "labels" / (Path(m["file"]).stem + ".txt"))[0]; W, H = int(m["w"]), int(m["h"])
        for i, r in enumerate(rr):
            c, cx, cy, w, h = r; boxes[m["source"]] += 1; why = []
            if min(w * W, h * H) < 8: why.append("tiny")
            if w * h > 0.5: why.append("huge")
            ar = (w * W) / max(1e-9, h * H)
            if (c in (0, 1) and not 0.4 <= ar <= 2.5) or (c in (2, 3) and not 0.3 <= ar <= 3): why.append("odd_aspect")
            for r2 in rr[i + 1:]:
                if {c, r2[0]} in ({0, 1}, {2, 3}) and 0.3 < box_iou(r, r2) <= 0.5: why.append("loose_contradiction")
            for wy in why: flags[wy] += 1; per_src[m["source"]][wy] += 1
            if why: flagged.append((len(why), m, r, why))
    res = {"boxes_per_source": dict(boxes), "flag_counts": dict(flags), "flags_per_source": {k: dict(v) for k, v in per_src.items()},
           "flagged_boxes": len(flagged), "note": "heuristic review candidates only; no annotation was changed"}
    out = ds.parent.parent / "dataset_audit"; save_json(res, out / "label_audit.json")
    random.seed(42); pick = sorted(flagged, key=lambda t: -t[0])[:a.sheet // 2] + random.sample(flagged, min(a.sheet // 2, len(flagged))) if flagged else []
    T = 260; cols = 4; S = Image.new("RGB", (cols * T, T * ((len(pick) + cols - 1) // cols or 1)), "white")
    for k, (_, m, r, why) in enumerate(pick):
        I = Image.open(ds / m["split"] / "images" / m["file"]).convert("RGB"); W, H = I.size; d = ImageDraw.Draw(I)
        d.rectangle([(r[1] - r[3] / 2) * W, (r[2] - r[4] / 2) * H, (r[1] + r[3] / 2) * W, (r[2] + r[4] / 2) * H], outline=(255, 0, 0), width=max(3, W // 150))
        d.text((5, 5), f"{CLASS_NAMES[r[0]]} {','.join(why)}", fill=(255, 0, 0)); I.thumbnail((T, T)); S.paste(I, ((k % cols) * T, (k // cols) * T))
    if pick: S.save(out / "suspicious_annotations.jpg", quality=85)
    print(res)


if __name__ == "__main__":
    main()
