"""OptiWork Edge Agent main daemon loop."""
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time
import urllib.error
import urllib.request

from EdgeAgent.app.agent_identity import detect_local_cidrs, get_hostname
from EdgeAgent.app.config import EdgeAgentConfig
from EdgeAgent.app.credentials_store import save_credentials
from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.cameras.device_info import sanitize_camera_report
from EdgeAgent.communication.backend_client import BackendClient
from EdgeAgent.communication.heartbeat import poll_heartbeat
from EdgeAgent.discovery.network_scanner import scan_network
from EdgeAgent.streaming.stream_manager import StreamManager

logger = get_logger()
_RUNNING = True
_STOP_EVENT = threading.Event()


def _load_local_dotenv() -> None:
    """Load EdgeAgent/.env into os.environ (without overwriting already-set env vars)."""
    edge_dir = Path(__file__).resolve().parents[1]
    env_file = edge_dir / ".env"
    if not env_file.exists():
        env_file = edge_dir.parent / ".env"
    if not env_file.exists():
        return
    try:
        for raw_line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, val)
    except OSError:
        pass


def _acquire_single_instance_lock():
    """Prevent duplicate background EdgeAgent instances on the same machine."""
    lock_path = Path(__file__).resolve().parents[1] / ".edge_agent.lock"
    try:
        fh = open(lock_path, "a+", encoding="utf-8")
        if sys.platform == "win32":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        return fh
    except OSError:
        try:
            fh.close()
        except Exception:
            pass
        return None


def _handle_stop(signum, frame) -> None:
    global _RUNNING
    logger.info("Received shutdown signal (%s). Stopping Edge Agent...", signum)
    _RUNNING = False
    _STOP_EVENT.set()


def run_once(
    cfg: EdgeAgentConfig,
    client: BackendClient,
    stream_manager: StreamManager | None = None,
    model_sync: object | None = None,
) -> None:
    cidrs = cfg.target_cidrs or detect_local_cidrs()
    commands = poll_heartbeat(
        client=client,
        version=cfg.agent_version,
        hostname=get_hostname(),
        network_cidrs=cidrs,
        active_cameras=len(stream_manager.active_camera_ids) if stream_manager else 0,
    )
    for cmd in commands:
        if cmd.get("command_type") == "discover_cameras":
            session_id = cmd["session_id"]
            scan_cidrs = cmd.get("target_cidrs") or cidrs
            logger.info("Executing discovery session %s on CIDRs=%s", session_id, scan_cidrs)
            try:
                raw_devices = scan_network(cidrs=scan_cidrs, timeout_s=cfg.discovery_timeout_s)
                sanitized = [sanitize_camera_report(d) for d in raw_devices]
                client.submit_discovery_results(session_id=session_id, cameras=sanitized, status="completed")
                logger.info("Submitted %d discovered camera(s) for session %s", len(sanitized), session_id)
            except Exception as exc:
                logger.error("Discovery session %s failed: %s", session_id, exc)
                client.submit_discovery_results(
                    session_id=session_id,
                    cameras=[],
                    status="failed",
                    error_message=str(exc),
                )

    if stream_manager is not None:
        desired = client.get_desired_streams()
        if desired is not None:
            stream_manager.sync_streams(desired)

    if model_sync is not None and hasattr(model_sync, "sync_if_due"):
        try:
            sync_res = model_sync.sync_if_due()
            if sync_res and (sync_res.get("swapped") or sync_res.get("rolled_back")):
                logger.info("Edge OTA model sync applied: %s", sync_res)
        except Exception as exc:
            logger.warning("Edge OTA model sync failed (keeping active models): %s", exc)


def _post_public_json(url: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def auto_pair(cfg: EdgeAgentConfig) -> EdgeAgentConfig:
    """Request a short-lived pairing code and wait for admin approval in the Operix UI."""
    cidrs = cfg.target_cidrs or detect_local_cidrs()
    req_url = f"{cfg.backend_url}/api/v1/edge/agent/pairing/request"
    poll_url = f"{cfg.backend_url}/api/v1/edge/agent/pairing/poll"

    resp = _post_public_json(
        req_url,
        {"hostname": get_hostname(), "version": cfg.agent_version, "network_cidrs": cidrs},
    )["data"]
    pairing_id = resp["pairing_id"]
    pairing_code = resp["pairing_code"]
    pairing_secret = resp["pairing_secret"]

    logger.info("============================================================")
    logger.info("AUTO-PAIRING CODE: %s", pairing_code)
    logger.info("Open Operix -> Settings -> Cameras -> Pair Agent and enter this code.")
    logger.info("Waiting for administrator approval...")
    logger.info("============================================================")

    while _RUNNING:
        _STOP_EVENT.wait(timeout=3.0)
        if not _RUNNING:
            break
        try:
            poll_res = _post_public_json(
                poll_url,
                {"pairing_id": pairing_id, "pairing_secret": pairing_secret},
            )["data"]
            if poll_res["status"] == "paired" and poll_res.get("agent_key"):
                cfg.agent_id = poll_res["agent_id"]
                cfg.agent_key = poll_res["agent_key"]
                save_credentials(cfg.agent_id, cfg.agent_key, cfg.backend_url)
                logger.info("Pairing approved! Credentials saved locally (agent_id=%s).", cfg.agent_id)
                return cfg
            if poll_res["status"] == "expired":
                raise RuntimeError("Pairing code expired before approval. Restart Edge Agent.")
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return cfg


def main() -> None:
    global _RUNNING
    _RUNNING = True
    _STOP_EVENT.clear()
    _load_local_dotenv()
    os.environ.setdefault("EDGE_BACKGROUND_LOG", "true")
    # Re-ensure rotating log file is attached even when started via python.exe
    get_logger()

    lock_handle = _acquire_single_instance_lock()
    if lock_handle is None:
        logger.info("Another Operix Edge Agent instance is already running. Exiting duplicate instance.")
        return

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    try:
        cfg = EdgeAgentConfig.from_env()
        if not cfg.agent_id or not cfg.agent_key:
            cfg = auto_pair(cfg)
        if not _RUNNING or not cfg.agent_id or not cfg.agent_key:
            return

        client = BackendClient(
            backend_url=cfg.backend_url,
            agent_id=cfg.agent_id,
            agent_key=cfg.agent_key,
            max_offline_queue=cfg.max_offline_queue,
            queue_db_path=cfg.offline_queue_db,
            verify_tls=cfg.verify_tls,
        )
        ai_worker = None
        event_dispatcher = None
        overlay_publisher = None
        model_sync = None
        if cfg.ai_enabled:
            from AI.inference.model_config import ModelConfig
            from EdgeAgent.communication.event_dispatcher import AsyncEventDispatcher
            from EdgeAgent.cv.ai_worker import EdgeAIWorker
            from EdgeAgent.cv.model_sync import EdgeModelSyncManager

            event_dispatcher = AsyncEventDispatcher(client=client)
            event_dispatcher.start()

            ai_configs = [
                ModelConfig(
                    model_id="ppe_v1",
                    task="ppe",
                    provider="ultralytics",
                    weights_path=cfg.ai_ppe_weights,
                    confidence_threshold=0.35,
                    device=cfg.ai_device,
                    target_fps=cfg.ai_ppe_fps,
                    extra={"conf": 0.25, "iou": 0.5, "imgsz": cfg.ai_ppe_imgsz},
                ),
                ModelConfig(
                    model_id="fall_v1",
                    task="fall",
                    provider="fall_detection",
                    weights_path=cfg.ai_fall_weights,
                    confidence_threshold=0.5,
                    device=cfg.ai_device,
                    target_fps=cfg.ai_fall_fps,
                    extra={"conf": 0.25, "imgsz": cfg.ai_fall_imgsz},
                ),
            ]

            def _deliver_ai_events(cam_id: str, evs: list) -> None:
                logger.info(
                    "AI events generated for camera=%s count=%d types=%s",
                    cam_id,
                    len(evs),
                    [e.get("event_type") for e in evs],
                )
                event_dispatcher.enqueue_events(evs)

            if cfg.ai_live_overlay:
                from EdgeAgent.communication.live_overlay_publisher import LiveOverlayPublisher

                overlay_publisher = LiveOverlayPublisher(
                    backend_url=cfg.backend_url,
                    agent_id=cfg.agent_id,
                    agent_key=cfg.agent_key,
                    verify_tls=cfg.verify_tls,
                )
                overlay_publisher.start()

            ai_worker = EdgeAIWorker(
                model_configs=ai_configs,
                # Latest-frame-only queue: never run inference on stale frames.
                max_queue_size=1,
                cooldown_seconds=cfg.ai_event_cooldown_s,
                on_events=_deliver_ai_events,
                on_overlay=overlay_publisher.publish if overlay_publisher is not None else None,
            )
            ai_worker.start()
            model_sync = EdgeModelSyncManager(
                backend_client=client,
                model_manager=ai_worker.model_manager,
                orchestrator=ai_worker.orchestrator,
                device=cfg.ai_device,
                builtin_model_ids={"ppe_v1", "fall_v1"},
            )

        stream_manager = StreamManager(
            backend_client=client,
            on_frame=ai_worker.enqueue_frame if ai_worker is not None else None,
            on_stream_reset=ai_worker.reset_camera if ai_worker is not None else None,
            ai_fps=cfg.ai_fps,
            ai_width=cfg.ai_width,
            ai_height=cfg.ai_height,
        )
        logger.info("OptiWork Edge Agent started (backend=%s, agent_id=%s, ai_enabled=%s)", cfg.backend_url, cfg.agent_id, cfg.ai_enabled)
        try:
            while _RUNNING:
                try:
                    run_once(cfg, client, stream_manager=stream_manager, model_sync=model_sync)
                except Exception as exc:
                    logger.warning("Heartbeat/sync cycle failed (will retry automatically): %s", exc)
                _STOP_EVENT.wait(timeout=cfg.heartbeat_interval_s)
        finally:
            stream_manager.stop_all()
            if ai_worker is not None:
                ai_worker.stop()
            if overlay_publisher is not None:
                overlay_publisher.stop()
            if event_dispatcher is not None:
                event_dispatcher.stop()
            else:
                client.flush_queue(force=True)
            client.close()
    finally:
        try:
            if sys.platform == "win32":
                import msvcrt
                lock_handle.seek(0)
                msvcrt.locking(lock_handle.fileno(), msvcrt.LK_UNLCK, 1)
            lock_handle.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
