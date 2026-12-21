"""Non-blocking background dispatcher for Edge AI events."""
import logging
import queue
import threading
from typing import Any, Dict, List, Optional

from EdgeAgent.communication.backend_client import BackendClient

logger = logging.getLogger("optiwork.edge_agent.event_dispatcher")


class AsyncEventDispatcher:
    """Decouples AI inference from synchronous HTTP delivery using a bounded handoff queue."""

    def __init__(self, client: BackendClient, max_handoff_size: int = 500) -> None:
        self.client = client
        self._handoff: queue.Queue[Dict[str, Any]] = queue.Queue(maxsize=max(1, max_handoff_size))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.handoff_spilled_to_disk: int = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="edge-event-dispatcher", daemon=True)
        self._thread.start()

    def enqueue_events(self, events: List[Dict[str, Any]]) -> None:
        for ev in events:
            try:
                self._handoff.put_nowait(ev)
            except queue.Full:
                # Never block AI inference: persist directly into durable SQLite queue
                self.handoff_spilled_to_disk += 1
                self.client._queue.enqueue("/api/v1/edge/agent/events", ev)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set() or not self._handoff.empty():
            try:
                ev = self._handoff.get(timeout=0.25)
            except queue.Empty:
                # Periodically flush due persistent items even if no new events arrived
                self.client.flush_queue()
                continue
            try:
                self.client.submit_cv_event(ev)
            except Exception as exc:  # pragma: no cover - defensive guard
                logger.warning("Unexpected dispatcher delivery error: %s", exc)
            finally:
                self._handoff.task_done()

    def stop(self, timeout_s: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
        # Spill any remaining handoff items into durable SQLite queue before final flush
        while True:
            try:
                ev = self._handoff.get_nowait()
            except queue.Empty:
                break
            self.client._queue.enqueue("/api/v1/edge/agent/events", ev)
            self._handoff.task_done()
        self.client.flush_queue(force=True)
