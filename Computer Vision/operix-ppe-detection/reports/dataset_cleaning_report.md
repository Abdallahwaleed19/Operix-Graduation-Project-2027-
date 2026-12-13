# OPERIX PPE — dataset cleaning report (2026-11-25)
Every number below is produced by `scripts/prepare_dataset.py` / `verify_dataset.py` / `audit_*.py` on the three verified sources. The full audit trail (every excluded image and every modified box, with reason) is `data/dataset_audit/cleaning_audit.csv`. Raw data is never modified.

## Funnel
| Step | Images |
|---|---:|
| Downloaded (Construction-PPE 1,000 + PPE2286 2,286 + Roboflow v30 717) | 4,003 |
| Excluded: no mapped class (not used as negatives; absence of a label ≠ absence of PPE) | −250 (v30: 240, Construction-PPE: 10) |
| Excluded: label conflict (worn + not-worn on the same region, IoU>0.5) | −0 |
| Excluded: exact duplicate (SHA-256) | −0 |
| Excluded: **true duplicate** (dihedral dHash ≤4 **and** thumbnail correlation ≥0.90; keeps highest resolution) | −92 (PPE2286 55, v30 37; 66 identical-orientation copies, **26 mirrored**; **11 pairs span two sources**) |
| **Final unique images** | **3,661** (Construction-PPE 990, PPE2286 2,231, v30 440) |
| Box modifications | 61 boxes clipped to the image border (overshoot < 1e-4, export rounding); 0 duplicate boxes removed |

Rotated copies (90/180/270°) are searched as well; none were found in these sources (only identity and mirror relations occurred).

## Same-scene grouping (leakage prevention)
Images of the same scene/camera/moment sequence are **kept** but forced into one group, and groups are split as a unit: 3,478 groups, 81 with more than one image (264 images; largest 24). Criterion: dihedral dHash ≤12 **and** thumbnail correlation ≥0.65 (calibrated on the data: the median correlation of raw dHash≤12 candidates was 0.42, most being unrelated plain-background images; real scene series are ≥0.8). Without the correlation check, dHash noise chained 1,149 unrelated images (31%) into a single group — found and fixed during this cleanup.
Final audit (`audit_global_uniqueness.py`, recomputed from the written files): exact duplicates 0; true-duplicate pairs 0; same-scene pairs 135 (13 across different sources); **pairs crossing splits 0; groups spanning splits 0**.

## Splits (group-level, seed 42)
| Split | Images | Hardhat_Worn | Hardhat_Not_Worn | Safety_Vest_Worn | Safety_Vest_Not_Worn |
|---|---:|---:|---:|---:|---:|
| train | 2,571 | 3,121 | 1,638 | 2,481 | 1,505 |
| valid | 733 | 893 | 469 | 710 | 430 |
| test | 357 | 458 | 240 | 363 | 220 |
Total annotations 12,528; images per class: 2,326 / 1,253 / 1,750 / 1,319. Imbalance max/min ≈ 2.1 (not severe).

## Label quality (heuristic audit — nothing deleted)
* Contradictory labels (IoU>0.5): **0** in all sources. Loosely overlapping contradictions (0.3–0.5): 0.
* Flagged boxes (review candidates): 378 tiny (<8 px short side: v30 206, Construction-PPE 172), 87 odd aspect (v30 56, Construction-PPE 28, PPE2286 3), 13 huge (all PPE2286). **v30 is the noisiest source** (≈11% tiny boxes). The review sheet shows mostly wide scenes with very distant workers, i.e. plausibly real small objects, but they are too small to confirm in a thumbnail; a human check is still pending. `data/dataset_audit/suspicious_annotations.jpg`.
* Boxes <32 px on both sides: 2,522 of 12,528 (20%) → small-object performance is a known risk; consider imgsz 960 in a later experiment.

## Known limitations
* 3,661 < 5,000: the size gate for `--stage final` is **not met**.
* Heavy overlap between sources (Roboflow sets re-use public images); 13 same-scene pairs cross sources; true duplicates were found across sources (11).
* Many posed/close-up portraits; stock-photo watermarks are visible in several images (see licensing note).
* "Not worn" is a head/torso **region** box in all three sources (verified visually), not an object box.
* Hash thresholds were calibrated on this data by visual inspection of sample pairs, not on a labelled duplicate benchmark.
