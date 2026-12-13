"""Annotated contact sheets per split/class + smallest-box ("difficult") sheet. Reads the dataset only; never edits it.

Usage: python scripts/generate_visual_gallery.py --dataset data/processed/PPE_Dataset --per-class 12
"""
from __future__ import annotations
import argparse, random, sys
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from common import *

COL = {0: (0, 170, 0), 1: (230, 0, 0), 2: (0, 120, 255), 3: (255, 140, 0)}


def render(img_path, lbl_path, tile):
    im = Image.open(img_path).convert("RGB"); W, H = im.size; d = ImageDraw.Draw(im)
    for c, cx, cy, w, h in read_yolo(lbl_path)[0]:
        d.rectangle([(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H], outline=COL[c], width=max(2, W // 300))
    im.thumbnail((tile, tile)); return im


def sheet(items, path, tile=320, cols=4):
    if not items: return
    rows = (len(items) + cols - 1) // cols; S = Image.new("RGB", (cols * tile, rows * tile), "white")
    for i, (ip, lp) in enumerate(items): S.paste(render(ip, lp, tile), ((i % cols) * tile, (i // cols) * tile))
    path.parent.mkdir(parents=True, exist_ok=True); S.save(path, quality=88)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset", required=True); ap.add_argument("--per-class", type=int, default=12)
    ap.add_argument("--out", default=None); ap.add_argument("--seed", type=int, default=42); a = ap.parse_args()
    random.seed(a.seed); ds = Path(a.dataset); out = Path(a.out) if a.out else ds.parent.parent / "dataset_audit" / "galleries"
    made = []
    for s in SPLITS:
        by = {k: [] for k in range(4)}; small = []
        for lp in sorted((ds / s / "labels").glob("*.txt")):
            ip = next((p for p in (ds / s / "images").glob(lp.stem + ".*")), None)
            if ip is None: continue
            rows = read_yolo(lp)[0]
            for k in {r[0] for r in rows}: by[k].append((ip, lp))
            if rows: small.append((min(r[3] * r[4] for r in rows), ip, lp))
        for k in range(4):
            if by[k]:
                p = out / f"{s}_{CLASS_NAMES[k]}.jpg"; sheet(random.sample(by[k], min(a.per_class, len(by[k]))), p); made.append(p)
        small.sort(key=lambda t: t[0]); p = out / f"{s}_smallest_boxes.jpg"
        sheet([(i, l) for _, i, l in small[: a.per_class]], p); made.append(p)
    bad = [p for p in made if not p.exists() or p.stat().st_size == 0]
    for p in made: print(p)
    print("generated", len(made), "sheets;", "ALL OPENABLE" if not bad else f"MISSING {bad}")
    for p in made: Image.open(p).verify()


if __name__ == "__main__":
    main()
