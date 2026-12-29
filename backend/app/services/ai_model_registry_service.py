"""
app/services/ai_model_registry_service.py
Service layer for Plug-and-Play Custom AI Model Registry, Handover Manifest Validation (Items 13 & 14),
Per-Camera Model Assignments (Item 10 & 11), and Edge OTA Sync Payload generation (Item 12).
"""
from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.errors import OperixException, ResourceNotFoundException
from ..models.ai_platform import AIModel, CameraModelAssignment
from ..models.operational import Camera
from ..models.tenant import Factory
from .object_storage_service import ObjectStorageService

ALLOWED_FORMATS = {"pt", "onnx", "open_vocab"}
FORBIDDEN_FORMATS = {"engine", "trt", "plan"}
ALLOWED_TASKS = {
    "generic_custom",
    "open_vocab",
    "ppe",
    "fall",
    "fire",
    "product_quality",
    "detect",
    "pose",
    "segment",
    "classify",
}
QUADRO_P620_RECOMMENDED_MAX_BYTES = 80 * 1024 * 1024  # 80 MB (~YOLO n/s variants)
QUADRO_P620_HARD_MAX_BYTES = 250 * 1024 * 1024       # 250 MB hard cap for 4 GB VRAM

_MODEL_KEY_RE = re.compile(r"[^a-z0-9_]+")


def normalize_model_key(raw: str) -> str:
    slug = _MODEL_KEY_RE.sub("_", (raw or "").strip().lower()).strip("_")
    return slug[:60] or f"custom_model_{uuid.uuid4().hex[:6]}"


def validate_handover_manifest(
    *,
    name: str,
    model_format: str,
    task_type: str,
    class_map_json: Optional[Dict[str, Any]] = None,
    open_vocab_prompts: Optional[List[str]] = None,
    file_size_bytes: Optional[int] = None,
    imgsz: int = 640,
    confidence_threshold: float = 0.45,
    iou_threshold: float = 0.50,
    ultralytics_version: Optional[str] = None,
    sha256: Optional[str] = None,
    evaluation_metrics: Optional[Dict[str, Any]] = None,
    hardware_profile: str = "quadro_p620_4gb",
) -> Dict[str, Any]:
    """
    Validates a model package against Operix Axis 4 Handover Standards (Items 13 & 14).
    Explicitly rejects `.engine` TensorRT files built on another GPU and verifies
    Quadro P620 (4 GB VRAM) fit, exact class_map_json, hyperparameters, and metrics.
    """
    fmt = (model_format or "").strip().lower().lstrip(".")
    task = (task_type or "generic_custom").strip().lower()
    class_map = dict(class_map_json or {})
    prompts = [str(p).strip() for p in (open_vocab_prompts or []) if str(p).strip()]
    metrics = dict(evaluation_metrics or {})

    blocking_errors: List[str] = []
    warnings: List[str] = []
    checklist: List[Dict[str, Any]] = []

    # 1. Approved Format Check (Item 13)
    if fmt in FORBIDDEN_FORMATS:
        blocking_errors.append(
            f"Format '.{fmt}' is strictly rejected: TensorRT engines are locked to the export machine's GPU/CUDA version. "
            "Deliver portable '.pt' (Ultralytics YOLO n/s) or '.onnx' weights instead."
        )
        checklist.append({"item": "approved_format", "passed": False, "detail": f"Forbidden format '.{fmt}'"})
    elif fmt not in ALLOWED_FORMATS:
        blocking_errors.append(f"Unsupported model format '{fmt}'. Allowed: .pt, .onnx, or open_vocab.")
        checklist.append({"item": "approved_format", "passed": False, "detail": f"Unsupported format '{fmt}'"})
    else:
        checklist.append({"item": "approved_format", "passed": True, "detail": f"Portable format '{fmt}' verified"})

    # 2. Quadro P620 4 GB VRAM Hardware Fit (Item 13)
    hw_ok = True
    hw_detail = f"Compatible with {hardware_profile} (imgsz={imgsz})"
    if imgsz > 1280:
        warnings.append(f"imgsz={imgsz} is high for Quadro P620 (4 GB VRAM); 640 is recommended for real-time multi-camera FPS.")
    if file_size_bytes is not None:
        mb = file_size_bytes / (1024 * 1024)
        if hardware_profile == "quadro_p620_4gb" and file_size_bytes > QUADRO_P620_HARD_MAX_BYTES:
            hw_ok = False
            blocking_errors.append(
                f"Model weights ({mb:.1f} MB) exceed Quadro P620 4 GB VRAM hard cap (250 MB). Use YOLOv8/YOLO11/YOLO26 'n' or 's' variants."
            )
            hw_detail = f"Too large ({mb:.1f} MB > 250 MB limit)"
        elif file_size_bytes > QUADRO_P620_RECOMMENDED_MAX_BYTES:
            warnings.append(f"Model weights ({mb:.1f} MB) exceed recommended 80 MB budget for multi-model GPU concurrency.")
            hw_detail = f"Heavy weights ({mb:.1f} MB — consider 'n' or 's' variant)"
        else:
            hw_detail = f"Optimal lightweight footprint ({mb:.1f} MB for {hardware_profile})"
    checklist.append({"item": "hardware_vram_fit", "passed": hw_ok, "detail": hw_detail})

    # 3. Task Specification (Item 14)
    task_ok = task in ALLOWED_TASKS
    if not task_ok:
        blocking_errors.append(f"Unknown task_type '{task}'. Supported: {sorted(ALLOWED_TASKS)}.")
    checklist.append({"item": "task_specification", "passed": task_ok, "detail": f"Task: {task}"})

    # 4. Exact Class Map / Open-Vocab Prompts (Item 14)
    has_mapping = bool(class_map) or (task == "open_vocab" and bool(prompts)) or (fmt == "open_vocab" and bool(prompts))
    if not has_mapping:
        warnings.append(
            "No class_map_json or open_vocab_prompts defined yet. Define violation (red) vs safe (green) classes before activating on live cameras."
        )
    checklist.append({
        "item": "class_map_defined",
        "passed": has_mapping,
        "detail": (
            f"{len(class_map)} mapped class(es)"
            if class_map
            else f"{len(prompts)} open-vocabulary prompt(s)"
            if prompts
            else "Missing class mapping"
        ),
    })

    # 5. Inference Hyperparameters (Item 14)
    hyper_ok = (0.0 <= confidence_threshold <= 1.0) and (0.0 <= iou_threshold <= 1.0) and (160 <= imgsz <= 2048)
    if not hyper_ok:
        blocking_errors.append("Invalid inference hyperparameters (conf/iou must be in [0,1], imgsz in [160,2048]).")
    checklist.append({
        "item": "inference_hyperparameters",
        "passed": hyper_ok,
        "detail": f"imgsz={imgsz}, conf={confidence_threshold}, iou={iou_threshold}",
    })

    # 6. Framework Version & SHA-256 Integrity (Item 12 & 14)
    has_ver_or_sha = bool(ultralytics_version) or bool(sha256) or fmt == "open_vocab"
    if not ultralytics_version:
        warnings.append("ultralytics_version not specified (e.g. '8.3.0'). Recording it prevents Edge runtime drift.")
    checklist.append({
        "item": "integrity_and_runtime_version",
        "passed": has_ver_or_sha,
        "detail": f"ultralytics={ultralytics_version or 'unspecified'}, sha256={'present' if sha256 else 'pending'}",
    })

    # 7. Evaluation Metrics & Test Sample Verification (Item 14)
    has_metrics = any(k in metrics for k in ("map50", "mAP50", "precision", "recall", "f1"))
    if not has_metrics:
        warnings.append("Evaluation metrics (mAP@50, Precision, Recall) not attached yet.")
    checklist.append({
        "item": "evaluation_metrics_attached",
        "passed": has_metrics,
        "detail": (
            f"mAP@50={metrics.get('map50', metrics.get('mAP50', 'N/A'))}, "
            f"P={metrics.get('precision', 'N/A')}, R={metrics.get('recall', 'N/A')}"
            if has_metrics
            else "Attach validation metrics before production rollout"
        ),
    })

    passed_count = sum(1 for c in checklist if c["passed"])
    return {
        "model_name": name,
        "passed": len(blocking_errors) == 0,
        "production_ready": len(blocking_errors) == 0 and passed_count >= 5,
        "score": round((passed_count / len(checklist)) * 100),
        "blocking_errors": blocking_errors,
        "warnings": warnings,
        "checklist": checklist,
    }


class AIModelRegistryService:
    """Tenant-scoped CRUD, upload, per-camera assignment, and Edge OTA sync."""

    @staticmethod
    def _enforce_model_quota(db: Session, factory_id: uuid.UUID) -> None:
        factory = db.execute(select(Factory).where(Factory.id == factory_id)).scalar_one_or_none()
        max_models = int(getattr(factory, "max_models", 10) or 10) if factory else 10
        current_count = int(
            db.execute(
                select(func.count()).select_from(AIModel).where(
                    AIModel.factory_id == factory_id,
                    AIModel.status != "archived",
                )
            ).scalar_one()
        )
        if current_count >= max_models:
            raise OperixException(
                message=f"Subscription AI model quota reached ({current_count}/{max_models}). Upgrade your plan in Settings to register more models.",
                status_code=402,
                error_code="MODEL_QUOTA_EXCEEDED",
            )

    @classmethod
    def list_models(cls, db: Session, factory_id: uuid.UUID, active_only: bool = False) -> Tuple[List[AIModel], int]:
        stmt = select(AIModel).where(AIModel.factory_id == factory_id)
        if active_only:
            stmt = stmt.where(AIModel.is_active.is_(True))
        stmt = stmt.order_by(AIModel.created_at.desc())
        items = list(db.execute(stmt).scalars().all())
        return items, len(items)

    @classmethod
    def get_model(cls, db: Session, factory_id: uuid.UUID, model_id: uuid.UUID) -> AIModel:
        model = db.execute(
            select(AIModel).where(AIModel.factory_id == factory_id, AIModel.id == model_id)
        ).scalar_one_or_none()
        if model is None:
            raise ResourceNotFoundException("AIModel", model_id)
        return model

    @classmethod
    def create_model(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        created_by: Optional[uuid.UUID],
        payload: Dict[str, Any],
    ) -> AIModel:
        cls._enforce_model_quota(db, factory_id)

        name = str(payload.get("name") or "").strip()
        if not name:
            raise OperixException("Model name is required.", status_code=422, error_code="INVALID_MODEL_NAME")

        model_format = str(payload.get("model_format") or "pt").strip().lower().lstrip(".")
        task_type = str(payload.get("task_type") or ("open_vocab" if model_format == "open_vocab" else "generic_custom")).strip().lower()
        provider_type = str(
            payload.get("provider_type")
            or ("open_vocab" if (task_type == "open_vocab" or model_format == "open_vocab") else "ultralytics")
        ).strip().lower()
        imgsz = int(payload.get("imgsz") or 640)
        conf = float(payload.get("confidence_threshold") if payload.get("confidence_threshold") is not None else 0.45)
        iou = float(payload.get("iou_threshold") if payload.get("iou_threshold") is not None else 0.50)
        target_fps = float(payload.get("target_fps") if payload.get("target_fps") is not None else 3.0)
        hardware_profile = str(payload.get("hardware_profile") or "quadro_p620_4gb")

        validation = validate_handover_manifest(
            name=name,
            model_format=model_format,
            task_type=task_type,
            class_map_json=payload.get("class_map_json"),
            open_vocab_prompts=payload.get("open_vocab_prompts"),
            file_size_bytes=payload.get("file_size_bytes"),
            imgsz=imgsz,
            confidence_threshold=conf,
            iou_threshold=iou,
            ultralytics_version=payload.get("ultralytics_version"),
            sha256=payload.get("sha256"),
            evaluation_metrics=payload.get("evaluation_metrics"),
            hardware_profile=hardware_profile,
        )
        if not validation["passed"]:
            raise OperixException(
                message=" | ".join(validation["blocking_errors"]),
                status_code=422,
                error_code="MODEL_HANDOVER_VALIDATION_FAILED",
            )

        model_key = normalize_model_key(payload.get("model_key") or name)
        version = str(payload.get("version") or "1.0.0").strip()

        existing = db.execute(
            select(AIModel).where(
                AIModel.factory_id == factory_id,
                AIModel.model_key == model_key,
                AIModel.version == version,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise OperixException(
                message=f"Model '{model_key}' version '{version}' already exists for this factory.",
                status_code=409,
                error_code="MODEL_VERSION_EXISTS",
            )

        model = AIModel(
            factory_id=factory_id,
            name=name,
            model_key=model_key,
            version=version,
            task_type=task_type,
            provider_type=provider_type,
            model_format=model_format,
            weights_url=payload.get("weights_url"),
            weights_storage_key=payload.get("weights_storage_key"),
            sha256=payload.get("sha256"),
            file_size_bytes=payload.get("file_size_bytes"),
            confidence_threshold=conf,
            iou_threshold=iou,
            imgsz=imgsz,
            target_fps=target_fps,
            ultralytics_version=payload.get("ultralytics_version"),
            class_map_json=dict(payload.get("class_map_json") or {}),
            open_vocab_prompts=payload.get("open_vocab_prompts"),
            evaluation_metrics=payload.get("evaluation_metrics"),
            handover_checklist=validation,
            hardware_profile=hardware_profile,
            status="ready",
            is_active=bool(payload.get("is_active", True)),
            created_by=created_by,
        )
        db.add(model)
        db.flush()
        db.refresh(model)
        return model

    @classmethod
    def upload_model_weights(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        created_by: Optional[uuid.UUID],
        filename: str,
        raw_bytes: bytes,
        metadata: Dict[str, Any],
    ) -> AIModel:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
        if ext in FORBIDDEN_FORMATS:
            raise OperixException(
                message=f"File extension '.{ext}' is rejected. Export portable '.pt' (Ultralytics) or '.onnx' weights instead of '.engine'.",
                status_code=422,
                error_code="FORBIDDEN_MODEL_FORMAT",
            )
        if ext not in ("pt", "onnx"):
            raise OperixException(
                message="Only '.pt' (Ultralytics YOLO) and '.onnx' weight files are supported for upload.",
                status_code=422,
                error_code="UNSUPPORTED_MODEL_FORMAT",
            )
        if not raw_bytes:
            raise OperixException("Uploaded weights file is empty.", status_code=422, error_code="EMPTY_MODEL_FILE")

        stored = ObjectStorageService.put_bytes(
            factory_id=factory_id,
            category="models",
            filename=filename,
            data=raw_bytes,
            content_type="application/octet-stream",
        )
        payload = dict(metadata)
        payload["model_format"] = ext
        payload["sha256"] = stored["sha256"]
        payload["file_size_bytes"] = stored["size_bytes"]
        payload["weights_storage_key"] = stored["storage_key"]
        if stored.get("public_url"):
            payload["weights_url"] = stored["public_url"]

        model = cls.create_model(db, factory_id=factory_id, created_by=created_by, payload=payload)
        if not model.weights_url:
            model.weights_url = f"/api/v1/edge/models/{model.id}/weights"
            db.flush()
            db.refresh(model)
        return model

    @classmethod
    def update_model(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        model_id: uuid.UUID,
        updates: Dict[str, Any],
    ) -> AIModel:
        model = cls.get_model(db, factory_id, model_id)
        allowed_fields = {
            "name",
            "confidence_threshold",
            "iou_threshold",
            "imgsz",
            "target_fps",
            "ultralytics_version",
            "class_map_json",
            "open_vocab_prompts",
            "evaluation_metrics",
            "status",
            "is_active",
            "weights_url",
        }
        for field, value in updates.items():
            if field in allowed_fields and value is not None:
                setattr(model, field, value)
        model.handover_checklist = validate_handover_manifest(
            name=model.name,
            model_format=model.model_format,
            task_type=model.task_type,
            class_map_json=model.class_map_json,
            open_vocab_prompts=model.open_vocab_prompts,
            file_size_bytes=model.file_size_bytes,
            imgsz=model.imgsz,
            confidence_threshold=model.confidence_threshold,
            iou_threshold=model.iou_threshold,
            ultralytics_version=model.ultralytics_version,
            sha256=model.sha256,
            evaluation_metrics=model.evaluation_metrics,
            hardware_profile=model.hardware_profile,
        )
        model.updated_at = datetime.now(timezone.utc)
        db.flush()
        db.refresh(model)
        return model

    @classmethod
    def delete_model(cls, db: Session, factory_id: uuid.UUID, model_id: uuid.UUID) -> None:
        model = cls.get_model(db, factory_id, model_id)
        db.delete(model)
        db.flush()

    @classmethod
    def get_camera_assignments(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        camera_id: uuid.UUID,
    ) -> List[Dict[str, Any]]:
        cam = db.execute(
            select(Camera).where(Camera.factory_id == factory_id, Camera.id == camera_id)
        ).scalar_one_or_none()
        if cam is None:
            raise ResourceNotFoundException("Camera", camera_id)

        models, _ = cls.list_models(db, factory_id)
        existing = {
            row.model_id: row
            for row in db.execute(
                select(CameraModelAssignment).where(
                    CameraModelAssignment.factory_id == factory_id,
                    CameraModelAssignment.camera_id == camera_id,
                )
            ).scalars().all()
        }
        out: List[Dict[str, Any]] = []
        for m in models:
            assign = existing.get(m.id)
            out.append({
                "model_id": str(m.id),
                "model_key": m.model_key,
                "name": m.name,
                "version": m.version,
                "task_type": m.task_type,
                "model_format": m.model_format,
                "is_active": m.is_active,
                "assigned": bool(assign and assign.is_enabled),
                "confidence_override": assign.confidence_override if assign else None,
                "target_fps_override": assign.target_fps_override if assign else None,
                "open_vocab_override": assign.open_vocab_override if assign else None,
            })
        return out

    @classmethod
    def set_camera_assignments(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        camera_id: uuid.UUID,
        assigned_by: Optional[uuid.UUID],
        items: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        cam = db.execute(
            select(Camera).where(Camera.factory_id == factory_id, Camera.id == camera_id)
        ).scalar_one_or_none()
        if cam is None:
            raise ResourceNotFoundException("Camera", camera_id)

        # Validate every requested model_id belongs to this factory
        valid_models = {
            m.id: m
            for m in db.execute(select(AIModel).where(AIModel.factory_id == factory_id)).scalars().all()
        }

        existing_rows = {
            row.model_id: row
            for row in db.execute(
                select(CameraModelAssignment).where(
                    CameraModelAssignment.factory_id == factory_id,
                    CameraModelAssignment.camera_id == camera_id,
                )
            ).scalars().all()
        }

        requested_ids = set()
        for item in items:
            mid = uuid.UUID(str(item["model_id"]))
            if mid not in valid_models:
                raise ResourceNotFoundException("AIModel", mid)
            is_enabled = bool(item.get("is_enabled", True))
            requested_ids.add(mid)
            if mid in existing_rows:
                row = existing_rows[mid]
                row.is_enabled = is_enabled
                row.confidence_override = item.get("confidence_override")
                row.target_fps_override = item.get("target_fps_override")
                row.open_vocab_override = item.get("open_vocab_override")
                row.assigned_by = assigned_by
            else:
                db.add(
                    CameraModelAssignment(
                        factory_id=factory_id,
                        camera_id=camera_id,
                        model_id=mid,
                        is_enabled=is_enabled,
                        confidence_override=item.get("confidence_override"),
                        target_fps_override=item.get("target_fps_override"),
                        open_vocab_override=item.get("open_vocab_override"),
                        assigned_by=assigned_by,
                    )
                )

        # Disable assignments omitted from the submitted checkbox list
        for mid, row in existing_rows.items():
            if mid not in requested_ids:
                row.is_enabled = False

        db.flush()
        return cls.get_camera_assignments(db, factory_id=factory_id, camera_id=camera_id)

    @classmethod
    def build_edge_ota_sync_payload(cls, db: Session, factory_id: uuid.UUID) -> Dict[str, Any]:
        """Build the OTA manifest consumed by EdgeAgent (`GET /api/v1/edge/models/sync`)."""
        models, _ = cls.list_models(db, factory_id, active_only=True)
        model_key_by_id = {m.id: m.model_key for m in models}

        assignments = db.execute(
            select(CameraModelAssignment).where(
                CameraModelAssignment.factory_id == factory_id,
                CameraModelAssignment.is_enabled.is_(True),
            )
        ).scalars().all()

        camera_assignments: Dict[str, List[str]] = {}
        for a in assignments:
            key = model_key_by_id.get(a.model_id)
            if key:
                camera_assignments.setdefault(str(a.camera_id), []).append(key)

        return {
            "factory_id": str(factory_id),
            "synced_at": datetime.now(timezone.utc).isoformat(),
            "models": [
                {
                    "id": str(m.id),
                    "name": m.name,
                    "model_key": m.model_key,
                    "version": m.version,
                    "task_type": m.task_type,
                    "provider_type": m.provider_type,
                    "model_format": m.model_format,
                    "weights_url": m.weights_url or (f"/api/v1/edge/models/{m.id}/weights" if m.weights_storage_key else ""),
                    "sha256": m.sha256,
                    "confidence_threshold": m.confidence_threshold,
                    "iou_threshold": m.iou_threshold,
                    "imgsz": m.imgsz,
                    "target_fps": m.target_fps,
                    "class_map_json": m.class_map_json or {},
                    "open_vocab_prompts": m.open_vocab_prompts or [],
                    "hardware_profile": m.hardware_profile,
                    "is_active": m.is_active,
                }
                for m in models
            ],
            "camera_assignments": camera_assignments,
        }
