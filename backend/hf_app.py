"""
hf_app.py — Hugging Face Spaces entrypoint for Operix Main Backend.

Starts an embedded localhost Redis server when REDIS_URL points to loopback
(enabling zero-cost WebSocket tickets with no external Redis dependency),
registers a ZeroGPU-compatible Gradio status probe mounted at /ui while keeping
/, /health, /health/live, /docs, /api/v1/*, and /ws/* handled natively by
FastAPI, and serves on port 7860.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import spaces

_ROOT = Path(__file__).resolve().parent
_AI_SERVICES = _ROOT / "ai-services"
for _p in (str(_ROOT), str(_AI_SERVICES)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Ensure writable storage paths inside the Hugging Face Space container (/tmp)
os.environ.setdefault("EVIDENCE_STORAGE_DIR", "/tmp/operix_storage/evidence")
os.environ.setdefault("REPORTS_STORAGE_DIR", "/tmp/operix_storage/reports")
os.environ.setdefault("OPERIX_REPORTS_STORAGE_DIR", "/tmp/operix_storage/reports")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/0")

for _d in (os.environ["EVIDENCE_STORAGE_DIR"], os.environ["REPORTS_STORAGE_DIR"]):
    Path(_d).mkdir(parents=True, exist_ok=True)


def _ensure_embedded_redis() -> None:
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not (
        redis_url.startswith("redis://127.0.0.1")
        or redis_url.startswith("redis://localhost")
    ):
        return
    if not shutil.which("redis-server"):
        print(
            "[operix] redis-server binary not found; assuming Redis is already reachable.",
            flush=True,
        )
        return
    if shutil.which("redis-cli"):
        probe = subprocess.run(
            ["redis-cli", "-h", "127.0.0.1", "-p", "6379", "ping"],
            capture_output=True,
            text=True,
            check=False,
        )
        if "PONG" in (probe.stdout or ""):
            return

    print("[operix] Starting embedded Redis on 127.0.0.1:6379...", flush=True)
    subprocess.Popen(
        [
            "redis-server",
            "--bind", "127.0.0.1",
            "--port", "6379",
            "--save", "",
            "--appendonly", "no",
            "--dir", "/tmp",
            "--logfile", "/tmp/redis.log",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(30):
        if shutil.which("redis-cli"):
            probe = subprocess.run(
                ["redis-cli", "-h", "127.0.0.1", "-p", "6379", "ping"],
                capture_output=True,
                text=True,
                check=False,
            )
            if "PONG" in (probe.stdout or ""):
                print("[operix] Embedded Redis is ready.", flush=True)
                return
        time.sleep(0.2)


_ensure_embedded_redis()

import gradio as gr
import uvicorn
from app.main import app as operix_app


@spaces.GPU
def operix_status_probe(query: str = "ping") -> str:
    return f"Operix Cloud Backend online ({query})"


with gr.Blocks(title="Operix Cloud Backend") as _status_ui:
    gr.Markdown(
        "# Operix — Industrial AI Safety Platform Cloud Backend\n"
        "FastAPI REST API, deterministic rule engine, and real-time WebSocket hub running on **Hugging Face Spaces**.\n\n"
        "- **Health Check:** [`/health`](/health) · [`/health/live`](/health/live)\n"
        "- **Interactive API Docs:** [`/docs`](/docs)\n"
        "- **WebSocket Endpoint:** `/ws/live`\n"
    )
    _probe_in = gr.Textbox(value="ping", label="Status Probe")
    _probe_out = gr.Textbox(label="Response")
    _probe_btn = gr.Button("Check Backend")
    _probe_btn.click(fn=operix_status_probe, inputs=_probe_in, outputs=_probe_out)

app = gr.mount_gradio_app(operix_app, _status_ui, path="/ui", ssr_mode=False)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
