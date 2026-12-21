# OPERIX — FINAL WINDOWS EDGE AGENT VALIDATION REPORT

**Validated:** 2026-12-21 UTC
**Component:** `EdgeAgent/` (Outbound HTTPS client, SQLite durable offline queue, ONVIF/ARP camera discovery, MediaMTX WHIP streaming, AI worker integration, Windows startup script `start_agent.ps1`)

---

## 1. Automated Test Results

- **Command:** `backend\.venv\Scripts\python.exe -m pytest EdgeAgent/tests -v`
- **Result:** **`26 passed, 1 skipped, 0 failed`**

| Test Module | Passed | Skipped | Verified Capabilities |
|---|---|---|---|
| `EdgeAgent/tests/test_edge_agent.py` | **9** | 0 | ARP/MAC parsing, SQLite offline queue + flush, auth errors not queued, reconnect manager backoff, camera report credential masking, credentials store roundtrip, WHIP H.264 passthrough/transcode + credential redaction, `StreamManager` auto-start/refresh/stop, **new `CredentialRedactingFilter` args & token redaction regression test** |
| `EdgeAgent/tests/test_edge_ai_integration.py` | **4** | 0 | Single-RTSP dual-output FFmpeg WHIP command, incomplete frame discard, AI worker drop-oldest isolation & reset, `StreamManager` AI callback forwarding |
| `EdgeAgent/tests/test_edge_event_delivery.py` | **6** | 0 | CV event submission, SQLite queue survives restart & recovers, HTTP 429 `Retry-After` + HTTP 500 exponential backoff, permanent 401/403 dead-lettering without blocking valid events, bounded queue overflow protection, concurrent non-blocking shutdown |
| `EdgeAgent/tests/test_stage3_streaming_resilience.py` | **7** | 0 | Relative weight path resolution, seamless token refresh without restarting FFmpeg, WHIP publisher token updates, heartbeat deduplication + 5xx break, malformed JSON handling, stale credentials ignored for mismatched `backend_url`, HTTP 401 does not wipe active streams |
| `EdgeAgent/tests/test_phase_4_3a_pipeline.py` | 0 | **1** | **SKIPPED** — live local RTSP/MediaMTX WHIP/WHEP pipeline test requires external `mediamtx` + `ffmpeg` runtime |

---

## 2. Security Fix Applied in This Final Phase

- **`EdgeAgent/app/logging/logger.py` (`CredentialRedactingFilter`):** Hardened filter to recursively redact credentials in both `record.msg` and `record.args` (tuples, lists, dicts, strings), and added masking for `opx_edge_*` agent keys, `Bearer` tokens, and `X-Agent-Key` header strings in addition to `scheme://user:pass@host` URLs. Verified by `test_credential_redacting_filter_masks_args_and_tokens`.

---

## 3. Edge Agent Re-Pairing & Hardware Status

- **Backend Protocol Compatibility Verified End-to-End (PG18):** Registration (`POST /api/v1/edge/agents`), heartbeat (`POST /api/v1/edge/agent/heartbeat`), `SECURITY DEFINER` `public.authenticate_edge_agent()`, and CV event submission (`POST /api/v1/edge/agent/events`) passed on real PostgreSQL 18 under `operix_app` (`NOBYPASSRLS`).
- **Stale Local Credentials Note:** `EdgeAgent/.agent_credentials.json` is git-ignored and untouched per workspace safety rules. Before running the Edge Agent against production `https://operix-backend.fly.dev` (Supabase `hdcgraztoedwdtcsmoem`), the operator must pair the workstation via the UI pairing flow (`POST /api/v1/edge/agents/pair`) because production currently has `0` registered `edge_agents`.
- **Physical Camera / ONVIF LAN Discovery:** Not executed against physical LAN IP cameras in this automated environment (**BLOCKED BY HARDWARE**); protocol parsing, MAC matching, and reconnection backoff are verified via unit tests.
