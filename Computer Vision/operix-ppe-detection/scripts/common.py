"""Shared helpers for the PPE pipeline (no machine-specific paths)."""
from __future__ import annotations
import hashlib, json, math, re
from pathlib import Path
import yaml
from PIL import Image

CLASS_NAMES = {0: "Hardhat_Worn", 1: "Hardhat_Not_Worn", 2: "Safety_Vest_Worn", 3: "Safety_Vest_Not_Worn"}
NUM_CLASSES = 4
IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SPLITS = ("train", "valid", "test")
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_yaml(p):
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def save_json(obj, p):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def norm_name(s) -> str:
    return re.sub(r"[\s\-]+", "_", str(s).strip().lower())


def dhash(img: Image.Image, size: int = 8) -> int:
    """64-bit difference hash (perceptual)."""
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for r in range(size):
        for c in range(size):
            bits = (bits << 1) | int(px[r * (size + 1) + c] > px[r * (size + 1) + c + 1])
    return bits


def read_yolo(path):
    """Return (rows, errors); rows = [(cls, cx, cy, w, h)]. Never raises on bad content."""
    rows, errs = [], []
    p = Path(path)
    if not p.exists():
        return rows, ["missing_label_file"]
    for i, line in enumerate(p.read_text().splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 5:
            errs.append(f"line{i}:not_5_values"); continue
        try:
            c = float(parts[0]); vals = [float(x) for x in parts[1:]]
        except ValueError:
            errs.append(f"line{i}:non_numeric"); continue
        if c != int(c):
            errs.append(f"line{i}:non_integer_class"); continue
        rows.append((int(c), *vals))
    return rows, errs


def box_problem(cx, cy, w, h, eps=1e-4):
    if not all(math.isfinite(v) for v in (cx, cy, w, h)):
        return "non_finite"
    if w <= 0 or h <= 0:
        return "non_positive_size"
    if min(cx, cy) < 0 or max(cx, cy, w, h) > 1:
        return "not_normalized"
    if cx - w / 2 < -eps or cy - h / 2 < -eps or cx + w / 2 > 1 + eps or cy + h / 2 > 1 + eps:
        return "outside_image"
    return None


def write_data_yaml(path):
    names = "\n".join(f"  {k}: {v}" for k, v in CLASS_NAMES.items())
    Path(path).write_text(f"path: .\ntrain: train/images\nval: valid/images\ntest: test/images\n\nnc: 4\nnames:\n{names}\n")


def clip_box(cx, cy, w, h):
    """Clip a box to [0,1]; used only for sub-1e-4 export rounding overshoot (counted in the prep summary)."""
    x1, y1, x2, y2 = max(0.0, cx - w / 2), max(0.0, cy - h / 2), min(1.0, cx + w / 2), min(1.0, cy + h / 2)
    return (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1


def dihedral_dhashes(img: Image.Image, size: int = 72):
    """dHash of the 8 dihedral variants (identity, mirror, rot90/180/270, mirror+rot...). Index 0 = identity.
    Comparing hash[0] of A with all 8 hashes of B detects B being A flipped/rotated."""
    base = img.convert("L").resize((size, size), Image.LANCZOS)
    T = Image.Transpose
    variants = [base, base.transpose(T.FLIP_LEFT_RIGHT), base.transpose(T.ROTATE_90), base.transpose(T.ROTATE_180), base.transpose(T.ROTATE_270),
                base.transpose(T.FLIP_LEFT_RIGHT).transpose(T.ROTATE_90), base.transpose(T.FLIP_LEFT_RIGHT).transpose(T.ROTATE_180),
                base.transpose(T.FLIP_LEFT_RIGHT).transpose(T.ROTATE_270)]
    return [dhash(v) for v in variants]


TRANSFORM_NAMES = ["identity", "mirror", "rot90", "rot180", "rot270", "mirror+rot90", "mirror+rot180", "mirror+rot270"]


def box_iou(a, b):
    """IoU of two YOLO rows (cls, cx, cy, w, h)."""
    ix = max(0.0, min(a[1] + a[3] / 2, b[1] + b[3] / 2) - max(a[1] - a[3] / 2, b[1] - b[3] / 2))
    iy = max(0.0, min(a[2] + a[4] / 2, b[2] + b[4] / 2) - max(a[2] - a[4] / 2, b[2] - b[4] / 2))
    i = ix * iy
    return i / (a[3] * a[4] + b[3] * b[4] - i + 1e-12)


def dihedral_thumbs(img: Image.Image, size: int = 24):
    """24x24 grayscale thumbnails of the 8 dihedral variants, each normalised (zero mean, unit std), flattened -> array (8, size*size).
    Independent confirmation signal for the dHash: dHash is noisy on low-texture images (plain backgrounds), correlation is not."""
    import numpy as np
    b = np.asarray(img.convert("L").resize((size, size), Image.BILINEAR), dtype=np.float32); out = []
    for k in range(4):
        for f in (False, True):
            x = np.rot90(b, k); x = x[:, ::-1] if f else x; x = x - x.mean(); out.append((x / (x.std() + 1e-6)).ravel())
    return np.stack(out)


def pair_corr(tA, tB) -> float:
    """Max pixel correlation between A and any dihedral variant of B (and vice versa)."""
    a, b = tA[0], tB[0]
    return max(float((tB @ a).max()) / a.size, float((tA @ b).max()) / b.size)
