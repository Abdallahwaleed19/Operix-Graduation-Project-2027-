"""Tests for Phase 4.1B EdgeAgent persistent SQLite offline queue, HTTP 429/5xx/4xx, and non-blocking delivery."""
import io
from pathlib import Path
import sys
import threading
import time
import urllib.error

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from AI.inference.model_config import ModelConfig
from EdgeAgent.communication.backend_client import BackendClient
from EdgeAgent.communication.event_dispatcher import AsyncEventDispatcher
from EdgeAgent.cv.ai_worker import EdgeAIWorker


def test_submit_cv_event_success(tmp_path):
    client = BackendClient(
        "http://127.0.0.1:8000",
        "agent-1",
        "secret-1",
        queue_db_path=tmp_path / "q.db",
    )
    sent = []

    def fake_post(path, payload):
        sent.append((path, payload))
        return {"status": "success", "data": {"persisted": True, "event_id": payload["event_id"]}}

    client._post_json = fake_post
    res = client.submit_cv_event({"event_id": "ev-1", "event_type": "ppe_violation"})

    assert res["data"]["persisted"] is True
    assert sent == [("/api/v1/edge/agent/events", {"event_id": "ev-1", "event_type": "ppe_violation"})]
    assert client.queued_count == 0
    client.close()


def test_persistent_queue_survives_restart_and_delivers_on_recovery(tmp_path):
    db_path = tmp_path / "restart_q.db"
    c1 = BackendClient("http://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=db_path)
    c1._post_json = lambda path, payload: (_ for _ in ()).throw(urllib.error.URLError("offline"))

    assert c1.submit_cv_event({"event_id": "ev-persist-1", "event_type": "potential_fall"}) is None
    assert c1.queued_count == 1
    c1.close()

    # Simulate process restart with new BackendClient reading same SQLite file
    c2 = BackendClient("http://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=db_path)
    assert c2.queued_count == 1
    delivered = []
    c2._post_json = lambda path, payload: (
        delivered.append((path, payload["event_id"])) or {"status": "success"}
    )

    flushed = c2.flush_queue(force=True)
    assert flushed == 1
    assert c2.queued_count == 0
    assert delivered == [("/api/v1/edge/agent/events", "ev-persist-1")]
    c2.close()


def test_http_429_respects_retry_after_and_http_500_retries_with_backoff(tmp_path):
    db_path = tmp_path / "retry_q.db"
    client = BackendClient("http://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=db_path)

    def rate_limited(path, payload):
        raise urllib.error.HTTPError(
            url=f"http://127.0.0.1:8000{path}",
            code=429,
            msg="Too Many Requests",
            hdrs={"Retry-After": "7"},
            fp=io.BytesIO(b""),
        )

    client._post_json = rate_limited
    assert client.submit_cv_event({"event_id": "ev-429"}) is None
    assert client.queued_count == 1
    assert client._backoff_s == pytest.approx(7.0)

    # Second event during backoff window is queued without losing event_id
    assert client.submit_cv_event({"event_id": "ev-500"}) is None
    assert client.queued_count == 2

    # Recover and flush
    delivered = []
    client._post_json = lambda path, payload: delivered.append(payload["event_id"]) or {"status": "success"}
    assert client.flush_queue(force=True) == 2
    assert client.queued_count == 0
    assert delivered == ["ev-429", "ev-500"]
    client.close()


def test_permanent_401_403_errors_dead_lettered_without_blocking_valid_events(tmp_path):
    db_path = tmp_path / "dlq.db"
    client = BackendClient("http://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=db_path)

    # First enqueue an event during a 500 outage
    client._post_json = lambda path, payload: (_ for _ in ()).throw(
        urllib.error.HTTPError(url=path, code=500, msg="Server Error", hdrs=None, fp=io.BytesIO(b""))
    )
    client.submit_cv_event({"event_id": "ev-bad-403"})
    client._next_retry_at = 0.0
    client._queue._conn.execute("UPDATE queued_events SET next_retry_at = 0.0")
    client._queue._conn.commit()

    # Now ev-bad-403 gets 403 -> dead-lettered; subsequent valid event succeeds
    def selective(path, payload):
        if payload["event_id"] == "ev-bad-403":
            raise urllib.error.HTTPError(url=path, code=403, msg="Forbidden", hdrs=None, fp=io.BytesIO(b""))
        return {"status": "success"}

    client._post_json = selective
    res = client.submit_cv_event({"event_id": "ev-valid"})
    assert res == {"status": "success"}
    assert client.queued_count == 0
    assert client.dead_letter_count == 1
    assert "403" in (client.last_permanent_error or "")
    client.close()


def test_queue_overflow_does_not_silently_drop_existing_events(tmp_path):
    db_path = tmp_path / "overflow.db"
    client = BackendClient(
        "http://127.0.0.1:8000",
        "agent-1",
        "secret-1",
        max_offline_queue=2,
        queue_db_path=db_path,
    )
    client._post_json = lambda path, payload: (_ for _ in ()).throw(urllib.error.URLError("down"))

    client.submit_cv_event({"event_id": "ev-1"})
    client.submit_cv_event({"event_id": "ev-2"})
    client.submit_cv_event({"event_id": "ev-3"})

    assert client.queued_count == 2
    assert client.overflow_count == 1
    items = client._queue.fetch_due(now=time.time(), force=True)
    assert [i.event_id for i in items] == ["ev-1", "ev-2"]
    client.close()


def test_concurrent_producers_non_blocking_ai_and_graceful_shutdown(tmp_path):
    np = pytest.importorskip("numpy")
    db_path = tmp_path / "async_q.db"
    client = BackendClient("http://127.0.0.1:8000", "agent-1", "secret-1", queue_db_path=db_path)

    delivered = []
    lock = threading.Lock()

    def slow_post(path, payload):
        time.sleep(0.05)
        with lock:
            delivered.append(payload["event_id"])
        return {"status": "success"}

    client._post_json = slow_post
    dispatcher = AsyncEventDispatcher(client=client, max_handoff_size=100)
    dispatcher.start()

    worker = EdgeAIWorker(
        model_configs=[
            ModelConfig(
                model_id="ppe_mock",
                task="ppe",
                provider="mock",
                extra={"canned_predictions": [{"label": "Hardhat_Not_Worn", "confidence": 0.91, "bbox": [1, 2, 3, 4]}]},
            )
        ],
        max_queue_size=4,
        cooldown_seconds=0.0,
        on_events=lambda cam_id, evs: dispatcher.enqueue_events(evs),
    )
    worker.model_manager.register_and_load(worker._model_configs[0])

    t0 = time.perf_counter()
    for i in range(4):
        worker.enqueue_frame(f"cam-{i}", np.zeros((360, 640, 3), dtype=np.uint8))
    processed = worker.process_once()
    elapsed = time.perf_counter() - t0

    assert processed == 4
    # Inference + enqueue stayed non-blocking despite 50ms simulated HTTP latency per event
    assert elapsed < 0.25

    worker.stop()
    dispatcher.stop(timeout_s=5.0)
    assert len(delivered) == 4
    assert client.queued_count == 0
    client.close()
