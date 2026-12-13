"""OPERIX PPE adapter.

Sits between the separate Person Detection service (sequence step 4 `detectPersons`) and the Rule Evaluation Engine
(step 7). It implements step 5 `detectPPE(workerRegions)` -> "helmet / vest status".

* The PPE model has exactly 4 classes (Hardhat_Worn, Hardhat_Not_Worn, Safety_Vest_Worn, Safety_Vest_Not_Worn).
  "Person" is NOT a model class: worker boxes come from the Person Detection service.
* Tracking happens AFTER this step (step 6, ByteTrack), so track_id is optional input and is echoed when present;
  `worker_index` (order of the person list) is the stable key inside one frame result.
* "No PPE detected for a worker" is reported as status "unknown", NEVER as "not_worn": absence of a detection is not
  evidence of absence of PPE. Only an explicit *_Not_Worn detection yields not_worn.
* process() never raises: bad frames / detector failures return a result with `error` set (the CV service maps this to
  the 'Processing Error' / 'record data gap' paths of the OPERIX state diagram).
"""
from __future__ import annotations
import time
from typing import Callable, Optional, Sequence

CONTRACT_VERSION = "operix.ppe.v1"
CLASS_NAMES = {0: "Hardhat_Worn", 1: "Hardhat_Not_Worn", 2: "Safety_Vest_Worn", 3: "Safety_Vest_Not_Worn"}
SLOTS = {"helmet": {0: "worn", 1: "not_worn"}, "vest": {2: "worn", 3: "not_worn"}}
VIOLATION_CODES = {"helmet": "HELMET_NOT_WORN", "vest": "VEST_NOT_WORN"}

Detector = Callable[["object"], list]   # image (BGR ndarray) -> [{"cls": int, "conf": float, "xyxy": [x1,y1,x2,y2]}]


def _area(b): return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _inter(a, b):
    return _area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


class YoloDetector:
    """Ultralytics wrapper. Refuses any model whose class list differs from the four required classes."""
    def __init__(self, weights: str, conf: float = 0.25, iou: float = 0.5, imgsz: int = 640, device=None):
        from ultralytics import YOLO
        self.model = YOLO(weights)
        names = {int(k): v for k, v in self.model.names.items()}
        if names != CLASS_NAMES:
            raise ValueError(f"Model classes {names} != required {CLASS_NAMES}")
        self.kw = dict(conf=conf, iou=iou, imgsz=imgsz, verbose=False, device=device)
        self.weights = str(weights)

    def __call__(self, image):
        r = self.model.predict(image, **self.kw)[0]
        return [{"cls": int(c), "conf": float(s), "xyxy": [float(v) for v in b]}
                for b, s, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]


class PPEAdapter:
    def __init__(self, detector: Detector, model_info: Optional[dict] = None, min_containment: float = 0.5,
                 head_band: float = 0.5, torso_band: tuple = (0.10, 0.90), run_on: str = "frame", crop_pad: float = 0.10):
        """min_containment: fraction of the PPE box that must lie inside the worker box.
        head_band: head boxes (cls 0/1) must have their centre in the top `head_band` of the worker box.
        torso_band: vest boxes (cls 2/3) must have their centre between these fractions of the worker height.
        run_on: 'frame' (one inference per frame, default) or 'worker_crops' (one inference per padded worker crop)."""
        assert run_on in ("frame", "worker_crops")
        self.detector, self.min_c, self.head_band, self.torso_band = detector, min_containment, head_band, torso_band
        self.run_on, self.crop_pad = run_on, crop_pad
        self.model_info = model_info or {"name": getattr(detector, "weights", "unknown"), "classes": list(CLASS_NAMES.values())}

    # ---------- detection ----------
    def _detect(self, frame, workers):
        if self.run_on == "frame":
            return self.detector(frame)
        H, W = frame.shape[:2]; out = []
        for w in workers:
            x1, y1, x2, y2 = w["bbox"]; pw, ph = (x2 - x1) * self.crop_pad, (y2 - y1) * self.crop_pad
            cx1, cy1, cx2, cy2 = int(max(0, x1 - pw)), int(max(0, y1 - ph)), int(min(W, x2 + pw)), int(min(H, y2 + ph))
            if cx2 - cx1 < 2 or cy2 - cy1 < 2: continue
            for d in self.detector(frame[cy1:cy2, cx1:cx2]):
                b = d["xyxy"]; out.append({**d, "xyxy": [b[0] + cx1, b[1] + cy1, b[2] + cx1, b[3] + cy1]})
        return out

    # ---------- association ----------
    def _plausible(self, det, worker):
        x1, y1, x2, y2 = worker; h = max(1e-9, y2 - y1)
        cy = ((det["xyxy"][1] + det["xyxy"][3]) / 2 - y1) / h
        if det["cls"] in (0, 1): return cy <= self.head_band
        return self.torso_band[0] <= cy <= self.torso_band[1]

    def associate(self, workers: Sequence[dict], dets: Sequence[dict]):
        """Each PPE detection goes to at most ONE worker: the one containing most of it; ties -> smaller worker box
        (the more specific person when workers overlap). Returns (assigned: {worker_idx: [det]}, unassigned: [det])."""
        assigned = {i: [] for i in range(len(workers))}; unassigned = []
        for d in dets:
            a = _area(d["xyxy"]); best = None
            if a <= 0: unassigned.append(d); continue
            for i, w in enumerate(workers):
                c = _inter(d["xyxy"], w["bbox"]) / a
                if c >= self.min_c and self._plausible(d, w["bbox"]):
                    key = (round(c, 3), -_area(w["bbox"]))
                    if best is None or key > best[0]: best = (key, i)
            (assigned[best[1]] if best else unassigned).append(d)
        return assigned, unassigned

    @staticmethod
    def _slot(dets, slot):
        cand = [d for d in dets if d["cls"] in SLOTS[slot]]
        if not cand:
            return {"status": "unknown", "confidence": None, "bbox": None}, None
        best = max(cand, key=lambda d: d["conf"])
        warn = None
        if len({SLOTS[slot][d["cls"]] for d in cand}) > 1:
            other = max((d for d in cand if SLOTS[slot][d["cls"]] != SLOTS[slot][best["cls"]]), key=lambda d: d["conf"])
            warn = {"code": f"CONFLICT_{slot.upper()}", "detail": f"both worn and not_worn detected; kept higher confidence ({best['conf']:.2f} vs {other['conf']:.2f})"}
        return {"status": SLOTS[slot][best["cls"]], "confidence": round(best["conf"], 4), "bbox": [round(v, 1) for v in best["xyxy"]]}, warn

    # ---------- public API ----------
    def process(self, frame, workers: Sequence[dict], camera_id: str = "unknown", frame_id: Optional[int] = None,
                timestamp: Optional[str] = None) -> dict:
        """workers: [{"bbox":[x1,y1,x2,y2] (pixels), "confidence": float?, "track_id": int|None?}] from Person Detection."""
        t0 = time.perf_counter()
        res = {"contract_version": CONTRACT_VERSION, "camera_id": camera_id, "frame_id": frame_id, "timestamp": timestamp,
               "model": self.model_info, "run_on": self.run_on, "status": "ok", "error": None, "workers": [],
               "unassigned_detections": [], "warnings": [], "inference_ms": None}
        try:
            if frame is None or getattr(frame, "ndim", 0) < 2 or frame.size == 0:
                raise ValueError("invalid or empty frame")
            ws = [{"bbox": [float(v) for v in w["bbox"]], "confidence": w.get("confidence"), "track_id": w.get("track_id")} for w in workers]
            dets = self._detect(frame, ws)
            assigned, un = self.associate(ws, dets)
        except Exception as e:                      # never propagate into the CV service loop
            res.update(status="error", error=f"{type(e).__name__}: {e}")
            res["workers"] = [self._unknown_worker(i, w) for i, w in enumerate(workers) if isinstance(w, dict) and "bbox" in w]
            res["inference_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            return res
        for i, w in enumerate(ws):
            helmet, hw = self._slot(assigned[i], "helmet"); vest, vw = self._slot(assigned[i], "vest")
            viol = [VIOLATION_CODES[s] for s, v in (("helmet", helmet), ("vest", vest)) if v["status"] == "not_worn"]
            known = [helmet["status"], vest["status"]]
            comp = False if viol else (True if all(k == "worn" for k in known) else None)
            for x in (hw, vw):
                if x: res["warnings"].append({**x, "worker_index": i})
            res["workers"].append({"worker_index": i, "track_id": w["track_id"], "bbox": w["bbox"], "person_confidence": w["confidence"],
                                   "helmet": helmet, "vest": vest, "violations": viol, "ppe_compliant": comp})
        res["unassigned_detections"] = [{"class_id": d["cls"], "class_name": CLASS_NAMES[d["cls"]], "confidence": round(d["conf"], 4),
                                         "bbox": [round(v, 1) for v in d["xyxy"]]} for d in un]
        res["inference_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return res

    @staticmethod
    def _unknown_worker(i, w):
        u = {"status": "unknown", "confidence": None, "bbox": None}
        return {"worker_index": i, "track_id": w.get("track_id"), "bbox": [float(v) for v in w["bbox"]], "person_confidence": w.get("confidence"),
                "helmet": dict(u), "vest": dict(u), "violations": [], "ppe_compliant": None}
