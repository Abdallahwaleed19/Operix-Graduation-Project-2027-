"""OptiWork Edge Agent main daemon loop."""
import json
import signal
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


def _handle_stop(signum, frame) -> None:
    global _RUNNING
    logger.info("Received shutdown signal (%s). Stopping Edge Agent...", signum)
    _RUNNING = False


def run_once(
    cfg: EdgeAgentConfig,
    client: BackendClient,
    stream_manager: StreamManager | None = None,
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
        stream_manager.sync_streams(desired)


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
        time.sleep(3.0)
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
    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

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
    )
    stream_manager = StreamManager(backend_client=client)
    logger.info("OptiWork Edge Agent started (backend=%s, agent_id=%s)", cfg.backend_url, cfg.agent_id)
    try:
        while _RUNNING:
            run_once(cfg, client, stream_manager=stream_manager)
            time.sleep(cfg.heartbeat_interval_s)
    finally:
        stream_manager.stop_all()


if __name__ == "__main__":
    main()
