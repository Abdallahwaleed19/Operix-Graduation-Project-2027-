"""
app/services/object_storage_service.py
Tenant-isolated object storage provider supporting Cloudflare R2 / AWS S3 (via boto3 when configured)
with automatic fallback to local tenant-scoped disk directories.

Every object key strictly uses the prefix `f/{factory_id}/{category}/{safe_filename}` to guarantee
cross-tenant storage isolation across multi-tenant deployments.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Any, Dict, Optional
import uuid

from ..core.config import settings
from ..core.errors import OperixException
from ..core.logging import logger

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_CATEGORIES = frozenset({"models", "calibration", "evidence", "reports"})


def sanitize_filename(name: str, default: str = "artifact.bin") -> str:
    base = Path(name or default).name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or default


def build_tenant_storage_key(factory_id: uuid.UUID, category: str, filename: str) -> str:
    cat = (category or "models").strip().lower()
    if cat not in _ALLOWED_CATEGORIES:
        raise OperixException(
            message=f"Invalid storage category '{cat}'.",
            status_code=400,
            error_code="INVALID_STORAGE_CATEGORY",
        )
    safe = sanitize_filename(filename)
    return f"f/{factory_id}/{cat}/{uuid.uuid4().hex[:10]}_{safe}"


class ObjectStorageService:
    """Pluggable R2/S3 + local filesystem object storage with strict factory_id prefix isolation."""

    @staticmethod
    def is_cloud_configured() -> bool:
        provider = (settings.OBJECT_STORAGE_PROVIDER or "local").strip().lower()
        return (
            provider in ("r2", "s3")
            and bool(settings.S3_BUCKET)
            and bool(settings.S3_ACCESS_KEY_ID)
            and bool(settings.S3_SECRET_ACCESS_KEY)
        )

    @staticmethod
    def active_provider() -> str:
        if ObjectStorageService.is_cloud_configured():
            return (settings.OBJECT_STORAGE_PROVIDER or "s3").strip().lower()
        return "local"

    @staticmethod
    def _local_root(category: str) -> Path:
        if category == "models":
            return settings.models_storage_path
        if category == "calibration":
            return settings.calibration_storage_path
        if category == "reports":
            return settings.reports_storage_path
        return settings.evidence_storage_path

    @staticmethod
    def _s3_client():
        import boto3  # type: ignore

        kwargs: Dict[str, Any] = {
            "aws_access_key_id": settings.S3_ACCESS_KEY_ID,
            "aws_secret_access_key": settings.S3_SECRET_ACCESS_KEY,
            "region_name": settings.S3_REGION or "auto",
        }
        if settings.S3_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        return boto3.client("s3", **kwargs)

    @classmethod
    def put_bytes(
        cls,
        *,
        factory_id: uuid.UUID,
        category: str,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> Dict[str, Any]:
        key = build_tenant_storage_key(factory_id, category, filename)
        sha256 = hashlib.sha256(data).hexdigest()
        size_bytes = len(data)

        if cls.is_cloud_configured():
            try:
                client = cls._s3_client()
                client.put_object(
                    Bucket=settings.S3_BUCKET,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                    Metadata={"factory-id": str(factory_id), "sha256": sha256},
                )
                public_url = (
                    f"{settings.S3_PUBLIC_BASE_URL.rstrip('/')}/{key}"
                    if settings.S3_PUBLIC_BASE_URL
                    else f"s3://{settings.S3_BUCKET}/{key}"
                )
                return {
                    "storage_key": key,
                    "provider": cls.active_provider(),
                    "bucket": settings.S3_BUCKET,
                    "sha256": sha256,
                    "size_bytes": size_bytes,
                    "public_url": public_url,
                }
            except Exception as exc:
                logger.warning(
                    "Cloud object storage upload failed (%s); falling back to local tenant disk: %s",
                    cls.active_provider(),
                    exc,
                )

        root = cls._local_root(category)
        rel_parts = Path(key)
        dest = (root / rel_parts).resolve()
        root_resolved = root.resolve()
        if not str(dest).startswith(str(root_resolved)):
            raise OperixException("Unsafe storage path rejected.", status_code=400, error_code="INVALID_PATH")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return {
            "storage_key": key,
            "provider": "local",
            "bucket": None,
            "sha256": sha256,
            "size_bytes": size_bytes,
            "public_url": None,
            "local_path": str(dest),
        }

    @classmethod
    def get_bytes(cls, *, factory_id: uuid.UUID, category: str, storage_key: str) -> Optional[bytes]:
        expected_prefix = f"f/{factory_id}/"
        if not storage_key or not storage_key.startswith(expected_prefix):
            raise OperixException(
                message="Cross-tenant object storage access denied.",
                status_code=403,
                error_code="STORAGE_TENANT_MISMATCH",
            )

        if cls.is_cloud_configured():
            try:
                client = cls._s3_client()
                obj = client.get_object(Bucket=settings.S3_BUCKET, Key=storage_key)
                return obj["Body"].read()
            except Exception:
                pass

        root = cls._local_root(category).resolve()
        path = (root / storage_key).resolve()
        if not str(path).startswith(str(root)) or not path.exists():
            return None
        return path.read_bytes()
