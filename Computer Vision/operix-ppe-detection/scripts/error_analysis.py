"""Error analysis of a fine-tuned checkpoint on one split -> CLEAN TEXT/JSON (no screenshots needed).
Greedy one-to-one matching of predictions to ground truth at IoU >= --iou-match (class-agnostic, highest IoU first), then:
  * confusion counts (GT class x predicted class, incl. background = missed / false alarm)
  * recall & precision per class, per SOURCE (from dataset_manifest.csv) and per box-SIZE bin (sqrt(area) in pixels of the written image)
  python scripts/error_analysis.py --weights best.pt --data data/processed/PPE_Dataset --split valid --out results/preliminary/diagnostics
"""
from __future__ import annotations
import argparse, csv, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from common import CLASS_NAMES, IMG_EXTS, read_yolo, save_json

BG = 4
BINS = [(0, 16, "<16px"), (16, 32, "16-32px"), (32, 64, "32-64px"), (64, 1e9, ">=64px")]


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0: return np.zeros((len(a), len(b)))
    ix = np.maximum(0, np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]))
    iy = np.maximum(0, np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]))
    inter = ix * iy; ua = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); ub = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (ua[:, None] + ub[None, :] - inter + 1e-12)


def match(gt, pred, thr=0.5):
    """gt: [(cls, x1,y1,x2,y2)], pred: [(cls, conf, x1,y1,x2,y2)] -> list of (gt_idx|None, pred_idx|None). One-to-one, highest IoU first."""
    G = np.array([g[1:] for g in gt], float).reshape(-1, 4); P = np.array([p[2:] for p in pred], float).reshape(-1, 4)
    M = iou_matrix(G, P); pairs = []; usedg, usedp = set(), set()
    if M.size:
        for gi, pi in sorted(((i, j) for i in range(M.shape[0]) for j in range(M.shape[1]) if M[i, j] >= thr), key=lambda t: -M[t]):
            if gi in usedg or pi in usedp: continue
            usedg.add(gi); usedp.add(pi); pairs.append((gi, pi))
    return pairs + [(i, None) for i in range(len(gt)) if i not in usedg] + [(None, j) for j in range(len(pred)) if j not in usedp]


class Tally:
    def __init__(self): self.cm = np.zeros((5, 5), int)          # rows GT (4 classes + background), cols pred
    def add(self, g, p): self.cm[BG if g is None else g, BG if p is None else p] += 1
    def stats(self):
        out = {}
        for c in range(4):
            tp, gt, pr = self.cm[c, c], self.cm[c].sum(), self.cm[:, c].sum()
            out[CLASS_NAMES[c]] = {"gt": int(gt), "pred": int(pr), "recall": round(tp / gt, 3) if gt else None, "precision": round(tp / pr, 3) if pr else None,
                                   "missed(FN)": int(self.cm[c, BG]), "wrong_class": int(gt - tp - self.cm[c, BG]), "false_alarms(FP)": int(self.cm[BG, c])}
        return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--weights", required=True); ap.add_argument("--data", required=True); ap.add_argument("--split", default="valid")
    ap.add_argument("--out", required=True); ap.add_argument("--conf", type=float, default=0.25); ap.add_argument("--iou-match", type=float, default=0.5)
    ap.add_argument("--imgsz", type=int, default=640); a = ap.parse_args()
    if a.split == "test": sys.exit("error_analysis is for validation only (the test split must not be used to diagnose/tune).")
    from ultralytics import YOLO
    ds = Path(a.data); m = YOLO(a.weights); assert {int(k): v for k, v in m.names.items()} == CLASS_NAMES, "not the 4-class PPE model"
    man = {r["image_id"]: r for r in csv.DictReader(open(ds / "dataset_manifest.csv", encoding="utf-8")) if r["split"] == a.split}
    files = sorted(p for p in (ds / a.split / "images").iterdir() if p.suffix.lower() in IMG_EXTS)
    tot = Tally(); src = defaultdict(Tally); size = defaultdict(Tally); srcs = defaultdict(lambda: defaultdict(Tally))
    for k in range(0, len(files), 16):
        for r in m.predict([str(f) for f in files[k:k + 16]], conf=a.conf, imgsz=a.imgsz, verbose=False):
            f = Path(r.path); row = man.get(f.stem); W, H = r.orig_shape[1], r.orig_shape[0]
            gt = [(c, (x - w / 2) * W, (y - h / 2) * H, (x + w / 2) * W, (y + h / 2) * H) for c, x, y, w, h in read_yolo(ds / a.split / "labels" / f"{f.stem}.txt")[0]]
            pr = [(int(c), float(s), *b) for b, s, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]
            for gi, pi in match(gt, pr, a.iou_match):
                g = None if gi is None else gt[gi][0]; p = None if pi is None else pr[pi][0]; s = row["source"] if row else "unknown"
                ref = gt[gi] if gi is not None else pr[pi][:1] + pr[pi][2:]
                sz = ((ref[3] - ref[1]) * (ref[4] - ref[2])) ** 0.5; label = next(n for lo, hi, n in BINS if lo <= sz < hi)
                tot.add(g, p); src[s].add(g, p); size[label].add(g, p); srcs[s][label].add(g, p)
    names = [CLASS_NAMES[i] for i in range(4)] + ["background"]
    res = {"weights": a.weights, "split": a.split, "conf": a.conf, "iou_match": a.iou_match, "images": len(files), "classes": names,
           "confusion_counts_rows_GT_cols_pred": tot.cm.tolist(), "overall": tot.stats(),
           "by_source": {s: t.stats() for s, t in src.items()}, "by_box_size": {n: size[n].stats() for _, _, n in BINS if n in size}}
    out = Path(a.out); save_json(res, out / "error_analysis.json")
    L = [f"# Error analysis ({a.split}, conf {a.conf}, IoU match {a.iou_match}) - {len(files)} images", "", "## Confusion counts (rows = ground truth, columns = predicted)", "",
         "| GT \\ pred | " + " | ".join(names) + " |", "|---|" + "---:|" * 5]
    L += [f"| {names[i]} | " + " | ".join(str(v) for v in tot.cm[i]) + " |" for i in range(5)]
    def table(title, groups):
        L.extend(["", f"## {title}", "", "| group | class | GT | recall | precision | missed | wrong class | false alarms |", "|---|---|---:|---:|---:|---:|---:|---:|"])
        for g, st in groups.items():
            for c, v in st.items(): L.append(f"| {g} | {c} | {v['gt']} | {v['recall']} | {v['precision']} | {v['missed(FN)']} | {v['wrong_class']} | {v['false_alarms(FP)']} |")
    table("Overall", {"ALL": res["overall"]}); table("By source", res["by_source"]); table("By box size (sqrt of area, px)", res["by_box_size"])
    (out / "error_analysis.md").write_text("\n".join(L)); print("\n".join(L))


if __name__ == "__main__":
    main()
