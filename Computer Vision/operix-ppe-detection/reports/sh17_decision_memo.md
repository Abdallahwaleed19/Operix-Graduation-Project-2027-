# SH17 — what it can and cannot give us, and what I need you to decide

## Verified facts (cloned the official repo; images/labels not downloaded)
8,099 images, 75,994 instances, 17 classes: person, ear, ear-mufs, face, face-guard, face-mask, foot, tool, glasses, gloves, helmet, hands, head, medical-suit, shoes, safety-suit, safety-vest. Images are Pexels photos (URL list in the repo), labels are distributed via Kaggle. License **CC BY-NC-SA 4.0** — non-commercial and share-alike: fine for a university project, but it would restrict OPERIX commercial use of any model/dataset derived from it and may require releasing derived data under the same licence. Check with your supervisor.

## The problem
SH17 has **no `Hardhat_Not_Worn` or `Safety_Vest_Not_Worn` classes**. Only the *worn* classes map directly (`helmet→0`, `safety-vest→2`). Using SH17 as-is would teach the model that bare heads and torsos are background → many false negatives on exactly the classes we most need. Under our rules it is therefore **not usable as-is**.

## Options (none applied; I will not derive labels without your approval)
**A. Do not use SH17** (default). Final dataset = other native 4-class sources; we may stay under 5,000 images and document why.
**B. Derive `Hardhat_Not_Worn` only**, from `head` boxes that overlap no `helmet` box. Same head-region convention as our other sources (verified). Risks: heads whose helmet was simply not annotated; tiny/occluded heads. Required validation before use: derive on all images, then you (or I, if images are provided) review a stratified random sample of ≥300 derived boxes; accept only if ≥95% are true bare heads; otherwise reject. **Vest** would still be unresolved: no torso box exists, and synthesising one from `person` geometry is a fabricated label → I recommend against it, which means SH17 images could only enter via a vest-ignoring mechanism that YOLO training does not support. Practical consequence: B alone does not make SH17 usable.
**C. Derive both from `person` boxes** (torso region estimated geometrically). Not recommended: invented box geometry, no ground truth, high noise.

My recommendation: **A**, and spend effort finding more native 4-class sources instead. If you want B/C, say so explicitly and provide SH17 (or a Kaggle token for Colab); I will then implement the derivation as a separate, fully logged script with the validation protocol above.
