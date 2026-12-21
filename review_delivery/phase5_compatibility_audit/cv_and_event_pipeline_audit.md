# Computer Vision (`Operix_Cam`) & Event Pipeline Audit

## `Operix_Cam/` Inspection (`config.py`, `stream_reader.py`, `main.py`)

- `Operix_Cam/stream_reader.py` implements `CameraStream` (threaded, lock-free double-buffered RTSP reader over TCP with auto-reconnect).
- `Operix_Cam/main.py` opens `CameraStream(RTSP_URL)` and renders OpenCV display overlays (`FPS`, resolution, `LIVE` / `RECONNECTING...`).
- **Gap Identified:** `Operix_Cam/` is currently a standalone RTSP stream viewer/grabber. It does **not** yet run inference (YOLO/ByteTrack/Pose) or emit HTTP `POST /api/v1/events/ingest` or `POST /api/v1/events/batch` payloads to the Backend.

## Backend Event Ingestion & Broadcast Pipeline (`events.py`, `event_service.py`, `schemas/events.py`)

- **Ingestion Endpoints:**
  - `POST /api/v1/events/ingest` (`CVEventIngest`)
  - `POST /api/v1/events/batch` (`CVFrameResultIngest`)
  - Both authenticate CV producers via `require_cv_producer_auth`.
- **Event Schema Contract (`CVEventIngest`):**
  - Requires `event_id` (UUIDv4 idempotency key), `event_type` (mapped via `CV_TO_DB_EVENT_TYPE`: `ppe_violation`, `potential_fall`/`fall`, `restricted_zone_entry`/`intrusion`/`exit`, `potential_fatigue`, `fire`, `smoke`, `temperature_anomaly`, `source_failure`), `event_state` (`started`/`ongoing`/`ended`), `module`, `camera_id`, `timestamp` (UTC), optional `frame_size`, `bbox` (`[x1, y1, x2, y2]` normalized by `normalize_coordinates`), `track_id`, `confidence`, `attributes`.
- **Pipeline Verification:** Backend `test_events.py`, `test_event_incident_integration.py`, `test_rules.py`, `test_rule_evaluation.py`, and `test_websockets.py` all passed within the 235-test Backend suite.
