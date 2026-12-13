"""Semantic probe for a NEW source BEFORE it is accepted (Part 5.5).

For each source class: counts, median box size, and (if the source has a Person class) where the box sits inside the
Person box, plus a crop sheet with the box outlined. Read the sheet: it tells you whether a class is a head box, a torso
box, a whole-person box, or an object box. Only then edit configs/sources.yaml.

Usage: python scripts/semantic_probe.py --source data/raw/my_source --out data/dataset_audit/probe_my_source [--person-class Person]
"""
from __future__ import annotations
import argparse, random, statistics as st, sys
from collections import defaultdict
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from common import *
from prepare_dataset import find_images, label_path_for, source_names


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--source", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--person-class", default="Person"); ap.add_argument("--crops", type=int, default=8); a = ap.parse_args()
    random.seed(42); root = Path(a.source); names = source_names(root); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    pid = next((k for k, v in names.items() if norm_name(v) == norm_name(a.person_class)), None)
    items = defaultdict(list); rel = defaultdict(list)
    for im in find_images(root):
        rows, _ = read_yolo(label_path_for(im)); P = [r for r in rows if r[0] == pid]
        for r in rows:
            if r[0] == pid: continue
            items[r[0]].append((im, r[1:]))
            best, ba = None, 0
            for p in P:
                ix = max(0, min(r[1] + r[3] / 2, p[1] + p[3] / 2) - max(r[1] - r[3] / 2, p[1] - p[3] / 2))
                iy = max(0, min(r[2] + r[4] / 2, p[2] + p[4] / 2) - max(r[2] - r[4] / 2, p[2] - p[4] / 2))
                f = ix * iy / (r[3] * r[4] + 1e-12)
                if f > ba: ba, best = f, p
            if best is not None and ba >= 0.5:
                rel[r[0]].append((r[4] / best[4], r[3] / best[3], (r[2] - (best[2] - best[4] / 2)) / best[4]))
    T = 200; ids = sorted(items); S = Image.new("RGB", (T * a.crops, T * len(ids)), "white"); lines = ["class,count,median_h/Person_h,median_w/Person_w,median_center_y_in_Person"]
    for ri, k in enumerate(ids):
        r = rel[k]; lines.append(f"{names[k]},{len(items[k])}," + (",".join(f"{st.median(x[i] for x in r):.2f}" for i in range(3)) if r else "n/a,n/a,n/a"))
        for ci, (ip, (cx, cy, w, h)) in enumerate(random.sample(items[k], min(a.crops, len(items[k])))):
            I = Image.open(ip).convert("RGB"); W, H = I.size
            x0, x1 = max(0, (cx - w) * W), min(W, (cx + w) * W); y0, y1 = max(0, (cy - h) * H), min(H, (cy + h) * H)
            c = I.crop((int(x0), int(y0), int(x1), int(y1))); ImageDraw.Draw(c).rectangle([(cx - w / 2) * W - x0, (cy - h / 2) * H - y0, (cx + w / 2) * W - x0, (cy + h / 2) * H - y0], outline="red", width=3)
            c.thumbnail((T, T)); S.paste(c, (ci * T, ri * T))
    S.save(out / "crops_by_class.jpg", quality=88); (out / "class_geometry.csv").write_text("\n".join(lines))
    print("\n".join(lines)); print("class order in sheet (top to bottom):", [names[k] for k in ids])


if __name__ == "__main__":
    main()
