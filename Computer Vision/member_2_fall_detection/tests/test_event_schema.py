"""Contract tests: the shared Operix schema (README section 6) and its validator."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from src._shared import Detection, Event, FrameResult, validate_frame_result  # noqa: E402

README_EVENT_KEYS = {"module", "event_type", "event_id", "event_state", "camera_id", "timestamp", "frame_index", "bbox", "track_id",
                     "confidence", "attributes"}
README_RESULT_KEYS = {"schema_version", "module", "camera_id", "frame_index", "timestamp", "frame_size", "detections", "events"}


def good_result() -> FrameResult:
    ev = Event("fall_detection", "potential_fall", "abc123", "started", "camera_01", "2026-11-19T10:31:51.100Z", 2210,
               [880.0, 640.0, 1290.0, 790.0], None, 0.81, {"local_track_id": 2, "rapid_descent": True, "rule_version": "v1"})
    det = Detection("person_pose", [880.0, 640.0, 1290.0, 790.0], 0.88, None, {"local_track_id": 2})
    return FrameResult("fall_detection", "camera_01", 2210, "2026-11-19T10:31:51.100Z", [2304, 1296], [det], [ev])


def test_a_correct_result_has_exactly_the_readme_fields_and_no_problems():
    fr = good_result()
    assert validate_frame_result(fr) == []
    d = fr.to_dict()
    assert set(d) == README_RESULT_KEYS and set(d["events"][0]) == README_EVENT_KEYS
    assert fr.schema_version == "1.0" and "frame_size" in d


def test_empty_result_is_a_pair_of_empty_lists_not_none():
    fr = FrameResult("fall_detection", "camera_01", 0, "2026-11-19T10:31:51.100Z", [640, 480])
    assert fr.detections == [] and fr.events == [] and validate_frame_result(fr) == []
    fr.events = None
    assert any("never None" in p for p in validate_frame_result(fr))


def test_the_validator_catches_every_kind_of_contract_violation():
    def problems(**changes_event):
        fr = good_result()
        for k, v in changes_event.items():
            setattr(fr.events[0], k, v)
        return validate_frame_result(fr)
    assert any("timestamp" in p for p in problems(timestamp="2026-11-19 10:31:51"))
    assert any("timestamp" in p for p in problems(timestamp="2026-11-19T10:31:51+02:00"))        # not UTC "Z"
    assert any("bbox" in p for p in problems(bbox=[10, 10, 5, 20]))
    assert any("confidence" in p for p in problems(confidence=1.5))
    assert any("event_state" in p for p in problems(event_state="finished"))
    assert any("snake_case" in p for p in problems(event_type="potentialFall"))
    assert any("event_id" in p for p in problems(event_id=""))
    assert any("differ" in p for p in problems(camera_id="camera_02"))
    assert any("track_id" in p for p in problems(track_id="7"))
    assert any("JSON" in p for p in problems(attributes={"x": object()}))
    fr = good_result()
    fr.timestamp, fr.frame_size, fr.frame_index = "yesterday", [640], -1
    assert len(validate_frame_result(fr)) >= 3
    fr = good_result()
    fr.detections[0].confidence = -0.1
    fr.detections[0].bbox = [1, 2, 3]
    assert len(validate_frame_result(fr)) >= 2
