"""Structured logger for OptiWork Edge Agent (redacts URL credentials and bearer/agent secrets)."""
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sys
from typing import Any

_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s]+)@")
_AGENT_KEY_RE = re.compile(r"opx_edge_[A-Za-z0-9_-]{8,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._-]{12,}", re.IGNORECASE)
_HEADER_KEY_RE = re.compile(r"(X-Agent-Key['\"\s:=]+)([^\s,'\"\}]+)", re.IGNORECASE)


def _redact_text(text: str) -> str:
    masked = _CRED_RE.sub(r"\1***:***@", text)
    masked = _AGENT_KEY_RE.sub("opx_edge_[REDACTED]", masked)
    masked = _BEARER_RE.sub(r"\1[REDACTED]", masked)
    masked = _HEADER_KEY_RE.sub(r"\1[REDACTED]", masked)
    return masked


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, tuple):
        return tuple(_redact_value(v) for v in value)
    if isinstance(value, list):
        return [_redact_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _redact_value(v) for k, v in value.items()}
    return value


class CredentialRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact_text(record.msg)
        if record.args:
            record.args = _redact_value(record.args)
        return True


def _configure_root_file_handler(formatter: logging.Formatter) -> None:
    """Attach one shared rotating log file handler on the parent optiwork.edge_agent logger."""
    root_edge = logging.getLogger("optiwork.edge_agent")
    if any(isinstance(h, RotatingFileHandler) for h in root_edge.handlers):
        return
    log_path_raw = os.getenv("EDGE_LOG_FILE", "").strip()
    if not log_path_raw and (sys.stderr is None or os.getenv("EDGE_BACKGROUND_LOG", "").lower() in ("1", "true", "yes")):
        log_path_raw = str(Path(__file__).resolve().parents[2] / ".edge_agent.log")
    if not log_path_raw:
        return
    try:
        log_path = Path(log_path_raw)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            log_path,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        fh.setFormatter(formatter)
        fh.addFilter(CredentialRedactingFilter())
        root_edge.addHandler(fh)
    except OSError:
        pass


def get_logger(name: str = "optiwork.edge_agent") -> logging.Logger:
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
    )
    _configure_root_file_handler(formatter)
    logger = logging.getLogger(name)
    if not logger.handlers:
        if sys.stderr is not None:
            handler = logging.StreamHandler()
            handler.setFormatter(formatter)
            handler.addFilter(CredentialRedactingFilter())
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
