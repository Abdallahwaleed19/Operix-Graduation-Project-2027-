"""
EdgeAgent/cv/ai_worker.py
Connects EdgeAgent camera frame streams to the shared AI ModelManager / InferenceEngine
with bounded per-camera queues (maxsize=4, drop-oldest), per-camera state isolation,
stream-loss resets, and clean shutdown.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from queue import Empty, Full, Queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from AI.inference.detection_schema import NormalizedDetection
from AI.inference.inference_engine import InferenceEngine
from AI.inference.model_config import ModelConfig
from AI.inference.model_manager import ModelManager
from AI.inference.orchestrator import InferenceOrchestrator
from AI.pipeline.event_processor import SafetyEventProcessor
from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.cv.live_overlay import LiveOverlayComposer

logger = get_logger("optiwork.edge_agent.ai")


@dataclass
class CameraFrameEnvelope:
    camera_id: str
    frame: Any
    width: int
    height: int
    captured_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class EdgeAIWorker:
    """Consumes bounded per-camera frame queues and runs multi-model AI inference."""

    def __init__(
        self,
        model_configs: Optional[List[ModelConfig]] = None,
        model_manager: Optional[ModelManager] = None,
        max_queue_size: int = 4,
        cooldown_seconds: float = 10.0,
        on_events: Optional[Callable[[str, List[Dict[str, Any]]], None]] = None,
        on_overlay: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        self.model_manager = model_manager or ModelManager()
        self._model_configs = list(model_configs or [])
        self.engine = InferenceEngine(self.model_manager)
        self.orchestrator = InferenceOrchestrator(self.model_manager, engine=self.engine)
        self.event_processor = SafetyEventProcessor(cooldown_seconds=cooldown_seconds)
        self.max_queue_size = max(1, int(max_queue_size))
        self.on_events = on_events
        self.on_overlay = on_overlay
        self.overlay = LiveOverlayComposer()
        self.last_latency_ms: float = 0.0

        self._lock = threading.Lock()
        self._queues: Dict[str, Queue[CameraFrameEnvelope]] = {}
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.frames_dropped: int = 0
        self.frames_processed: int = 0

    def start(self) -> None:
        for cfg in self._model_configs:
            self.model_manager.register_and_load(cfg)
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="edge-ai-worker", daemon=True)
        self._thread.start()
        logger.info("EdgeAIWorker started with %d loaded model(s)", len(self.model_manager.get_loaded()))

    def stop(self, timeout_s: float = 4.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
        with self._lock:
            for cam_id, q in self._queues.items():
                self._clear_queue(q)
                self.engine.reset_camera(cam_id)
            self._queues.clear()
        self.model_manager.unload_all()
        logger.info("EdgeAIWorker stopped cleanly")

    @staticmethod
    def _clear_queue(q: Queue[CameraFrameEnvelope]) -> None:
        while not q.empty():
            try:
                q.get_nowait()
            except Empty:
                break

    def _get_or_create_queue(self, camera_id: str) -> Queue[CameraFrameEnvelope]:
        with self._lock:
            q = self._queues.get(camera_id)
            if q is None:
                q = Queue(maxsize=self.max_queue_size)
                self._queues[camera_id] = q
            return q

    def enqueue_frame(self, camera_id: str, frame: Any) -> None:
        """Non-blocking drop-oldest enqueue so FFmpeg WHIP never stalls."""
        if self._stop_event.is_set() or frame is None:
            return
        h, w = (frame.shape[:2] if hasattr(frame, "shape") and len(frame.shape) >= 2 else (0, 0))
        env = CameraFrameEnvelope(camera_id=str(camera_id), frame=frame, width=int(w), height=int(h))
        q = self._get_or_create_queue(str(camera_id))
        if q.full():
            try:
                q.get_nowait()
                self.frames_dropped += 1
            except Empty:
                pass
        try:
            q.put_nowait(env)
            self._wake_event.set()
        except Full:
            self.frames_dropped += 1

    def reset_camera(self, camera_id: str) -> None:
        cam = str(camera_id)
        with self._lock:
            q = self._queues.get(cam)
            if q is not None:
                self._clear_queue(q)
        self.engine.reset_camera(cam)
        self.overlay.reset_camera(cam)

    def remove_camera(self, camera_id: str) -> None:
        cam = str(camera_id)
        with self._lock:
            q = self._queues.pop(cam, None)
            if q is not None:
                self._clear_queue(q)
        self.engine.reset_camera(cam)
        self.overlay.reset_camera(cam)

    def queue_size(self, camera_id: str) -> int:
        with self._lock:
            q = self._queues.get(str(camera_id))
            return q.qsize() if q is not None else 0

    def _filter_events(self, detections: List[NormalizedDetection], frame_size: List[int]) -> List[Dict[str, Any]]:
        formatted: List[Dict[str, Any]] = []
        for det in detections:
            # Stateful fall lifecycle events (started/ended) bypass stateless cooldown
            is_stateful_fall = det.event_type == "worker_fall" and det.metadata.get("event_state") in ("started", "ended")
            if is_stateful_fall or self.event_processor.should_emit(det):
                formatted.append(det.to_cv_event_ingest(frame_size=frame_size))
        return formatted

    def process_once(self) -> int:
        """Process at most one queued frame per camera; returns count processed."""
        with self._lock:
            items = list(self._queues.items())
        processed = 0
        for cam_id, q in items:
            try:
                env = q.get_nowait()
            except Empty:
                continue
            # Enforce strict camera isolation and multi-model aggregation via orchestrator
            agg = self.orchestrator.process_frame(env.camera_id, env.frame)
            self.frames_processed += 1
            processed += 1
            self.last_latency_ms = float(getattr(agg, "latency_ms", 0.0) or 0.0)
            if self.on_overlay is not None:
                self._publish_overlay(env, agg)
            if agg.detections:
                events = self._filter_events(agg.detections, [env.width, env.height])
                if events and self.on_events is not None:
                    try:
                        self.on_events(env.camera_id, events)
                    except Exception as exc:
                        logger.warning("AI event callback failed for camera=%s: %s", env.camera_id, exc)
        return processed

    def _publish_overlay(self, env: CameraFrameEnvelope, agg: Any) -> None:
        """Real-time visual overlay (never persisted). Failures must not affect inference."""
        try:
            raw = getattr(agg, "raw_by_model", None) or {}
            if not raw:
                return
            self.overlay.ingest(env.camera_id, raw, [env.width, env.height])
            payload = self.overlay.compose(env.camera_id)
            if payload is not None:
                payload["latency_ms"] = round(self.last_latency_ms, 1)
                self.on_overlay(env.camera_id, payload)
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.debug("Live overlay publish failed for camera=%s: %s", env.camera_id, exc)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            did_work = self.process_once()
            if did_work == 0:
                self._wake_event.wait(timeout=0.05)
                self._wake_event.clear()
