"""Fine-tune a PRETRAINED Ultralytics YOLO checkpoint on the 4-class PPE dataset (NOT training from scratch).

Examples
  python scripts/train.py --data data/processed/PPE_Dataset --project /content/drive/MyDrive/PPE/runs --name yolo11s_640
  python scripts/train.py --data ... --project ... --name yolo11s_640 --resume          # continue after a Colab disconnect
  python scripts/train.py --data ... --project ... --compare                            # n/s/m, ranked on VALIDATION only
The test split is never touched here.
"""
from __future__ import annotations
import argparse, csv, json, platform, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import *


def env_info() -> dict:
    import torch, ultralytics
    gpu = torch.cuda.is_available()
    return {"python": platform.python_version(), "torch": torch.__version__, "ultralytics": ultralytics.__version__,
            "cuda_available": gpu, "cuda_version": torch.version.cuda, "gpu": torch.cuda.get_device_name(0) if gpu else None,
            "gpu_memory_gb": round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1) if gpu else None,
            "platform": platform.platform()}


def runtime_yaml(dataset: Path, run_dir: Path) -> Path:
    """Ultralytics resolves 'path: .' against its own datasets dir, so write an absolute-path copy for the run."""
    y = load_yaml(dataset / "data.yaml"); y["path"] = str(dataset.resolve())
    assert y["nc"] == 4 and {int(k): v for k, v in y["names"].items()} == CLASS_NAMES, "data.yaml must define the 4 mandatory classes"
    p = run_dir / "data_runtime.yaml"; run_dir.mkdir(parents=True, exist_ok=True)
    import yaml; p.write_text(yaml.safe_dump(y, sort_keys=False)); return p


def best_epoch_metrics(results_csv: Path) -> dict:
    rows = list(csv.DictReader(open(results_csv)))
    rows = [{k.strip(): v for k, v in r.items()} for r in rows]
    b = max(rows, key=lambda r: float(r["metrics/mAP50-95(B)"]))
    return {"best_epoch": int(float(b["epoch"])), "val_precision": float(b["metrics/precision(B)"]), "val_recall": float(b["metrics/recall(B)"]),
            "val_mAP50": float(b["metrics/mAP50(B)"]), "val_mAP50_95": float(b["metrics/mAP50-95(B)"]), "epochs_run": len(rows)}


def check_gate(dataset: Path, stage: str) -> dict:
    """Stage gate. smoke: none. preliminary: dataset must be structurally valid + leak-free (size may be below minimum).
    final: additionally the size gate must be met. Reads the audit written by scripts/verify_dataset.py."""
    if stage == "smoke":
        return {}
    vp = dataset.parent.parent / "dataset_audit" / "verification.json"
    if not vp.exists():
        sys.exit(f"{vp} not found - run scripts/verify_dataset.py first.")
    V = json.loads(vp.read_text())
    if not (V["structural_ok"] and V["duplicates_leakage"]["passed"]):
        sys.exit("Dataset failed structural/leakage validation - training refused.")
    if stage == "final" and V["size_gate"] == "BELOW_MINIMUM":
        sys.exit(f"FINAL training refused: dataset has {V['images']} images (< minimum {V['min_images']}). Use --stage preliminary for an experiment.")
    return {"dataset_images": V["images"], "size_gate": V["size_gate"], "annotations_per_class": V["annotations_per_class"]}


def run_one(cfg: dict, dataset: Path, project: Path, name: str, resume: bool, allow_cpu: bool, extra: dict, stage: str = "smoke") -> dict:
    from ultralytics import YOLO
    gate = check_gate(dataset, stage); project = project / stage
    done_info = project / name / "training_run_info.json"
    if resume and done_info.exists() and (project / name / "weights" / "best.pt").exists():
        print(f"[already completed] {project / name} - not re-training. Use a new --name to train again.")
        return json.loads(done_info.read_text())
    env = env_info()
    if not env["cuda_available"] and not allow_cpu:
        sys.exit("No CUDA GPU detected. Refusing to start a real training run (use --allow-cpu ONLY for smoke tests).")
    run_dir = project / name; last = run_dir / "weights" / "last.pt"
    data_yaml = runtime_yaml(dataset, run_dir)
    fp = sha256_file(dataset / "dataset_manifest.csv"); fpf = run_dir / "dataset_manifest.sha256"
    if resume and last.exists() and fpf.exists() and fpf.read_text().strip() != fp:
        sys.exit("The dataset was rebuilt DIFFERENTLY from the one this run started with (manifest fingerprint changed). Resuming would mix splits. "
                 "Do not change sources between sessions; or start a new RUN_NAME.")
    if not (resume and last.exists()): fpf.write_text(fp)
    t0 = time.time()
    if resume and last.exists():
        print(f"[resume] continuing from {last}"); model = YOLO(str(last)); model.train(resume=True)
        start_ckpt = "resumed:last.pt"
    else:
        assert str(cfg["model"]).endswith(".pt"), "model must be a pretrained .pt checkpoint (a .yaml would mean training from scratch)"
        assert "/" not in str(cfg["model"]) and "\\" not in str(cfg["model"]), "start from the official COCO checkpoint by name (e.g. yolo11s.pt), never from an earlier run's weights"
        model = YOLO(cfg["model"])                       # downloads/loads genuine COCO-pretrained weights
        ck = Path(getattr(model, "ckpt_path", cfg["model"]))
        start_ckpt = f"{cfg['model']} sha256={sha256_file(ck) if ck.exists() else 'n/a'}"
        args = dict(data=str(data_yaml), epochs=cfg["epochs"], imgsz=cfg["imgsz"], batch=cfg["batch"], patience=cfg["patience"],
                    seed=cfg["seed"], deterministic=cfg["deterministic"], workers=cfg["workers"], save_period=cfg["save_period"],
                    cache=cfg["cache"], pretrained=True, plots=cfg["plots"], project=str(project.resolve()), name=name, exist_ok=True,
                    val=True, device=0 if env["cuda_available"] else "cpu")
        args.update(extra); model.train(**args)          # nc=4 from data.yaml -> head re-initialised, compatible layers transferred
    minutes = round((time.time() - t0) / 60, 1)
    best = run_dir / "weights" / "best.pt"
    assert best.exists() and last.exists() and (run_dir / "results.csv").exists(), "training outputs missing - run did NOT complete"
    (run_dir / f"STAGE_{stage.upper()}.txt").write_text(
        f"stage={stage}\n" + ("PRELIMINARY EXPERIMENT - dataset below the size gate. Do NOT report as final results.\n" if stage == "preliminary" else
                              "SMOKE TEST - plumbing only, metrics meaningless.\n" if stage == "smoke" else "FINAL training.\n"))
    info = {"stage": stage, "dataset_manifest_sha256": fp, **gate, "name": name, "pretrained_start": start_ckpt, "config": cfg, "overrides": extra, "environment": env, "minutes": minutes,
            "best_pt": str(best), "best_pt_mb": round(best.stat().st_size / 1e6, 1), "dataset": str(dataset), **best_epoch_metrics(run_dir / "results.csv")}
    save_json(info, run_dir / "training_run_info.json"); print(info); return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--stage", required=True, choices=["smoke", "preliminary", "final"]); ap.add_argument("--config", default="configs/train_config.yaml")
    ap.add_argument("--project", default="results/runs"); ap.add_argument("--name", default=None)
    ap.add_argument("--model", default=None); ap.add_argument("--imgsz", type=int, default=None); ap.add_argument("--epochs", type=int, default=None)
    ap.add_argument("--batch", type=int, default=None); ap.add_argument("--patience", type=int, default=None); ap.add_argument("--fraction", type=float, default=None, help="smoke tests only")
    ap.add_argument("--resume", action="store_true"); ap.add_argument("--compare", action="store_true"); ap.add_argument("--allow-cpu", action="store_true")
    a = ap.parse_args(); cfg = load_yaml(a.config)
    for k in ("model", "imgsz", "epochs", "batch", "patience"):
        if getattr(a, k) is not None: cfg[k] = getattr(a, k)
    extra = {"fraction": a.fraction} if a.fraction else {}
    project, dataset = Path(a.project), Path(a.data)
    if a.compare:
        res = []
        for m in cfg["compare_models"]:
            c = {**cfg, "model": m}; nm = f"{Path(m).stem}_{c['imgsz']}"
            try: res.append(run_one(c, dataset, project, nm, True, a.allow_cpu, extra, a.stage))
            except Exception as e: print(f"[compare] {m} failed: {e}"); res.append({"name": nm, "error": str(e)})
        ok = [r for r in res if "val_mAP50_95" in r]
        ok.sort(key=lambda r: (-round(r["val_mAP50_95"], 3), r["best_pt_mb"]))
        with open(project / a.stage / "model_comparison_VALIDATION.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["name", "val_mAP50_95", "val_mAP50", "val_precision", "val_recall", "best_pt_mb", "minutes", "best_epoch"]); w.writeheader()
            for r in ok: w.writerow({k: r[k] for k in w.fieldnames})
        print("selected on VALIDATION mAP50-95:", ok[0]["name"] if ok else None)
    else:
        run_one(cfg, dataset, project, a.name or f"{Path(cfg['model']).stem}_{cfg['imgsz']}", a.resume, a.allow_cpu, extra, a.stage)


if __name__ == "__main__":
    main()
