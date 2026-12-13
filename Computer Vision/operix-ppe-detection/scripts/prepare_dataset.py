"""Build the unified OPERIX 4-class PPE dataset from the registered sources (raw data is never modified).

Pipeline (every removal/modification is written to data/dataset_audit/cleaning_audit.csv):
 1. map classes BY NAME (unmapped classes dropped, never relabelled); validate every row; clip sub-1e-4 rounding overshoot
 2. label audit: same-class duplicate boxes (IoU>0.95) -> one removed; contradictory pair (worn+not_worn on the same region, IoU>0.5) -> image excluded
 3. TRUE duplicates: exact SHA-256, and perceptual dHash over all 8 dihedral variants (flip/rotate) at Hamming <= --dup-hamming -> keep the highest-resolution copy
 4. SCENE groups: images within Hamming <= --scene-hamming (dihedral) or sharing a source scene-name are kept but forced into ONE group
 5. group-level stratified split (train/valid/test) -> resize -> write YOLO dataset + dataset_manifest.csv
Usage: python scripts/prepare_dataset.py --raw data/raw --out data/processed/PPE_Dataset
"""
from __future__ import annotations
import argparse, csv, random, re, shutil, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from common import *
from audit_duplicates import dihedral_pairs, popcount64, UnionFind


def find_images(root: Path):
    return sorted(p for p in root.rglob("*") if p.suffix.lower() in IMG_EXTS)


def label_path_for(img: Path) -> Path:
    parts = list(img.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] == "images":
            parts[i] = "labels"; break
    return Path(*parts).with_suffix(".txt")


def source_names(root: Path) -> dict:
    y = next(iter(sorted(root.rglob("data.yaml"))), None)
    if y is None:
        raise FileNotFoundError(f"no data.yaml under {root}")
    n = load_yaml(y)["names"]
    return {int(k): v for k, v in (n.items() if isinstance(n, dict) else enumerate(n))}


def group_of(src: str, stem: str, regex) -> str:
    if regex:
        m = re.match(regex, stem)
        if m: return f"{src}:{m.group('g')}"
    m = re.match(r"^(.*?)_(jpg|jpeg|png)\.rf\.", stem)          # Roboflow export name
    return f"{src}:{m.group(1)}" if m else f"{src}:{stem}"


def label_audit(rows):
    """Returns (clean_rows, removed_dup_boxes, conflict_description|None)."""
    keep, removed = [], 0
    for r in rows:
        if any(k[0] == r[0] and box_iou(k, r) > 0.95 for k in keep): removed += 1; continue
        keep.append(r)
    for i in range(len(keep)):
        for j in range(i + 1, len(keep)):
            a, b = keep[i], keep[j]
            if {a[0], b[0]} in ({0, 1}, {2, 3}) and box_iou(a, b) > 0.5:
                return keep, removed, f"{CLASS_NAMES[a[0]]} vs {CLASS_NAMES[b[0]]} IoU={box_iou(a, b):.2f}"
    return keep, removed, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw"); ap.add_argument("--out", default="data/processed/PPE_Dataset"); ap.add_argument("--sources", default="configs/sources.yaml")
    ap.add_argument("--ratios", type=float, nargs=3, default=(0.7, 0.2, 0.1)); ap.add_argument("--max-side", type=int, default=1280)
    ap.add_argument("--dup-hamming", type=int, default=4, help="dihedral dHash distance <= this => TRUE duplicate (removed)")
    ap.add_argument("--scene-hamming", type=int, default=12, help="dihedral dHash distance <= this => same scene (kept, grouped); the audit checks <=10, so 2 bits of safety margin vs resize/JPEG drift")
    ap.add_argument("--dup-corr", type=float, default=0.90, help="true duplicate also needs thumbnail correlation >= this"); ap.add_argument("--scene-corr", type=float, default=0.65, help="same-scene also needs correlation >= this (stops dHash noise on plain images from chaining unrelated images)")
    ap.add_argument("--seed", type=int, default=42); ap.add_argument("--allow-partial-sources", action="store_true")
    ap.add_argument("--max-images-per-source", type=int, default=0, help="rehearsal/smoke tests only")
    a = ap.parse_args(); random.seed(a.seed)
    raw, out = Path(a.raw), Path(a.out)
    audit_dir = out.parent.parent / "dataset_audit"; audit_dir.mkdir(parents=True, exist_ok=True)
    reg = load_yaml(a.sources)["sources"]
    staging = out.parent / f"_staging_{out.name}"; shutil.rmtree(staging, ignore_errors=True); staging.mkdir(parents=True, exist_ok=True)
    log, cand, summary = [], [], {"sources": {}, "clipped_boxes": 0, "duplicate_boxes_removed": 0}   # log rows: (op, source, file, reason, detail)

    for sname, cfg in reg.items():
        st = {"status": cfg["status"], "downloaded_images": 0, "accepted_candidates": 0}; summary["sources"][sname] = st
        if cfg["status"] != "accepted": st["note"] = "skipped: status != accepted"; continue
        root = raw / cfg["path"]
        if not root.exists(): st["note"] = f"missing folder {root}"; continue
        if set(cfg.get("covers", [])) != {0, 1, 2, 3} and not a.allow_partial_sources:
            st["note"] = "rejected: source does not cover all 4 classes"; continue
        names = source_names(root)
        cmap = {sid: cfg["class_map"][norm_name(n)] for sid, n in names.items() if norm_name(n) in cfg["class_map"]}
        st["class_map_resolved"] = {names[k]: v for k, v in cmap.items()}; st["dropped_source_classes"] = [n for k, n in names.items() if k not in cmap]
        imgs = find_images(root)
        if a.max_images_per_source: imgs = imgs[: a.max_images_per_source]
        st["downloaded_images"] = len(imgs)
        for im in imgs:
            try:
                with Image.open(im) as I: I.verify()
                with Image.open(im) as I:
                    I.load(); w, h = I.size
                sha = sha256_file(im); iid = f"{sname}_{sha[:12]}"; wpath = im
                if a.max_side and max(w, h) > a.max_side:          # write the resized file NOW and hash THAT file (no hash drift later)
                    with Image.open(im) as I:
                        sc = a.max_side / max(w, h); wpath = staging / f"{iid}.jpg"
                        I.convert("RGB").resize((round(w * sc), round(h * sc)), Image.LANCZOS).save(wpath, quality=95)
                with Image.open(wpath) as I: I.load(); nw, nh = I.size; Irgb = I.convert("RGB"); hs = dihedral_dhashes(Irgb); th = dihedral_thumbs(Irgb)
            except Exception as e:
                log.append(("exclude_image", sname, im.name, "unreadable_image", str(e)[:80])); continue
            rows, errs = read_yolo(label_path_for(im))
            if errs: log.append(("exclude_image", sname, im.name, "label_format_error", ";".join(errs[:3]))); continue
            keep, bad = [], None
            for r in rows:
                if r[0] not in cmap: continue
                p = box_problem(*r[1:])
                if p: bad = p; break
                b = clip_box(*r[1:])
                if max(abs(x - y) for x, y in zip(b, r[1:])) > 1e-9:
                    summary["clipped_boxes"] += 1; log.append(("modify_box", sname, im.name, "box_clipped", "overshoot < 1e-4 clipped to image border"))
                keep.append((cmap[r[0]], *b))
            if bad: log.append(("exclude_image", sname, im.name, f"invalid_box:{bad}", "labels not repaired")); continue
            if not keep: log.append(("exclude_image", sname, im.name, "no_mapped_annotations", "not used as negative: absence of labels != absence of PPE")); continue
            keep, nrem, conflict = label_audit(keep)
            if nrem: summary["duplicate_boxes_removed"] += nrem; log.append(("modify_box", sname, im.name, "duplicate_box_removed", f"{nrem} same-class box(es) with IoU>0.95"))
            if conflict: log.append(("exclude_image", sname, im.name, "label_conflict", conflict)); continue
            cand.append(dict(source=sname, path=im, wpath=wpath, sha=sha, hs=hs, th=th, w=w, h=h, nw=nw, nh=nh, rows=keep, group=group_of(sname, im.stem, cfg.get("group_regex")),
                             license=cfg.get("license", ""), origin=next((v for k, v in cfg.get("origin_prefixes", {}).items() if im.name.startswith(k)), "")))
            st["accepted_candidates"] += 1

    # ---- 3a. exact duplicates ----
    seen, uniq = {}, []
    for c in cand:
        if c["sha"] in seen: log.append(("exclude_image", c["source"], c["path"].name, "exact_duplicate", f"same bytes as {seen[c['sha']]}")); continue
        seen[c["sha"]] = f"{c['source']}/{c['path'].name}"; uniq.append(c)
    # ---- 3b. true duplicates incl. flipped/rotated ----
    V = np.array([c["hs"] for c in uniq], dtype=np.uint64) if uniq else np.zeros((0, 8), np.uint64)
    THu = [c["th"] for c in uniq]
    pairs = dihedral_pairs(V, a.dup_hamming, lambda i, j: pair_corr(THu[i], THu[j]) >= a.dup_corr) if len(uniq) > 1 else []
    uf = UnionFind(len(uniq)); tinfo = {}
    for i, j, d, t in pairs:
        uf.union(i, j); tinfo[(i, j)] = (d, t)
    comps = defaultdict(list)
    for i in range(len(uniq)): comps[uf.find(i)].append(i)
    final = []
    for mem in comps.values():
        k = max(mem, key=lambda i: (uniq[i]["w"] * uniq[i]["h"], uniq[i]["sha"]))
        for i in mem:
            if i == k: continue
            dd = popcount64(V[i] ^ V[k, 0]); t = int(dd.argmin()); d = int(dd.min())     # exact relation of the removed copy to the kept one
            log.append(("exclude_image", uniq[i]["source"], uniq[i]["path"].name, "true_duplicate",
                        f"kept {uniq[k]['source']}/{uniq[k]['path'].name}; dhash_dist={d}; corr={pair_corr(uniq[i]["th"], uniq[k]["th"]):.2f}; removed copy is [{TRANSFORM_NAMES[t]}] of kept"))
        final.append(uniq[k])
    # ---- 4. scene groups among the survivors ----
    Vf = np.array([c["hs"] for c in final], dtype=np.uint64) if final else np.zeros((0, 8), np.uint64)
    THf = [c["th"] for c in final]
    pf = dihedral_pairs(Vf, a.scene_hamming, lambda i, j: pair_corr(THf[i], THf[j]) >= a.scene_corr) if len(final) > 1 else []
    names_ = sorted({c["group"] for c in final}); idx = {g: i for i, g in enumerate(names_)}; ug = UnionFind(len(names_))
    for i, j, d, t in pf: ug.union(idx[final[i]["group"]], idx[final[j]["group"]])
    for c in final: c["scene"] = f"scene{ug.find(idx[c['group']]):05d}"
    summary["scene_pairs_grouped"] = len(pf)
    groups = defaultdict(list)
    for c in final: groups[c["scene"]].append(c)
    # ---- 5. group-level stratified split ----
    glist = sorted(groups.items(), key=lambda kv: kv[0]); random.shuffle(glist)
    glist.sort(key=lambda kv: -sum(len(c["rows"]) for c in kv[1]))
    ratios = dict(zip(SPLITS, a.ratios)); totc = Counter(r[0] for c in final for r in c["rows"]); totn = len(final)
    tgt = {s: {**{k: totc[k] * ratios[s] for k in range(4)}, "img": totn * ratios[s]} for s in SPLITS}; cur = {s: Counter() for s in SPLITS}
    for g, items in glist:
        gc = Counter(r[0] for c in items for r in c["rows"]); gc["img"] = len(items)
        s = min(SPLITS, key=lambda s: sum(((cur[s][k] + gc[k]) / (tgt[s][k] + 1e-9)) for k in list(range(4)) + ["img"] if gc[k] > 0))
        cur[s].update(gc)
        for c in items: c["split"] = s
    # ---- write ----
    if out.exists(): shutil.rmtree(out)
    for s in SPLITS: (out / s / "images").mkdir(parents=True); (out / s / "labels").mkdir(parents=True)
    man = []
    for c in sorted(final, key=lambda c: (c["source"], c["path"].name)):
        iid = f"{c['source']}_{c['sha'][:12]}"; ext = c["path"].suffix.lower(); dst = out / c["split"] / "images" / f"{iid}{ext}"
        resized = c["wpath"] != c["path"]; nw, nh = c["nw"], c["nh"]
        dst = dst.with_suffix(c["wpath"].suffix.lower()) if resized else dst
        shutil.move(str(c["wpath"]), dst) if resized else shutil.copy2(c["path"], dst)
        (out / c["split"] / "labels" / f"{iid}.txt").write_text("\n".join(f"{r[0]} {r[1]:.6f} {r[2]:.6f} {r[3]:.6f} {r[4]:.6f}" for r in c["rows"]) + "\n")
        cc = Counter(r[0] for r in c["rows"]); h0 = c["hs"][0]
        man.append(dict(image_id=iid, file=dst.name, split=c["split"], source=c["source"], original_file=c["path"].name, sha256=c["sha"], dhash=h0,
                        group_id=c["scene"], scene_size=len(groups[c["scene"]]), orig_w=c["w"], orig_h=c["h"], w=nw, h=nh, resized=int(resized),
                        origin_family=c["origin"], license=c["license"], n_ann=len(c["rows"]), **{f"n_{CLASS_NAMES[k]}": cc[k] for k in range(4)}))
    shutil.rmtree(staging, ignore_errors=True)       # staging holds only resized copies of duplicates/rejects at this point
    write_data_yaml(out / "data.yaml")
    with open(out / "dataset_manifest.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(man[0].keys())); wr.writeheader(); wr.writerows(man)
    with open(audit_dir / "cleaning_audit.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f); wr.writerow(["operation", "source", "file", "reason", "detail"]); wr.writerows(log)
    summary.update(candidates_after_validation=len(cand), exact_duplicates_removed=len(cand) - len(uniq), true_duplicates_removed=len(uniq) - len(final),
                   final_images=len(final), scene_groups=len(groups), multi_image_scene_groups=sum(1 for g in groups.values() if len(g) > 1),
                   images_in_multi_image_scenes=sum(len(g) for g in groups.values() if len(g) > 1),
                   cleaning_ops=dict(Counter(f"{r[0]}:{r[3].split(':')[0]}" for r in log)), split_images={s: sum(1 for c in final if c["split"] == s) for s in SPLITS},
                   per_source_final=dict(Counter(c["source"] for c in final)), params=dict(vars(a)))
    save_json(summary, audit_dir / "prep_summary.json")
    print(summary["split_images"], "final:", len(final), "| ops:", summary["cleaning_ops"], "| scene groups:", len(groups), f"({summary['multi_image_scene_groups']} multi-image)")


if __name__ == "__main__":
    main()
