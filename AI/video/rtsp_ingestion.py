"""
AI/video/rtsp_ingestion.py
Multi-camera RTSP frame grabber with configurable sampling (2-5 FPS),
bounded queue backpressure (drop-oldest), exponential reconnect, and graceful shutdown.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from queue import Full, Queue
import threading
import time
from typing import Any, Callable, Dict, Optional

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - optional in lightweight test environments
    cv2 = None


@dataclass
class FramePacket:
    camera_id: str
    frame_index: int
    captured_at: datetime
    frame: Any
    width: int = 0
    height: int = 0


class RTSPCameraWorker:
    """Reads frames from a single RTSP stream at target FPS into a bounded queue."""

    def __init__(
        self,
        camera_id: str,
        rtsp_url: str,
        target_fps: float = 3.0,
        max_queue_size: int = 8,
        capture_factory: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self.camera_id = camera_id
        self.rtsp_url = rtsp_url
        self.target_fps = max(0.5, min(30.0, target_fps))
        self.frame_queue: Queue[FramePacket] = Queue(maxsize=max_queue_size)
        self._capture_factory = capture_factory
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._connected = False
        self._frame_counter = 0

    @property
    def is_connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name=f"rtsp-{self.camera_id}", daemon=True)
        self._thread.start()

    def stop(self, timeout_s: float = 3.0) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
        self._connected = False

    def _open_capture(self) -> Any:
        if self._capture_factory is not None:
            return self._capture_factory(self.rtsp_url)
        if cv2 is None:
            raise RuntimeError("opencv-python is not installed in this environment.")
        return cv2.VideoCapture(self.rtsp_url)

    def push_frame(self, frame: Any, width: int = 0, height: int = 0) -> None:
        """Push a frame with drop-oldest backpressure so inference never stalls."""
        self._frame_counter += 1
        pkt = FramePacket(
            camera_id=self.camera_id,
            frame_index=self._frame_counter,
            captured_at=datetime.now(timezone.utc),
            frame=frame,
            width=width,
            height=height,
        )
        if self.frame_queue.full():
            try:
                self.frame_queue.get_nowait()
            except Exception:
                pass
        try:
            self.frame_queue.put_nowait(pkt)
        except Full:
            pass

    def _run_loop(self) -> None:
        backoff_s = 1.0
        interval_s = 1.0 / self.target_fps
        while not self._stop_event.is_set():
            cap = None
            try:
                cap = self._open_capture()
                if cap is None or not cap.isOpened():
                    self._connected = False
                    self._stop_event.wait(backoff_s)
                    backoff_s = min(30.0, backoff_s * 2.0)
                    continue

                self._connected = True
                backoff_s = 1.0
                last_sample = 0.0
                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok:
                        self._connected = False
                        break
                    now = time.monotonic()
                    if now - last_sample >= interval_s:
                        last_sample = now
                        h, w = (frame.shape[:2] if hasattr(frame, "shape") else (0, 0))
                        self.push_frame(frame, width=int(w), height=int(h))
            except Exception:
                self._connected = False
                self._stop_event.wait(backoff_s)
                backoff_s = min(30.0, backoff_s * 2.0)
            finally:
                if cap is not None and hasattr(cap, "release"):
                    cap.release()


class MultiCameraIngestionManager:
    """Manages RTSP workers for multiple cameras with graceful shutdown."""

    def __init__(self, default_fps: float = 3.0) -> None:
        self.default_fps = default_fps
        self._workers: Dict[str, RTSPCameraWorker] = {}

    def add_camera(
        self,
        camera_id: str,
        rtsp_url: str,
        target_fps: Optional[float] = None,
        auto_start: bool = True,
        capture_factory: Optional[Callable[[str], Any]] = None,
    ) -> RTSPCameraWorker:
        if camera_id in self._workers:
            self._workers[camera_id].stop()
        worker = RTSPCameraWorker(
            camera_id=camera_id,
            rtsp_url=rtsp_url,
            target_fps=target_fps or self.default_fps,
            capture_factory=capture_factory,
        )
        self._workers[camera_id] = worker
        if auto_start:
            worker.start()
        return worker

    def remove_camera(self, camera_id: str) -> None:
        worker = self._workers.pop(camera_id, None)
        if worker is not None:
            worker.stop()

    def get_worker(self, camera_id: str) -> Optional[RTSPCameraWorker]:
        return self._workers.get(camera_id)

    def stop_all(self) -> None:
        for worker in list(self._workers.values()):
            worker.stop()
        self._workers.clear()
