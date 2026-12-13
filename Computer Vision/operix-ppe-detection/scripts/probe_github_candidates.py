"""Survey GitHub repos for YOLO-format PPE datasets WITHOUT downloading images (blobless clone: file names + data.yaml only).
Prints image/label counts, class names and license/README hints so a candidate can be judged before any real download.
  python scripts/probe_github_candidates.py --search "no_helmet no_vest yolo dataset" --search "hardhat NO-Hardhat dataset"
  python scripts/probe_github_candidates.py --repo owner/name
A repo is only a CANDIDATE after this; it becomes a source only after download + scripts/semantic_probe.py + license check.
"""
from __future__ import annotations
import argparse, json, re, shutil, subprocess, tempfile, urllib.parse, urllib.request
from pathlib import Path


def sh(cmd, cwd=None, timeout=90):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout).stdout


def search(q, n):
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q, "per_page": n})
    try:
        return [r["full_name"] for r in json.load(urllib.request.urlopen(url, timeout=20)).get("items", [])]
    except Exception as e:
        print(f"[search failed: {e}]"); return []


def probe(repo):
    d = Path(tempfile.mkdtemp())
    try:
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", f"https://github.com/{repo}", str(d / "r")], capture_output=True, timeout=90)
        if r.returncode: return {"repo": repo, "error": "clone failed"}
        files = sh(["git", "ls-tree", "-r", "--name-only", "HEAD"], d / "r").splitlines()
        imgs = [f for f in files if re.search(r"\.(jpe?g|png)$", f, re.I)]
        lbls = [f for f in files if re.search(r"labels?/.*\.txt$", f)]
        yamls = [f for f in files if re.search(r"(data|dataset)\.ya?ml$", f)]
        names = None
        for y in yamls[:3]:
            t = sh(["git", "show", f"HEAD:{y}"], d / "r")
            m = re.search(r"names:\s*(\[.*?\]|(?:\n\s+\d+:.*)+)", t, re.S)
            if m: names = re.sub(r"\s+", " ", m.group(1))[:300]; break
        rd = [f for f in files if re.search(r"README\.(dataset|roboflow)\.txt$", f)]
        lic = ""
        if rd:
            t = sh(["git", "show", f"HEAD:{rd[0]}"], d / "r"); m = re.search(r"License:\s*(.+)", t); lic = m.group(1).strip() if m else ""
        return {"repo": repo, "images": len(imgs), "label_txt": len(lbls), "classes": names, "roboflow_license": lic,
                "license_file": next((f for f in files if re.match(r"(?i)licen[sc]e", Path(f).name)), None)}
    except Exception as e:
        return {"repo": repo, "error": str(e)[:80]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--search", action="append", default=[]); ap.add_argument("--repo", action="append", default=[])
    ap.add_argument("--per-query", type=int, default=8); ap.add_argument("--min-images", type=int, default=300); a = ap.parse_args()
    repos = list(a.repo)
    for q in a.search: repos += search(q, a.per_query)
    seen = set()
    for r in repos:
        if r in seen: continue
        seen.add(r); p = probe(r)
        if "error" in p or p["images"] >= a.min_images: print(json.dumps(p))
