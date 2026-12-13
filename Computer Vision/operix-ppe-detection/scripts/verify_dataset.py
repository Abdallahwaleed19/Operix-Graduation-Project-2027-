"""Validate the final dataset (Part 7) and produce the acceptance report (Part 8).

Usage: python scripts/verify_dataset.py --dataset data/processed/PPE_Dataset [--min-images 5000 --target-images 10000]
Exit code 0 = structurally valid; the SIZE gate is reported separately (it can fail on a valid but too-small dataset).
"""
from __future__ import annotations
import argparse, csv, sys
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from common import *
from audit_duplicates import audit
from audit_global_uniqueness import run as global_audit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True); ap.add_argument("--min-images", type=int, default=5000)
    ap.add_argument("--target-images", type=int, default=10000); ap.add_argument("--previous-size", type=int, default=717)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(); ds = Path(a.dataset)
    out = Path(a.out) if a.out else ds.parent.parent / "dataset_audit"; out.mkdir(parents=True, exist_ok=True)
    errs = defaultdict(list); R = {"splits": {}}
    all_names = Counter(); img_hash_seen = {}
    ann_c = {s: Counter() for s in SPLITS}; img_c = {s: Counter() for s in SPLITS}; multi = Counter(); empty = Counter()
    sizes = Counter(); small = Counter(); n_img = {}
    yml = load_yaml(ds / "data.yaml")
    if yml.get("nc") != 4 or {int(k): v for k, v in yml["names"].items()} != CLASS_NAMES:
        errs["data_yaml"].append("data.yaml classes differ from the 4 mandatory classes")
    for s in SPLITS:
        idir, ldir = ds / s / "images", ds / s / "labels"
        if not idir.is_dir() or not ldir.is_dir():
            errs["structure"].append(f"missing {s}/images or {s}/labels"); continue
        imgs = [p for p in idir.iterdir() if p.is_file()]; lbls = {p.stem: p for p in ldir.glob("*.txt")}
        n_img[s] = len(imgs)
        for p in imgs:
            if p.suffix.lower() not in IMG_EXTS: errs["bad_extension"].append(str(p)); continue
            if p.name in all_names: errs["duplicate_filename"].append(p.name)
            all_names[p.name] += 1
            try:
                with Image.open(p) as I: I.verify()
                with Image.open(p) as I: w, h = I.size
            except Exception as e:
                errs["corrupt_image"].append(f"{p.name}: {e}"); continue
            sizes[max(w, h) // 320 * 320] += 1
            if p.stem not in lbls: errs["missing_label"].append(p.name); continue
            rows, le = read_yolo(lbls[p.stem])
            for e in le: errs["label_format"].append(f"{p.name}:{e}")
            if not rows: empty[s] += 1
            seen = set()
            for c, cx, cy, bw, bh in rows:
                if c not in CLASS_NAMES: errs["class_id_out_of_range"].append(f"{p.name}:{c}"); continue
                pr = box_problem(cx, cy, bw, bh, eps=1e-6)
                if pr: errs[f"box_{pr}"].append(p.name)
                ann_c[s][c] += 1; seen.add(c)
                if bw * w < 32 and bh * h < 32: small[c] += 1
            for c in seen: img_c[s][c] += 1
            if len(seen) > 1: multi[s] += 1
        for stem in set(lbls) - {p.stem for p in imgs}: errs["label_without_image"].append(stem)
    total_imgs = sum(n_img.values()); tot_ann = Counter(); tot_img = Counter()
    for s in SPLITS: tot_ann.update(ann_c[s]); tot_img.update(img_c[s])
    man_p = ds / "dataset_manifest.csv"; man = list(csv.DictReader(open(man_p, encoding="utf-8"))) if man_p.exists() else []
    src_counts = Counter(r["source"] for r in man)
    dup = audit(man_p, 4) if man else {"passed": False}
    glob = global_audit(ds) if man else {"leak_free": False}
    dup["informational_unconfirmed_dhash_cross_split_pairs"] = dup.get("cross_split_near_dup_pairs")   # plain dHash, NO correlation check: noisy on plain images, informational only
    dup["passed"] = (dup.get("cross_split_exact_leaks", 1) == 0 and dup.get("group_id_split_leaks", 1) == 0 and bool(glob.get("leak_free")))
    # conflicting annotations: same class, IoU>0.9 duplicates inside one image
    conflicts = 0
    for s in SPLITS:
        for lp in (ds / s / "labels").glob("*.txt"):
            rows, _ = read_yolo(lp)
            for i in range(len(rows)):
                for j in range(i + 1, len(rows)):
                    a_, b_ = rows[i], rows[j]
                    ix = max(0, min(a_[1] + a_[3] / 2, b_[1] + b_[3] / 2) - max(a_[1] - a_[3] / 2, b_[1] - b_[3] / 2))
                    iy = max(0, min(a_[2] + a_[4] / 2, b_[2] + b_[4] / 2) - max(a_[2] - a_[4] / 2, b_[2] - b_[4] / 2))
                    inter = ix * iy; iou = inter / (a_[3] * a_[4] + b_[3] * b_[4] - inter + 1e-12)
                    if iou > 0.9: conflicts += 1
    rare = min(tot_ann.values()) if tot_ann else 0
    imb = (max(tot_ann.values()) / max(1, rare)) if tot_ann else None
    structural_ok = not errs
    size_status = "TARGET_MET" if total_imgs >= a.target_images else "MINIMUM_MET" if total_imgs >= a.min_images else "BELOW_MINIMUM"
    R.update(structural_ok=structural_ok, errors={k: len(v) for k, v in errs.items()}, error_examples={k: v[:5] for k, v in errs.items()},
             images=total_imgs, split_images=n_img, annotations=sum(tot_ann.values()),
             annotations_per_class={CLASS_NAMES[k]: tot_ann[k] for k in range(4)}, images_per_class={CLASS_NAMES[k]: tot_img[k] for k in range(4)},
             per_split_annotations={s: {CLASS_NAMES[k]: ann_c[s][k] for k in range(4)} for s in SPLITS},
             per_split_images_with_class={s: {CLASS_NAMES[k]: img_c[s][k] for k in range(4)} for s in SPLITS},
             empty_label_images=dict(empty), multi_class_images=dict(multi), small_box_counts_lt32px={CLASS_NAMES[k]: small[k] for k in range(4)},
             imbalance_ratio_max_over_min=imb, near_identical_same_class_boxes_iou_gt_0_9=conflicts,
             source_contributions=dict(src_counts), duplicates_leakage=dup, global_uniqueness=glob, longest_side_histogram=dict(sorted(sizes.items())),
             previous_dataset_images=a.previous_size, size_gate=size_status, min_images=a.min_images, target_images=a.target_images,
             improvement_factor_vs_previous=round(total_imgs / a.previous_size, 2))
    save_json(R, out / "verification.json")
    md = ["# Dataset verification & acceptance report (auto-generated)\n",
          f"- Structural validation: **{'PASSED' if structural_ok else 'FAILED'}**  | Leakage audit: **{'PASSED' if dup.get('passed') else 'FAILED'}**",
          f"- Size gate: **{size_status}** ({total_imgs} images; minimum {a.min_images}, target {a.target_images}; previous dataset {a.previous_size}, factor x{R['improvement_factor_vs_previous']})",
          f"- Splits: {n_img}", f"- Annotations/class: {R['annotations_per_class']}", f"- Images/class: {R['images_per_class']}",
          f"- Sources: {dict(src_counts)}", f"- Global uniqueness (all sources, flip/rotate-aware): {glob.get('verdict')} | true-dup pairs: {glob.get('true_duplicate_pairs_incl_flip_rotate')} | same-scene pairs: {glob.get('same_scene_pairs')} (cross-source {glob.get('same_scene_pairs_cross_source')}) | pairs crossing splits: {glob.get('pairs_crossing_splits')}",
          f"- Empty-label images: {dict(empty)}", f"- Boxes <32px both sides, per class: {R['small_box_counts_lt32px']}",
          f"- Errors: {R['errors'] or 'none'}", "\nPer-split annotations:"]
    for s in SPLITS: md.append(f"  - {s}: {R['per_split_annotations'][s]}")
    (out / "verification.md").write_text("\n".join(md)); print("\n".join(md))
    sys.exit(0 if structural_ok and dup.get("passed") else 1)


if __name__ == "__main__":
    main()
