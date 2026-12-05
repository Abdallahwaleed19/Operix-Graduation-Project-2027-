# Shared contract: what is temporary and what needs team agreement

The team README (section 6) is the source of truth. The official `shared/` package does not exist yet, so Member 2 uses a **temporary local copy** in `src/shared_compat/schemas.py` (Detection, Event, FrameResult, CVModule and a validator). `src/_shared.py` imports `shared.schemas` first and falls back to the local copy; when the official package exists, nothing else needs to change.

## Followed exactly
- Classes and fields of `Detection`, `Event`, `FrameResult` (README 6.1), `schema_version = "1.0"`, `module = "fall_detection"`, `event_type = "potential_fall"`.
- Boxes `[x1, y1, x2, y2]` in original-frame pixels; `confidence` in 0..1; timestamps ISO 8601 UTC with `Z`; `frame_size = [width, height]`; empty results are empty lists, never `None`; one `started` event per incident, one `ended` event with the same `event_id`.
- No dependency on FastAPI or PostgreSQL.

## PROPOSED changes (not silently applied to the contract; please agree as a team)
| # | Gap in the README | What Member 2 did | Why |
|---|---|---|---|
| 1 | `process_frame` has no `frame_index`, but events and results require it. | Added an optional last parameter `frame_index=None` (default: internal counter). | Dropped frames or RTSP reconnects would otherwise give wrong indexes. Backward compatible. |
| 2 | The type of `timestamp` is not specified. | Accepts `datetime`, ISO string, epoch seconds or `None` (= now, UTC). Invalid values fall back to now with a warning. | Different callers (MP4 reader, RTSP adapter) produce different types. |
| 3 | README 6.6 says the integration layer adds `attributes.person_track_id`; README 7.2 says the module maps ids by IoU when `context["persons"]` exists. | With context the module sets BOTH `track_id` and `attributes.person_track_id` to Member 1's id. Without context both stay `null` and only `attributes.local_track_id` is set. | The backend gets a usable id either way. |
| 4 | `camera_id` default is `"camera_01"` in the signature. | The module takes `camera_id` from its config when the call does not pass one. | One module object serves one camera. |
| 5 | README 6.5 asks every module to use the shared debouncer `shared/events.py`. | The temporal state machine already emits exactly one `started` and one `ended` event per incident, with a cooldown. `ongoing` messages are not emitted. | The shared file does not exist; the behaviour matches the lifecycle in the README. |
| 6 | Event naming for the database (`SafetyRule.event_type`) is not defined in the README or ERD. | `event_type = "potential_fall"` everywhere. | The backend needs a mapping table; to be agreed with the backend owner. |

## Output example (also saved by notebook 08 in `runs/member2/module_samples/`)
A `started` event has: `module`, `event_type`, `event_id`, `event_state`, `camera_id`, `timestamp`, `frame_index`, `bbox`, `track_id`, `confidence` and `attributes` with `local_track_id`, `person_track_id`, `reason`, `rule_version`, `trigger`, `drop_ratio`, `lying_fraction`, `delay_from_onset_s`, `rapid_descent` and `onset_timestamp`.
