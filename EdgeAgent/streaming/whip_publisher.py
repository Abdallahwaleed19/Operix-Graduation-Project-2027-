"""
EdgeAgent/streaming/whip_publisher.py
Manages FFmpeg RTSP-to-WHIP publishing with H.264 passthrough (or transcode fallback),
reconnect backoff, graceful shutdown, and strict credential redaction.
"""
from collections import deque
from queue import Full, Queue
import subprocess
import threading
import time
from typing import Any, Callable, List, Optional

try:
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - optional when AI frames are disabled
    np = None

from EdgeAgent.app.logging.logger import get_logger
from EdgeAgent.discovery.mac_resolver import extract_rtsp_host_port
from EdgeAgent.discovery.network_scanner import check_tcp_port
from EdgeAgent.monitoring.reconnect_manager import ReconnectManager
from EdgeAgent.streaming.ffprobe_helper import StreamProbeResult, probe_rtsp_stream, redact_url

logger = get_logger("optiwork.edge_agent.whip")
_SUBPROCESS_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_GPU_ACCEL_CACHE: dict[str, tuple[Optional[str], str]] = {}


def detect_gpu_video_accel(ffmpeg_bin: str = "ffmpeg") -> tuple[Optional[str], str]:
    """
    Auto-detect working GPU hardware decode + H.264 hardware encode on this host.
    Returns (hw_decode, video_encoder), e.g. ('cuda', 'h264_qsv') or (None, 'libx264').
    Cached per ffmpeg binary so probing runs only once per process.
    """
    if ffmpeg_bin in _GPU_ACCEL_CACHE:
        return _GPU_ACCEL_CACHE[ffmpeg_bin]

    hw_decode: Optional[str] = None
    try:
        hw_proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-hwaccels"],
            capture_output=True,
            text=True,
            timeout=4.0,
            check=False,
            creationflags=_SUBPROCESS_NO_WINDOW,
        )
        hw_list = {line.strip().lower() for line in (hw_proc.stdout or "").splitlines()}
        if "cuda" in hw_list:
            hw_decode = "cuda"
    except (OSError, subprocess.SubprocessError):
        hw_decode = None

    video_encoder = "libx264"
    probe_candidates = [
        (
            "h264_nvenc",
            [
                ffmpeg_bin, "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc=duration=0.2:size=320x180:rate=10",
                "-c:v", "h264_nvenc", "-preset", "p1", "-tune", "ull", "-zerolatency", "1",
                "-profile:v", "baseline", "-bf", "0", "-g", "20", "-b:v", "650k",
                "-f", "null", "-",
            ],
        ),
        (
            "h264_qsv",
            [
                ffmpeg_bin, "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc=duration=0.2:size=320x180:rate=10",
                "-c:v", "h264_qsv", "-preset", "veryfast", "-profile:v", "baseline",
                "-bf", "0", "-g", "20", "-async_depth", "1", "-look_ahead", "0",
                "-forced_idr", "1", "-repeat_pps", "1", "-max_slice_size", "1100",
                "-b:v", "650k", "-f", "null", "-",
            ],
        ),
    ]
    for enc_name, test_cmd in probe_candidates:
        try:
            res = subprocess.run(
                test_cmd,
                capture_output=True,
                text=True,
                timeout=6.0,
                check=False,
                creationflags=_SUBPROCESS_NO_WINDOW,
            )
            if res.returncode == 0:
                video_encoder = enc_name
                break
        except (OSError, subprocess.SubprocessError):
            continue

    _GPU_ACCEL_CACHE[ffmpeg_bin] = (hw_decode, video_encoder)
    logger.info("Detected FFmpeg video acceleration: hw_decode=%s, video_encoder=%s", hw_decode or "cpu", video_encoder)
    return hw_decode, video_encoder


def build_ffmpeg_whip_command(
    rtsp_url: str,
    whip_url: str,
    bearer_token: Optional[str] = None,
    basic_auth_header: Optional[str] = None,
    probe: Optional[StreamProbeResult] = None,
    ffmpeg_bin: str = "ffmpeg",
    enable_ai_frames: bool = False,
    ai_fps: float = 15.0,
    ai_width: int = 640,
    ai_height: int = 360,
    hw_decode: Optional[str] = None,
    video_encoder: str = "libx264",
) -> List[str]:
    """Build an FFmpeg command publishing RTSP to MediaMTX WHIP (plus optional AI pipe:1)."""
    use_copy = probe.is_h264_passthrough_compatible if probe is not None else True
    cmd: List[str] = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "warning",
    ]
    if hw_decode and not use_copy:
        cmd.extend(["-hwaccel", hw_decode])
    cmd.extend([
        "-rtsp_transport",
        "tcp",
        "-fflags",
        "+nobuffer+discardcorrupt",
        "-flags",
        "low_delay",
        "-analyzeduration",
        "1500000",
        "-probesize",
        "1500000",
        "-i",
        rtsp_url,
        "-an",
    ])
    if use_copy:
        cmd.extend(["-c:v", "copy"])
    elif video_encoder == "h264_nvenc":
        cmd.extend([
            "-c:v", "h264_nvenc",
            "-pix_fmt", "yuv420p",
            "-preset", "p1",
            "-tune", "ull",
            "-zerolatency", "1",
            "-profile:v", "baseline",
            "-bf", "0",
            "-rc", "cbr",
            "-b:v", "650k",
            "-maxrate", "800k",
            "-bufsize", "350k",
            "-g", "20",
            "-forced-idr", "1",
        ])
    elif video_encoder == "h264_qsv":
        cmd.extend([
            "-c:v", "h264_qsv",
            "-pix_fmt", "nv12",
            "-preset", "veryfast",
            "-profile:v", "baseline",
            "-bf", "0",
            "-async_depth", "1",
            "-look_ahead", "0",
            "-forced_idr", "1",
            "-repeat_pps", "1",
            "-max_slice_size", "1100",
            "-b:v", "650k",
            "-maxrate", "800k",
            "-bufsize", "350k",
            "-g", "20",
        ])
    else:
        cmd.extend([
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-profile:v", "baseline",
            "-bf", "0",
            "-preset", "ultrafast",
            "-tune", "zerolatency",
            "-x264-params", "repeat-headers=1:slice-max-size=1100:keyint=20:min-keyint=10:scenecut=0",
            "-b:v", "650k",
            "-maxrate", "800k",
            "-bufsize", "350k",
            "-g", "20",
        ])

    if bearer_token:
        cmd.extend(["-authorization", bearer_token])
    elif basic_auth_header:
        cmd.extend(["-headers", f"Authorization: {basic_auth_header}\r\n"])

    cmd.extend(["-ts_buffer_size", "4194304", "-handshake_timeout", "10000", "-f", "whip", whip_url])
    if enable_ai_frames:
        clamped_fps = max(0.5, min(30.0, float(ai_fps)))
        cmd.extend([
            "-map", "0:v:0",
            "-an",
            "-vf", f"fps={clamped_fps},scale={int(ai_width)}:{int(ai_height)}",
            "-f", "rawvideo",
            "-pix_fmt", "bgr24",
            "pipe:1",
        ])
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
        on_frame: Optional[Callable[[str, Any], None]] = None,
        on_stream_reset: Optional[Callable[[str], None]] = None,
        ai_fps: float = 15.0,
        ai_width: int = 640,
        ai_height: int = 360,
    ) -> None:
        self.camera_id = camera_id
        self.rtsp_url = rtsp_url
        self.whip_url = whip_url
        self.bearer_token = bearer_token
        self.basic_auth_header = basic_auth_header
        self.probe = probe
        self.ffmpeg_bin = ffmpeg_bin
        self.on_frame = on_frame
        self.on_stream_reset = on_stream_reset
        self.ai_fps = float(ai_fps)
        self.ai_width = int(ai_width)
        self.ai_height = int(ai_height)
        self._stop_event = threading.Event()
        self._proc_lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._reconnect = ReconnectManager(base_delay_s=2.0, max_delay_s=8.0)
        self._force_transcode: bool = False
        self.frames_emitted: int = 0
        self._last_frame_at: float = 0.0
        self.is_streaming: bool = False
        self.last_exit_code: Optional[int] = None
        self._probe_fn = probe_rtsp_stream
        self._port_check_fn = check_tcp_port
        self._gpu_failed: bool = False

    def update_publish_token(self, bearer_token: Optional[str]) -> None:
        """Store a refreshed WHIP publish token for the next reconnect without stopping the active stream."""
        self.bearer_token = bearer_token

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name=f"whip-{self.camera_id}", daemon=True)
        self._thread.start()

    def stop(self, timeout_s: float = 4.0) -> None:
        self._stop_event.set()
        self.is_streaming = False
        with self._proc_lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=timeout_s)
                except subprocess.TimeoutExpired:
                    pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)

    def _read_exact_frame(self, stdout_stream: Any, expected_bytes: int) -> Optional[bytes]:
        buf = bytearray()
        while len(buf) < expected_bytes and not self._stop_event.is_set():
            chunk = stdout_stream.read(expected_bytes - len(buf))
            if not chunk:
                return None  # EOF or incomplete frame: discard safely
            buf.extend(chunk)
        return bytes(buf) if len(buf) == expected_bytes else None

    def _drain_stdout_frames(self, stdout_stream: Any) -> None:
        expected_bytes = self.ai_width * self.ai_height * 3
        try:
            while not self._stop_event.is_set():
                raw = self._read_exact_frame(stdout_stream, expected_bytes)
                if raw is None:
                    break
                if self.frames_emitted == 0 or not self.is_streaming:
                    self.is_streaming = True
                    self._reconnect.record_success(self.camera_id)
                self._last_frame_at = time.monotonic()
                self.frames_emitted += 1
                if self.on_frame is not None:
                    if np is not None:
                        frame = np.frombuffer(raw, dtype=np.uint8).reshape((self.ai_height, self.ai_width, 3)).copy()
                    else:
                        frame = raw
                    try:
                        self.on_frame(self.camera_id, frame)
                    except Exception as exc:
                        logger.warning("AI frame callback error for camera=%s: %s", self.camera_id, exc)
        finally:
            try:
                stdout_stream.close()
            except Exception:
                pass

    def _drain_stderr(self, stderr_stream: Any, tail: deque) -> None:
        try:
            for line in iter(stderr_stream.readline, b""):
                if not line:
                    break
                tail.append(line.decode("utf-8", errors="replace").rstrip())
        finally:
            try:
                stderr_stream.close()
            except Exception:
                pass

    def _notify_stream_reset(self) -> None:
        if self.on_stream_reset is not None:
            try:
                self.on_stream_reset(self.camera_id)
            except Exception as exc:
                logger.warning("Stream reset callback error for camera=%s: %s", self.camera_id, exc)

    def _wait_until_rtsp_reachable(self) -> bool:
        """Fast 1.5s poll until LAN RTSP port opens so powered-off cameras never hang FFmpeg."""
        if not self.rtsp_url.lower().startswith("rtsp://"):
            return True
        host, port = extract_rtsp_host_port(self.rtsp_url)
        if not host or host in ("127.0.0.1", "localhost", "::1"):
            return True
        logged_wait = False
        while not self._stop_event.is_set():
            if self._port_check_fn(host, port, 0.45):
                if logged_wait:
                    logger.info("Camera=%s RTSP port %s:%d is now ONLINE; starting stream immediately.", self.camera_id, host, port)
                return True
            if not logged_wait:
                logger.info("Camera=%s RTSP %s:%d offline; waiting for power-on (1.5s check)...", self.camera_id, host, port)
                logged_wait = True
            self._stop_event.wait(1.5)
        return False

    def _terminate_proc(self, proc: subprocess.Popen) -> None:
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass

    def _run_loop(self) -> None:
        enable_ai = self.on_frame is not None
        safe_rtsp = redact_url(self.rtsp_url)
        while not self._stop_event.is_set():
            if not self._wait_until_rtsp_reachable():
                break

            # Re-probe codec once camera comes online if initial probe ran while camera was off
            if self.probe is None and not self._force_transcode:
                try:
                    self.probe = self._probe_fn(self.rtsp_url, timeout_s=5.0)
                    logger.info(
                        "Probed camera=%s codec=%s (h264_passthrough=%s)",
                        self.camera_id,
                        self.probe.video_codec,
                        self.probe.is_h264_passthrough_compatible,
                    )
                except Exception as exc:
                    logger.warning("Pre-publish probe failed for camera=%s (%s); defaulting to libx264 transcode.", self.camera_id, exc)
                    self._force_transcode = True

            effective_probe = (
                StreamProbeResult(video_codec="non_h264")
                if self._force_transcode
                else self.probe
            )
            if self._gpu_failed:
                hw_decode, video_encoder = None, "libx264"
            else:
                hw_decode, video_encoder = detect_gpu_video_accel(self.ffmpeg_bin)
            cmd = build_ffmpeg_whip_command(
                rtsp_url=self.rtsp_url,
                whip_url=self.whip_url,
                bearer_token=self.bearer_token,
                basic_auth_header=self.basic_auth_header,
                probe=effective_probe,
                ffmpeg_bin=self.ffmpeg_bin,
                enable_ai_frames=enable_ai,
                ai_fps=self.ai_fps,
                ai_width=self.ai_width,
                ai_height=self.ai_height,
                hw_decode=hw_decode,
                video_encoder=video_encoder,
            )
            logger.info(
                "Starting WHIP publish for camera=%s source=%s target=%s (hw_decode=%s encoder=%s)",
                self.camera_id,
                safe_rtsp,
                self.whip_url,
                hw_decode or "cpu",
                "copy" if (effective_probe is None or effective_probe.is_h264_passthrough_compatible) else video_encoder,
            )
            stdout_thread: Optional[threading.Thread] = None
            stderr_thread: Optional[threading.Thread] = None
            stderr_tail: deque = deque(maxlen=30)
            proc: Optional[subprocess.Popen] = None
            try:
                if enable_ai:
                    self._last_frame_at = 0.0
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        bufsize=0,
                        creationflags=_SUBPROCESS_NO_WINDOW,
                    )
                    with self._proc_lock:
                        self._proc = proc
                    stdout_thread = threading.Thread(
                        target=self._drain_stdout_frames,
                        args=(proc.stdout,),
                        name=f"ai-pipe-{self.camera_id}",
                        daemon=True,
                    )
                    stderr_thread = threading.Thread(
                        target=self._drain_stderr,
                        args=(proc.stderr, stderr_tail),
                        name=f"whip-err-{self.camera_id}",
                        daemon=True,
                    )
                    stdout_thread.start()
                    stderr_thread.start()
                    started_at = time.monotonic()
                    while proc.poll() is None and not self._stop_event.is_set():
                        now_m = time.monotonic()
                        if self._last_frame_at == 0.0:
                            if (now_m - started_at) >= 12.0:
                                logger.warning("WHIP startup stalled (>12s without first frame) for camera=%s; restarting...", self.camera_id)
                                break
                        elif (now_m - self._last_frame_at) >= 10.0:
                            logger.warning("WHIP frame stream stalled (>10s) for camera=%s; restarting...", self.camera_id)
                            break
                        self._stop_event.wait(0.25)
                    self._terminate_proc(proc)
                else:
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        bufsize=0,
                        creationflags=_SUBPROCESS_NO_WINDOW,
                    )
                    with self._proc_lock:
                        self._proc = proc
                    stderr_thread = threading.Thread(
                        target=self._drain_stderr,
                        args=(proc.stderr, stderr_tail),
                        name=f"whip-err-{self.camera_id}",
                        daemon=True,
                    )
                    stderr_thread.start()
                    started_at = time.monotonic()
                    while proc.poll() is None and not self._stop_event.is_set():
                        if not self.is_streaming and (time.monotonic() - started_at) >= 2.0:
                            self.is_streaming = True
                            self._reconnect.record_success(self.camera_id)
                        self._stop_event.wait(0.25)
                    self._terminate_proc(proc)

                stderr = "\n".join(stderr_tail)
                if stdout_thread is not None:
                    stdout_thread.join(timeout=2.0)
                    stdout_thread = None
                self.is_streaming = False
                self.last_exit_code = proc.returncode if proc is not None else None
                self._notify_stream_reset()
                if self._stop_event.is_set():
                    break
                if stderr:
                    logger.warning("WHIP publisher stderr (camera=%s): %s", self.camera_id, redact_url(stderr.strip()))
                    if "supports only codec h264" in stderr.lower() and not self._force_transcode:
                        logger.info("Switching camera=%s to H.264 transcode after non-H.264 WHIP rejection", self.camera_id)
                        self._force_transcode = True
                    elif (
                        not self._gpu_failed
                        and self.frames_emitted == 0
                        and any(k in stderr.lower() for k in ("h264_qsv", "h264_nvenc", "mfx", "cuvid", "cuda", "hwaccel"))
                    ):
                        logger.warning("GPU video pipeline error on camera=%s; falling back to libx264.", self.camera_id)
                        self._gpu_failed = True
            except OSError as exc:
                self.is_streaming = False
                self._notify_stream_reset()
                logger.error("Failed to start FFmpeg WHIP for camera=%s: %s", self.camera_id, exc)
            finally:
                if stdout_thread is not None:
                    stdout_thread.join(timeout=2.0)
                if stderr_thread is not None:
                    stderr_thread.join(timeout=2.0)
                with self._proc_lock:
                    if self._proc is proc:
                        self._proc = None

            delay = self._reconnect.record_failure(self.camera_id)
            logger.info("Reconnecting WHIP publisher for camera=%s in %.1fs", self.camera_id, delay)
            self._stop_event.wait(delay)
