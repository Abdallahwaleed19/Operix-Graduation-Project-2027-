"""Global uniqueness / leakage audit over the FINAL dataset (all sources, all splits).
Recomputes dihedral dHash from the written images (flip + rotations), plus exact SHA-256, and reports:
 true-duplicate pairs (<= dup_hamming; strict 2 here because prep removes <=4 and hashes drift by a bit or two after JPEG), same-scene pairs (<= scene_hamming), and how many of them cross splits (must be 0) or sources.
  python scripts/audit_global_uniqueness.py --dataset data/processed/PPE_Dataset
"""
from __future__ import annotations
import argparse, csv, sys
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from common import *
from audit_duplicates import dihedral_pairs


def run(ds: Path, dup_hamming: int = 2, scene_hamming: int = 10, scene_corr: float = 0.65, sheet_pairs: int = 12, write: bool = True) -> dict:
    rows = list(csv.DictReader(open(ds / "dataset_manifest.csv", encoding="utf-8"))); n = len(rows)
    sha = Counter(r["sha256"] for r in rows)
    V = []; TH = []
    for r in rows:
        I = Image.open(ds / r["split"] / "images" / r["file"]).convert("RGB"); V.append(dihedral_dhashes(I)); TH.append(dihedral_thumbs(I))
    V = np.array(V, dtype=np.uint64)
    pairs = dihedral_pairs(V, scene_hamming, lambda i, j: pair_corr(TH[i], TH[j]) >= scene_corr)
    true_dup = [p for p in pairs if p[2] <= dup_hamming and pair_corr(TH[p[0]], TH[p[1]]) >= 0.90]
    cross_split = [p for p in pairs if rows[p[0]]["split"] != rows[p[1]]["split"]]
    cross_src = [p for p in pairs if rows[p[0]]["source"] != rows[p[1]]["source"]]
    group_split = {}
    for r in rows: group_split.setdefault(r["group_id"], set()).add(r["split"])
    res = {"images": n, "sources": dict(Counter(r["source"] for r in rows)), "exact_duplicate_extra_images": sum(v - 1 for v in sha.values() if v > 1),
           "true_duplicate_pairs_incl_flip_rotate": len(true_dup), "same_scene_pairs": len(pairs) - len(true_dup), "same_scene_pairs_cross_source": len(cross_src),
           "pairs_crossing_splits": len(cross_split), "groups_spanning_splits": sum(1 for s in group_split.values() if len(s) > 1),
           "dup_hamming": dup_hamming, "scene_hamming": scene_hamming, "scene_corr": scene_corr}
    res["leak_free"] = not (res["exact_duplicate_extra_images"] or true_dup or cross_split or res["groups_spanning_splits"])
    res["verdict"] = "GLOBALLY UNIQUE and LEAK-FREE (dihedral dHash)" if res["leak_free"] else "REVIEW NEEDED"
    if write:
        out = ds.parent.parent / "dataset_audit"; save_json(res, out / "global_uniqueness.json")
        top = sorted(pairs, key=lambda p: p[2])[:sheet_pairs]
        if top:
            T = 220; S = Image.new("RGB", (2 * T, T * len(top)), "white")
            for k, (i, j, d, t) in enumerate(top):
                for c, idx in enumerate((i, j)):
                    I = Image.open(ds / rows[idx]["split"] / "images" / rows[idx]["file"]).convert("RGB"); I.thumbnail((T, T)); S.paste(I, (c * T, k * T))
            S.save(out / "closest_same_scene_pairs.jpg", quality=85)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset", required=True); a = ap.parse_args(); print(run(Path(a.dataset)))
