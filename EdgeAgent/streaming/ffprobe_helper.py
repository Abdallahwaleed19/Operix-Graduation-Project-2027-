"""FFprobe wrapper for inspecting camera RTSP stream codecs without exposing credentials."""
from dataclasses import dataclass
import json
import re
import subprocess
from typing import Optional

_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s]+)@")


def redact_url(url: str) -> str:
    return _CRED_RE.sub(r"\1***:***@", url)


@dataclass
class StreamProbeResult:
    video_codec: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[str] = None
    pixel_format: Optional[str] = None
    audio_codec: Optional[str] = None

    @property
    def is_h264_passthrough_compatible(self) -> bool:
        return (self.video_codec or "").lower() == "h264"


def probe_rtsp_stream(rtsp_url: str, ffprobe_bin: str = "ffprobe", timeout_s: float = 10.0) -> StreamProbeResult:
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-rtsp_transport",
        "tcp",
        "-show_streams",
        "-of",
        "json",
        rtsp_url,
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise RuntimeError(f"Failed to execute ffprobe for {redact_url(rtsp_url)}: {exc}") from exc

    if proc.returncode != 0:
        err = redact_url(proc.stderr or "ffprobe failed")
        raise RuntimeError(f"ffprobe error on {redact_url(rtsp_url)}: {err.strip()}")

    data = json.loads(proc.stdout or "{}")
    result = StreamProbeResult()
    for stream in data.get("streams", []):
        ctype = stream.get("codec_type")
        if ctype == "video" and result.video_codec is None:
            result.video_codec = stream.get("codec_name")
            result.width = stream.get("width")
            result.height = stream.get("height")
            result.fps = stream.get("avg_frame_rate") or stream.get("r_frame_rate")
            result.pixel_format = stream.get("pix_fmt")
        elif ctype == "audio" and result.audio_codec is None:
            result.audio_codec = stream.get("codec_name")
    return result
