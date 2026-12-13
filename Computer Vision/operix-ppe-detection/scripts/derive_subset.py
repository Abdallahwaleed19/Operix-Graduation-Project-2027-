"""Derive a sub-dataset from the FULL prepared dataset by source, KEEPING every image's original split (so ablations are comparable).
  python scripts/derive_subset.py --dataset data/processed/PPE_Dataset --exclude-source roboflow_construction_site_safety_v30 --out data/processed/PPE_Dataset_no_v30
  python scripts/derive_subset.py --dataset data/processed/PPE_Dataset --include-source roboflow_construction_site_safety_v30 --out data/processed/PPE_Dataset_only_v30
  python scripts/derive_subset.py --dataset data/processed/PPE_Dataset --split-from outputs_preliminary/dataset_manifest.csv --out data/processed/PPE_Dataset_pinned
--split-from re-imposes the EXACT split of an earlier run (image_id -> split from that run's manifest), so a dataset rebuilt in another environment (hash drift
changes groups/splits slightly) can never leak training images into the evaluation split. Images missing on either side are dropped and counted.
Images are hard-linked when possible (no extra disk). The output stays under data/processed so the audit folder is shared.
"""
from __future__ import annotations
import argparse, csv, os, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import SPLITS, save_json, write_data_yaml


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--exclude-source", action="append", default=[]); ap.add_argument("--include-source", action="append", default=[]); ap.add_argument("--split-from", default=None); a = ap.parse_args()
    if a.exclude_source and a.include_source: sys.exit("give only one of --exclude-source / --include-source")
    ds, out = Path(a.dataset), Path(a.out); rows = list(csv.DictReader(open(ds / "dataset_manifest.csv", encoding="utf-8")))
    known = {r["source"] for r in rows}
    for s in a.exclude_source + a.include_source:
        if s not in known: sys.exit(f"unknown source {s!r}; available: {sorted(known)}")
    keep = [dict(r) for r in rows if (r["source"] not in a.exclude_source) and (not a.include_source or r["source"] in a.include_source)]
    pin = {"missing_in_rebuild": 0, "not_in_reference": 0, "split_changed_vs_rebuild": 0}
    if a.split_from:
        ref = {r["image_id"]: r["split"] for r in csv.DictReader(open(a.split_from, encoding="utf-8"))}
        pin["missing_in_rebuild"] = len(set(ref) - {r["image_id"] for r in rows})
        kept = []
        for r in keep:
            if r["image_id"] not in ref: pin["not_in_reference"] += 1; continue
            if ref[r["image_id"]] != r["split"]: pin["split_changed_vs_rebuild"] += 1
            r["_src_split"] = r["split"]; r["split"] = ref[r["image_id"]]; kept.append(r)
        keep = kept
    if out.exists(): shutil.rmtree(out)
    for s in SPLITS: (out / s / "images").mkdir(parents=True); (out / s / "labels").mkdir(parents=True)
    for r in keep:
        for kind, name in (("images", r["file"]), ("labels", Path(r["file"]).stem + ".txt")):
            src, dst = ds / r.get("_src_split", r["split"]) / kind / name, out / r["split"] / kind / name
            try: os.link(src, dst)
            except OSError: shutil.copy2(src, dst)
    write_data_yaml(out / "data.yaml")
    with open(out / "dataset_manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows([{k: v for k, v in r.items() if not k.startswith("_")} for r in keep])
    summ = {"pinned_to": a.split_from, **({"pinning": pin} if a.split_from else {}), "from": str(ds), "exclude": a.exclude_source, "include": a.include_source, "images": len(keep), "per_split": {s: sum(1 for r in keep if r["split"] == s) for s in SPLITS}}
    save_json(summ, out / "SUBSET.json"); print(summ)


if __name__ == "__main__":
    main()
