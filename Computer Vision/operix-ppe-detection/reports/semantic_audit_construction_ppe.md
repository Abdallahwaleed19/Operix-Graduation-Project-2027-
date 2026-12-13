# Semantic audit — Ultralytics Construction-PPE (2026-11-24)

**Question:** what does each box represent, especially `no_helmet` and `no_vest`, and can they be mapped to our 4 classes without conversion?

## Evidence
1. **Publisher definition** (docs.ultralytics.com/datasets/detect/construction-ppe, README.md in the archive): `helmet` = protective helmet/hard hat; `no_helmet` = *visible head without a helmet*; `vest` = high-visibility vest, jacket **or shirt**; `no_vest` = *visible torso without high-visibility safety clothing*. "An occluded or out-of-frame body part does not by itself establish missing equipment."
2. **Geometry vs the dataset's own Person boxes** (train+val, boxes ≥50% inside a Person box): 

| class | n | box height / Person height (median) | box centre, fraction down the Person box (median) |
|---|---:|---:|---:|
| helmet | 1576 | 0.13 | 0.08 |
| no_helmet | 813 | 0.17 | 0.10 |
| vest | 1816 | 0.40 | 0.35 |
| no_vest | 567 | 0.40 | 0.36 |

   `helmet` and `no_helmet` have the same head-region geometry; `vest` and `no_vest` have the same torso geometry.
3. **Visual check:** 8 random crops per class with the box outlined — `reports/semantic_crops_construction_ppe.jpg` (rows: helmet, no_helmet, vest, no_vest). `no_helmet` boxes are bare/uncovered heads (some small or blurred; one resembles a dark cap), `no_vest` boxes are torsos in ordinary clothing, `vest` boxes are torsos in hi-vis.

## Verdict: PARTIALLY ACCEPT (4 of 12 classes), direct mapping, no conversion needed
`helmet→Hardhat_Worn(0)`, `no_helmet→Hardhat_Not_Worn(1)`, `vest→Safety_Vest_Worn(2)`, `no_vest→Safety_Vest_Not_Worn(3)`.
Dropped (not relabelled): gloves, boots, goggles, Person, no_goggle, no_gloves, no_boots, forklift. Person is **not** a model class.

## Known limitations (must appear in the final report)
* **Not-worn = a *region* box, not an object.** A "Hardhat_Not_Worn" box is a head; a "Safety_Vest_Not_Worn" box is a torso. Same convention as the worn classes (head / torso region), so the classes are mutually consistent, but it differs from an object-only convention. Any new source must use the same convention or be rejected.
* `Hardhat_Not_Worn` = head without a *helmet*; a cap/beanie counts as not-worn. `Safety_Vest_Worn` includes hi-vis jackets/shirts.
* **Label provenance:** expert human annotation **plus AI auto-annotation** (per Ultralytics) — expect some label noise; not all labels are human-verified.
* **Image provenance:** "human-collected **and generated** images". Per-image origin is not recorded (`manifest.jsonl` has file/split/sha256/annotation count only). Filenames form two families (293 `source-*`, 707 `ultralytics-ppe-nov2026-*`); which family is generated is **unknown** and is stored in `dataset_manifest.csv:origin_family` as a hint only. Generated images are a domain-gap risk for real CCTV footage; Ultralytics itself recommends evaluating on independent real-camera images.
* Mostly medium/close views; few CCTV-like wide shots (diversity goal of the master prompt not met by this source alone).
* 10 of 1000 images have no mapped annotation (excluded, *not* used as negatives); 4 boxes had rounding overshoot ≤5e-6 → 9 boxes clipped to the image border (counted in `prep_summary.json`); 2 near-duplicates removed.
