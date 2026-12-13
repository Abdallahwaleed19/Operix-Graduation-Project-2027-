"""Scan files for leaked secrets (the exact ROBOFLOW_API_KEY value from the environment + generic api_key=... patterns). Never prints the secret.
  python scripts/scan_for_secrets.py PATH [PATH...]   -> exit 1 if anything is found
"""
import os, re, sys
from pathlib import Path
TEXT = {".py", ".md", ".txt", ".json", ".csv", ".yaml", ".yml", ".ipynb", ".log", ".cfg", ".toml", ".sh"}


def scan(paths, key=None):
    key = key or os.environ.get("ROBOFLOW_API_KEY") or ""; hits = []
    pat = re.compile(r"api[_-]?key\s*[=:]\s*['\"]?([A-Za-z0-9_\-]{16,})", re.I)
    for root in paths:
        for p in ([Path(root)] if Path(root).is_file() else Path(root).rglob("*")):
            if not p.is_file() or p.suffix.lower() not in TEXT or p.stat().st_size > 20e6 or p.is_symlink(): continue
            try: t = p.read_text(errors="ignore")
            except Exception: continue
            if key and len(key) >= 8 and key in t: hits.append((str(p), "exact key value"))
            for m in pat.finditer(t):
                if m.group(1) not in ("YOUR_API_KEY", "REDACTED") and not m.group(1).startswith("***"): hits.append((str(p), "api_key=<literal>"))
    return hits


if __name__ == "__main__":
    h = scan(sys.argv[1:] or ["."])
    for f, why in h: print(f"SECRET? {f}: {why}")
    print("secret scan:", "CLEAN" if not h else f"{len(h)} finding(s)"); sys.exit(1 if h else 0)
