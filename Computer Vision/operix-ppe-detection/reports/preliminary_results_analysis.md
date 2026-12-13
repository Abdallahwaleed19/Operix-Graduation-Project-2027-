# OPERIX PPE — PRELIMINARY fine-tuning results (read from the user's Google Drive on 2026-11-27)
**Stage: preliminary. NOT final results.** Dataset below the size gate (3,661 < 5,000). Source files: `outputs_preliminary/` (metrics.json valid/test, training_run/results.csv, training_run_info.json).

## What actually ran (verified from `training_run_info.json` and the pasted log)
YOLO11s from the COCO-pretrained `yolo11s.pt` (sha256 recorded), Tesla T4, ultralytics 8.4.220, imgsz 640, seed 42, 85 epochs in 82.8 min, early stopping (patience 30) → best epoch 55. Dataset: 3,661 images, 12,528 annotations (4,472 / 2,347 / 3,554 / 2,155 per class). The split Colab produced differs slightly from the local build (valid 724 vs 733 images) because the environment changes the image hashes; counts per class are identical. The exact split is therefore re-imposed from the saved manifest in the diagnostics notebook (`derive_subset.py --split-from`).

## Validation (best.pt, 724 images, conf 0.001 / IoU 0.6, evaluate.py)
| | P | R | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| ALL | 0.599 | 0.655 | 0.625 | 0.431 |
| Hardhat_Worn | 0.562 | 0.680 | 0.642 | 0.456 |
| Hardhat_Not_Worn | 0.557 | 0.604 | 0.547 | 0.372 |
| Safety_Vest_Worn | 0.819 | 0.820 | 0.847 | 0.588 |
| Safety_Vest_Not_Worn | 0.458 | 0.517 | 0.463 | 0.310 |
**By source (validation):** Construction-PPE (81 imgs) mAP50 0.721 / mAP50-95 0.495 · PPE2286 (587) 0.633 / 0.439 · **Roboflow v30 (56) 0.341 / 0.171, recall 0.321.**
Speed (T4, per image): 6.7 ms inference + 1.1 preprocess + 2.1 postprocess.

## Preliminary test (370-ish images, flagged `--preliminary-test`, NOT final)
ALL P 0.704 / R 0.697 / mAP50 0.704 / mAP50-95 0.495; Hardhat_Worn 0.751/0.553; Hardhat_Not_Worn 0.630/0.405; Safety_Vest_Worn 0.855/0.631; Safety_Vest_Not_Worn 0.581/0.391 (mAP50 / mAP50-95). No per-source breakdown was computed for test.
**Test > validation is NOT evidence of good generalisation**: the checkpoint was selected on validation (which should make validation optimistic), so the gap most likely reflects the composition of the two small splits (e.g. fewer v30 images in test). Not established.

## Training curve (results.csv)
Train box/cls loss keep falling (cls 0.626 at epoch 55 → 0.474 at 85) while validation cls loss rises (min 1.030 at epoch 56 → 1.159 at 85) and validation mAP50-95 plateaus at ≈0.42–0.43 from epoch ~37. → overfitting after epoch ~40–55; more epochs will not help; the limit is data quality/quantity, not training length.

## Findings and what is NOT established
1. Vest_Worn is strong; both "Not_Worn" classes and Hardhat_Worn are weak. Recall of Safety_Vest_Not_Worn ≈ 0.52.
2. **v30 is by far the worst source (mAP50 0.34 vs 0.63–0.72).** Consistent with the label audit (≈11% tiny boxes, negatives on non-construction people), but this does NOT prove v30 labels are the cause: its validation images could simply be harder (distant/small objects), and n=56 is small. The ablation in `PPE_Diagnostics_Ablation_Colab.ipynb` (train without v30, compare on identical validation images, including v30-only) is designed to separate the two explanations.
3. The confusion matrix PNG could only be read as garbled OCR text from Drive; the confusion counts are produced as clean text by `scripts/error_analysis.py` (diagnostics notebook).
4. Comparison with the old 717-image project is not like-for-like (old: 82-image test set, different dataset); mAP50-95 is higher (0.431/0.495 vs 0.360–0.387) but Hardhat_Worn mAP50 is lower (0.64 vs 0.81).
