# Dataset verification & acceptance report (auto-generated)

- Structural validation: **PASSED**  | Leakage audit: **PASSED**
- Size gate: **BELOW_MINIMUM** (3661 images; minimum 5000, target 10000; previous dataset 717, factor x5.11)
- Splits: {'train': 2571, 'valid': 733, 'test': 357}
- Annotations/class: {'Hardhat_Worn': 4472, 'Hardhat_Not_Worn': 2347, 'Safety_Vest_Worn': 3554, 'Safety_Vest_Not_Worn': 2155}
- Images/class: {'Hardhat_Worn': 2326, 'Hardhat_Not_Worn': 1253, 'Safety_Vest_Worn': 1750, 'Safety_Vest_Not_Worn': 1319}
- Sources: {'construction_ppe': 990, 'ppe2286_roboflow': 2231, 'roboflow_construction_site_safety_v30': 440}
- Global uniqueness (all sources, flip/rotate-aware): GLOBALLY UNIQUE and LEAK-FREE (dihedral dHash) | true-dup pairs: 0 | same-scene pairs: 135 (cross-source 13) | pairs crossing splits: 0
- Empty-label images: {}
- Boxes <32px both sides, per class: {'Hardhat_Worn': 1118, 'Hardhat_Not_Worn': 745, 'Safety_Vest_Worn': 406, 'Safety_Vest_Not_Worn': 253}
- Errors: none

Per-split annotations:
  - train: {'Hardhat_Worn': 3121, 'Hardhat_Not_Worn': 1638, 'Safety_Vest_Worn': 2481, 'Safety_Vest_Not_Worn': 1505}
  - valid: {'Hardhat_Worn': 893, 'Hardhat_Not_Worn': 469, 'Safety_Vest_Worn': 710, 'Safety_Vest_Not_Worn': 430}
  - test: {'Hardhat_Worn': 458, 'Hardhat_Not_Worn': 240, 'Safety_Vest_Worn': 363, 'Safety_Vest_Not_Worn': 220}