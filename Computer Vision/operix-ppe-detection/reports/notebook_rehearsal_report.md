# Notebook rehearsal report (2026-11-25)
`tests/rehearse_notebook.py` executes every code cell of `notebooks/PPE_Fine_Tuning_Colab.ipynb` in a real IPython kernel against a simulated Colab layout (`/content`, a fake Drive folder `MyDrive/PPE_Project`, a fake `google.colab` module, a patched `torch.cuda`). Documented substitutions only: no pip install; local symlinks instead of the 650 MB download; 60 images per source; training `--allow-cpu --epochs 1 --imgsz 320 --batch 4 --fraction 0.05 --model yolo11n.pt`; `--imgsz 320` for evaluate/infer.

## Result of the final run
All 24 cells executed (`--stage preliminary --rerun-train`): Drive layout and unpack, dataset build + all audits (156-image subset: structurally valid, leak-free), pretrained fine-tuning (log: *Overriding model.yaml nc=80 with nc=4*, *Transferred 493/499 items from pretrained weights*), training curves, validation (overall/per-class/per-source), preliminary test labelled NOT FINAL, confusion matrices (normal + normalised) and PR/F1/P/R curves for valid **and** test, prediction images, OPERIX adapter JSON, secret scan CLEAN, outputs saved to the Drive folder (`best.pt`, `last.pt`, training_run, results, dataset_audit, manifest). Re-running the training cell prints *[already completed]* instead of crashing. `STAGE='final'` is stopped by the size gate (expected failure, tested).

## Defects the rehearsal found and that are now fixed
1. GPU-check cell crashed with a cryptic `FileNotFoundError` if no GPU runtime was selected → now prints the instruction.
2. **Evaluation plots (confusion matrix, curves) were written to `runs/detect/...` instead of the results folder and silently skipped** → absolute paths + the notebook now *asserts* the plots exist.
3. Re-running a finished training cell would have crashed → completed runs are detected and skipped.
(Earlier in the session: dHash asymmetry under 90/270° rotation, hash drift after resizing, and giant-group chaining from dHash noise were found by the audits and fixed — see `dataset_cleaning_report.md`.)

## NOT verified by the rehearsal (honest list)
GPU behaviour (AMP check, AutoBatch `batch=-1`, speed, memory, the 1–2 h estimate); the real 650 MB / git downloads from inside Colab (each download path was tested separately here, Construction-PPE via a `file://` stand-in); the Colab Secrets and Roboflow/Hugging Face live calls (`discover_datasets.py` tested offline with real class lists only); Drive I/O speed; Colab session limits. Metrics from the rehearsal are meaningless (4 training images).
