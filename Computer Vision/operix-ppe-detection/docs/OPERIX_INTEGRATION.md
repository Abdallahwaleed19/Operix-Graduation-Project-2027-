# OPERIX integration — PPE module

Reference: *OPERIX Sequence Diagram* (steps 3–7), *Use Case* ("Detect PPE Violations" ⟵ include ⟵ "Monitor Worker Safety"), *State* (Processing Data / Processing Error / Record Data Gap).

```
Video Ingestion --3 sendFrames--> Computer Vision Service
  4 detectPersons(frame)  -> Person Detection service (separate; NOT part of the PPE model)  -> worker boxes
  5 detectPPE(workerRegions) -> operix/ppe_adapter.py (this module)  -> helmet / vest status per worker
  6 assignTrackIds        -> ByteTrack (after PPE; so track_id is null in the PPE result)
  7 evaluateRules(tracks, PPE) -> Rule Evaluation Engine
```
**No architectural change.** The PPE model is a 4-class detector; the adapter ties its boxes to the worker boxes supplied by Person Detection.

## Call
```python
from operix.ppe_adapter import PPEAdapter, YoloDetector
adapter = PPEAdapter(YoloDetector("models/best.pt", conf=0.25, iou=0.5), run_on="frame")   # or "worker_crops"
result  = adapter.process(frame_bgr, workers=[{"bbox":[x1,y1,x2,y2], "confidence":0.93, "track_id": None}],
                          camera_id="cam-03", frame_id=1042, timestamp="2026-11-24T10:00:00Z")
```
Output schema: `operix/contract/ppe_result.schema.json` (contract `operix.ppe.v1`). Tested with 11 unit tests (`python tests/test_adapter.py`).

## Semantics the Rule Engine must respect
| Field | Meaning |
|---|---|
| `helmet.status` / `vest.status` | `worn` / `not_worn` (explicit detection) / `unknown` (nothing detected for this worker) |
| `unknown` | **Not** a violation: absence of a detection is not evidence of absence of PPE (occlusion, distance, blur). Recommended: raise a violation only after N consecutive frames per `track_id` (rule engine / tracker side). |
| `violations` | `HELMET_NOT_WORN`, `VEST_NOT_WORN` — only from explicit `*_Not_Worn` detections |
| `ppe_compliant` | `false` any explicit not_worn; `true` both worn; `null` insufficient evidence |
| `status:"error"` | bad frame or detector failure; all workers `unknown`; CV service should record a data gap (state diagram: Processing Error / Record Data Gap). The adapter never raises. |
| `warnings` | `CONFLICT_HELMET/VEST` when worn and not_worn were both detected for one worker (higher confidence kept) |
| `unassigned_detections` | PPE boxes not inside any worker box (e.g. person missed by Person Detection) |

## Association rules (all thresholds configurable)
A PPE box is a candidate for a worker if ≥50% of its area lies in the worker box **and** its centre is plausible (head classes in the top 50% of the worker box; vest classes between 10% and 90% of its height). Each PPE box goes to exactly one worker — the one containing most of it; ties go to the smaller worker box (the more specific person when workers overlap). Sanity check on the dataset's own ground-truth Person/PPE boxes: 98.7% of PPE boxes were associated (1.3% unassigned). This is a plausibility check, **not** a model metric.

## Open decisions for the OPERIX team
1. `run_on="frame"` (default, one inference per frame) vs `"worker_crops"` (matches the diagram's `detectPPE(workerRegions)` literally, better for small/distant workers, costs one inference per worker). Choose after measuring on real footage.
2. Temporal smoothing of `unknown`/flicker belongs after tracking (step 6/7).
