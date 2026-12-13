"""Acquire raw sources into data/raw/<name>/ and record provenance (SOURCE.json). Raw data is never modified afterwards.

  python scripts/download_dataset.py --construction-ppe                       # Ultralytics Construction-PPE (GitHub release)
  python scripts/download_dataset.py --unzip my_download.zip --name sh17      # a ZIP you downloaded yourself (SH17, Roboflow export, ...)
  ROBOFLOW_API_KEY=... python scripts/download_dataset.py --roboflow WORKSPACE PROJECT VERSION --name my_rf   # UNTESTED (Roboflow was unreachable when written)
"""
from __future__ import annotations
import argparse, datetime, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import *
CPPE = "https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip"


def record(dest: Path, **kw):
    n = sum(1 for p in dest.rglob("*") if p.suffix.lower() in IMG_EXTS)
    save_json({"downloaded_utc": datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat() + "Z", "images_found": n, "license_verified": False, **kw}, dest / "SOURCE.json")
    print(f"{dest}: {n} images; provenance saved (license_verified=false until you confirm it)")


GITHUB_SOURCES = {   # name -> (repo, sub-folder holding the Roboflow YOLO export, publisher/provenance note)
    "ppe2286": ("Fanindhra3648/PPE-Safety-Detection", "data/raw/ppe_dataset", "Roboflow Universe ying2001/20250731-ppe2286 (CC BY 4.0 per README.dataset.txt)"),
    "roboflow_css_v30": ("JoyKarmoker/Construction-Site-Safety-PPE-Detection", "Train/Construction_Site_Safety", "Roboflow Universe roboflow-universe-projects/construction-site-safety v30 (CC BY 4.0)"),
}


def github_source(raw: Path, name: str):
    repo, sub, note = GITHUB_SOURCES[name]; dest = raw / name
    if dest.exists(): print(f"{dest} exists - skipping"); return
    tmp = raw / f"_git_{name}"; shutil.rmtree(tmp, ignore_errors=True)
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", f"https://github.com/{repo}", str(tmp)], check=True)
    subprocess.run(["git", "sparse-checkout", "set", sub], cwd=tmp, check=True)
    shutil.copytree(tmp / sub, dest); shutil.rmtree(tmp, ignore_errors=True)
    record(dest, source_url=f"https://github.com/{repo}", subfolder=sub, provenance=note)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default="data/raw"); ap.add_argument("--name")
    ap.add_argument("--construction-ppe", action="store_true"); ap.add_argument("--github-sources", action="store_true", help="download ppe2286 + roboflow_css_v30 from their GitHub mirrors"); ap.add_argument("--unzip"); ap.add_argument("--cppe-url", default=CPPE, help="override (tests only)"); ap.add_argument("--roboflow", nargs=3, metavar=("WS", "PROJ", "VER"))
    a = ap.parse_args(); raw = Path(a.raw); raw.mkdir(parents=True, exist_ok=True)
    if a.github_sources:
        for n in GITHUB_SOURCES: github_source(raw, n)
    if a.construction_ppe and (raw / "construction_ppe").exists():
        print(f"{raw / 'construction_ppe'} exists - skipping")
    elif a.construction_ppe:
        zp = raw / "construction-ppe.zip"; print("downloading", a.cppe_url); urllib.request.urlretrieve(a.cppe_url, zp)
        tmp = raw / "_cppe_tmp"; zipfile.ZipFile(zp).extractall(tmp); dest = raw / "construction_ppe"
        (next(tmp.iterdir()) if len(list(tmp.iterdir())) == 1 else tmp).rename(dest); zp.unlink(); record(dest, source_url=CPPE, publisher="Ultralytics")
    elif a.unzip:
        if not a.name: sys.exit("--name required"); 
        dest = raw / a.name; zipfile.ZipFile(a.unzip).extractall(dest); record(dest, source_zip=a.unzip, sha256=sha256_file(a.unzip))
    elif a.roboflow:
        import os, re
        key = os.environ.get("ROBOFLOW_API_KEY")            # the key is ONLY read from the environment: never an argument, never printed, never saved
        if not key: sys.exit("ROBOFLOW_API_KEY is not set (Colab: key icon -> Secrets, or the notebook's hidden prompt).")
        from roboflow import Roboflow
        ws, pj, ver = a.roboflow; dest = raw / (a.name or pj)
        try:
            Roboflow(api_key=key).workspace(ws).project(pj).version(int(ver)).download("yolov8", location=str(dest), overwrite=False)
        except Exception as e:
            sys.exit("Roboflow download failed: " + re.sub(r"(api_key=)[A-Za-z0-9_\-]+", r"\1***", str(e).replace(key, "***"))[:300])
        record(dest, source=f"roboflow:{ws}/{pj}/v{ver}", note="license must be read from data.yaml / README.dataset.txt and confirmed before the source is accepted")
    elif not a.github_sources: ap.print_help()


if __name__ == "__main__":
    main()
