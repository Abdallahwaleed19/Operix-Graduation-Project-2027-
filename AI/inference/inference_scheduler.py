"""Connects MultiCameraIngestionManager queues to InferenceEngine."""
from typing import Callable, List

from AI.inference.detection_schema import InferenceBatchResult
from AI.inference.inference_engine import InferenceEngine
from AI.video.rtsp_ingestion import MultiCameraIngestionManager


class InferenceScheduler:
    """Polls camera frame queues and dispatches batches to downstream handlers."""

    def __init__(
        self,
        ingestion: MultiCameraIngestionManager,
        engine: InferenceEngine,
        on_result: Callable[[InferenceBatchResult], None],
    ) -> None:
        self.ingestion = ingestion
        self.engine = engine
        self.on_result = on_result

    def step_camera(self, camera_id: str) -> List[InferenceBatchResult]:
        worker = self.ingestion.get_worker(camera_id)
        if worker is None:
            return []
        results: List[InferenceBatchResult] = []
        while not worker.frame_queue.empty():
            pkt = worker.frame_queue.get_nowait()
            batch = self.engine.run_frame(pkt.camera_id, pkt.frame)
            self.on_result(batch)
            results.append(batch)
        return results
