# OPERIX PPE Detection — HANDOVER (model fine-tuned on Colab T4)

**STATUS: PRELIMINARY model.** Fine-tuned on 3,661 images (below the project's 5,000-image gate for a *final* model). All numbers below are real measurements, but they are NOT final results.

## 1. Folder map (everything is in this folder)
| Folder | Contents |
|---|---|
| `01_model_weights/` | **best.pt** (the model to use) and last.pt (19,166,554 bytes each) |
| `02_training_run_curves_and_matrices/` | results.csv (per-epoch metrics), results.png (training curves), confusion_matrix(.png/_normalized.png), BoxPR/F1/P/R curves, labels.jpg, val_batch*_pred/labels.jpg (prediction examples), train_batch*.jpg, args.yaml, training_run_info.json, STAGE_PRELIMINARY.txt |
| `03_validation_evaluation/` | metrics (json/csv, overall + per class + per source), confusion matrices, PR curve on the 724-image validation split |
| `04_preliminary_test_evaluation_NOT_FINAL/` | metrics + confusion matrices + PR curve on the test split (run once, labelled preliminary) |
| `05_dataset_and_audit/` | dataset_manifest.csv (every image: source, split, hash, group), cleaning_audit.csv (every removed/modified item and why), prep_summary.json, verification.json, label_audit.json, global_uniqueness.json |
| `06_code_and_notebooks/` | project source ZIP (scripts, configs, tests, reports, adapter) + Colab notebooks |

## 2. Model identity
- Architecture: **YOLO11s**, 9,414,348 parameters, 21.4 GFLOPs. **Fine-tuned from the COCO-pretrained `yolo11s.pt`** (sha256 `85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5`) - NOT trained from scratch.
- Classes (exactly 4, fixed IDs): `0 Hardhat_Worn`, `1 Hardhat_Not_Worn`, `2 Safety_Vest_Worn`, `3 Safety_Vest_Not_Worn`. "Not worn" boxes are head/torso REGION boxes.
- Training: imgsz 640, max 100 epochs, patience 30, AutoBatch, seed 42, deterministic. 85 epochs run (early stop), **best epoch 55**, 82.8 minutes on Tesla T4.
- Software: Python 3.13.16, torch 2.14.1+cu130, ultralytics 8.4.220.
- Data: 3,661 unique images, 12,528 annotations (Hardhat_Worn 4,472 / Hardhat_Not_Worn 2,347 / Safety_Vest_Worn 3,554 / Safety_Vest_Not_Worn 2,155). Sources: Ultralytics Construction-PPE (990), Roboflow PPE2286 (2,231), Roboflow Construction Site Safety v30 (440). Manifest fingerprint of the training run: `a4852bcf67afeeebf57c0b2acadf8abd4de2081a5ae453f24384d48142b2b828`.

## 3. Results (PRELIMINARY)
Validation (724 images, best.pt, conf 0.001, IoU 0.6):
| Class | P | R | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| ALL | 0.599 | 0.655 | 0.625 | 0.431 |
| Hardhat_Worn | 0.562 | 0.680 | 0.642 | 0.456 |
| Hardhat_Not_Worn | 0.557 | 0.604 | 0.547 | 0.372 |
| Safety_Vest_Worn | 0.819 | 0.820 | 0.847 | 0.588 |
| Safety_Vest_Not_Worn | 0.458 | 0.517 | 0.463 | 0.310 |

Per source (validation) mAP50 / mAP50-95: Construction-PPE (81 imgs) 0.721/0.495; PPE2286 (587) 0.633/0.439; **Roboflow v30 (56) 0.341/0.171 (weakest)**.
Preliminary test (run once, NOT final): ALL mAP50 0.704, mAP50-95 0.495 (P 0.704, R 0.697). Higher than validation is NOT evidence of better generalisation (small splits differ in composition; the checkpoint was chosen on validation).
Speed on T4: 0.3 ms preprocess + 6.6 ms inference + 3.0 ms postprocess per image.
**No claim of 90% accuracy is made or supported.** Overfitting after epoch ~40-55 (see results.png/results.csv): more epochs will not help.

## 4. How to use best.pt
```python
from ultralytics import YOLO
m = YOLO("best.pt")                                  # names: {0:'Hardhat_Worn',1:'Hardhat_Not_Worn',2:'Safety_Vest_Worn',3:'Safety_Vest_Not_Worn'}
r = m.predict("image.jpg", conf=0.25, iou=0.5, imgsz=640, save=True)   # annotated image in runs/detect/
for b in r[0].boxes: print(m.names[int(b.cls)], float(b.conf), b.xyxy.tolist())
```
Scripts in the project ZIP: `scripts/infer_image.py`, `scripts/infer_video.py` (`--weights best.pt --source ... --conf 0.25`).
**OPERIX integration:** `operix/ppe_adapter.py` associates PPE boxes with worker boxes from the separate Person Detection service and returns JSON (schema `operix/contract/ppe_result.schema.json`, contract `operix.ppe.v1`). "unknown" = nothing detected for that worker; it is NOT a violation. See `docs/OPERIX_INTEGRATION.md` in the ZIP.

## 5. Known limitations (read before continuing)
1. Not-Worn classes are weak (mAP50 0.46-0.55; Safety_Vest_Not_Worn recall ~0.52).
2. **Other head coverings (cap, beanie, hood) are almost absent from the training data (~5% of a 60-box sample)** and at least one Hardhat_Not_Worn label shows a visible hard hat. The model is NOT reliable at separating a hard hat from other headgear. Fix = targeted data (workers with caps/hoods/non-industrial helmets, head box labelled Hardhat_Not_Worn), not hyper-parameters.
3. ~20% of boxes are < 32 px (distant workers); 378 boxes < 8 px (mostly v30) have not been human-reviewed.
4. Image licences: the three sources state CC BY 4.0, but stock-photo watermarks are visible in some images; two sources were obtained via GitHub mirrors without their own licence file. Fine for the graduation project; get a legal check before publishing the data or commercial use. SH17 was deliberately excluded (no not-worn classes, CC BY-NC-SA).
5. The model was never evaluated on real CCTV footage.

## 6. How to continue (all notebooks are Colab, T4 GPU, "Run all")
0. The notebook that produced THIS model is `notebooks/PPE_Fine_Tuning_Colab.ipynb` **inside the project ZIP** (06_code_and_notebooks/). Re-running it reproduces the training (it resumes/skips if the run already exists on Drive).
1. `PPE_Improve_Auto_Colab.ipynb` (06_code_and_notebooks/): trains (a) without v30 and (b) at 960 px, optionally (c) both; picks the best by a fixed rule on validation (needs +0.005 mAP50-95, else the baseline stays). Never touches the test split. It re-imposes the exact original split from `dataset_manifest.csv`.
2. `PPE_Diagnostics_Ablation_Colab.ipynb`: error analysis as clean text + the v30 ablation.
3. For a FINAL model: reach >= 5,000 validated images (Roboflow/HF discovery cell is built in), add head-covering hard negatives, review labels, then `--stage final` (refused automatically below 5,000) and evaluate the test split ONCE.
Order of the pipeline scripts: `download_dataset.py` -> `prepare_dataset.py` -> `verify_dataset.py` -> `train.py --stage preliminary|final` -> `evaluate.py`. Re-running training reuses `runs/preliminary/yolo11s_640` on Drive and says "already completed".
NOTE: rebuilding the dataset in another environment can shift the split slightly (hash differences); always pin it with `scripts/derive_subset.py --split-from dataset_manifest.csv`.

## 7. Where the original run lives on Drive
`PPE_Project/runs/preliminary/yolo11s_640/` (weights incl. epoch checkpoints, results.csv, run info) and `PPE_Project/outputs_preliminary/` (everything copied after training). This handover folder is a curated copy.
