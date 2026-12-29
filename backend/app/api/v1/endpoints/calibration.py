"""
app/api/v1/endpoints/calibration.py
REST API for AI Calibration Studio (Item 6) & Per-Factory Replay Fine-Tuning + Quality Gate (Item 7).
"""
from __future__ import annotations

import base64
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ....core.security import AuthorizationException
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.calibration_service import CalibrationService
from ...deps import AuthenticatedUser, get_authenticated_tenant_db, get_current_user_context

router = APIRouter(prefix="/calibration", tags=["AI Calibration Studio & Replay Fine-Tuning"])

_WRITE_ROLES = frozenset({"safety_supervisor", "factory_manager", "factory_admin", "platform_admin"})


def _require_writer(user: AuthenticatedUser) -> None:
    if (user.role or "").strip().lower() not in _WRITE_ROLES:
        raise AuthorizationException("Insufficient permissions for AI calibration studio.", error_code="INSUFFICIENT_PERMISSIONS")


class SampleCreateJSONRequest(BaseModel):
    source_type: str = Field(default="live_capture")
    filename: Optional[str] = "live_capture.jpg"
    camera_id: Optional[uuid.UUID] = None
    preview_data_url: Optional[str] = None
    target_prompts: List[str] = Field(default_factory=list)


class SampleReviewRequest(BaseModel):
    review_status: str = Field(..., description="'approved' | 'rejected' | 'pending_review'")
    reviewed_labels: Optional[List[Dict[str, Any]]] = None


class TrainingJobCreateRequest(BaseModel):
    target_model_name: str = Field(..., min_length=2, max_length=120)
    target_version: str = Field(default="1.0.1", max_length=40)
    base_model_id: Optional[uuid.UUID] = None
    compute_target: str = Field(default="serverless_gpu", description="'serverless_gpu' | 'edge_local'")
    replay_ratio: float = Field(default=0.30, ge=0.0, le=0.90)
    epochs: int = Field(default=25, ge=1, le=300)
    baseline_map50: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class QualityGateEvaluateRequest(BaseModel):
    candidate_map50: float = Field(..., ge=0.0, le=1.0)
    precision: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    recall: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weights_url: Optional[str] = None
    sha256: Optional[str] = None


def _serialize_sample(s: Any) -> Dict[str, Any]:
    return {
        "id": str(s.id),
        "factory_id": str(s.factory_id),
        "camera_id": str(s.camera_id) if s.camera_id else None,
        "source_type": s.source_type,
        "filename": s.filename,
        "content_type": s.content_type,
        "storage_key": s.storage_key,
        "preview_data_url": s.preview_data_url,
        "target_prompts": s.target_prompts or [],
        "auto_labels": s.auto_labels or [],
        "reviewed_labels": s.reviewed_labels,
        "avg_confidence": s.avg_confidence,
        "needs_active_review": s.needs_active_review,
        "review_status": s.review_status,
        "is_hard_negative": s.is_hard_negative,
        "incident_id": str(s.incident_id) if s.incident_id else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
    }


def _serialize_job(j: Any) -> Dict[str, Any]:
    return {
        "id": str(j.id),
        "factory_id": str(j.factory_id),
        "base_model_id": str(j.base_model_id) if j.base_model_id else None,
        "target_model_name": j.target_model_name,
        "target_version": j.target_version,
        "compute_target": j.compute_target,
        "compute_provider": j.compute_provider,
        "replay_ratio": j.replay_ratio,
        "epochs": j.epochs,
        "sample_count": j.sample_count,
        "hard_negative_count": j.hard_negative_count,
        "baseline_map50": j.baseline_map50,
        "candidate_map50": j.candidate_map50,
        "quality_gate_passed": j.quality_gate_passed,
        "promotion_decision": j.promotion_decision,
        "status": j.status,
        "metrics_json": j.metrics_json or {},
        "external_job_ref": j.external_job_ref,
        "resulting_model_id": str(j.resulting_model_id) if j.resulting_model_id else None,
        "created_at": j.created_at.isoformat() if j.created_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
    }


@router.post("/samples/upload", response_model=APIResponse[dict], status_code=status.HTTP_201_CREATED)
async def upload_calibration_sample(
    file: UploadFile = File(...),
    target_prompts: str = Form(""),
    camera_id: Optional[str] = Form(None),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    raw = await file.read()
    ctype = file.content_type or "image/jpeg"
    source_type = "upload_video" if ctype.startswith("video/") else "upload_image"
    prompts = [p.strip() for p in (target_prompts or "").split(",") if p.strip()]
    preview_url: Optional[str] = None
    if ctype.startswith("image/") and len(raw) <= 180_000:
        preview_url = f"data:{ctype};base64,{base64.b64encode(raw).decode('ascii')}"
    cam_uuid = uuid.UUID(camera_id) if camera_id else None

    sample = CalibrationService.create_sample(
        db,
        factory_id=user.factory_id,
        uploaded_by=user.user_id,
        source_type=source_type,
        filename=file.filename or "sample.jpg",
        content_type=ctype,
        raw_bytes=raw,
        preview_data_url=preview_url,
        camera_id=cam_uuid,
        target_prompts=prompts,
    )
    return APIResponse(status="success", data=_serialize_sample(sample), meta=APIResponseMeta(factory_id=user.factory_id))


@router.post("/samples", response_model=APIResponse[dict], status_code=status.HTTP_201_CREATED)
def create_calibration_sample_json(
    req: SampleCreateJSONRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    sample = CalibrationService.create_sample(
        db,
        factory_id=user.factory_id,
        uploaded_by=user.user_id,
        source_type=req.source_type,
        filename=req.filename,
        content_type="image/jpeg",
        raw_bytes=None,
        preview_data_url=req.preview_data_url,
        camera_id=req.camera_id,
        target_prompts=req.target_prompts,
    )
    return APIResponse(status="success", data=_serialize_sample(sample), meta=APIResponseMeta(factory_id=user.factory_id))


@router.get("/samples", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def list_calibration_samples(
    review_status: Optional[str] = Query(default=None),
    active_learning_only: bool = Query(default=False),
    hard_negatives_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=200),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    res = CalibrationService.list_samples(
        db,
        factory_id=user.factory_id,
        review_status=review_status,
        active_learning_only=active_learning_only,
        hard_negatives_only=hard_negatives_only,
        limit=limit,
    )
    return APIResponse(
        status="success",
        data={
            "items": [_serialize_sample(s) for s in res["items"]],
            "summary": res["summary"],
        },
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch("/samples/{sample_id}/review", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def review_calibration_sample(
    sample_id: uuid.UUID,
    req: SampleReviewRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    sample = CalibrationService.review_sample(
        db,
        factory_id=user.factory_id,
        sample_id=sample_id,
        reviewer_id=user.user_id,
        review_status=req.review_status,
        reviewed_labels=req.reviewed_labels,
    )
    return APIResponse(status="success", data=_serialize_sample(sample), meta=APIResponseMeta(factory_id=user.factory_id))


@router.delete("/samples/{sample_id}", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def delete_calibration_sample(
    sample_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    CalibrationService.delete_sample(db, user.factory_id, sample_id)
    return APIResponse(status="success", data={"deleted": True, "sample_id": str(sample_id)}, meta=APIResponseMeta(factory_id=user.factory_id))


@router.post("/training-jobs", response_model=APIResponse[dict], status_code=status.HTTP_201_CREATED)
def start_replay_training_job(
    req: TrainingJobCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    job = CalibrationService.start_training_job(
        db,
        factory_id=user.factory_id,
        created_by=user.user_id,
        **req.model_dump(),
    )
    return APIResponse(status="success", data=_serialize_job(job), meta=APIResponseMeta(factory_id=user.factory_id))


@router.get("/training-jobs", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def list_replay_training_jobs(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    jobs = CalibrationService.list_training_jobs(db, user.factory_id)
    return APIResponse(
        status="success",
        data={"items": [_serialize_job(j) for j in jobs], "total": len(jobs)},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post("/training-jobs/{job_id}/evaluate", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def evaluate_training_quality_gate(
    job_id: uuid.UUID,
    req: QualityGateEvaluateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_writer(user)
    job, promoted_model = CalibrationService.evaluate_quality_gate(
        db,
        factory_id=user.factory_id,
        job_id=job_id,
        actor_id=user.user_id,
        **req.model_dump(),
    )
    return APIResponse(
        status="success",
        data={
            "job": _serialize_job(job),
            "promoted_model_id": str(promoted_model.id) if promoted_model else None,
        },
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
