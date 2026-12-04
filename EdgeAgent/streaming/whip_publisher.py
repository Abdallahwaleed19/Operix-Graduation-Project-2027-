"""
EdgeAgent/streaming/whip_publisher.py
Manages FFmpeg RTSP-to-WHIP publishing with H.264 passthrough (or transcode fallback),
reconnect backoff, graceful shutdown, and strict credential redaction.
"""
import subprocess
import threading
from typing import List, Optional

from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.monitoring.reconnect_manager import ReconnectManager
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult, redact_url

logger = get_logger("optiwork.edge_agent.whip")


def build_ffmpeg_whip_command(
    rtsp_url: str,
    whip_url: str,
    bearer_token: Optional[str] = None,
    basic_auth_header: Optional[str] = None,
    probe: Optional[StreamProbeResult] = None,
    ffmpeg_bin: str = "ffmpeg",
) -> List[str]:
    """Build an FFmpeg command publishing RTSP to MediaMTX WHIP."""
    use_copy = probe.is_h264_passthrough_compatible if probe is not None else True
    cmd: List[str] = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "warning",
        "-rtsp_transport",
        "tcp",
        "-i",
        rtsp_url,
        "-an",
    ]
    if use_copy:
        cmd.extend(["-c:v", "copy"])
    else:
        cmd.extend([
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-profile:v", "baseline",
            "-bf", "0",
            "-preset", "ultrafast",
            "-tune", "zerolatency",
            "-b:v", "1500k",
            "-maxrate", "2000k",
            "-bufsize", "1000k",
            "-g", "30",
        ])

    if bearer_token:
        cmd.extend(["-authorization", bearer_token])
    elif basic_auth_header:
        cmd.extend(["-headers", f"Authorization: {basic_auth_header}\r\n"])

    cmd.extend(["-ts_buffer_size", "4194304", "-handshake_timeout", "10000", "-f", "whip", whip_url])
    return cmd


class WHIPCameraPublisher:
    """Runs FFmpeg WHIP publisher for one camera with reconnect backoff and safe cleanup."""

    def __init__(
        self,
        camera_id: str,
        rtsp_url: str,
        whip_url: str,
        bearer_token: Optional[str] = None,
        basic_auth_header: Optional[str] = None,
        probe: Optional[StreamProbeResult] = None,
        ffmpeg_bin: str = "ffmpeg",
    ) -> None:
        self.camera_id = camera_id
        self.rtsp_url = rtsp_url
        self.whip_url = whip_url
        self.bearer_token = bearer_token
        self.basic_auth_header = basic_auth_header
        self.probe = probe
        self.ffmpeg_bin = ffmpeg_bin
        self._stop_event = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._reconnect = ReconnectManager(base_delay_s=2.0, max_delay_s=30.0)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name=f"whip-{self.camera_id}", daemon=True)
        self._thread.start()

    def stop(self, timeout_s: float = 4.0) -> None:
        self._stop_event.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)

    def _run_loop(self) -> None:
        cmd = build_ffmpeg_whip_command(
            rtsp_url=self.rtsp_url,
            whip_url=self.whip_url,
            bearer_token=self.bearer_token,
            basic_auth_header=self.basic_auth_header,
            probe=self.probe,
            ffmpeg_bin=self.ffmpeg_bin,
        )
        safe_rtsp = redact_url(self.rtsp_url)
        while not self._stop_event.is_set():
            logger.info("Starting WHIP publish for camera=%s source=%s target=%s", self.camera_id, safe_rtsp, self.whip_url)
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                _, stderr = self._proc.communicate()
                if self._stop_event.is_set():
                    break
                if stderr:
                    logger.warning("WHIP publisher stderr (camera=%s): %s", self.camera_id, redact_url(stderr.strip()))
            except OSError as exc:
                logger.error("Failed to start FFmpeg WHIP for camera=%s: %s", self.camera_id, exc)

            delay = self._reconnect.record_failure(self.camera_id)
            logger.info("Reconnecting WHIP publisher for camera=%s in %.1fs", self.camera_id, delay)
            self._stop_event.wait(delay)
