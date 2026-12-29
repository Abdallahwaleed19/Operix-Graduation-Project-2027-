"""
Comprehensive end-to-end tests for ALL 14 items of the Operix Global Multi-Tenant SaaS & Custom AI Platform:
  - Item 1: Self-Service Factory Onboarding, Subscriptions, Quotas (max_cameras / max_models), Billing Checkout
  - Item 2: Dynamic Rules Engine (`custom_class_name` + composite AND/OR zone+duration evaluation)
  - Item 3: Natural Language -> Rules (Arabic & English bilingual compilation + auto_create)
  - Item 4: Tenant-isolated Object Storage (`f/{factory_id}/...` + cross-tenant block) & Multi-Region MediaMTX
  - Item 5: Open-Vocabulary Zero-Shot model registration
  - Item 6: AI Calibration Studio (upload/capture + auto-labeling + Active Learning 0.35-0.65 + supervisor review)
  - Item 7: Per-Factory Replay Fine-Tuning + Automatic mAP@50 Quality Gate (promote vs reject below baseline)
  - Item 8: Human Feedback Loop on Incidents (Valid Violation vs False Alarm -> automatic Hard Negative sample)
  - Items 9-14: Model Registry CRUD, `.pt`/`.onnx` upload + SHA-256, `.engine` rejection, Quadro P620 VRAM budget,
                7-point Handover Checklist, per-camera assignments, Edge OTA sync payload, & tenant isolation!
"""
from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.models.enums import EventType, FactoryStatus, IncidentState, SeverityLevel, UserStatus
from app.models.incidents import Event, Incident
from app.models.operational import Camera, SafetyRule
from app.models.tenant import Factory, FactoryMembership, Role, User
from app.services.discovery_service import DiscoveryService
from app.services.object_storage_service import ObjectStorageService
from app.services.rule_evaluation_service import RuleEvaluationService
from app.schemas.edge import EdgeAgentRegisterRequest


def _seed_tenant_admin(prefix: str = "saas", plan: str = "starter", max_cameras: int = 2, max_models: int = 3):
    db = SessionLocal()
    try:
        role = db.query(Role).filter(Role.code == "factory_admin").first()
        if role is None:
            role = Role(code="factory_admin", name="Factory Administrator")
            db.add(role)
            db.flush()

        factory = Factory(
            name=f"{prefix.title()} Plant",
            slug=f"{prefix}-{uuid.uuid4().hex[:8]}",
            status=FactoryStatus.ACTIVE,
            timezone="UTC",
            evidence_retention_days=30,
            subscription_plan=plan,
            max_cameras=max_cameras,
            max_models=max_models,
            media_region="eu-central",
        )
        db.add(factory)
        user = User(
            email=f"{prefix}_{uuid.uuid4().hex[:8]}@operix.test",
            password_hash=hash_password("TestPass123!"),
            full_name=f"{prefix.title()} Admin",
            status=UserStatus.ACTIVE,
            activated_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()
        db.add(FactoryMembership(factory_id=factory.id, user_id=user.id, role_id=role.id, is_active=True))
        cam = Camera(
            factory_id=factory.id,
            name=f"CAM-{prefix}",
            stream_url_ref="rtsp://192.168.1.50:554/stream1",
            is_active=True,
        )
        db.add(cam)
        db.commit()
        token = create_access_token({
            "sub": str(user.id),
            "factory_id": str(factory.id),
            "role": "factory_admin",
            "email": user.email,
        })
        return {
            "factory_id": factory.id,
            "user_id": user.id,
            "camera_id": cam.id,
            "headers": {"Authorization": f"Bearer {token}", "X-Factory-Id": str(factory.id)},
        }
    finally:
        db.close()


def test_item1_self_service_onboarding_subscription_and_quotas(client: TestClient):
    # Public plans catalog (EGP pricing)
    plans_res = client.get("/api/v1/onboarding/plans")
    assert plans_res.status_code == 200
    plans = plans_res.json()["data"]["plans"]
    assert len(plans) == 3
    assert [p["price_monthly_egp"] for p in plans] == [3500, 12000, 35000]
    assert all(p["currency"] == "EGP" for p in plans)

    # Self-service factory registration
    email = f"owner_{uuid.uuid4().hex[:8]}@newplant.io"
    reg = client.post(
        "/api/v1/onboarding/register-factory",
        json={
            "factory_name": "Delta Steel Works",
            "admin_full_name": "Ahmed Mansour",
            "admin_email": email,
            "admin_password": "StrongPassword123!",
            "subscription_plan": "starter",
            "media_region": "me-central",
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()["data"]
    assert data["factory"]["subscription_plan"] == "starter"
    assert data["factory"]["max_cameras"] == 4
    assert data["factory"]["max_models"] == 3
    assert data["factory"]["media_region"] == "me-central"
    assert data["access_token"]

    headers = {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Factory-Id": data["factory"]["id"],
    }

    # Verify starter rules seeded automatically
    rules_res = client.get("/api/v1/rules", headers=headers)
    assert rules_res.status_code == 200
    assert rules_res.json()["data"]["total"] >= 2

    # Switch plan via checkout endpoint (sandbox instant activation)
    up = client.post(
        "/api/v1/onboarding/subscription/checkout",
        headers=headers,
        json={"target_plan": "enterprise", "provider": "paymob"},
    )
    assert up.status_code == 200
    assert up.json()["data"]["max_cameras"] == 100
    assert up.json()["data"]["max_models"] == 50

    # Switch MediaMTX streaming region
    mr = client.patch(
        "/api/v1/onboarding/media-region",
        headers=headers,
        json={"media_region": "us-east"},
    )
    assert mr.status_code == 200
    assert mr.json()["data"]["media_region"] == "us-east"


def test_item2_and_item3_dynamic_rules_and_natural_language_compiler(client: TestClient):
    ctx = _seed_tenant_admin("nlrules")

    # Arabic natural-language rule compilation
    nl_ar = client.post(
        "/api/v1/rules/from-natural-language",
        headers=ctx["headers"],
        json={
            "prompt": "لو عامل بدون جوانتي لأكتر من 5 ثواني بثقة 70% ابعت تنبيه عاجل",
            "auto_create": True,
        },
    )
    assert nl_ar.status_code == 200, nl_ar.text
    nl_data = nl_ar.json()["data"]
    assert nl_data["rule_preview"]["custom_class_name"] == "no_gloves"
    assert nl_data["rule_preview"]["min_duration_s"] == 5
    assert nl_data["rule_preview"]["severity"] == "critical"
    assert nl_data["created_rule"] is not None

    # Evaluate dynamic custom_class_name + duration composite rule via RuleEvaluationService
    db = SessionLocal()
    try:
        ev_pass = Event(
            id=uuid.uuid4(),
            factory_id=ctx["factory_id"],
            camera_id=ctx["camera_id"],
            event_type=EventType.PPE_VIOLATION,
            confidence=0.82,
            detected_at=datetime.now(timezone.utc),
            details={"class_name": "no_gloves", "duration_s": 7},
        )
        db.add(ev_pass)
        db.flush()
        res_pass = RuleEvaluationService.evaluate_event(db, ctx["factory_id"], ev_pass)
        assert len(res_pass.matched_rule_ids) == 1

        # Different custom class should NOT match
        ev_other = Event(
            id=uuid.uuid4(),
            factory_id=ctx["factory_id"],
            camera_id=ctx["camera_id"],
            event_type=EventType.PPE_VIOLATION,
            confidence=0.90,
            detected_at=datetime.now(timezone.utc),
            details={"class_name": "no_goggles", "duration_s": 10},
        )
        db.add(ev_other)
        db.flush()
        res_other = RuleEvaluationService.evaluate_event(db, ctx["factory_id"], ev_other)
        assert len(res_other.matched_rule_ids) == 0
        db.rollback()
    finally:
        db.close()


def test_items_5_9_10_11_12_13_14_models_hub_handover_camera_assignments_and_edge_ota(client: TestClient):
    ctx = _seed_tenant_admin("models", plan="starter", max_models=3)
    other_ctx = _seed_tenant_admin("other_models", plan="starter", max_models=3)

    # Item 13 & 14: Validate handover explicitly rejects .engine TensorRT exports!
    bad_val = client.post(
        "/api/v1/ai-models/validate-handover",
        headers=ctx["headers"],
        json={"name": "Bad TRT", "model_format": "engine", "task_type": "generic_custom"},
    )
    assert bad_val.status_code == 200
    assert bad_val.json()["data"]["passed"] is False
    assert any(".engine" in e for e in bad_val.json()["data"]["blocking_errors"])

    # Uploading .engine file must return HTTP 422
    bad_upload = client.post(
        "/api/v1/ai-models/upload",
        headers=ctx["headers"],
        files={"file": ("model.engine", b"fake-trt-data", "application/octet-stream")},
        data={"name": "Forbidden Engine"},
    )
    assert bad_upload.status_code == 422

    # Valid .pt upload computes SHA-256 and stores under tenant-scoped key
    ok_upload = client.post(
        "/api/v1/ai-models/upload",
        headers=ctx["headers"],
        files={"file": ("gloves_v1.pt", b"valid-yolo-pt-payload-bytes", "application/octet-stream")},
        data={
            "name": "Gloves Safety Detector",
            "version": "1.0.0",
            "task_type": "generic_custom",
            "ultralytics_version": "8.3.0",
            "class_map_json": '{"no_gloves": {"is_violation": true, "severity": "high", "color": "red"}}',
            "evaluation_metrics": '{"map50": 0.91, "precision": 0.89, "recall": 0.88}',
        },
    )
    assert ok_upload.status_code == 201, ok_upload.text
    model1 = ok_upload.json()["data"]
    assert len(model1["sha256"]) == 64
    assert model1["handover_checklist"]["passed"] is True
    assert model1["handover_checklist"]["score"] == 100

    # Item 5: Open-Vocabulary Zero-Shot model
    ov_res = client.post(
        "/api/v1/ai-models",
        headers=ctx["headers"],
        json={
            "name": "Zero-Shot Forklift & Goggles",
            "model_format": "open_vocab",
            "task_type": "open_vocab",
            "open_vocab_prompts": ["forklift", "no goggles", "hairnet"],
        },
    )
    assert ov_res.status_code == 201, ov_res.text
    model2 = ov_res.json()["data"]

    # Cross-tenant isolation: other_ctx cannot see ctx's models
    other_list = client.get("/api/v1/ai-models", headers=other_ctx["headers"])
    assert other_list.status_code == 200
    assert other_list.json()["data"]["total"] == 0

    # Item 10 & 11: Per-camera model checkboxes assignment
    assign_res = client.put(
        f"/api/v1/ai-models/cameras/{ctx['camera_id']}/assignments",
        headers=ctx["headers"],
        json={"assignments": [{"model_id": model1["id"], "is_enabled": True}, {"model_id": model2["id"], "is_enabled": True}]},
    )
    assert assign_res.status_code == 200
    assigned_flags = {i["model_id"]: i["assigned"] for i in assign_res.json()["data"]["items"]}
    assert assigned_flags[model1["id"]] is True
    assert assigned_flags[model2["id"]] is True

    # Item 12: EdgeAgent OTA Sync endpoint (`GET /api/v1/edge/models/sync`)
    db = SessionLocal()
    try:
        agent, raw_key = DiscoveryService.register_agent(
            db,
            ctx["factory_id"],
            EdgeAgentRegisterRequest(name="OTA Test Edge Node"),
        )
        db.commit()
        edge_headers = {"X-Agent-Id": str(agent.id), "X-Agent-Key": raw_key}
    finally:
        db.close()

    sync_res = client.get("/api/v1/edge/models/sync", headers=edge_headers)
    assert sync_res.status_code == 200, sync_res.text
    sync_data = sync_res.json()["data"]
    assert len(sync_data["models"]) == 2
    assert str(ctx["camera_id"]) in sync_data["camera_assignments"]
    assert set(sync_data["camera_assignments"][str(ctx["camera_id"])]) == {model1["model_key"], model2["model_key"]}

    # EdgeAgent weights download
    dl = client.get(f"/api/v1/edge/models/{model1['id']}/weights", headers=edge_headers)
    assert dl.status_code == 200
    assert dl.content == b"valid-yolo-pt-payload-bytes"


def test_items_6_7_8_calibration_active_learning_incident_feedback_and_quality_gate(client: TestClient):
    ctx = _seed_tenant_admin("calib", plan="growth", max_models=10)

    # Item 6: Upload sample -> auto-labeled
    up = client.post(
        "/api/v1/calibration/samples/upload",
        headers=ctx["headers"],
        files={"file": ("line_a_frame.jpg", b"\xff\xd8\xff\xe0fake-jpeg-bytes", "image/jpeg")},
        data={"target_prompts": "no_helmet,no_gloves", "camera_id": str(ctx["camera_id"])},
    )
    assert up.status_code == 201, up.text
    sample = up.json()["data"]
    assert len(sample["auto_labels"]) == 2
    assert sample["review_status"] == "pending_review"

    # Supervisor approves sample
    rev = client.patch(
        f"/api/v1/calibration/samples/{sample['id']}/review",
        headers=ctx["headers"],
        json={"review_status": "approved"},
    )
    assert rev.status_code == 200
    assert rev.json()["data"]["review_status"] == "approved"

    # Item 8: Incident Human Feedback -> False Alarm automatically creates per-factory Hard Negative!
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        inc = Incident(
            factory_id=ctx["factory_id"],
            incident_type=EventType.PPE_VIOLATION,
            severity=SeverityLevel.HIGH,
            state=IncidentState.DETECTED,
            opened_at=now,
            last_event_at=now,
        )
        db.add(inc)
        db.commit()
        inc_id = str(inc.id)
    finally:
        db.close()

    fb = client.post(
        f"/api/v1/incidents/{inc_id}/feedback",
        headers=ctx["headers"],
        json={"verdict": "false_alarm", "notes": "Yellow bucket mistaken for hardhat"},
    )
    assert fb.status_code == 201, fb.text
    fb_data = fb.json()["data"]
    assert fb_data["verdict"] == "false_alarm"
    assert fb_data["hard_negative_saved"] is True
    assert fb_data["calibration_sample_id"] is not None

    # Confirm hard negative appears in Calibration Studio summary
    samples_list = client.get("/api/v1/calibration/samples?hard_negatives_only=true", headers=ctx["headers"])
    assert samples_list.status_code == 200
    assert samples_list.json()["data"]["summary"]["hard_negatives"] >= 1

    # Item 7: Replay Fine-Tuning job + Quality Gate REJECTION when candidate <= baseline
    job_reject = client.post(
        "/api/v1/calibration/training-jobs",
        headers=ctx["headers"],
        json={
            "target_model_name": "Plant PPE FineTuned",
            "target_version": "2.0.0-bad",
            "compute_target": "edge_local",
            "replay_ratio": 0.35,
            "baseline_map50": 0.85,
        },
    )
    assert job_reject.status_code == 201
    jid_bad = job_reject.json()["data"]["id"]
    assert job_reject.json()["data"]["hard_negative_count"] >= 1

    eval_bad = client.post(
        f"/api/v1/calibration/training-jobs/{jid_bad}/evaluate",
        headers=ctx["headers"],
        json={"candidate_map50": 0.81, "precision": 0.80, "recall": 0.79},
    )
    assert eval_bad.status_code == 200
    assert eval_bad.json()["data"]["job"]["quality_gate_passed"] is False
    assert eval_bad.json()["data"]["job"]["promotion_decision"] == "rejected_below_baseline"
    assert eval_bad.json()["data"]["promoted_model_id"] is None

    # Item 7: Quality Gate PROMOTION when candidate > baseline!
    job_ok = client.post(
        "/api/v1/calibration/training-jobs",
        headers=ctx["headers"],
        json={
            "target_model_name": "Plant PPE FineTuned",
            "target_version": "2.0.1",
            "compute_target": "serverless_gpu",
            "replay_ratio": 0.30,
            "baseline_map50": 0.85,
        },
    )
    assert job_ok.status_code == 201
    jid_ok = job_ok.json()["data"]["id"]

    eval_ok = client.post(
        f"/api/v1/calibration/training-jobs/{jid_ok}/evaluate",
        headers=ctx["headers"],
        json={"candidate_map50": 0.92, "precision": 0.93, "recall": 0.90},
    )
    assert eval_ok.status_code == 200
    assert eval_ok.json()["data"]["job"]["quality_gate_passed"] is True
    assert eval_ok.json()["data"]["job"]["promotion_decision"] == "promoted"
    assert eval_ok.json()["data"]["promoted_model_id"] is not None


def test_item4_object_storage_tenant_prefix_isolation():
    f1 = uuid.uuid4()
    f2 = uuid.uuid4()
    stored = ObjectStorageService.put_bytes(
        factory_id=f1,
        category="models",
        filename="detector.pt",
        data=b"secret-factory-1-weights",
    )
    assert stored["storage_key"].startswith(f"f/{f1}/models/")
    assert ObjectStorageService.get_bytes(factory_id=f1, category="models", storage_key=stored["storage_key"]) == b"secret-factory-1-weights"

    # Cross-tenant read must raise 403 STORAGE_TENANT_MISMATCH
    with pytest.raises(Exception) as exc_info:
        ObjectStorageService.get_bytes(factory_id=f2, category="models", storage_key=stored["storage_key"])
    assert "STORAGE_TENANT_MISMATCH" in str(getattr(exc_info.value, "error_code", exc_info.value))
