"""Structured logger for OptiWork Edge Agent (redacts URL credentials and bearer/agent secrets)."""
import logging
import re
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


def get_logger(name: str = "optiwork.edge_agent") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(CredentialRedactingFilter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
