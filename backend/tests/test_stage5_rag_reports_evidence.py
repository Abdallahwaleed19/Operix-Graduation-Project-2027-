"""Stage 5 tests for RAG ingestion & counts, AIActionService RBAC/idempotency/resolve, Reports .xlsx/disk listing/normalization, and Evidence WebP/hash checks."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys
import uuid
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR / "ai-services") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "ai-services"))

from app.api.deps import AuthenticatedUser, get_current_user_context, get_db
from app.core.database import SessionLocal, engine
from app.main import create_application
from app.models.ai import AIDocument, AIDocumentChunk
from app.models.enums import EventType, FactoryStatus, IncidentState, SeverityLevel
from app.models.incidents import Incident
from app.models.tenant import Factory, Role
from app.services.ai_action_service import AIActionService
from app.services.hybrid_rag_service import HybridRAGService


@pytest.mark.anyio
async def test_ai_action_idempotency_factory_isolation_investigate_and_resolve():
    svc = AIActionService()
    f1 = uuid.uuid4()
    f2 = uuid.uuid4()
    u1 = uuid.uuid4()
    u2 = uuid.uuid4()

    AIDocument.__table__.create(bind=engine, checkfirst=True)
    AIDocumentChunk.__table__.create(bind=engine, checkfirst=True)
    db = SessionLocal()
    try:
        db.add(Factory(id=f1, name="Act F1", slug=f"act1-{f1.hex[:6]}", status=FactoryStatus.ACTIVE))
        db.add(Factory(id=f2, name="Act F2", slug=f"act2-{f2.hex[:6]}", status=FactoryStatus.ACTIVE))
        inc_id = uuid.uuid4()
        db.add(
            Incident(
                id=inc_id,
                factory_id=f1,
                incident_type=EventType.PPE_VIOLATION,
                severity=SeverityLevel.HIGH,
                state=IncidentState.DETECTED,
                opened_at=datetime.now(timezone.utc),
                last_event_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

        # 1. Viewer cannot execute investigate_incident
        rej = await svc.execute_action(
            db=db,
            factory_id=f1,
            user_id=u1,
            user_role="viewer",
            action_id="a-inv-1",
            action_type="investigate_incident",
            parameters={"incident_id": str(inc_id)},
            broadcast=False,
        )
        assert rej["status"] == "rejected"

        # 2. Same idempotency_key across factories does NOT leak Factory 1 cached result to Factory 2
        r1 = await svc.execute_action(
            db=db,
            factory_id=f1,
            user_id=u1,
            user_role="safety_supervisor",
            action_id="a-1",
            action_type="maintenance",
            parameters={"target": "Bay-1"},
            idempotency_key="shared-key",
            broadcast=False,
        )
        r2 = await svc.execute_action(
            db=db,
            factory_id=f2,
            user_id=u2,
            user_role="safety_supervisor",
            action_id="a-2",
            action_type="maintenance",
            parameters={"target": "Bay-2"},
            idempotency_key="shared-key",
            broadcast=False,
        )
        assert r1["details"]["target"] == "Bay-1"
        assert r2["details"]["target"] == "Bay-2"
        assert r1["audit_reference"] != r2["audit_reference"]

        # 3. resolve_incident transitions real Incident row
        r_res = await svc.execute_action(
            db=db,
            factory_id=f1,
            user_id=u1,
            user_role="safety_supervisor",
            action_id="a-res-1",
            action_type="resolve_incident",
            parameters={"incident_id": str(inc_id), "resolution_note": "Worker donned hardhat"},
            broadcast=False,
        )
        assert r_res["status"] == "executed"
        db.commit()
        refreshed = db.get(Incident, inc_id)
        assert refreshed.state == IncidentState.RESOLVED
        assert refreshed.resolved_by == u1
        assert refreshed.resolution_note == "Worker donned hardhat"
    finally:
        db.close()


def test_rag_ingest_document_rbac_and_exact_incident_counts_above_100():
    app = create_application()
    f_id = uuid.uuid4()
    u_id = uuid.uuid4()
    role_ref = {"role": "viewer"}

    def _override_user():
        return AuthenticatedUser(user_id=u_id, factory_id=f_id, role=role_ref["role"], full_name="Tester")

    app.dependency_overrides[get_current_user_context] = _override_user
    client = TestClient(app)

    AIDocument.__table__.create(bind=engine, checkfirst=True)
    AIDocumentChunk.__table__.create(bind=engine, checkfirst=True)
    db = SessionLocal()
    try:
        db.add(Factory(id=f_id, name="RAG Plant", slug=f"rag-{f_id.hex[:6]}", status=FactoryStatus.ACTIVE))
        for i in range(105):
            db.add(
                Incident(
                    id=uuid.uuid4(),
                    factory_id=f_id,
                    incident_type=EventType.PPE_VIOLATION,
                    severity=SeverityLevel.HIGH,
                    state=IncidentState.DETECTED,
                    opened_at=datetime.now(timezone.utc),
                    last_event_at=datetime.now(timezone.utc),
                )
            )
        db.commit()

        # Viewer rejected from indexing documents
        r_view = client.post(
            "/api/v1/assistant/documents",
            json={"title": "SOP-1", "content": "All personnel must wear Class E safety helmets in Foundry."},
        )
        assert r_view.status_code == 403

        # Supervisor cannot index 'sensitive' doc
        role_ref["role"] = "safety_supervisor"
        r_sens = client.post(
            "/api/v1/assistant/documents",
            json={
                "title": "HR Confidential",
                "content": "Disciplinary procedures for safety non-compliance.",
                "classification": "sensitive",
            },
        )
        assert r_sens.status_code == 403

        # Supervisor can index 'ordinary' SOP
        r_ok = client.post(
            "/api/v1/assistant/documents",
            json={
                "title": "Foundry PPE SOP",
                "content": "Foundry Zone 3 requires fire-resistant coveralls and aluminized helmet shields.",
                "classification": "ordinary",
            },
        )
        assert r_ok.status_code == 201
        assert r_ok.json()["data"]["chunks_indexed"] >= 1

        # Exact incident count exceeds 100 cap
        op_facts, _, _ = HybridRAGService._retrieve_operational_sql(
            db,
            factory_id=f_id,
            user_id=u_id,
            role_code="safety_supervisor",
            question="How many incidents happened?",
            lang="en",
        )
        assert op_facts["total_incidents"] == 105
    finally:
        db.close()
        app.dependency_overrides.clear()


def test_reports_xlsx_extension_persistence_and_schema_alignment(tmp_path):
    from reports_generation.schemas import FactoryInfo, ReportFormat, ReportType
    from reports_generation.services.report_data_service import ReportDataService
    from reports_generation.services.report_export_service import ReportExportService
    from reports_generation.services.report_service import ReportService

    fid = uuid.uuid4()
    mock_analytics = MagicMock()
    mock_analytics.get_workforce_overview.return_value = MagicMock(
        model_dump=lambda: {"total_users": 5, "active_workers": 4, "inactive_workers": 1, "by_role": {"factory_admin": 1, "factory_manager": 1}}
    )
    mock_analytics.get_attendance_metrics.return_value = MagicMock(model_dump=lambda: {"activity_rate_pct": 80.0})
    mock_analytics.get_productivity_metrics.return_value = MagicMock(model_dump=lambda: {"avg_handled_per_worker": 3.5, "low_performers": []})
    mock_analytics.get_incident_analytics.return_value = MagicMock(
        model_dump=lambda: {
            "total_incidents": 10,
            "by_severity": {"high": 6, "low": 4},
            "by_state": {"resolved": 8, "detected": 2},
            "resolution_rate_pct": 80.0,
            "avg_time_to_resolve_hrs": 0.5,
        }
    )
    mock_analytics.get_camera_coverage.return_value = MagicMock(
        model_dump=lambda: {
            "total_cameras": 2,
            "active_cameras": 2,
            "overall_coverage_pct": 95.5,
            "per_camera": [{"camera_name": "Line-1", "is_active": True}],
        }
    )
    mock_analytics.get_workforce_summary.return_value = MagicMock(
        model_dump=lambda: {
            "workforce": mock_analytics.get_workforce_overview().model_dump(),
            "incidents": mock_analytics.get_incident_analytics().model_dump(),
            "camera_coverage": mock_analytics.get_camera_coverage().model_dump(),
        }
    )
    mock_repo = MagicMock()
    mock_repo.get_factory_info.return_value = FactoryInfo(factory_id=fid, name="Plant Align")
    mock_repo.get_detailed_incidents.return_value = []
    mock_repo.get_unobserved_gaps.return_value = []
    mock_repo.get_active_safety_rules_count.return_value = 3

    data_svc = ReportDataService(analytics_service=mock_analytics, repository=mock_repo)
    cov_data = data_svc.get_camera_coverage_report_data(fid)
    assert cov_data.coverage_percentage == 95.5
    assert cov_data.per_camera_status[0]["name"] == "Line-1"

    inc_data = data_svc.get_incident_report_data(fid)
    assert inc_data.resolution_rate == pytest.approx(0.8)
    assert inc_data.avg_resolution_time_minutes == pytest.approx(30.0)

    class _StubExcelGen:
        def generate_workforce_excel(self, data, target_path: Path):
            target_path.write_bytes(b"PK\x03\x04stub-xlsx")
            return target_path

    export_svc = ReportExportService(storage_dir=tmp_path, excel_generator=_StubExcelGen())
    svc = ReportService(data_service=data_svc, export_service=export_svc, storage_dir=tmp_path)
    meta = svc.generate_report(ReportType.WORKFORCE, ReportFormat.EXCEL, factory_id=fid)
    assert meta.file_name.endswith(".xlsx")
    assert Path(meta.file_path).exists()

    # Fresh ReportService instance (no in-memory _registry) still discovers the file on disk
    restarted_svc = ReportService(data_service=data_svc, export_service=export_svc, storage_dir=tmp_path)
    listed = restarted_svc.list_reports(fid)
    assert len(listed) == 1
    assert listed[0].report_id == meta.report_id
    assert listed[0].format == ReportFormat.EXCEL


def test_evidence_webp_magic_check(tmp_path):
    from incident_evidence.exceptions import InvalidMimeTypeError
    from incident_evidence.schemas import EvidenceKind, EvidenceUploadRequest
    from incident_evidence.services.evidence_upload_service import EvidenceUploadService

    upload_svc = EvidenceUploadService(storage_dir=tmp_path)
    req = EvidenceUploadRequest(
        factory_id=uuid.uuid4(),
        event_id=uuid.uuid4(),
        kind=EvidenceKind.SNAPSHOT,
        captured_at=datetime.now(timezone.utc),
    )

    fake_avi_disguised_as_webp = b"RIFF\x00\x00\x00\x00AVI LIST"
    with pytest.raises(InvalidMimeTypeError):
        upload_svc.upload(MagicMock(), req, fake_avi_disguised_as_webp, "image/webp")
