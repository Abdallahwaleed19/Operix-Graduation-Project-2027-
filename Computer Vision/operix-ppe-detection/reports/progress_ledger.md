# OPERIX PPE — progress ledger (updated 2026-11-25)

| # | Stage | Status | Evidence / blocker |
|---|---|---|---|
| 1 | Project inspection | COMPLETED AND VERIFIED | old project + diagrams inspected; old 717 set re-obtained (counts identical) |
| 2 | Dataset source research | IN PROGRESS | GitHub fully probed; Roboflow/HF candidates found by web search (UNVERIFIED); live inspection needs Colab + API key (`discover_datasets.py`, tested offline only) |
| 3 | Dataset acquisition | IN PROGRESS | 3 sources downloaded+inspected; **3,661 globally unique, leak-free images**; target 5,000 not met |
| 4 | License verification | PARTIAL | CC BY 4.0 evidence read for all 3, but via GitHub mirrors for two of them; **third-party image copyright is unverified (watermarks seen)** — see source_registry.md |
| 5 | Dataset mapping | COMPLETED AND VERIFIED | by NAME (PPE2286 ids are reversed vs ours); semantic audits for all 3 |
| 6 | Dataset preparation / cleaning | COMPLETED AND VERIFIED for the current 3 sources | `dataset_cleaning_report.md`, `cleaning_audit.csv`, unit test passes |
| 7 | Duplicate + leakage control | COMPLETED AND VERIFIED | 92 true duplicates removed (26 mirrored); 0 pairs/groups crossing splits; thresholds calibrated visually |
| 8 | Annotation validation | COMPLETED AND VERIFIED | 0 structural errors; 0 contradictory labels; 61 boxes clipped (logged) |
| 9 | Visual review | IN PROGRESS | galleries/semantic crops viewed; the 378 tiny-box candidates (mostly v30) are NOT human-reviewed yet |
| 10 | Dataset acceptance | PASSED for preliminary use; **BLOCKED for final** (3,661 < 5,000) | |
| 11 | Pretrained checkpoint verification | IN PROGRESS | rehearsal: "Overriding nc=80 with nc=4; Transferred 493/499 items" (yolo11n on CPU). yolo11s downloads in Colab |
| 12 | Fine-tuning | **COMPLETED (PRELIMINARY stage only)** on Colab T4: YOLO11s from pretrained yolo11s.pt, 85 epochs, best epoch 55 — verified from training_run_info.json, results.csv and metrics.json on the user's Drive (`preliminary_results_analysis.md`) | not a final result; dataset < 5,000 |
| 13 | Validation | COMPLETED for preliminary (mAP50 0.625 / mAP50-95 0.431; v30 source 0.341) | |
| 14 | Best checkpoint selection | COMPLETED for preliminary (epoch 55, on validation) | |
| 15 | Final test evaluation | NOT STARTED. A *preliminary* test run exists (mAP50 0.704) — not final | final test only after the final dataset |
| 16 | Optimisation / ablation | PREPARED: diagnostics + v30 ablation notebook rehearsed on CPU; not yet run on GPU | |
| 17 | Inference + OPERIX adapter | scripts and adapter tested (11 tests) with throw-away models; no real results | |
| 18 | Documentation | IN PROGRESS | final technical report needs real results |
| 19 | Packaging | source ZIP rebuilt (see delivery) | |
| 20 | Final delivery | NOT STARTED | |
