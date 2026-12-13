"""Synthetic proof that the cleaning pipeline removes true duplicates (incl. flip/rotate), groups same-scene shots, rejects contradictory labels,
removes duplicate boxes and never uses unlabeled images as negatives.  Run: python tests/test_cleaning.py"""
import csv, subprocess, sys, tempfile, json
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent
rng = np.random.default_rng(7)


def scene(seed):                                   # structured random picture (blobs) -> stable, distinct hashes
    r = np.random.default_rng(seed); im = Image.new("RGB", (320, 240), tuple(int(x) for x in r.integers(0, 255, 3)))
    a = np.asarray(im).copy()
    for _ in range(14):
        x, y, w, h = r.integers(0, 260), r.integers(0, 180), r.integers(20, 90), r.integers(20, 70); a[y:y + h, x:x + w] = r.integers(0, 255, 3)
    return Image.fromarray(a)


def shot_variant(img):
    """Same background, different 'moment': grow a changed patch until the dihedral dHash distance is in the same-scene band (5..12)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from common import dihedral_dhashes; from audit_duplicates import popcount64
    h0 = np.array(dihedral_dhashes(img), dtype=np.uint64)
    for size in range(20, 200, 6):
        a = np.asarray(img).copy(); a[100:100 + size, 120:120 + size] = (255, 255, 0); v = Image.fromarray(a)
        d = int(popcount64(np.array(dihedral_dhashes(v), dtype=np.uint64) ^ h0[0]).min())
        if 5 <= d <= 12: return v
    raise RuntimeError("could not build a same-scene variant")


def put(root, name, img, labels):
    (root / "images").mkdir(parents=True, exist_ok=True); (root / "labels").mkdir(parents=True, exist_ok=True)
    img.save(root / "images" / f"{name}.png"); (root / "labels" / f"{name}.txt").write_text("\n".join(labels) + ("\n" if labels else ""))


def test_all():
    t = Path(tempfile.mkdtemp()); raw = t / "raw" / "toy"; (t / "data" / "dataset_audit").mkdir(parents=True)
    (raw).mkdir(parents=True); (raw / "data.yaml").write_text("names: [helmet, no_helmet, vest, no_vest, person]\n")
    ok = ["0 0.5 0.3 0.2 0.2", "2 0.5 0.6 0.3 0.3"]
    base = scene(1)
    put(raw, "a_orig", base, ok)
    put(raw, "b_mirror", base.transpose(Image.Transpose.FLIP_LEFT_RIGHT), ["0 0.5 0.3 0.2 0.2"])           # flipped copy of a   -> true duplicate
    put(raw, "c_rot180", base.transpose(Image.Transpose.ROTATE_180), ["0 0.5 0.3 0.2 0.2"])                  # rotated copy of a   -> true duplicate
    put(raw, "d_other", scene(2), ok)                                                                         # distinct image      -> kept
    put(raw, "e_conflict", scene(3), ["0 0.5 0.3 0.2 0.2", "1 0.5 0.3 0.2 0.2"])                              # helmet + no_helmet on same box -> excluded
    put(raw, "f_dupbox", scene(4), ["2 0.5 0.6 0.3 0.3", "2 0.5 0.6 0.3 0.3", "3 0.2 0.2 0.1 0.1"])           # duplicate box removed, image kept
    put(raw, "g_unlabeled", scene(5), ["4 0.5 0.5 0.3 0.3"])                                                  # only a dropped class -> excluded, NOT a negative
    s1 = scene(6); s2 = shot_variant(s1)
    put(raw, "h_scene1", s1, ok); put(raw, "h_scene2", s2, ok)                                                # same scene, different shot (dist 5..12) -> kept + grouped
    (t / "sources.yaml").write_text("sources:\n  toy:\n    status: accepted\n    path: toy\n    class_map: {helmet: 0, no_helmet: 1, vest: 2, no_vest: 3}\n    covers: [0,1,2,3]\n")
    r = subprocess.run([sys.executable, str(ROOT / "scripts/prepare_dataset.py"), "--raw", str(t / "raw"), "--out", str(t / "data/processed/DS"), "--sources", str(t / "sources.yaml"), "--max-side", "0"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    log = list(csv.DictReader(open(t / "data/dataset_audit/cleaning_audit.csv")))
    reasons = {(x["file"], x["reason"]) for x in log}
    assert sum(1 for x in log if x["reason"] == "true_duplicate") == 2, log                                   # b_mirror + c_rot180 removed
    assert any("mirror" in x["detail"] or "rot180" in x["detail"] for x in log if x["reason"] == "true_duplicate")
    assert ("e_conflict.png", "label_conflict") in reasons and ("g_unlabeled.png", "no_mapped_annotations") in reasons
    assert ("f_dupbox.png", "duplicate_box_removed") in reasons
    man = list(csv.DictReader(open(t / "data/processed/DS/dataset_manifest.csv"))); kept = {m["original_file"] for m in man}
    assert len(kept & {"a_orig.png", "b_mirror.png", "c_rot180.png"}) == 1 and kept - {"a_orig.png", "b_mirror.png", "c_rot180.png"} == {"d_other.png", "f_dupbox.png", "h_scene1.png", "h_scene2.png"}, kept
    g = {m["original_file"]: m["group_id"] for m in man}; assert g["h_scene1.png"] == g["h_scene2.png"]          # same scene -> same group -> same split
    lab = (next((t / "data/processed/DS").rglob("*" + [m for m in man if m["original_file"] == "f_dupbox.png"][0]["image_id"] + ".txt"))).read_text().split("\n")
    assert sum(1 for l in lab if l.startswith("2 ")) == 1
    print("cleaning test PASSED:", json.loads((t / "data/dataset_audit/prep_summary.json").read_text())["cleaning_ops"])


if __name__ == "__main__":
    test_all()
