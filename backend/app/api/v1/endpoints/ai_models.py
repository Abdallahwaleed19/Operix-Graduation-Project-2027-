"""
app/api/v1/endpoints/ai_models.py
REST API for AI Models Hub:
  - Plug-and-Play Custom AI Models (.pt / .onnx / open_vocab)
  - Axis 4 Handover Checklist & Format Validator (.engine rejection + Quadro P620 VRAM budget)
  - Per-Camera Model Assignments (checkbox toggles)
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ....core.security import AuthorizationException
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.ai_model_registry_service import (
    AIModelRegistryService,
    validate_handover_manifest,
)
from ....services.object_storage_service import ObjectStorageService
from ...deps import AuthenticatedUser, get_authenticated_tenant_db, get_current_user_context

router = APIRouter(prefix="/ai-models", tags=["AI Models Hub"])

_WRITE_ROLES = frozenset({"safety_supervisor", "factory_manager", "factory_admin", "platform_admin"})


def _require_writer(user: AuthenticatedUser) -> None:
    if (user.role or "").strip().lower() not in _WRITE_ROLES:
        raise AuthorizationException("Insufficient permissions to manage AI models.", error_code="INSUFFICIENT_PERMISSIONS")


class HandoverValidateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=140)
    model_format: str = Field(default="pt")
    task_type: str = Field(default="generic_custom")
    class_map_json: Optional[Dict[str, Any]] = None
    open_vocab_prompts: Optional[List[str]] = None
    file_size_bytes: Optional[int] = None
    imgsz: int = Field(default=640, ge=160, le=2048)
    confidence_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    iou_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    ultralytics_version: Optional[str] = None
    sha256: Optional[str] = None
    evaluation_metrics: Optional[Dict[str, Any]] = None
    hardware_profile: str = Field(default="quadro_p620_4gb")


class AIModelCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=140)
    model_key: Optional[str] = Field(default=None, max_length=80)
    version: str = Field(default="1.0.0", max_length=40)
    task_type: str = Field(default="generic_custom")
    provider_type: Optional[str] = None
    model_format: str = Field(default="pt")
    weights_url: Optional[str] = None
    sha256: Optional[str] = None
    file_size_bytes: Optional[int] = None
    confidence_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    iou_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    imgsz: int = Field(default=640, ge=160, le=2048)
    target_fps: float = Field(default=3.0, gt=0.0, le=60.0)
    ultralytics_version: Optional[str] = None
    class_map_json: Dict[str, Any] = Field(default_factory=dict)
    open_vocab_prompts: Optional[List[str]] = None
    evaluation_metrics: Optional[Dict[str, Any]] = None
    hardware_profile: str = Field(default="quadro_p620_4gb")
    is_active: bool = True


class AIModelUpdateRequest(BaseModel):
    name: Optional[str] = None
    confidence_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    iou_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    imgsz: Optional[int] = Field(default=None, ge=160, le=2048)
    target_fps: Optional[float] = Field(default=None, gt=0.0, le=60.0)
    ultralytics_version: Optional[str] = None
    class_map_json: Optional[Dict[str, Any]] = None
    open_vocab_prompts: Optional[List[str]] = None
    evaluation_metrics: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    is_active: Optional[bool] = None
    weights_url: Optional[str] = None


class CameraAssignmentItem(BaseModel):
    model_id: uuid.UUID
    is_enabled: bool = True
    confidence_override: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    target_fps_override: Optional[float] = Field(default=None, gt=0.0, le=60.0)
    open_vocab_override: Optional[List[str]] = None


class CameraAssignmentsUpdateRequest(BaseModel):
    assignments: List[CameraAssignmentItem] = Field(default_factory=list)


def _serialize_model(m: Any) -> Dict[str, Any]:
    return {
        "id": str(m.id),
        "factory_id": str(m.factory_id),
        "name": m.name,
        "model_key": m.model_key,
        "version": m.version,
        "task_type": m.task_type,
        "provider_type": m.provider_type,
        "model_format": m.model_format,
        "weights_url": m.weights_url,
        "sha256": m.sha256,
        "file_size_bytes": m.file_size_bytes,
        "confidence_threshold": m.confidence_threshold,
        "iou_threshold": m.iou_threshold,
        "imgsz": m.imgsz,
        "target_fps": m.target_fps,
        "ultralytics_version": m.ultralytics_version,
        "class_map_json": m.class_map_json or {},
        "open_vocab_prompts": m.open_vocab_prompts or [],
        "evaluation_metrics": m.evaluation_metrics or {},
        "handover_checklist": m.handover_checklist or {},
        "hardware_profile": m.hardware_profile,
        "status": m.status,
        "is_active": m.is_active,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


@router.post("/validate-handover", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def validate_model_handover(
    req: HandoverValidateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
) -> APIResponse[dict]:
    report = validate_handover_manifest(**req.model_dump())
    return APIResponse(status="success", data=report, meta=APIResponseMeta(factory_id=user.factory_id))


@router.get("", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def list_ai_models(
    active_only: bool = False,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    items, total = AIModelRegistryService.list_models(db, user.factory_id, active_only=active_only)
    return APIResponse(
        status="success",
        data={
            "items": [_serialize_model(m) for m in items],
            "total": total,
            "storage_provider": ObjectStorageService.active_provider(),
            "approved_formats": ["pt", "onnx", "open_vocab"],
            "rejected_formats": ["engine", "trt"],
        },
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post("", response_model=APIResponse[dict], status_code=status.HTTP_201_CREATED)
def register_ai_model(
    req: AIModelCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    model = AIModelRegistryService.create_model(
        db,
        factory_id=user.factory_id,
        created_by=user.user_id,
        payload=req.model_dump(),
    )
    return APIResponse(status="success", data=_serialize_model(model), meta=APIResponseMeta(factory_id=user.factory_id))


@router.post("/upload", response_model=APIResponse[dict], status_code=status.HTTP_201_CREATED)
async def upload_ai_model_weights(
    file: UploadFile = File(...),
    name: str = Form(...),
    version: str = Form("1.0.0"),
    task_type: str = Form("generic_custom"),
    confidence_threshold: float = Form(0.45),
    iou_threshold: float = Form(0.50),
    imgsz: int = Form(640),
    target_fps: float = Form(3.0),
    ultralytics_version: Optional[str] = Form(None),
    class_map_json: str = Form("{}"),
    evaluation_metrics: str = Form("{}"),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    raw = await file.read()
    try:
        parsed_class_map = json.loads(class_map_json or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="class_map_json must be valid JSON.") from exc
    try:
        parsed_metrics = json.loads(evaluation_metrics or "{}")
    except json.JSONDecodeError:
        parsed_metrics = {}

    model = AIModelRegistryService.upload_model_weights(
        db,
        factory_id=user.factory_id,
        created_by=user.user_id,
        filename=file.filename or "weights.pt",
        raw_bytes=raw,
        metadata={
            "name": name,
            "version": version,
            "task_type": task_type,
            "confidence_threshold": confidence_threshold,
            "iou_threshold": iou_threshold,
            "imgsz": imgsz,
            "target_fps": target_fps,
            "ultralytics_version": ultralytics_version,
            "class_map_json": parsed_class_map,
            "evaluation_metrics": parsed_metrics,
        },
    )
    return APIResponse(status="success", data=_serialize_model(model), meta=APIResponseMeta(factory_id=user.factory_id))


@router.get("/{model_id}/weights", status_code=status.HTTP_200_OK)
def download_ai_model_weights(
    model_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> Response:
    model = AIModelRegistryService.get_model(db, user.factory_id, model_id)
    if not model.weights_storage_key:
        raise HTTPException(status_code=404, detail="No uploaded weights stored for this model.")
    data = ObjectStorageService.get_bytes(
        factory_id=user.factory_id,
        category="models",
        storage_key=model.weights_storage_key,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Weights binary not found in storage.")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{model.model_key}_{model.version}.{model.model_format}"'},
    )


@router.patch("/{model_id}", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def update_ai_model(
    model_id: uuid.UUID,
    req: AIModelUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    model = AIModelRegistryService.update_model(
        db,
        factory_id=user.factory_id,
        model_id=model_id,
        updates=req.model_dump(exclude_unset=True),
    )
    return APIResponse(status="success", data=_serialize_model(model), meta=APIResponseMeta(factory_id=user.factory_id))


@router.delete("/{model_id}", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def delete_ai_model(
    model_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    AIModelRegistryService.delete_model(db, user.factory_id, model_id)
    return APIResponse(status="success", data={"deleted": True, "model_id": str(model_id)}, meta=APIResponseMeta(factory_id=user.factory_id))


@router.get("/cameras/{camera_id}/assignments", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def get_camera_model_assignments(
    camera_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    items = AIModelRegistryService.get_camera_assignments(db, factory_id=user.factory_id, camera_id=camera_id)
    return APIResponse(
        status="success",
        data={"camera_id": str(camera_id), "items": items},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.put("/cameras/{camera_id}/assignments", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def save_camera_model_assignments(
    camera_id: uuid.UUID,
    req: CameraAssignmentsUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    items = AIModelRegistryService.set_camera_assignments(
        db,
        factory_id=user.factory_id,
        camera_id=camera_id,
        assigned_by=user.user_id,
        items=[a.model_dump() for a in req.assignments],
    )
    return APIResponse(
        status="success",
        data={"camera_id": str(camera_id), "items": items},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
