"""Discover + INSPECT candidate PPE datasets on Roboflow Universe and Hugging Face WITHOUT downloading images.
Prints class names, image counts, license (where the API exposes it) and a compatibility verdict against the 4 target classes.
A verdict is advice only: a dataset becomes a source only after download -> scripts/semantic_probe.py -> manual entry in configs/sources.yaml.

  ROBOFLOW_API_KEY=... python scripts/discover_datasets.py --roboflow      # key is read from the environment, never printed
  python scripts/discover_datasets.py --huggingface                         # public metadata, no key needed
"""
from __future__ import annotations
import argparse, json, os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import load_yaml, norm_name, save_json

SYN = {  # normalised class name -> target role. Anything else is dropped; names in AMBIGUOUS are NEVER auto-mapped.
    "helmet_worn": {"helmet", "hardhat", "hard_hat", "safety_helmet", "helmet_worn"},
    "helmet_not": {"no_helmet", "nohelmet", "no_hardhat", "no_hard_hat", "no_safety_helmet", "without_helmet"},
    "vest_worn": {"vest", "safety_vest", "safetyvest", "vest_worn", "hi_vis_vest"},
    "vest_not": {"no_vest", "novest", "no_safety_vest", "nosafetyvest", "without_vest"},
}
AMBIGUOUS = re.compile(r"^(head|face|worker|undefined|wrong_.*|.*_(helmet|vest)$|(white|yellow|red|blue|orange|green)_.*)$")


def redact(text: str) -> str:
    key = os.environ.get("ROBOFLOW_API_KEY", "")
    if key: text = text.replace(key, "***")
    return re.sub(r"(api_key=)[A-Za-z0-9_\-]+", r"\1***", text)


def classify(names) -> dict:
    roles, amb, dropped = {}, [], []
    for n in names:
        k = norm_name(n)
        r = next((role for role, s in SYN.items() if k in s), None)
        if r: roles.setdefault(r, []).append(n)
        elif AMBIGUOUS.match(k): amb.append(n)
        else: dropped.append(n)
    have = set(roles)
    verdict = ("COMPATIBLE_CANDIDATE" if have == set(SYN) and not any(len(v) > 1 for v in roles.values()) else
               "REVIEW_MULTIPLE_NAMES_FOR_ONE_ROLE" if have == set(SYN) else
               "PARTIAL_NOT_USABLE" if have else "INCOMPATIBLE")
    missing = sorted(set(SYN) - have)
    return {"verdict": verdict, "roles": roles, "ambiguous_not_mapped": amb, "ignored": dropped, "missing_roles": missing}


def inspect_roboflow(cands):
    key = os.environ.get("ROBOFLOW_API_KEY")
    if not key: sys.exit("ROBOFLOW_API_KEY is not set (Colab: add it under the key icon -> Secrets, or the notebook asks with a hidden prompt).")
    from roboflow import Roboflow
    rf = Roboflow(api_key=key); out = []
    for c in cands:
        ws, pj = c["slug"].split("/")
        try:
            p = rf.workspace(ws).project(pj)
            vers = [{"version": getattr(v, "version", None), "images": getattr(v, "images", None)} for v in p.versions()]
            cls = list(p.classes.keys()) if isinstance(p.classes, dict) else list(p.classes)
            out.append({"source": "roboflow", "slug": c["slug"], "type": p.type, "classes": p.classes, "splits": p.splits, "versions": vers, **classify(cls)})
        except Exception as e:
            out.append({"source": "roboflow", "slug": c["slug"], "error": redact(f"{type(e).__name__}: {e}")[:200]})
    return out


def inspect_hf(repos, terms, per_term=15):
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi(); seen = list(repos)
    for t in terms:
        try: seen += [d.id for d in api.list_datasets(search=t, limit=per_term)]
        except Exception as e: print("[hf search failed]", redact(str(e))[:100])
    out = []
    for rid in dict.fromkeys(seen):
        try:
            info = api.dataset_info(rid); files = [s.rfilename for s in (info.siblings or [])]
            imgs = sum(1 for f in files if re.search(r"\.(jpe?g|png)$", f, re.I)); lic = next((t.split(":", 1)[1] for t in (info.tags or []) if t.startswith("license:")), None)
            names = None; y = next((f for f in files if re.search(r"(^|/)(data|dataset)\.ya?ml$", f)), None)
            if y:
                d = load_yaml(hf_hub_download(rid, y, repo_type="dataset")); n = d.get("names"); names = list(n.values()) if isinstance(n, dict) else n
            row = {"source": "huggingface", "repo": rid, "license": lic, "image_files_listed": imgs, "has_data_yaml": bool(y), "classes": names}
            row.update(classify(names) if names else {"verdict": "FORMAT_UNKNOWN_MANUAL_REVIEW"}); out.append(row)
        except Exception as e:
            out.append({"source": "huggingface", "repo": rid, "error": redact(f"{type(e).__name__}: {e}")[:200]})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--roboflow", action="store_true"); ap.add_argument("--huggingface", action="store_true")
    ap.add_argument("--candidates", default="configs/discovery_candidates.yaml"); ap.add_argument("--out", default="data/dataset_audit/discovery.json"); a = ap.parse_args()
    cfg = load_yaml(a.candidates); res = []
    if a.roboflow: res += inspect_roboflow(cfg["roboflow"])
    if a.huggingface: res += inspect_hf(cfg["huggingface"]["datasets"], cfg["huggingface"]["search_terms"])
    save_json(res, a.out)
    for r in res: print(json.dumps({k: v for k, v in r.items() if k in ("slug", "repo", "license", "verdict", "classes", "image_files_listed", "versions", "missing_roles", "error")}, default=str))
    print("\nNOTHING was downloaded or accepted. Next for a COMPATIBLE_CANDIDATE: download -> scripts/semantic_probe.py -> read crops -> register in configs/sources.yaml.")
