# Dataset source registry (updated 2026-11-24, second pass)
"Verified" = actually downloaded here, counted, and semantically inspected.

| Source | Verified? | Images | Annotations used | License | Decision |
|---|---|---:|---|---|---|
| Ultralytics Construction-PPE | **yes** | 1,000 (988 kept) | helmet/no_helmet/vest/no_vest (8 other classes dropped) | CC BY 4.0 (LICENSE.txt in archive + docs) | PARTIALLY ACCEPT |
| Roboflow **PPE2286** (ying2001/20250731-ppe2286; obtained via GitHub mirror Fanindhra3648/PPE-Safety-Detection) | **yes** | 2,286 (2,261 kept) | Helmet/NoHelmet/Vest/NoVest — native 4-class | CC BY 4.0 (per README.dataset.txt; mirror repo has no license file — re-check at the Roboflow page) | ACCEPT |
| Roboflow **Construction Site Safety v30** (= the previous 717-image set; obtained via GitHub mirror JoyKarmoker/…; counts identical to your historical stats 521/114/82, 574/402/424/582) | **yes** | 717 (433 kept; 250 had no mapped class) | Hardhat/NO-Hardhat/Safety Vest/NO-Safety Vest (+20 other classes dropped) | CC BY 4.0 | PARTIALLY ACCEPT (supplementary; negatives include many non-construction people) |
| SH17 (ahmadmughees/SH17dataset) | repo inspected; **images/labels NOT downloaded** (Pexels + Kaggle unreachable from the sandbox) | 8,099 (per README) | no "not worn" classes (person, head, helmet, safety-vest, … 17 total) | **CC BY-NC-SA 4.0** (README) + Pexels license for the photos | ON HOLD — needs your decision, see `sh17_decision_memo.md` |
| Construction Hazard Detection (yihong1120) | repo inspected: code + 36 test images only, no dataset | — | — | AGPL-3.0 (code) | REJECT as a data source |
| njvisionpower SHWD / adxcmd mirror / other "helmet" sets | probed only | — | helmet-only classes (no vest) | not verified | NOT USABLE under the 4-class policy (no vest classes) |
| tandonrishav18/YOLO-ResNet-PPE_Monitoring- | probed | 1,494 | a copy of Construction-PPE | — | DUPLICATE of an existing source |
| Roboflow Universe / Hugging Face / Kaggle datasets | **not reachable from the sandbox** | — | — | — | Must be probed from Colab (open internet) |

**Merged and cleaned result** (see `dataset_cleaning_report.md`): **3,661 unique images** (verified globally unique and leak-free across all three sources), size gate BELOW_MINIMUM (5,000).

## Licensing & mapping review of the three used sources (2026-11-25)
| Source | Raw ids → our class (mapped by NAME) | License evidence | Concerns |
|---|---|---|---|
| Construction-PPE | helmet 0→0, no_helmet 6→1, vest 2→2, no_vest 11→3 (8 other classes dropped) | CC BY 4.0 (LICENSE.txt in archive, README, Ultralytics docs) | images partly generated; AI+human annotation |
| PPE2286 | Helmet 0→0, NoHelmet 1→1, **Vest 3→2, NoVest 2→3** (ids are in the opposite order to ours: id-based mapping would swap the vest classes) | CC BY 4.0 per README.dataset.txt in a GitHub **mirror**; mirror has no license file; original page not reachable from the sandbox | many images appear to be web/stock photos (watermarks seen) |
| Roboflow v30 | Hardhat 2→0, NO-Hardhat 5→1, Safety Vest 11→2, NO-Safety Vest 7→3 (Person 8 and 20 others dropped) — identical to the historical mapping | CC BY 4.0 in README.dataset.txt and data.yaml of the export (via GitHub mirror) | negatives include non-construction people; ≈11% tiny boxes |

**Important licensing caution (not legal advice).** "CC BY 4.0" on a Roboflow Universe page licenses the *annotations/compilation* chosen by the uploader; it does not by itself grant rights to the underlying third-party photos. Several images in PPE2286 and v30 carry visible stock-photo or commercial watermarks. For an academic graduation project, training and reporting results is the usual use; **redistributing the images** (e.g. publishing the dataset) or **commercial OPERIX deployment** needs a proper legal check. The repository therefore ships the manifest + a deterministic rebuild pipeline rather than hosting the images publicly.

## Candidates found by web search 2026-11-25 (UNVERIFIED — metadata inspection pending via `scripts/discover_datasets.py`)
| Candidate | What the search snippet claims | Status |
|---|---|---|
| Roboflow `ying2001/ppe2-5` | classes Helmet, Vest, NoHelmet, NoVest; same author as PPE2286 | likely heavy overlap; to inspect |
| Roboflow `vincentspace/ppe-detection-1-cniwr` (also HF `VincentGOURBIN/ppe-detection`) | helmet, no-helmet, no-vest, person, vest; CC BY 4.0 (v2) | to inspect |
| Roboflow `hassnae/merge_ppe` | 7,444 images, 13 classes incl. No-Helmet/No-Vest/Undefined; merge of Universe sets | overlap + mixed-semantics risk; to inspect |
| HF `jhboyo/ppe-dataset`, `Mr-Kamal/PPE_Detection`, model `melihuzunoglu/ppe-detection`, Roboflow `ppedetection-d3zni/ppe-yolo-project` | no not-worn classes / derived no-vest / colour and "wrong_*" classes | REJECTED on sight |
SH17: excluded (decision Option A, approved 2026-11-25).
