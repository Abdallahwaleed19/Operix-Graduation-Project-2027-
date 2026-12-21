"""Tests for real-time green (PPE compliant) / red (PPE violation & fall) overlay pipeline."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from AI.inference.model_config import ModelConfig
from EdgeAgent.cv.ai_worker import EdgeAIWorker
from EdgeAgent.cv.live_overlay import LiveOverlayComposer


class LiveOverlayTests(unittest.TestCase):
    def test_compliant_ppe_produces_green_ok_boxes(self):
        comp = LiveOverlayComposer(min_interval_s=0.0)
        comp.ingest(
            "cam-1",
            {
                "ppe_v1": {
                    "task": "ppe",
                    "predictions": [
                        {"label": "Hardhat_Worn", "confidence": 0.91, "bbox": [210, 40, 290, 110]},
                        {"label": "Safety_Vest_Worn", "confidence": 0.88, "bbox": [190, 120, 310, 260]},
                    ],
                },
                "fall_v1": {
                    "task": "fall",
                    "predictions": [
                        {
                            "label": "person_pose",
                            "confidence": 0.94,
                            "bbox": [180, 30, 320, 340],
                            "track_id": 1,
                            "metadata": {"fall_state": "NORMAL", "state": "upright"},
                        }
                    ],
                },
            },
            frame_size=[640, 360],
            now=10.0,
        )
        payload = comp.compose("cam-1", now=10.0)
        self.assertIsNotNone(payload)
        person = next(d for d in payload["detections"] if d["kind"] == "person")
        self.assertEqual(person["status"], "ok")
        self.assertIn("Helmet", person["label"])
        self.assertIn("Vest", person["label"])
        self.assertEqual(payload["summary"]["compliant"], 1)
        self.assertEqual(payload["summary"]["violations"], 0)

    def test_violation_flips_box_red_and_highest_confidence_wins(self):
        comp = LiveOverlayComposer(min_interval_s=0.0)
        # Strong Hardhat_Worn beats weak stray Hardhat_Not_Worn
        comp.ingest(
            "cam-1",
            {
                "ppe_v1": {
                    "task": "ppe",
                    "predictions": [
                        {"label": "Hardhat_Worn", "confidence": 0.89, "bbox": [210, 40, 290, 110]},
                        {"label": "Hardhat_Not_Worn", "confidence": 0.42, "bbox": [215, 42, 285, 108]},
                    ],
                },
                "fall_v1": {
                    "task": "fall",
                    "predictions": [
                        {
                            "label": "person_pose",
                            "confidence": 0.92,
                            "bbox": [180, 30, 320, 340],
                            "track_id": 1,
                            "metadata": {"fall_state": "NORMAL", "state": "upright"},
                        }
                    ],
                },
            },
            frame_size=[640, 360],
            now=20.0,
        )
        ok_payload = comp.compose("cam-1", now=20.0)
        self.assertEqual(next(d for d in ok_payload["detections"] if d["kind"] == "person")["status"], "ok")

        # Worker removes helmet -> flips to red violation immediately
        comp.ingest(
            "cam-1",
            {
                "ppe_v1": {
                    "task": "ppe",
                    "predictions": [
                        {"label": "Hardhat_Not_Worn", "confidence": 0.84, "bbox": [210, 40, 290, 110]},
                    ],
                },
            },
            frame_size=[640, 360],
            now=20.2,
        )
        red_payload = comp.compose("cam-1", now=20.2)
        person = next(d for d in red_payload["detections"] if d["kind"] == "person")
        self.assertEqual(person["status"], "violation")
        self.assertIn("No Helmet", person["label"])

    def test_fall_turns_red_immediately_on_possible_fall_or_lying(self):
        comp = LiveOverlayComposer(min_interval_s=0.0)
        comp.ingest(
            "cam-1",
            {
                "fall_v1": {
                    "task": "fall",
                    "predictions": [
                        {
                            "label": "person_pose",
                            "confidence": 0.85,
                            "bbox": [100, 220, 460, 330],
                            "track_id": 2,
                            "metadata": {"fall_state": "POSSIBLE_FALL", "state": "lying"},
                        }
                    ],
                },
            },
            frame_size=[640, 360],
            now=30.0,
        )
        payload = comp.compose("cam-1", now=30.0)
        person = next(d for d in payload["detections"] if d["kind"] == "person")
        self.assertEqual(person["status"], "fall")
        self.assertEqual(payload["summary"]["falls"], 1)

    def test_edge_ai_worker_emits_green_overlay_without_creating_violation_event(self):
        overlays = []
        events = []

        class _FakeFrame:
            shape = (360, 640, 3)

        worker = EdgeAIWorker(
            model_configs=[
                ModelConfig(
                    model_id="ppe_mock",
                    task="ppe",
                    provider="mock",
                    extra={
                        "canned_predictions": [
                            {"label": "Hardhat_Worn", "confidence": 0.93, "bbox": [100, 20, 180, 90]}
                        ]
                    },
                )
            ],
            on_events=lambda cam, evs: events.extend(evs),
            on_overlay=lambda cam, ov: overlays.append(ov),
        )
        for cfg in worker._model_configs:
            worker.model_manager.register_and_load(cfg)
        worker.overlay.min_interval_s = 0.0
        worker.enqueue_frame("cam-green", _FakeFrame())
        worker.process_once()
        worker.model_manager.unload_all()

        self.assertEqual(events, [])
        self.assertEqual(len(overlays), 1)
        self.assertEqual(overlays[0]["detections"][0]["status"], "ok")
        self.assertEqual(overlays[0]["detections"][0]["label"], "Helmet")


if __name__ == "__main__":
    unittest.main()
