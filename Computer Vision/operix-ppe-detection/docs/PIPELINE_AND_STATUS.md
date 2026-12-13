# PPE Detection — OPERIX module (v3 rebuild)

Four classes only: `0 Hardhat_Worn · 1 Hardhat_Not_Worn · 2 Safety_Vest_Worn · 3 Safety_Vest_Not_Worn`.
Method: **fine-tuning COCO-pretrained Ultralytics YOLO11** (not training from scratch).

## STATUS — read first (2026-11-25)
* Dataset: **3,661 unique, validated, leak-free images** from 3 sources (cleaned: 92 true duplicates incl. mirrored copies removed; same-scene images grouped so they cannot straddle train/valid/test). The 5,000-image minimum is **not met** → `--stage final` is refused by the scripts; `--stage preliminary` is available.
* Ready: acquisition, cleaning, audits, stage-gated training/evaluation, inference, OPERIX adapter + JSON contract, Colab notebook. The notebook was **executed end to end in a rehearsal** (real IPython kernel, simulated Colab/Drive, CPU, subset) — see `reports/notebook_rehearsal_report.md`.
* **A preliminary fine-tuning HAS been run on a Colab T4** (YOLO11s, 85 epochs; validation mAP50 0.625, mAP50-95 0.431 — see `reports/preliminary_results_analysis.md`). It is a preliminary result on a dataset below the size gate, NOT a final result. The weights live on the user's Drive, not in this package. Next: `notebooks/PPE_Diagnostics_Ablation_Colab.ipynb` (error analysis + v30 ablation).
* Stages: `smoke` · `preliminary` (experiment, never final) · `final` (needs the size gate; the only stage whose test split is "final").
* Details: `reports/progress_ledger.md`, `reports/dataset_cleaning_report.md`, `reports/source_registry.md`.

## Roboflow API key (only needed for optional dataset discovery)
Never put the key in code. In Colab: sidebar 🔑 → add secret `ROBOFLOW_API_KEY` → enable Notebook access (or type it into the hidden prompt). Scripts read it only from the environment, redact it from errors, and `scripts/scan_for_secrets.py` checks outputs before saving/packaging.

## Quick start (Colab, GPU)
Upload `PPE_Detection_Project_source.zip` to `MyDrive/PPE_Project/`, open `notebooks/PPE_Fine_Tuning_Colab.ipynb`, run top to bottom. The notebook stops by design if the dataset is below the size gate.

## Local pipeline
```
pip install -r requirements.txt
python scripts/download_dataset.py --construction-ppe --github-sources   # or --unzip my.zip --name my_source
python scripts/semantic_probe.py --source data/raw/my_source --out data/dataset_audit/probe_my_source   # READ crops, then edit configs/sources.yaml
python scripts/prepare_dataset.py --raw data/raw --out data/processed/PPE_Dataset      # clean + dedup + group + split (audit trail in data/dataset_audit/)
python scripts/verify_dataset.py --dataset data/processed/PPE_Dataset
python scripts/generate_visual_gallery.py --dataset data/processed/PPE_Dataset
python scripts/train.py --data data/processed/PPE_Dataset --stage preliminary --project results/runs --name yolo11s_640   # needs CUDA; --stage final only after the size gate
python scripts/evaluate.py --weights <best.pt> --data ... --split valid --out results/metrics/valid
python scripts/evaluate.py --weights <best.pt> --data ... --split test  --out results/final/test --confirm-final   # final-stage models only, once
python scripts/infer_image.py --weights <best.pt> --source img_or_dir ; python scripts/infer_video.py --weights <best.pt> --source clip.mp4
python tests/test_adapter.py
```
OPERIX integration: `docs/OPERIX_INTEGRATION.md`. Licenses: `LICENSE_AND_ATTRIBUTION.md`.
Design rules: a source is used only if `status: accepted` in `configs/sources.yaml`; images with no mapped labels are **never** used as negatives; the test split can be evaluated once (lock file).
