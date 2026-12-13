"""Adapter tests with a stub detector (no model/GPU needed). Run: python -m pytest -q tests  (or python tests/test_adapter.py)"""
import json, sys
from pathlib import Path
import numpy as np, jsonschema
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from operix.ppe_adapter import PPEAdapter

SCHEMA = json.load(open(ROOT / "operix/contract/ppe_result.schema.json"))
FRAME = np.zeros((720, 1280, 3), np.uint8)
def det(c, conf, b): return {"cls": c, "conf": conf, "xyxy": b}
def run(dets, workers, **kw):
    r = PPEAdapter(lambda im: dets, **kw).process(FRAME, workers, camera_id="cam1", frame_id=1, timestamp="2026-11-24T10:00:00Z")
    jsonschema.validate(r, SCHEMA); return r
W1 = {"bbox": [100, 100, 300, 500], "confidence": 0.9}

def test_compliant_worker():
    r = run([det(0, .9, [160, 105, 230, 150]), det(2, .8, [120, 200, 280, 380])], [W1])
    w = r["workers"][0]; assert w["helmet"]["status"] == "worn" and w["vest"]["status"] == "worn" and w["ppe_compliant"] is True and not w["violations"]

def test_violations():
    r = run([det(1, .7, [160, 105, 230, 150]), det(3, .6, [120, 200, 280, 380])], [W1])
    assert r["workers"][0]["violations"] == ["HELMET_NOT_WORN", "VEST_NOT_WORN"] and r["workers"][0]["ppe_compliant"] is False

def test_absence_is_unknown_not_violation():
    w = run([], [W1])["workers"][0]
    assert w["helmet"]["status"] == "unknown" and w["violations"] == [] and w["ppe_compliant"] is None

def test_overlapping_workers_each_get_own_ppe():
    A = {"bbox": [100, 100, 300, 500]}; B = {"bbox": [250, 120, 450, 520]}
    r = run([det(0, .9, [150, 105, 220, 150]), det(1, .8, [330, 125, 400, 170])], [A, B])
    assert r["workers"][0]["helmet"]["status"] == "worn" and r["workers"][1]["helmet"]["status"] == "not_worn"

def test_conflict_keeps_higher_confidence_and_warns():
    r = run([det(0, .5, [160, 105, 230, 150]), det(1, .8, [162, 106, 232, 152])], [W1])
    assert r["workers"][0]["helmet"]["status"] == "not_worn" and r["warnings"][0]["code"] == "CONFLICT_HELMET"

def test_detection_outside_any_worker_is_unassigned():
    r = run([det(0, .9, [800, 100, 860, 150])], [W1]); assert len(r["unassigned_detections"]) == 1 and r["workers"][0]["helmet"]["status"] == "unknown"

def test_helmet_in_legs_region_rejected():
    r = run([det(0, .9, [160, 400, 230, 450])], [W1]); assert r["workers"][0]["helmet"]["status"] == "unknown"

def test_track_id_passthrough():
    r = run([], [{"bbox": [1, 1, 50, 100], "track_id": 7}]); assert r["workers"][0]["track_id"] == 7

def test_bad_frame_never_raises():
    r = PPEAdapter(lambda im: []).process(None, [W1]); jsonschema.validate(r, SCHEMA)
    assert r["status"] == "error" and r["workers"][0]["ppe_compliant"] is None

def test_detector_exception_handled():
    def boom(im): raise RuntimeError("CUDA OOM")
    r = PPEAdapter(boom).process(FRAME, [W1]); jsonschema.validate(r, SCHEMA); assert r["status"] == "error" and "CUDA OOM" in r["error"]

def test_worker_crops_mode_maps_back_to_frame_coords():
    r = run([det(0, .9, [15, 25, 45, 50])], [{"bbox": [200, 200, 300, 400]}], run_on="worker_crops")
    h = r["workers"][0]["helmet"]; assert h["status"] == "worn" and h["bbox"][0] >= 180

if __name__ == "__main__":
    fns = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for f in fns: f(); print("PASS", f.__name__)
    print(len(fns), "tests passed")
