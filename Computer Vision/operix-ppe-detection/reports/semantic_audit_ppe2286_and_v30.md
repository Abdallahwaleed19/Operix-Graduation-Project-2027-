# Semantic audit — PPE2286 and Roboflow Construction Site Safety v30 (2026-11-24)
Method: `scripts/semantic_probe.py` → crops with the box outlined (`reports/probe_ppe2286/`, `reports/probe_roboflow_v30/`), 10 random crops per class, read by eye.

**PPE2286** (no Person class → no geometric check). Raw ids: Helmet 0, NoHelmet 1, NoVest 2, Vest 3 (mapped by NAME, not by id).
Helmet/NoHelmet = head-region boxes (NoHelmet includes bare heads from behind/profile); Vest/NoVest = torso boxes. Same convention as Construction-PPE → direct mapping. Stats (train+valid): Helmet 2,421 / NoHelmet 1,174 / NoVest 1,058 / Vest 1,385 boxes, 2,286 images, 0 empty labels, 0 malformed rows. Limitation: many posed/close-up portraits; few wide site views.

**v30** (has Person). Geometry: Hardhat 0.13 / NO-Hardhat 0.15 of Person height, both centred ≈0.08 down (head); Safety Vest 0.39 / NO-Safety Vest 0.42 (torso; NO-Safety Vest centre 0.48 vs 0.37 → slightly lower/larger boxes). Visual: same head/torso convention. Limitations: negatives include many non-construction people (selfies, masked faces, casual clothing) and a few boxes only a few pixels wide; 250 of 717 images contain none of our 4 classes (excluded, not used as negatives).

Verdict: PPE2286 ACCEPT; v30 PARTIALLY ACCEPT (supplementary). Residual risk common to all three sources: "not worn" is a *region* box (head/torso) — consistent across sources, but not an object-level convention; label noise is not quantified.
