"""Create the deliverable ZIP (code, configs, notebooks, docs, audits, small results; NO dataset images, NO .pt weights) and verify it.
python scripts/package_results.py --out ../PPE_Detection_Project_source.zip
"""
from __future__ import annotations
import argparse, sys, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent
EXCL_DIRS = {"__pycache__", ".git", ".ipynb_checkpoints", ".pytest_cache"}
EXCL_SUFFIX = {".pt", ".onnx", ".engine", ".zip", ".mp4"}


def keep(p: Path) -> bool:
    rel = p.relative_to(ROOT)
    if any(x in EXCL_DIRS for x in rel.parts) or p.suffix in EXCL_SUFFIX: return False
    if rel.parts[0] == "data" and rel.parts[1:2] and rel.parts[1] in ("raw", "processed"): return False
    if rel.parts[0] == "results" and "runs" in rel.parts: return False
    return p.is_file() and p.stat().st_size < 25e6


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and keep(p))
    from scan_for_secrets import scan
    hits = scan([str(f) for f in files])
    if hits:
        raise SystemExit(f"Refusing to package: possible secrets found in {[h[0] for h in hits]}")
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files: z.write(p, Path("PPE_Detection_Project") / p.relative_to(ROOT))
    with zipfile.ZipFile(a.out) as z:
        assert z.testzip() is None; names = set(z.namelist())
    miss = [p for p in files if str(Path("PPE_Detection_Project") / p.relative_to(ROOT)) not in names]
    print(f"{a.out}: {len(files)} files, {Path(a.out).stat().st_size/1e6:.1f} MB, verified={'OK' if not miss else miss}")


if __name__ == "__main__":
    main()
