"""OptiWork Edge Agent main daemon loop."""
import signal
import time

from EdgeAgent.app.agent_identity import detect_local_cidrs, get_hostname
from EdgeAgent.app.config import EdgeAgentConfig
from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.cameras.device_info import sanitize_camera_report
from EdgeAgent.communication.backend_client import BackendClient
from EdgeAgent.communication.heartbeat import poll_heartbeat
from EdgeAgent.discovery.network_scanner import scan_network

logger = get_logger()
_RUNNING = True


def _handle_stop(signum, frame) -> None:
    global _RUNNING
    logger.info("Received shutdown signal (%s). Stopping Edge Agent...", signum)
    _RUNNING = False


def run_once(cfg: EdgeAgentConfig, client: BackendClient) -> None:
    cidrs = cfg.target_cidrs or detect_local_cidrs()
    commands = poll_heartbeat(
        client=client,
        version=cfg.agent_version,
        hostname=get_hostname(),
        network_cidrs=cidrs,
        active_cameras=0,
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


def main() -> None:
    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    cfg = EdgeAgentConfig.from_env()
    client = BackendClient(
        backend_url=cfg.backend_url,
        agent_id=cfg.agent_id,
        agent_key=cfg.agent_key,
        max_offline_queue=cfg.max_offline_queue,
    )
    logger.info("OptiWork Edge Agent started (backend=%s, agent_id=%s)", cfg.backend_url, cfg.agent_id)
    while _RUNNING:
        run_once(cfg, client)
        time.sleep(cfg.heartbeat_interval_s)


if __name__ == "__main__":
    main()
