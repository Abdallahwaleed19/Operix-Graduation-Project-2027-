"""Exact + near-duplicate analysis (SHA-256 + 64-bit dHash, Hamming distance) and cross-split leakage check.

Usage: python scripts/audit_duplicates.py --dataset data/processed/PPE_Dataset [--hamming 4]
"""
from __future__ import annotations
import argparse, csv
from collections import defaultdict
from pathlib import Path
import numpy as np
from common import save_json


_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def popcount64(a: np.ndarray) -> np.ndarray:
    a = np.ascontiguousarray(a, dtype=np.uint64)
    return _POP[a.view(np.uint8).reshape(a.shape + (8,))].sum(-1)


def dihedral_pairs(V: np.ndarray, max_hamming: int, confirm=None):
    """V: (n, 8) uint64 dihedral hashes. Returns [(i, j, dist, transform_idx)] i<j with min_t ham(V[i,0], V[j,t]) <= max_hamming."""
    out = []
    for i in range(len(V) - 1):
        d1 = popcount64(V[i + 1:] ^ V[i, 0])                  # A vs every variant of B
        d2 = popcount64(V[i + 1:, :1] ^ V[i, :])              # B vs every variant of A  (dHash is NOT symmetric under 90/270 rotation)
        d = np.minimum(d1, d2); m = d.min(1); t = d.argmin(1)
        for j in np.nonzero(m <= max_hamming)[0]:
            if confirm is None or confirm(i, i + 1 + int(j)):          # optional second, independent check (thumbnail correlation)
                out.append((i, i + 1 + int(j), int(m[j]), int(t[j])))
    return out


def near_dup_pairs(hashes: list[int], max_hamming: int, flips: list[int] | None = None):
    """All index pairs (i<j) with Hamming distance <= max_hamming. If `flips` (dHash of the mirrored image) is given the
    distance is min(d(a,b), d(flip(a),b)), so horizontally mirrored copies are caught."""
    h = np.array(hashes, dtype=np.uint64); n = len(h); pairs = []
    f = np.array(flips, dtype=np.uint64) if flips is not None else None
    for i in range(n):
        if i + 1 >= n:
            break
        d = popcount64(h[i + 1:] ^ h[i])
        if f is not None:
            d = np.minimum(d, popcount64(h[i + 1:] ^ f[i]))
        for j in np.nonzero(d <= max_hamming)[0]:
            pairs.append((i, i + 1 + int(j), int(d[j])))
    return pairs


class UnionFind:
    def __init__(self, n): self.p = list(range(n))
    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def union(self, a, b): self.p[self.find(a)] = self.find(b)


def audit(manifest_csv: Path, max_hamming: int = 4, scene_hamming: int = 10) -> dict:
    rows = list(csv.DictReader(open(manifest_csv, encoding="utf-8")))
    exact = defaultdict(list)
    for r in rows:
        exact[r["sha256"]].append(r)
    exact_groups = [v for v in exact.values() if len(v) > 1]
    hashes = [int(r["dhash"]) for r in rows]; flips = [int(r["dhash_flip"]) for r in rows] if "dhash_flip" in rows[0] else None
    dup_pairs = near_dup_pairs(hashes, max_hamming, flips)              # true duplicates (incl. mirrored copies)
    pairs = near_dup_pairs(hashes, scene_hamming, flips)                # same-scene frames
    leak_pairs = [(a, b, d) for a, b, d in pairs if rows[a]["split"] != rows[b]["split"]]
    exact_leaks = [g for g in exact_groups if len({r["split"] for r in g}) > 1]
    uf = UnionFind(len(rows))
    for a, b, _ in pairs: uf.union(a, b)
    comps = defaultdict(list)
    for i in range(len(rows)): comps[uf.find(i)].append(i)
    split_group_leaks = [c for c in comps.values() if len({rows[i]["split"] for i in c}) > 1]
    # group_id leakage (video/scene grouping)
    gsplits = defaultdict(set)
    for r in rows: gsplits[r["group_id"]].add(r["split"])
    group_leaks = [g for g, s in gsplits.items() if len(s) > 1]
    return {
        "images": len(rows), "hamming_threshold": max_hamming,
        "exact_duplicate_groups": len(exact_groups), "exact_duplicate_extra_images": sum(len(g) - 1 for g in exact_groups),
        "near_duplicate_pairs_le_hamming": len(dup_pairs), "same_scene_pairs_le_scene_hamming": len(pairs), "scene_hamming_threshold": scene_hamming, "flip_aware": flips is not None, "near_duplicate_clusters": sum(1 for c in comps.values() if len(c) > 1),
        "cross_split_exact_leaks": len(exact_leaks), "cross_split_near_dup_pairs": len(leak_pairs),
        "cross_split_near_dup_clusters": len(split_group_leaks), "group_id_split_leaks": len(group_leaks),
        "examples_cross_split": [(rows[a]["image_id"], rows[b]["image_id"], d) for a, b, d in leak_pairs[:10]],
        "passed": not (exact_groups or dup_pairs or leak_pairs or group_leaks),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True); ap.add_argument("--hamming", type=int, default=4)
    a = ap.parse_args(); ds = Path(a.dataset)
    res = audit(ds / "dataset_manifest.csv", a.hamming)
    out = ds.parent.parent / "dataset_audit" / "duplicates_leakage.json" if (ds.parent.parent / "dataset_audit").exists() else ds / "duplicates_leakage.json"
    save_json(res, out); print(res); print("saved", out)
