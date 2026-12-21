"""
scripts/seed_dev_synthetic_data.py
Idempotent development-only synthetic dataset seeder for Operix AI/RAG testing.

SAFETY GUARANTEES:
  - REFUSES to run against production cloud hosts (Supabase / legacy Neon) or APP_ENV=production.
  - NEVER modifies the `users` table or generates passwords/tokens/API keys.
  - Supports --dry-run and --cleanup (removes only seed-tagged records).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os
import sys
from pathlib import Path
from typing import Dict
import uuid

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "ai-services"))

from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.orm import Session

from app.models.ai import AIDocument, AIDocumentChunk
from app.models.enums import (
    AlertStatus,
    CameraType,
    DeliveryStatus,
    EventType,
    EvidenceKind,
    GapReason,
    IncidentState,
    NotificationChannel,
    SensorType,
    SeverityLevel,
    SourceStatus,
    ZoneType,
)
from app.models.incidents import Alert, AlertDelivery, Event, EvidenceFile, Incident, NotificationTarget
from app.models.operational import Camera, Department, MonitoringZone, SafetyRule, Sensor, UnobservedGap
from app.models.tenant import Factory

PROD_HOST_MARKERS = ("ep-twilight-tree-bgf00wrn", "supabase.co", "supabase.com")
SEED_TAG = "seed-dev-v1"
DEFAULT_FACTORY_ID = uuid.UUID("aaaaaaaa-0001-0001-0001-000000000001")


def _det_uuid(kind: str, idx: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"operix.{SEED_TAG}.{kind}.{idx}")


def verify_non_production_target(db_url: str) -> None:
    if not db_url:
        raise RuntimeError("DEV_DATABASE_URL is not set. Refusing to run without explicit dev target.")
    if os.getenv("APP_ENV", "").lower() == "production":
        raise RuntimeError("APP_ENV=production detected. Refusing to seed production.")
    lowered = db_url.lower()
    if any(marker in lowered for marker in PROD_HOST_MARKERS):
        raise RuntimeError("Production cloud host detected in database URL. Refusing to seed production.")


def run_seed(db_url: str, *, dry_run: bool = False, cleanup: bool = False) -> Dict[str, int]:
    verify_non_production_target(db_url)
    engine = create_engine(db_url, pool_pre_ping=True)
    report: Dict[str, int] = {}
    now = datetime.now(timezone.utc)

    with Session(engine) as db:
        factory = db.get(Factory, DEFAULT_FACTORY_ID)
        if factory is None:
            raise RuntimeError(f"Target factory {DEFAULT_FACTORY_ID} not found in development database.")

        if cleanup:
            for model, kind in [
                (AIDocumentChunk, "chunk"),
                (AIDocument, "doc"),
                (AlertDelivery, "delivery"),
                (Alert, "alert"),
                (NotificationTarget, "target"),
                (EvidenceFile, "evidence"),
                (Event, "event"),
                (Incident, "incident"),
                (UnobservedGap, "gap"),
                (MonitoringZone, "zone"),
                (SafetyRule, "rule"),
                (Sensor, "sensor"),
                (Camera, "camera"),
                (Department, "dept"),
            ]:
                ids = [_det_uuid(kind, i) for i in range(1, 15)]
                res = db.execute(delete(model).where(model.id.in_(ids)))
                report[model.__tablename__] = res.rowcount or 0
            if dry_run:
                db.rollback()
            else:
                db.commit()
            return report

        # 1. Departments (10)
        dept_names = [
            "Assembly Line A", "Welding Bay B", "Packaging Unit", "Warehouse North",
            "Press Shop", "Paint Booth", "CNC Machining", "Quality Lab",
            "Loading Dock", "Maintenance Bay",
        ]
        depts = []
        for i, name in enumerate(dept_names, 1):
            did = _det_uuid("dept", i)
            obj = db.get(Department, did)
            if obj is None:
                obj = Department(id=did, factory_id=DEFAULT_FACTORY_ID, name=name)
                db.add(obj)
                report["departments"] = report.get("departments", 0) + 1
            depts.append(obj)
        db.flush()

        # 2. Cameras (10)
        cam_statuses = [
            SourceStatus.AVAILABLE, SourceStatus.AVAILABLE, SourceStatus.AVAILABLE,
            SourceStatus.UNAVAILABLE, SourceStatus.AVAILABLE, SourceStatus.RECOVERING,
            SourceStatus.AVAILABLE, SourceStatus.CONFIGURED, SourceStatus.AVAILABLE,
            SourceStatus.AVAILABLE,
        ]
        cameras = []
        for i in range(1, 11):
            cid = _det_uuid("camera", i)
            obj = db.get(Camera, cid)
            if obj is None:
                obj = Camera(
                    id=cid,
                    factory_id=DEFAULT_FACTORY_ID,
                    department_id=depts[i - 1].id,
                    name=f"CAM-{i:02d}",
                    camera_type=CameraType.THERMAL if i in (2, 6) else CameraType.CCTV,
                    location_label=f"{dept_names[i - 1]} Gate",
                    stream_url_ref=f"rtsp://internal-nvr.local/cam-{i:02d}",
                    status=cam_statuses[i - 1],
                    status_since=now - timedelta(hours=i),
                    is_active=True,
                )
                db.add(obj)
                report["cameras"] = report.get("cameras", 0) + 1
            cameras.append(obj)
        db.flush()

        # 3. Sensors (10)
        for i in range(1, 11):
            sid = _det_uuid("sensor", i)
            if db.get(Sensor, sid) is None:
                db.add(
                    Sensor(
                        id=sid,
                        factory_id=DEFAULT_FACTORY_ID,
                        department_id=depts[i - 1].id,
                        name=f"TEMP-{i:02d}",
                        sensor_type=SensorType.TEMPERATURE,
                        unit="C",
                        location_label=f"{dept_names[i - 1]} Zone",
                        sampling_interval_s=30,
                        status=SourceStatus.AVAILABLE,
                        is_active=True,
                    )
                )
                report["sensors"] = report.get("sensors", 0) + 1
        db.flush()

        # 4. Monitoring Zones (10)
        zone_types = [ZoneType.PPE_REQUIRED, ZoneType.RESTRICTED, ZoneType.MONITORED]
        for i in range(1, 11):
            zid = _det_uuid("zone", i)
            if db.get(MonitoringZone, zid) is None:
                db.add(
                    MonitoringZone(
                        id=zid,
                        factory_id=DEFAULT_FACTORY_ID,
                        camera_id=cameras[i - 1].id,
                        name=f"Zone-{i:02d} ({dept_names[i - 1]})",
                        zone_type=zone_types[i % len(zone_types)],
                        polygon=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
                        is_active=True,
                    )
                )
                report["monitoring_zones"] = report.get("monitoring_zones", 0) + 1
        db.flush()

        # 5. Safety Rules (10)
        ev_types = list(EventType)
        sev_levels = [SeverityLevel.CRITICAL, SeverityLevel.HIGH, SeverityLevel.MEDIUM, SeverityLevel.LOW]
        for i in range(1, 11):
            rid = _det_uuid("rule", i)
            if db.get(SafetyRule, rid) is None:
                et = ev_types[(i - 1) % len(ev_types)]
                db.add(
                    SafetyRule(
                        id=rid,
                        factory_id=DEFAULT_FACTORY_ID,
                        name=f"Rule-{i:02d}: {et.value.replace('_', ' ').title()}",
                        event_type=et,
                        severity=sev_levels[(i - 1) % len(sev_levels)],
                        threshold_value=1.0 if i % 2 == 0 else None,
                        notify=True,
                        is_enabled=True,
                    )
                )
                report["safety_rules"] = report.get("safety_rules", 0) + 1
        db.flush()

        # 6. Incidents (10) & Events (10) & Evidence (10)
        states = [IncidentState.DETECTED, IncidentState.ALERT_DISPATCHED, IncidentState.UNDER_REVIEW, IncidentState.RESOLVED]
        incidents = []
        for i in range(1, 11):
            iid = _det_uuid("incident", i)
            obj = db.get(Incident, iid)
            opened = now - timedelta(days=(i * 3) % 45, hours=i)
            st = states[(i - 1) % len(states)]
            if obj is None:
                obj = Incident(
                    id=iid,
                    factory_id=DEFAULT_FACTORY_ID,
                    incident_type=ev_types[(i - 1) % 6],
                    severity=sev_levels[(i - 1) % len(sev_levels)],
                    state=st,
                    opened_at=opened,
                    last_event_at=opened + timedelta(minutes=2),
                    resolved_at=(opened + timedelta(minutes=15)) if st == IncidentState.RESOLVED else None,
                    resolution_note="Resolved after safety verification." if st == IncidentState.RESOLVED else None,
                )
                db.add(obj)
                report["incidents"] = report.get("incidents", 0) + 1
            incidents.append(obj)
        db.flush()

        for i in range(1, 11):
            eid = _det_uuid("event", i)
            if db.get(Event, eid) is None:
                db.add(
                    Event(
                        id=eid,
                        factory_id=DEFAULT_FACTORY_ID,
                        incident_id=incidents[i - 1].id,
                        event_type=incidents[i - 1].incident_type,
                        camera_id=cameras[i - 1].id,
                        detected_at=incidents[i - 1].opened_at,
                        confidence=0.91,
                        details={"zone": dept_names[i - 1], "seed": SEED_TAG},
                    )
                )
                report["events"] = report.get("events", 0) + 1

            evid = _det_uuid("evidence", i)
            if db.get(EvidenceFile, evid) is None:
                db.add(
                    EvidenceFile(
                        id=evid,
                        factory_id=DEFAULT_FACTORY_ID,
                        event_id=eid,
                        kind=EvidenceKind.SNAPSHOT if i % 2 == 1 else EvidenceKind.CLIP,
                        storage_key=f"f/{DEFAULT_FACTORY_ID}/dev/{SEED_TAG}/inc-{i:02d}.jpg",
                        content_type="image/jpeg" if i % 2 == 1 else "video/mp4",
                        size_bytes=48200 + i * 500,
                        sha256=f"{i:064x}",
                        duration_s=None if i % 2 == 1 else 12.5,
                        captured_at=incidents[i - 1].opened_at,
                    )
                )
                report["evidence_files"] = report.get("evidence_files", 0) + 1
        db.flush()

        # 7. AI Safety Documents & Chunks (10)
        docs_spec = [
            ("Welding PPE Standard SOP-01", "ordinary", "en", "All personnel in Welding Bay B must wear EN-166 welding goggles, fire-resistant apron, and safety helmet at all times."),
            ("إجراءات الوقاية في منطقة اللحام", "ordinary", "ar", "يلتزم جميع العاملين في منطقة اللحام بارتداء نظارات اللحام والخوذة الواقية والأحذية المعزولة قبل بدء العمل."),
            ("Restricted Zone Intrusion Protocol", "ordinary", "en", "Unauthorized entry into active press or forklift zones triggers an immediate critical alert and line pause."),
            ("دليل التعامل مع حوادث السقوط والإغماء", "ordinary", "ar", "عند رصد حالة سقوط، يجب إخطار مشرف السلامة خلال دقيقتين وتأمين محيط الحادث واستدعاء الإسعاف الصناعي."),
            ("Fire & Smoke Emergency SOP-04", "ordinary", "en", "Thermal anomalies above 75C or smoke detection require immediate evacuation and fire suppression activation."),
            ("صيانة الكاميرات وفقدان البث", "ordinary", "ar", "في حال انقطاع بث الكاميرا لأكثر من 5 دقائق، يتم توجيه كاميرا مجاورة وإصدار تذكرة صيانة عاجلة."),
            ("Forklift Transit Safety Policy", "ordinary", "en", "Pedestrians must remain inside marked walkways; forklift speed in Warehouse North is capped at 10 km/h."),
            ("تقرير الإدارة الشهري للحوادث الحرجة", "sensitive", "ar", "ملخص إداري حساس: مراجعة التزام المشرفين وإجراءات التحقيق الداخلي في الحوادث المتكررة."),
            ("Internal Investigation Protocol (Admin Only)", "sensitive", "en", "Sensitive administrative procedure for HR escalation and disciplinary review following repeated PPE non-compliance."),
            ("سياسة الاحتفاظ بالأدلة الرقمية", "sensitive", "ar", "يتم الاحتفاظ بملفات الأدلة المصورة لمدة 30 يوماً مع التحقق من بصمة SHA-256 للوصول الإداري المصرح به."),
        ]
        for i, (title, classification, lang, content) in enumerate(docs_spec, 1):
            doc_id = _det_uuid("doc", i)
            if db.get(AIDocument, doc_id) is None:
                db.add(
                    AIDocument(
                        id=doc_id,
                        factory_id=DEFAULT_FACTORY_ID,
                        title=title,
                        source_type="safety_manual",
                        source_ref=f"{SEED_TAG}-{i:02d}",
                        classification=classification,
                        language=lang,
                    )
                )
                report["ai_documents"] = report.get("ai_documents", 0) + 1
            chunk_id = _det_uuid("chunk", i)
            if db.get(AIDocumentChunk, chunk_id) is None:
                db.add(
                    AIDocumentChunk(
                        id=chunk_id,
                        document_id=doc_id,
                        factory_id=DEFAULT_FACTORY_ID,
                        chunk_index=0,
                        content=content,
                        chunk_metadata={"title": title, "classification": classification},
                        classification=classification,
                    )
                )
                report["ai_document_chunks"] = report.get("ai_document_chunks", 0) + 1

        if dry_run:
            db.rollback()
        else:
            db.commit()

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic development data into Operix Dev DB.")
    parser.add_argument("--dry-run", action="store_true", help="Rollback instead of committing.")
    parser.add_argument("--cleanup", action="store_true", help="Remove only seed-tagged records.")
    args = parser.parse_args()

    dev_url = os.getenv("DEV_DATABASE_URL", "")
    report = run_seed(dev_url, dry_run=args.dry_run, cleanup=args.cleanup)
    print(f"Seed report (dry_run={args.dry_run}, cleanup={args.cleanup}): {report}")


if __name__ == "__main__":
    main()
