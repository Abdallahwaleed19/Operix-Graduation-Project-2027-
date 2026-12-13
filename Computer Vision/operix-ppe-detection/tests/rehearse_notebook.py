"""REHEARSAL of notebooks/PPE_Fine_Tuning_Colab.ipynb in a real IPython kernel against a simulated Colab layout (/content, a fake Drive folder, a fake
google.colab module, a patched torch.cuda).  It executes EVERY code cell of the notebook, exactly as written, except for these documented substitutions
that make it finish on a CPU sandbox: (1) no pip install, (2) local symlinks instead of the 650 MB dataset download, (3) --max-images-per-source 60,
(4) training: --allow-cpu --epochs 1 --imgsz 320 --batch 4 --fraction 0.05 --model yolo11n.pt, (5) --imgsz 320 for evaluate/infer.
What it proves: every path, file name, script argument, class mapping, stage gate and Drive location in the notebook works end to end.
What it does NOT prove: GPU behaviour (AMP, AutoBatch, speed/memory), real network download from Colab, or any model quality.
  python tests/rehearse_notebook.py --raw /path/with/construction_ppe,ppe2286,roboflow_css_v30 --stage preliminary [--rerun-train]
"""
import argparse, json, os, shutil, subprocess, sys, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", required=True); ap.add_argument("--stage", default="preliminary"); ap.add_argument("--rerun-train", action="store_true")
    ap.add_argument("--notebook", default="PPE_Fine_Tuning_Colab.ipynb"); ap.add_argument("--fake-weights", default=None, help="diagnostics notebook: stand-in best.pt placed on the fake Drive"); a = ap.parse_args()
    content = Path("/content"); shutil.rmtree(content, ignore_errors=True); drive = content / "drive/MyDrive/PPE_Project"; drive.mkdir(parents=True)
    subprocess.run([sys.executable, str(ROOT / "scripts/package_results.py"), "--out", str(drive / ("PPE_Detection_Project_source_v2.zip" if a.fake_weights else "PPE_Detection_Project_source.zip"))], check=True)
    gc = types.ModuleType("google.colab"); gc.drive = types.SimpleNamespace(mount=lambda p, **k: print("[fake drive.mount]", p)); sys.modules["google"] = types.ModuleType("google"); sys.modules["google.colab"] = gc; sys.modules["google"].colab = gc
    import torch
    torch.cuda.is_available = lambda: True; torch.cuda.get_device_name = lambda i=0: "REHEARSAL-FAKE-GPU"
    torch.cuda.get_device_properties = lambda i=0: types.SimpleNamespace(total_memory=15e9)
    if a.fake_weights:      # diagnostics notebook expects a finished training run + its manifest on Drive: fabricate stand-ins (rehearsal only)
        ref = Path("/tmp/diag_ref"); shutil.rmtree(ref, ignore_errors=True); rawd = Path("/tmp/diag_raw"); shutil.rmtree(rawd, ignore_errors=True); rawd.mkdir()
        for n in ("construction_ppe", "ppe2286", "roboflow_css_v30"): os.symlink(f"{a.raw.rstrip('/')}/{n}", rawd / n)
        subprocess.run([sys.executable, str(ROOT / "scripts/prepare_dataset.py"), "--raw", str(rawd), "--out", str(ref / "data/processed/PPE_Dataset"), "--max-images-per-source", "60"], check=True, cwd=ROOT, capture_output=True)
        (drive / "outputs_preliminary").mkdir(); shutil.copy(ref / "data/processed/PPE_Dataset/dataset_manifest.csv", drive / "outputs_preliminary/dataset_manifest.csv")
        wd = drive / "runs/preliminary/yolo11s_640/weights"; wd.mkdir(parents=True); shutil.copy(a.fake_weights, wd / "best.pt")
    from IPython.core.interactiveshell import InteractiveShell
    sh = InteractiveShell.instance(); nb = json.load(open(ROOT / "notebooks" / a.notebook)); raw = a.raw.rstrip("/")
    links = " && ".join(f"ln -sfn {raw}/{n} data/raw/{n}" for n in ("construction_ppe", "ppe2286", "roboflow_css_v30"))
    subs = [("!pip install -q ultralytics pyyaml pandas jsonschema pillow opencv-python-headless", "pass"),
            ("!python scripts/download_dataset.py --construction-ppe --github-sources", f"!mkdir -p data/raw && {links}"),
            ("--out data/processed/PPE_Dataset\n!python scripts/verify", "--out data/processed/PPE_Dataset --max-images-per-source 60\n!python scripts/verify"),
            ("--name {RUN_NAME} --resume", "--name {RUN_NAME} --resume --allow-cpu --epochs 1 --imgsz 320 --batch 4 --fraction 0.05 --model yolo11n.pt"),
            ("--split valid --out {OUT}/valid --per-source", "--split valid --out {OUT}/valid --per-source --imgsz 320"),
            ("--out results/preliminary/test --preliminary-test", "--out results/preliminary/test --preliminary-test --imgsz 320"),
            ("--out results/final/test --confirm-final", "--out results/final/test --confirm-final --imgsz 320"),
            ("--out {OUT}/predictions --conf 0.25", "--out {OUT}/predictions --conf 0.25 --imgsz 320"),
            ("STAGE = 'preliminary'", f"STAGE = '{a.stage}'"),
            ("--out data/processed/PPE_Dataset\n!python scripts/derive_subset.py", "--out data/processed/PPE_Dataset --max-images-per-source 60\n!python scripts/derive_subset.py"),
            ("--name {ABL_RUN} --resume", "--name {ABL_RUN} --resume --allow-cpu --epochs 1 --imgsz 320 --batch 4 --fraction 0.2 --model yolo11n.pt"),
            ("--out results/diagnostics/base", "--out results/diagnostics/base --imgsz 320 --conf 0.05"),
            ("--out results/diagnostics/{tag}_on_{sub}", "--out results/diagnostics/{tag}_on_{sub} --imgsz 320"),
            ("EXTRA = ''", "EXTRA = '--allow-cpu --epochs 1 --imgsz 320 --batch 4 --fraction 0.2 --model yolo11n.pt'"), ("EXTRA_EVAL = ''", "EXTRA_EVAL = '--imgsz 320'"),
            ("RUN_E3 = 'auto'", "RUN_E3 = 'yes'")]
    failed = 0; train_src = None
    for i, c in enumerate(nb["cells"]):
        if c["cell_type"] != "code": continue
        src = "".join(c["source"])
        for o, n in subs: src = src.replace(o, n)
        if "scripts/train.py" in src: train_src = src
        print(f"\n===== cell {i} =====", flush=True); r = sh.run_cell(src)
        if not r.success: print(f"CELL {i} FAILED: {r.error_in_exec or r.error_before_exec}"); failed += 1; break
    if a.rerun_train and train_src and not failed:
        print("\n===== RE-RUN of the training cell (must say already completed, not crash) =====", flush=True); r = sh.run_cell(train_src); failed += 0 if r.success else 1
    print("\nREHEARSAL:", "ALL CELLS EXECUTED" if not failed else "FAILED"); sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
