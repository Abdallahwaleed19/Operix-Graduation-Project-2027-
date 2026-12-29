"""
app/services/hybrid_rag_service.py
Hybrid RAG (Controlled SQL + pgvector Semantic Search + Persistent Chat History)
for the Operix Industrial AI Safety Platform.

Enforces:
  - Backend-only JWT / RBAC authorization (ai.sensitive_data.read for Category 2).
  - Strict refusal of Category 3 credentials/secrets for ALL roles.
  - Strict tenant isolation (factory_id) on SQL, Vector Search, and Chat History.
  - Bilingual Arabic (Egyptian + MSA) & English responses with grounded citations,
    KPI cards, charts, tables, interactive navigation/action buttons, and follow-ups.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.errors import ResourceNotFoundException, TenantAccessDeniedException
from ..core.logging import logger
from ..models.ai import AIAuditLog, AIConversation, AIDocument, AIDocumentChunk, AIMessage
from ..models.enums import IncidentState, SeverityLevel, SourceStatus
from ..models.incidents import Alert, Event, EvidenceFile, Incident
from ..models.operational import Camera, Department, MonitoringZone, SafetyRule, Sensor
from ..models.tenant import Factory, FactoryMembership, Role, User
from .ai_security_service import AISecurityService
from llm_rag_assistant.retrieval.camera_context import fetch_factory_camera_safety_context


def detect_language(text: str) -> str:
    """Detect Arabic vs English from message script."""
    if any("\u0600" <= ch <= "\u06FF" for ch in (text or "")):
        return "ar"
    return "en"


_AR_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")


def _normalize_query(text: str) -> str:
    """Normalize Arabic/English mixed text for dialect-tolerant intent matching."""
    t = _AR_DIACRITICS_RE.sub("", (text or "").strip().lower())
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return t


def _detect_intents(question: str) -> set[str]:
    """Identify targeted operational/admin topic(s) without falsely triggering full-site dumps."""
    q = _normalize_query(question)
    intents: set[str] = set()

    if any(w in q for w in ("camera", "cameras", "cam ", "cams", "cctv", "rtsp", "onvif", "live feed", "stream", "كاميرا", "كاميرات", "الكاميرا", "الكاميرات", "بث مباشر")):
        intents.add("cameras")
    if any(w in q for w in ("sensor", "sensors", "thermal", "temperature", "smoke", "gas", "heat", "حساس", "حساسات", "سنسور", "حرار", "دخان", "غاز")):
        intents.add("sensors")
    if any(w in q for w in ("alert", "alerts", "notification", "notifications", "unread", "تنبيه", "تنبيهات", "اشعار", "اشعارات", "انذار", "انذارات", "غير مقروء")):
        intents.add("alerts")
    if any(w in q for w in ("incident", "incidents", "violation", "violations", "critical", "hazard", "accident", "fall", "حادث", "حادثه", "حوادث", "مخالف", "مخالفات", "خطر", "حرجه", "مفتوحه", "محلوله", "سقوط", "وقع")):
        intents.add("incidents")
    if any(w in q for w in ("rule", "rules", "policy", "policies", "threshold", "constraint", "constraints", "قاعد", "قواعد", "قوانين", "سياس", "شروط", "قيود")):
        intents.add("rules")
    if any(w in q for w in ("zone", "zones", "department", "departments", "area", "areas", "restricted", "منطق", "مناطق", "قسم", "اقسام", "خطوط الانتاج", "محظور")):
        intents.add("zones")
    if any(w in q for w in ("event", "events", "detection", "detections", "recurring", "most common", "most frequent", "top violation", "حدث", "احداث", "رصد", "تتكرر", "متكرر", "اكتر مخالفه", "اكثر مخالفه")):
        intents.add("events")
    if any(w in q for w in ("sop", "manual", "procedure", "procedures", "protocol", "guideline", "guidelines", "how should", "what should", "اجراءات", "دليل السلامه", "تعليمات السلامه", "بروتوكول", "ازاي اتعامل")):
        intents.add("safety_docs")
    if any(w in q for w in ("employee", "employees", "staff", "user", "users", "member", "members", "account", "accounts", "role", "roles", "email", "emails", "audit", "retention", "موظف", "موظفين", "مستخدم", "مستخدمين", "حساب", "حسابات", "اعضاء", "ادوار", "ايميل", "تدقيق", "مين شغال", "مين مسجل", "عدد المستخدمين", "عدد الموظفين")):
        intents.add("admin_users")
    if any(w in q for w in ("who am i", "my profile", "my account", "my role", "my phone", "my email", "my address", "about me", "انا مين", "بياناتي", "معلوماتي", "حسابي", "دوري", "صلاحيتي", "عني", "رقمي", "عنواني", "ايميلي", "اسمي")):
        intents.add("self_profile")
        # Prevent "my email/account/role" from also pulling the full admin users directory
        if not any(w in q for w in ("all users", "employees", "staff", "members", "موظف", "مستخدمين", "اعضاء", "كل الحسابات")):
            intents.discard("admin_users")
    if any(w in q for w in ("compare", "comparison", "previous month", "last month", "قارن", "مقارنه", "الشهر اللي فات", "الشهر الماضي")):
        intents.add("comparison")

    # Broad factory-wide report/overview ONLY when explicitly requested AND no narrower specific topic was asked
    explicit_full_report = any(
        w in q
        for w in (
            "full report",
            "factory report",
            "safety report",
            "factory summary",
            "full summary",
            "executive summary",
            "overview",
            "overall status",
            "health check",
            "everything",
            "all data",
            "تقرير شامل",
            "تقرير كامل",
            "ملخص شامل",
            "ملخص المصنع",
            "نظره عامه",
            "حاله المصنع",
            "حاله السلامه في المصنع",
            "وضع المصنع",
            "كل حاجه",
            "تفاصيل المصنع",
            "معلومات المصنع",
            "تقرير السلامه",
        )
    )
    generic_summary = any(w in q for w in ("report", "summary", "تقرير", "ملخص"))

    if explicit_full_report and not intents:
        intents.add("report")
    elif generic_summary and not intents:
        intents.add("report")

    if not intents:
        intents.add("report")
    return intents


def _extract_query_filters(question: str) -> Dict[str, Any]:
    """Extract fine-grained filter criteria (severity, state, online/offline, unread, event type, count-only)."""
    q = _normalize_query(question)
    filters: Dict[str, Any] = {
        "severity": None,
        "state": None,
        "camera_status": None,
        "sensor_status": None,
        "rule_enabled": None,
        "alerts_unread_only": False,
        "event_type": None,
        "count_only": False,
        "names_only": False,
    }

    # Severity filter
    if any(w in q for w in ("critical", "حرج", "حرجه", "خطير جدا", "الخطيره")):
        filters["severity"] = "critical"
    elif any(w in q for w in ("high severity", "high priority", "عاليه الخطورة", "عالي الخطورة", "خطوره عاليه")):
        filters["severity"] = "high"
    elif any(w in q for w in ("medium severity", "متوسطه الخطورة", "متوسط الخطورة")):
        filters["severity"] = "medium"
    elif any(w in q for w in ("low severity", "منخفضه الخطورة", "بسيطه")):
        filters["severity"] = "low"

    # Incident state filter
    if any(w in q for w in ("open", "unresolved", "active incident", "مفتوح", "مفتوحه", "غير محلول", "لسه مفتوح")):
        filters["state"] = "open"
    elif any(w in q for w in ("resolved", "closed", "محلول", "محلوله", "مغلق", "مغلقه", "تم حل")):
        filters["state"] = "resolved"
    elif any(w in q for w in ("under review", "acknowledged", "قيد المراجعه", "تحت المراجعه")):
        filters["state"] = "under_review"

    # Camera / Sensor status filter
    if any(w in q for w in ("offline", "unavailable", "disconnected", "down", "not working", "غير متصل", "فصل", "فاصله", "معطل", "معطله", "مش شغال", "مش شغاله", "واقفه")):
        filters["camera_status"] = "unavailable"
        filters["sensor_status"] = "unavailable"
    elif any(w in q for w in ("online", "available", "connected", "working", "شغال", "شغاله", "متصل", "متصله", "تعمل")):
        filters["camera_status"] = "available"
        filters["sensor_status"] = "available"

    # Rules enabled/disabled filter
    if any(w in q for w in ("disabled rule", "inactive rule", "معطل", "معطله", "غير مفعل", "موقوف")):
        filters["rule_enabled"] = False
    elif any(w in q for w in ("active rule", "enabled rule", "مفعل", "مفعله", "نشط", "نشطه")):
        filters["rule_enabled"] = True

    # Alerts unread filter
    if any(w in q for w in ("unread", "new alert", "غير مقروء", "غير مقروءه", "لم تقرا", "جديده")):
        filters["alerts_unread_only"] = True

    # Specific safety event type hint
    if any(w in q for w in ("helmet", "hardhat", "vest", "ppe", "خوذه", "خوذ", "ستره", "معدات الوقايه")):
        filters["event_type"] = "ppe_violation"
    elif any(w in q for w in ("fall", "fallen", "سقوط", "وقع", "وقوع")):
        filters["event_type"] = "fall"
    elif any(w in q for w in ("fire", "smoke", "حريق", "نار", "دخان")):
        filters["event_type"] = "fire"
    elif any(w in q for w in ("restricted", "intrusion", "محظور", "دخول غير مصرح")):
        filters["event_type"] = "restricted_zone"

    # Count-focused phrasing
    if any(w in q for w in ("how many", "count", "number of", "كم ", "كام ", "عدد ")):
        filters["count_only"] = True

    # Names-only / ultra-concise phrasing (e.g. "عايز اسم الكاميرا بس", "names only", "بدون تفاصيل")
    if any(
        w in q
        for w in (
            "اسم الكاميرا",
            "اسماء الكاميرات",
            "الاسم بس",
            "الاسماء بس",
            "اسماء بس",
            "اسمها بس",
            "اسمهم بس",
            "الاسماء فقط",
            "الاسم فقط",
            "اسماء فقط",
            "اسم فقط",
            "بدون تفاصيل",
            "من غير تفاصيل",
            "مش عايز تفاصيل",
            "مش عايز الرصد",
            "names only",
            "only names",
            "only the name",
            "just the name",
            "just names",
            "without details",
            "no details",
        )
    ):
        filters["names_only"] = True

    return filters


def _resolve_conversational_intents(question: str, history_turns: Optional[List[Tuple[str, str]]] = None) -> set[str]:
    """Resolve intents from current question, inheriting prior user topic on short follow-ups/corrections."""
    q = _normalize_query(question)
    intents = _detect_intents(question)
    if intents != {"report"} or not history_turns:
        return intents

    # Check if user actually asked for an explicit full report — if so, keep "report"
    if any(w in q for w in ("تقرير شامل", "ملخص المصنع", "حاله السلامه", "full report", "overview", "summary", "تقرير")):
        return intents

    # Otherwise, inherit the last non-report user topic from recent conversation turns
    for role, content in reversed(history_turns):
        if role == "user":
            prev_intents = _detect_intents(content)
            if prev_intents and prev_intents != {"report"}:
                return prev_intents
    return intents


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class HybridRAGService:
    """Orchestrates authorized SQL retrieval, semantic vector search, LLM synthesis, and persistent chat."""

    # ------------------------------------------------------------------
    # Persistent Conversation Management
    # ------------------------------------------------------------------

    @staticmethod
    def list_conversations(
        db: Session,
        *,
        factory_id: UUID,
        user_id: UUID,
        search: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        stmt = (
            select(AIConversation)
            .where(
                AIConversation.factory_id == factory_id,
                AIConversation.user_id == user_id,
            )
            .order_by(AIConversation.updated_at.desc())
            .limit(limit)
        )
        if search and search.strip():
            stmt = stmt.where(func.lower(AIConversation.title).contains(search.strip().lower()))
        rows = db.execute(stmt).scalars().all()
        return [
            {
                "id": str(c.id),
                "title": c.title,
                "factory_id": str(c.factory_id),
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
            for c in rows
        ]

    @staticmethod
    def get_conversation_detail(
        db: Session,
        *,
        conversation_id: UUID,
        factory_id: UUID,
        user_id: UUID,
    ) -> Dict[str, Any]:
        conv = db.get(AIConversation, conversation_id)
        if conv is None:
            raise ResourceNotFoundException("Conversation", conversation_id)
        if conv.factory_id != factory_id or conv.user_id != user_id:
            raise TenantAccessDeniedException("Access denied to this conversation.")

        msgs = db.execute(
            select(AIMessage)
            .where(
                AIMessage.conversation_id == conv.id,
                AIMessage.factory_id == factory_id,
            )
            .order_by(AIMessage.created_at.asc())
        ).scalars().all()

        return {
            "id": str(conv.id),
            "title": conv.title,
            "created_at": conv.created_at.isoformat(),
            "updated_at": conv.updated_at.isoformat(),
            "messages": [
                {
                    "id": str(m.id),
                    "role": m.role,
                    "content": m.content,
                    "language": m.language,
                    "structured_data": m.structured_data,
                    "citations": m.citations or [],
                    "suggested_actions": m.suggested_actions or [],
                    "follow_up_questions": m.follow_up_questions or [],
                    "created_at": m.created_at.isoformat(),
                }
                for m in msgs
            ],
        }

    @staticmethod
    def rename_conversation(
        db: Session,
        *,
        conversation_id: UUID,
        factory_id: UUID,
        user_id: UUID,
        title: str,
    ) -> Dict[str, Any]:
        conv = db.get(AIConversation, conversation_id)
        if conv is None:
            raise ResourceNotFoundException("Conversation", conversation_id)
        if conv.factory_id != factory_id or conv.user_id != user_id:
            raise TenantAccessDeniedException("Access denied to this conversation.")
        conv.title = title.strip()[:200] or "New Chat"
        conv.updated_at = datetime.now(timezone.utc)
        db.flush()
        return {"id": str(conv.id), "title": conv.title, "updated_at": conv.updated_at.isoformat()}

    @staticmethod
    def delete_conversation(
        db: Session,
        *,
        conversation_id: UUID,
        factory_id: UUID,
        user_id: UUID,
    ) -> bool:
        conv = db.get(AIConversation, conversation_id)
        if conv is None:
            return False
        if conv.factory_id != factory_id or conv.user_id != user_id:
            raise TenantAccessDeniedException("Access denied to this conversation.")
        db.delete(conv)
        db.flush()
        return True

    @staticmethod
    def _get_or_create_conversation(
        db: Session,
        *,
        conversation_id: Optional[str],
        factory_id: UUID,
        user_id: UUID,
        first_question: str,
    ) -> AIConversation:
        if conversation_id:
            try:
                cid = UUID(str(conversation_id))
                conv = db.get(AIConversation, cid)
                if conv is not None:
                    if conv.factory_id != factory_id or conv.user_id != user_id:
                        raise TenantAccessDeniedException("Access denied to this conversation.")
                    return conv
            except ValueError:
                pass
        title = first_question.strip().splitlines()[0][:80] or "New Chat"
        conv = AIConversation(factory_id=factory_id, user_id=user_id, title=title)
        db.add(conv)
        db.flush()
        return conv

    # ------------------------------------------------------------------
    # Date Range & Intent Parsing (Arabic + English)
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_date_window(question: str, now: datetime) -> Tuple[Optional[datetime], Optional[datetime], str]:
        q = question.lower()
        if any(w in q for w in ("today", "النهارده", "اليوم")):
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            return start, now, "today"
        if any(w in q for w in ("yesterday", "امبارح", "أمس")):
            end = now.replace(hour=0, minute=0, second=0, microsecond=0)
            start = end - timedelta(days=1)
            return start, end, "yesterday"
        if any(w in q for w in ("last month", "الشهر اللي فات", "الشهر الماضي", "الشهر السابق")):
            first_this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            last_month_end = first_this_month
            last_month_start = (first_this_month - timedelta(days=1)).replace(day=1)
            return last_month_start, last_month_end, "last_month"
        if any(w in q for w in ("this month", "الشهر ده", "هذا الشهر")):
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            return start, now, "this_month"
        if any(w in q for w in ("week", "أسبوع", "الأسبوع")):
            return now - timedelta(days=7), now, "last_7_days"
        return None, None, "all_time"

    # ------------------------------------------------------------------
    # Controlled SQL Retrieval (ORM-only, Tenant-Isolated)
    # ------------------------------------------------------------------

    @classmethod
    def _retrieve_operational_sql(
        cls,
        db: Session,
        *,
        factory_id: UUID,
        user_id: UUID,
        role_code: str,
        question: str,
        lang: str,
        include_network_details: bool = False,
        resolved_intents: Optional[set[str]] = None,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """
        Retrieve authorized Category 1 operational metrics and records via SQLAlchemy ORM.
        Returns (facts_dict, citations, ui_blocks).
        """
        now = datetime.now(timezone.utc)
        q = _normalize_query(question)
        start_dt, end_dt, window_label = cls._parse_date_window(question, now)

        factory = db.get(Factory, factory_id)
        try:
            me = db.get(User, user_id)
        except Exception:
            me = None

        inc_base = select(Incident).where(Incident.factory_id == factory_id)
        count_stmt = select(Incident.severity, Incident.state, func.count(Incident.id)).where(
            Incident.factory_id == factory_id
        )
        if start_dt is not None:
            inc_base = inc_base.where(Incident.opened_at >= start_dt)
            count_stmt = count_stmt.where(Incident.opened_at >= start_dt)
        if end_dt is not None:
            inc_base = inc_base.where(Incident.opened_at <= end_dt)
            count_stmt = count_stmt.where(Incident.opened_at <= end_dt)

        grouped_counts = db.execute(count_stmt.group_by(Incident.severity, Incident.state)).all()
        total_incidents = 0
        critical_count = 0
        high_count = 0
        medium_count = 0
        low_count = 0
        open_count = 0
        ack_count = 0
        resolved_count = 0
        for sev, st, cnt in grouped_counts:
            c = int(cnt)
            total_incidents += c
            if sev == SeverityLevel.CRITICAL:
                critical_count += c
            elif sev == SeverityLevel.HIGH:
                high_count += c
            elif sev == SeverityLevel.MEDIUM:
                medium_count += c
            elif sev == SeverityLevel.LOW:
                low_count += c
            if st != IncidentState.RESOLVED:
                open_count += c
            else:
                resolved_count += c
            if st == IncidentState.UNDER_REVIEW:
                ack_count += c

        all_incidents = db.execute(inc_base.order_by(Incident.opened_at.desc()).limit(100)).scalars().all()

        # Comparison with previous month if asked
        compare_prev = any(w in q for w in ("compare", "قارن", "مقارنه", "الشهر اللي فات", "previous month", "last month"))
        prev_month_count: Optional[int] = None
        if compare_prev:
            first_this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            last_month_start = (first_this_month - timedelta(days=1)).replace(day=1)
            prev_month_count = db.execute(
                select(func.count())
                .select_from(Incident)
                .where(
                    Incident.factory_id == factory_id,
                    Incident.opened_at >= last_month_start,
                    Incident.opened_at < first_this_month,
                )
            ).scalar_one()

        # Cameras, Sensors, Rules, Departments, Zones, Evidence count
        cameras = db.execute(
            select(Camera).where(Camera.factory_id == factory_id).order_by(Camera.name)
        ).scalars().all()
        sensors = db.execute(
            select(Sensor).where(Sensor.factory_id == factory_id).order_by(Sensor.name)
        ).scalars().all()
        all_rules = db.execute(
            select(SafetyRule).where(SafetyRule.factory_id == factory_id).order_by(SafetyRule.name)
        ).scalars().all()
        rules = [r for r in all_rules if r.is_enabled]
        departments = db.execute(
            select(Department).where(Department.factory_id == factory_id).order_by(Department.name)
        ).scalars().all()
        try:
            zones = db.execute(
                select(MonitoringZone).where(MonitoringZone.factory_id == factory_id).order_by(MonitoringZone.name)
            ).scalars().all()
        except Exception:
            zones = []
        try:
            evidence_count = db.execute(
                select(func.count()).select_from(EvidenceFile).where(EvidenceFile.factory_id == factory_id)
            ).scalar_one()
        except Exception:
            evidence_count = 0
        try:
            recent_alerts = db.execute(
                select(Alert)
                .where(Alert.factory_id == factory_id)
                .order_by(Alert.created_at.desc())
                .limit(30)
            ).scalars().all()
            alerts_total = db.execute(
                select(func.count()).select_from(Alert).where(Alert.factory_id == factory_id)
            ).scalar_one()
            alerts_unread = db.execute(
                select(func.count())
                .select_from(Alert)
                .where(Alert.factory_id == factory_id, Alert.read_at.is_(None))
            ).scalar_one()
        except Exception:
            recent_alerts = []
            alerts_total = 0
            alerts_unread = 0

        # Top recurring event types
        event_counts = db.execute(
            select(Event.event_type, func.count(Event.id))
            .where(Event.factory_id == factory_id)
            .group_by(Event.event_type)
            .order_by(func.count(Event.id).desc())
        ).all()
        total_events = sum(int(cnt) for _, cnt in event_counts)

        cam_available = sum(1 for c in cameras if c.status == SourceStatus.AVAILABLE)
        cam_unavailable = sum(1 for c in cameras if c.status == SourceStatus.UNAVAILABLE)
        sensor_available = sum(1 for s in sensors if s.status == SourceStatus.AVAILABLE)
        sensor_unavailable = sum(1 for s in sensors if s.status == SourceStatus.UNAVAILABLE)
        camera_ctx = fetch_factory_camera_safety_context(
            db,
            factory_id=factory_id,
            limit=50,
            include_network_details=include_network_details,
        )

        facts: Dict[str, Any] = {
            "factory_name": factory.name if factory else "Operix Plant",
            "factory_timezone": factory.timezone if factory else "UTC",
            "current_user": {
                "full_name": me.full_name if me else "Operix User",
                "email": me.email if me else "",
                "phone": getattr(me, "phone", None) if me else None,
                "contact_number": getattr(me, "contact_number", None) if me else None,
                "address": getattr(me, "address", None) if me else None,
                "job_title": getattr(me, "job_title", None) if me else None,
                "bio": getattr(me, "bio", None) if me else None,
                "role_code": role_code,
                "status": me.status.value if me and hasattr(me.status, "value") else "active",
            },
            "window": window_label,
            "total_incidents": total_incidents,
            "critical_incidents": critical_count,
            "high_incidents": high_count,
            "medium_incidents": medium_count,
            "low_incidents": low_count,
            "open_incidents": open_count,
            "acknowledged_incidents": ack_count,
            "resolved_incidents": resolved_count,
            "prev_month_incidents": prev_month_count,
            "total_events": total_events,
            "evidence_files_count": int(evidence_count or 0),
            "alerts_total": int(alerts_total or 0),
            "alerts_unread": int(alerts_unread or 0),
            "alerts": [
                {
                    "id": str(al.id),
                    "message": al.message,
                    "severity": al.severity.value if hasattr(al.severity, "value") else str(al.severity),
                    "status": al.status.value if hasattr(al.status, "value") else str(al.status),
                    "is_read": al.read_at is not None,
                    "resolved": al.resolved_at is not None,
                    "acknowledged": al.acknowledged_at is not None,
                    "created_at": al.created_at.isoformat() if al.created_at else None,
                }
                for al in recent_alerts[:25]
            ],
            "cameras_total": len(cameras),
            "cameras_available": cam_available,
            "cameras_unavailable": cam_unavailable,
            "cameras": camera_ctx["cameras"],
            "recent_camera_events": camera_ctx["recent_camera_events"],
            "sensors_total": len(sensors),
            "sensors_available": sensor_available,
            "sensors_unavailable": sensor_unavailable,
            "sensors": [
                {
                    "id": str(s.id),
                    "name": s.name,
                    "sensor_type": s.sensor_type,
                    "unit": s.unit,
                    "status": s.status.value if hasattr(s.status, "value") else str(s.status),
                    "location_label": s.location_label,
                }
                for s in sensors[:30]
            ],
            "active_rules": len(rules),
            "total_rules": len(all_rules),
            "departments": [{"id": str(d.id), "name": d.name} for d in departments],
            "zones": [
                {
                    "id": str(z.id),
                    "name": z.name,
                    "zone_type": z.zone_type,
                    "is_active": bool(getattr(z, "is_active", True)),
                    "is_restricted": str(z.zone_type).lower() == "restricted",
                }
                for z in zones[:30]
            ],
            "top_events": [
                {"event_type": et.value if hasattr(et, "value") else str(et), "count": int(cnt)}
                for et, cnt in event_counts
            ],
            "recent_incidents": [
                {
                    "id": str(inc.id),
                    "type": inc.incident_type.value,
                    "severity": inc.severity.value,
                    "state": inc.state.value,
                    "opened_at": inc.opened_at.isoformat(),
                    "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
                    "summary": getattr(inc, "summary", None),
                }
                for inc in all_incidents[:15]
            ],
            "safety_rules": [
                {
                    "id": str(r.id),
                    "name": r.name,
                    "event_type": r.event_type.value,
                    "severity": r.severity.value,
                    "is_enabled": bool(r.is_enabled),
                    "cooldown_s": getattr(r, "cooldown_s", None),
                }
                for r in all_rules[:25]
            ],
        }

        intents = resolved_intents if resolved_intents is not None else _detect_intents(question)
        filters = _extract_query_filters(question)

        # Apply incident sub-filters for scoped citations & structured tables
        filtered_inc_objs = list(all_incidents)
        if filters["severity"]:
            filtered_inc_objs = [i for i in filtered_inc_objs if i.severity.value == filters["severity"]]
        if filters["state"] == "open":
            filtered_inc_objs = [i for i in filtered_inc_objs if i.state != IncidentState.RESOLVED]
        elif filters["state"] == "resolved":
            filtered_inc_objs = [i for i in filtered_inc_objs if i.state == IncidentState.RESOLVED]
        elif filters["state"] == "under_review":
            filtered_inc_objs = [i for i in filtered_inc_objs if i.state == IncidentState.UNDER_REVIEW]
        if filters["event_type"]:
            filtered_inc_objs = [
                i for i in filtered_inc_objs
                if filters["event_type"] in i.incident_type.value.lower()
            ]

        # Strictly intent-scoped citations (no unrelated module noise)
        citations: List[Dict[str, Any]] = []
        if intents & {"incidents", "comparison", "report"}:
            for inc in filtered_inc_objs[:3]:
                citations.append({
                    "source_title": f"Incident {inc.incident_type.value} ({inc.severity.value})",
                    "source_type": "incident_record",
                    "source_id": str(inc.id),
                    "snippet": f"State: {inc.state.value}, Opened: {inc.opened_at.strftime('%Y-%m-%d %H:%M')}",
                    "similarity_score": 1.0,
                })
        if intents & {"cameras", "events", "report"}:
            for ev in camera_ctx["recent_camera_events"][:3]:
                cam_label = ev.get("camera_name") or "Camera"
                citations.append({
                    "source_title": f"Camera Event: {ev['event_type']} ({cam_label})",
                    "source_type": "camera_event",
                    "source_id": ev["id"],
                    "snippet": f"Confidence: {ev.get('confidence')}, Occurred: {ev.get('occurred_at')}",
                    "similarity_score": 1.0,
                })
        if "alerts" in intents:
            for al in recent_alerts[:3]:
                citations.append({
                    "source_title": f"Alert ({al.severity.value if hasattr(al.severity, 'value') else al.severity})",
                    "source_type": "alert_record",
                    "source_id": str(al.id),
                    "snippet": (al.message or "")[:160],
                    "similarity_score": 1.0,
                })
        if "rules" in intents and not (intents & {"incidents", "report"}):
            for r in all_rules[:3]:
                citations.append({
                    "source_title": f"Safety Rule: {r.name}",
                    "source_type": "safety_rule",
                    "source_id": str(r.id),
                    "snippet": f"Event: {r.event_type.value}, Severity: {r.severity.value}, Enabled: {r.is_enabled}",
                    "similarity_score": 1.0,
                })
        if "sensors" in intents and not (intents & {"incidents", "report"}):
            for s in sensors[:3]:
                citations.append({
                    "source_title": f"Sensor: {s.name}",
                    "source_type": "sensor_record",
                    "source_id": str(s.id),
                    "snippet": f"Type: {s.sensor_type or '—'}, Status: {s.status.value if hasattr(s.status, 'value') else s.status}",
                    "similarity_score": 1.0,
                })

        # Strictly intent-scoped structured UI data (no site-wide widget dump on focused questions)
        structured: Optional[Dict[str, Any]] = None
        if filters.get("names_only") or intents == {"self_profile"} or intents == {"safety_docs"} or intents == {"admin_users"}:
            structured = None
        elif intents == {"cameras"}:
            structured = {
                "kpis": [
                    {"label": "إجمالي الكاميرات" if lang == "ar" else "Total Cameras", "value": len(cameras), "tone": "neutral"},
                    {"label": "متصلة" if lang == "ar" else "Online", "value": cam_available, "tone": "success"},
                    {"label": "غير متصلة" if lang == "ar" else "Offline", "value": cam_unavailable, "tone": "danger" if cam_unavailable else "success"},
                ],
                "chart": None,
                "table": None,
            }
        elif intents == {"sensors"}:
            structured = {
                "kpis": [
                    {"label": "إجمالي الحساسات" if lang == "ar" else "Total Sensors", "value": len(sensors), "tone": "neutral"},
                    {"label": "متصلة" if lang == "ar" else "Online", "value": sensor_available, "tone": "success"},
                    {"label": "غير متصلة" if lang == "ar" else "Offline", "value": sensor_unavailable, "tone": "warning" if sensor_unavailable else "success"},
                ],
                "chart": None,
                "table": None,
            }
        elif intents == {"rules"}:
            disabled_rules = len(all_rules) - len(rules)
            structured = {
                "kpis": [
                    {"label": "إجمالي القواعد" if lang == "ar" else "Total Rules", "value": len(all_rules), "tone": "neutral"},
                    {"label": "مفعّلة" if lang == "ar" else "Enabled", "value": len(rules), "tone": "success"},
                    {"label": "معطّلة" if lang == "ar" else "Disabled", "value": disabled_rules, "tone": "warning" if disabled_rules else "neutral"},
                ],
                "chart": None,
                "table": None,
            }
        elif intents == {"alerts"}:
            structured = {
                "kpis": [
                    {"label": "إجمالي التنبيهات" if lang == "ar" else "Total Alerts", "value": int(alerts_total or 0), "tone": "neutral"},
                    {"label": "غير مقروءة" if lang == "ar" else "Unread", "value": int(alerts_unread or 0), "tone": "danger" if alerts_unread else "success"},
                    {"label": "مقروءة" if lang == "ar" else "Read", "value": max(0, int(alerts_total or 0) - int(alerts_unread or 0)), "tone": "success"},
                ],
                "chart": None,
                "table": None,
            }
        elif intents == {"zones"}:
            restricted_cnt = sum(1 for z in zones if str(z.zone_type).lower() == "restricted")
            structured = {
                "kpis": [
                    {"label": "الأقسام" if lang == "ar" else "Departments", "value": len(departments), "tone": "primary"},
                    {"label": "مناطق المراقبة" if lang == "ar" else "Zones", "value": len(zones), "tone": "neutral"},
                    {"label": "مناطق محظورة" if lang == "ar" else "Restricted", "value": restricted_cnt, "tone": "warning" if restricted_cnt else "neutral"},
                ],
                "chart": None,
                "table": None,
            }
        elif intents <= {"events"}:
            chart = None
            if facts["top_events"]:
                chart = {
                    "type": "bar",
                    "title": "توزيع المخالفات والأحداث" if lang == "ar" else "Events Breakdown",
                    "labels": [e["event_type"] for e in facts["top_events"][:6]],
                    "values": [e["count"] for e in facts["top_events"][:6]],
                }
            structured = {
                "kpis": [
                    {"label": "إجمالي الأحداث" if lang == "ar" else "Total Events", "value": total_events, "tone": "primary"},
                    {"label": "أنواع المخالفات" if lang == "ar" else "Event Types", "value": len(facts["top_events"]), "tone": "neutral"},
                ],
                "chart": chart,
                "table": None,
            }
        elif "report" not in intents and (intents & {"incidents", "comparison"}):
            inc_kpis = [
                {"label": "إجمالي الحوادث" if lang == "ar" else "Total Incidents", "value": total_incidents, "tone": "neutral"},
                {"label": "مفتوحة" if lang == "ar" else "Open", "value": open_count, "tone": "warning" if open_count else "success"},
                {"label": "حرجة" if lang == "ar" else "Critical", "value": critical_count, "tone": "danger" if critical_count else "success"},
                {"label": "محلولة" if lang == "ar" else "Resolved", "value": resolved_count, "tone": "success"},
            ]
            structured = {
                "kpis": inc_kpis,
                "chart": None,
                "table": None,
            }
        else:
            # Explicit full factory report / executive overview
            kpis = [
                {"label": "إجمالي الحوادث" if lang == "ar" else "Total Incidents", "value": total_incidents, "tone": "neutral"},
                {"label": "الحوادث الحرجة" if lang == "ar" else "Critical", "value": critical_count, "tone": "danger" if critical_count else "success"},
                {"label": "الكاميرات المتصلة" if lang == "ar" else "Cameras Online", "value": f"{cam_available}/{len(cameras)}", "tone": "success" if cam_unavailable == 0 else "warning"},
                {"label": "قواعد السلامة" if lang == "ar" else "Active Rules", "value": len(rules), "tone": "primary"},
            ]
            chart = None
            if facts["top_events"]:
                chart = {
                    "type": "bar",
                    "title": "توزيع المخالفات والأحداث" if lang == "ar" else "Events Breakdown",
                    "labels": [e["event_type"] for e in facts["top_events"][:6]],
                    "values": [e["count"] for e in facts["top_events"][:6]],
                }
            structured = {"kpis": kpis, "chart": chart, "table": None}

        return facts, citations, structured

    @classmethod
    def _retrieve_sensitive_admin_sql(
        cls,
        db: Session,
        *,
        factory_id: UUID,
        lang: str,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[str]]:
        """
        Category 2 Administrator-only SQL retrieval.
        Caller MUST verify ai.sensitive_data.read BEFORE calling this method.
        Applies strict field-level filtering — NEVER returns password_hash or tokens.
        """
        factory = db.get(Factory, factory_id)
        total_users = db.execute(
            select(func.count())
            .select_from(FactoryMembership)
            .where(FactoryMembership.factory_id == factory_id)
        ).scalar_one()
        rows = db.execute(
            select(User, FactoryMembership, Role)
            .join(FactoryMembership, FactoryMembership.user_id == User.id)
            .join(Role, Role.id == FactoryMembership.role_id)
            .where(FactoryMembership.factory_id == factory_id)
            .order_by(User.created_at.desc())
            .limit(50)
        ).all()

        employees: List[Dict[str, Any]] = []
        record_ids: List[str] = []
        for u, m, r in rows:
            record_ids.append(str(u.id))
            employees.append(
                AISecurityService.filter_employee_record({
                    "user_id": str(u.id),
                    "full_name": u.full_name,
                    "email": u.email,
                    "role_code": r.code,
                    "role_name": r.name,
                    "status": u.status.value,
                    "is_active": m.is_active,
                    "activated_at": u.activated_at.isoformat() if u.activated_at else None,
                    "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                    "created_at": u.created_at.isoformat(),
                })
            )

        evidence_rows = db.execute(
            select(EvidenceFile)
            .where(EvidenceFile.factory_id == factory_id)
            .order_by(EvidenceFile.created_at.desc())
            .limit(10)
        ).scalars().all()
        for ev in evidence_rows:
            record_ids.append(str(ev.id))

        facts = {
            "factory": {
                "id": str(factory.id) if factory else str(factory_id),
                "name": factory.name if factory else "Operix Factory",
                "slug": factory.slug if factory else "",
                "status": factory.status.value if factory else "active",
                "timezone": factory.timezone if factory else "UTC",
                "evidence_retention_days": factory.evidence_retention_days if factory else 30,
            },
            "total_users": int(total_users or len(employees)),
            "employees": employees,
            "restricted_evidence": [
                {
                    "id": str(ev.id),
                    "event_id": str(ev.event_id),
                    "kind": ev.kind.value,
                    "size_bytes": ev.size_bytes,
                    "created_at": ev.created_at.isoformat(),
                }
                for ev in evidence_rows
            ],
        }
        citations = [
            {
                "source_title": f"Admin Factory Directory ({len(employees)} users)",
                "source_type": "admin_sensitive_record",
                "source_id": str(factory_id),
                "snippet": "Authorized administrator-only employee & factory metadata.",
                "similarity_score": 1.0,
            }
        ]
        return facts, citations, record_ids

    # ------------------------------------------------------------------
    # Semantic Vector Retrieval (pgvector / DB chunks + permission filter)
    # ------------------------------------------------------------------

    @classmethod
    def _retrieve_vector_chunks(
        cls,
        db: Session,
        *,
        factory_id: UUID,
        question: str,
        include_sensitive: bool,
        top_k: int = 4,
    ) -> List[Dict[str, Any]]:
        """Retrieve authorized semantic document chunks scoped to factory_id and classification."""
        allowed_classes = ["ordinary", "sensitive"] if include_sensitive else ["ordinary"]
        rows = db.execute(
            select(AIDocumentChunk, AIDocument)
            .join(AIDocument, AIDocument.id == AIDocumentChunk.document_id)
            .where(
                AIDocumentChunk.factory_id == factory_id,
                AIDocumentChunk.classification.in_(allowed_classes),
            )
            .limit(100)
        ).all()

        if not rows:
            return []

        # Attempt real embedding if configured, otherwise lexical + keyword overlap scoring
        query_vec: Optional[List[float]] = None
        try:
            from llm_rag_assistant.providers.embedding_provider import get_embedding_provider
            emb_provider = get_embedding_provider()
            query_vec = emb_provider.embed_query(question).tolist()
        except Exception:
            query_vec = None

        q_tokens = {t for t in re.findall(r"[\w\u0600-\u06FF]+", question.lower()) if len(t) > 1}
        scored: List[Tuple[float, AIDocumentChunk, AIDocument]] = []
        for chunk, doc in rows:
            score = 0.0
            if query_vec and isinstance(chunk.embedding, list) and len(chunk.embedding) == len(query_vec):
                score = _cosine_similarity(query_vec, chunk.embedding)
            else:
                c_tokens = {t for t in re.findall(r"[\w\u0600-\u06FF]+", chunk.content.lower()) if len(t) > 1}
                overlap = len(q_tokens & c_tokens)
                score = overlap / max(1, len(q_tokens))
            if score > 0.05:
                scored.append((score, chunk, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "source_title": doc.title,
                "source_type": doc.source_type,
                "source_id": str(doc.id),
                "classification": chunk.classification,
                "snippet": chunk.content[:240],
                "content": chunk.content,
                "similarity_score": round(float(score), 3),
            }
            for score, chunk, doc in scored[:top_k]
        ]

    @staticmethod
    def _filter_incidents(incidents: List[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        out = list(incidents)
        if filters.get("severity"):
            out = [i for i in out if i.get("severity") == filters["severity"]]
        if filters.get("state") == "open":
            out = [i for i in out if i.get("state") != "resolved"]
        elif filters.get("state") == "resolved":
            out = [i for i in out if i.get("state") == "resolved"]
        elif filters.get("state") == "under_review":
            out = [i for i in out if i.get("state") == "under_review"]
        if filters.get("event_type"):
            out = [i for i in out if filters["event_type"] in str(i.get("type", "")).lower()]
        return out

    @classmethod
    def _build_scoped_llm_context(
        cls,
        *,
        intents: set[str],
        filters: Dict[str, Any],
        op_facts: Dict[str, Any],
        admin_facts: Optional[Dict[str, Any]],
        vector_chunks: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Slice context strictly to ONLY the requested topic(s) so the LLM never dumps unrelated site modules."""
        scoped: Dict[str, Any] = {
            "factory_name": op_facts.get("factory_name", "Operix Plant"),
            "requested_topics": sorted(intents),
        }
        active_filters = {k: v for k, v in filters.items() if v}
        if active_filters:
            scoped["applied_filters"] = active_filters

        if "self_profile" in intents:
            scoped["current_user"] = op_facts.get("current_user")

        if "cameras" in intents or "report" in intents:
            cams = list(op_facts.get("cameras") or [])
            if filters.get("camera_status"):
                cams = [c for c in cams if str(c.get("status", "")).lower() == filters["camera_status"]]
            scoped["cameras"] = {
                "total": op_facts.get("cameras_total", 0),
                "online": op_facts.get("cameras_available", 0),
                "offline": op_facts.get("cameras_unavailable", 0),
                "items": cams[:15],
            }
            if op_facts.get("recent_camera_events") and not filters.get("names_only") and ("cameras" in intents or "events" in intents):
                scoped["recent_camera_events"] = op_facts["recent_camera_events"][:8]

        if "sensors" in intents or "report" in intents:
            sensors = list(op_facts.get("sensors") or [])
            if filters.get("sensor_status"):
                sensors = [s for s in sensors if str(s.get("status", "")).lower() == filters["sensor_status"]]
            scoped["sensors"] = {
                "total": op_facts.get("sensors_total", 0),
                "online": op_facts.get("sensors_available", 0),
                "offline": op_facts.get("sensors_unavailable", 0),
                "items": sensors[:15],
            }

        if "alerts" in intents or "report" in intents:
            alerts = list(op_facts.get("alerts") or [])
            if filters.get("alerts_unread_only"):
                alerts = [a for a in alerts if not a.get("is_read")]
            if filters.get("severity"):
                alerts = [a for a in alerts if a.get("severity") == filters["severity"]]
            scoped["alerts"] = {
                "total": op_facts.get("alerts_total", 0),
                "unread": op_facts.get("alerts_unread", 0),
                "matching_count": len(alerts),
                "items": alerts[:15],
            }

        if "rules" in intents or "report" in intents:
            rules = list(op_facts.get("safety_rules") or [])
            if filters.get("rule_enabled") is True:
                rules = [r for r in rules if r.get("is_enabled")]
            elif filters.get("rule_enabled") is False:
                rules = [r for r in rules if not r.get("is_enabled")]
            scoped["safety_rules"] = {
                "total": op_facts.get("total_rules", len(rules)),
                "enabled": op_facts.get("active_rules", 0),
                "items": rules[:20],
            }

        if "zones" in intents or "report" in intents:
            scoped["departments"] = op_facts.get("departments") or []
            scoped["zones"] = op_facts.get("zones") or []

        if "events" in intents or "report" in intents:
            scoped["events"] = {
                "total": op_facts.get("total_events", 0),
                "top_events": op_facts.get("top_events") or [],
            }
            if op_facts.get("recent_camera_events"):
                scoped["recent_camera_events"] = op_facts["recent_camera_events"][:8]

        if "incidents" in intents or "comparison" in intents or "report" in intents:
            filtered_inc = cls._filter_incidents(op_facts.get("recent_incidents") or [], filters)
            scoped["incidents"] = {
                "window": op_facts.get("window", "all_time"),
                "total": op_facts.get("total_incidents", 0),
                "open": op_facts.get("open_incidents", 0),
                "under_review": op_facts.get("acknowledged_incidents", 0),
                "resolved": op_facts.get("resolved_incidents", 0),
                "by_severity": {
                    "critical": op_facts.get("critical_incidents", 0),
                    "high": op_facts.get("high_incidents", 0),
                    "medium": op_facts.get("medium_incidents", 0),
                    "low": op_facts.get("low_incidents", 0),
                },
                "prev_month_incidents": op_facts.get("prev_month_incidents"),
                "matching_items": filtered_inc[:12],
            }

        if admin_facts is not None and ("admin_users" in intents or "report" in intents):
            scoped["administrator_sensitive_data"] = admin_facts

        relevant_docs = [
            {"title": c["source_title"], "content": c["content"]}
            for c in vector_chunks
            if "safety_docs" in intents or float(c.get("similarity_score", 0)) >= 0.25
        ]
        if relevant_docs:
            scoped["safety_documents"] = relevant_docs

        return scoped

    # ------------------------------------------------------------------
    # Grounded Answer Synthesis (Real LLM when configured, else structured)
    # ------------------------------------------------------------------

    @classmethod
    def _synthesize_answer(
        cls,
        *,
        question: str,
        lang: str,
        op_facts: Dict[str, Any],
        admin_facts: Optional[Dict[str, Any]],
        vector_chunks: List[Dict[str, Any]],
        history_turns: List[Tuple[str, str]],
        resolved_intents: Optional[set[str]] = None,
    ) -> Tuple[str, str, str, bool]:
        """
        Return (answer_markdown, provider_name, model_name, is_mock).
        Never fabricates numbers; uses real LLM when configured and reachable.
        Strictly answers ONLY the requested topic(s) without dumping unrelated modules.
        """
        from llm_rag_assistant.config.settings import get_settings
        from llm_rag_assistant.providers.llm_provider import ChatMessage, get_llm_provider

        cfg = get_settings()
        is_mock = cfg.llm_provider == "mock"
        intents = resolved_intents if resolved_intents is not None else _resolve_conversational_intents(question, history_turns)
        filters = _extract_query_filters(question)

        if not is_mock:
            try:
                provider = get_llm_provider()
                admin_note_ar = (
                    " تنبيه صلاحيات: المستخدم factory_admin مصرح له برؤية administrator_sensitive_data فقط عندما يسأل عنها."
                    if admin_facts is not None and ("admin_users" in intents or "report" in intents)
                    else ""
                )
                admin_note_en = (
                    " AUTHORIZATION NOTE: Backend RBAC verified factory_admin; administrator_sensitive_data is authorized when relevant to the question."
                    if admin_facts is not None and ("admin_users" in intents or "report" in intents)
                    else ""
                )
                sys_prompt = (
                    "أنت المساعد الذكي لمنصة Operix للسلامة الصناعية. افهم العامية المصرية والفصحى والإنجليزية بطلاقة ورد بأسلوب طبيعي ذكي ومباشر.\n"
                    "قواعد صارمة جدًا:\n"
                    "1. أجب على سؤال المستخدم المحدد فقط بدقة واختصار مباشر — ممنوع تمامًا سرد أقسام أو جداول أو رصد أو تفاصيل إضافية لم يطلبها.\n"
                    "2. انتبه للمحادثة السابقة؛ إذا صحّحك المستخدم أو قال 'مش عايز ده، عايز اسم الكاميرا بس' أو 'بدون تفاصيل'، التزم بطلبه الجديد حرفيًا وأعطه المطلوب فقط بأقصر شكل ممكن (مثلاً قائمة أسماء فقط بدون جداول أو رصد).\n"
                    "3. إذا سأل عن رقم محدد، ابدأ بالرقم مباشرة. وإذا لم توجد عناصر مطابقة، قل ذلك بوضوح في سطر واحد بدون حشو.\n"
                    "4. التزم فقط بالحقائق والأرقام الموجودة في VERIFIED CONTEXT ولا تخترع أي اسم أو رقم أو معرف." + admin_note_ar
                    if lang == "ar"
                    else "You are the Operix Industrial AI Safety Assistant. Respond STRICTLY in ENGLISH only, even if earlier turns were in Arabic.\n"
                    "STRICT RULES:\n"
                    "1. Answer ONLY the user's exact question directly and concisely. NEVER dump unrelated modules, extra tables, detections, or site-wide summaries unless explicitly asked.\n"
                    "2. Pay close attention to conversation history: if the user corrects you or asks for 'names only' / 'without details', obey literally with a minimal clean list of ONLY what they asked for.\n"
                    "3. If zero items match, state that concisely in one line — never pad with unrelated records.\n"
                    "4. Rely strictly on VERIFIED CONTEXT; never invent numbers, names, or IDs." + admin_note_en
                )
                context_payload = cls._build_scoped_llm_context(
                    intents=intents,
                    filters=filters,
                    op_facts=op_facts,
                    admin_facts=admin_facts,
                    vector_chunks=vector_chunks,
                )
                msgs: List[ChatMessage] = [ChatMessage(role="system", content=sys_prompt)]
                for role, content in history_turns[-8:]:
                    msgs.append(ChatMessage(role=role, content=content))
                lang_reminder = (
                    "أجب باللغة العربية فقط وعلى الجزء المطلوب بالضبط في سؤال المستخدم بدون أي تفاصيل زائدة."
                    if lang == "ar"
                    else "Respond strictly in English only, answering ONLY what was asked with zero extra fluff."
                )
                msgs.append(
                    ChatMessage(
                        role="user",
                        content=f"VERIFIED CONTEXT:\n{context_payload}\n\nUSER QUESTION:\n{question}\n\n{lang_reminder}",
                    )
                )
                answer = provider.generate(msgs, temperature=0.1)
                return answer, provider.provider_name, provider.model_name, False
            except Exception as exc:
                logger.warning("Real LLM provider failed, falling back to deterministic synthesis: %s", exc)

        # Precision-scoped deterministic synthesis from real DB + vector records
        lines: List[str] = []
        is_ar = lang == "ar"
        factory_name = op_facts.get("factory_name", "Operix Plant")

        if "self_profile" in intents and op_facts.get("current_user"):
            cu = op_facts["current_user"]
            if is_ar:
                lines.append("### بيانات حسابك الحالي")
                lines.append(f"- **الاسم:** {cu['full_name']}")
                lines.append(f"- **البريد الإلكتروني:** `{cu['email']}`")
                if cu.get("job_title"):
                    lines.append(f"- **المسمى الوظيفي:** {cu['job_title']}")
                if cu.get("phone"):
                    lines.append(f"- **رقم الهاتف:** `{cu['phone']}`")
                if cu.get("contact_number"):
                    lines.append(f"- **رقم التواصل الإضافي:** `{cu['contact_number']}`")
                if cu.get("address"):
                    lines.append(f"- **العنوان:** {cu['address']}")
                lines.append(f"- **الدور (Role):** `{cu['role_code']}` | **الحالة:** {cu['status']}")
            else:
                lines.append("### Your Profile Details")
                lines.append(f"- **Name:** {cu['full_name']}")
                lines.append(f"- **Email:** `{cu['email']}`")
                if cu.get("job_title"):
                    lines.append(f"- **Job Title:** {cu['job_title']}")
                if cu.get("phone"):
                    lines.append(f"- **Phone:** `{cu['phone']}`")
                if cu.get("contact_number"):
                    lines.append(f"- **Contact Number:** `{cu['contact_number']}`")
                if cu.get("address"):
                    lines.append(f"- **Address:** {cu['address']}")
                lines.append(f"- **Role:** `{cu['role_code']}` | **Status:** {cu['status']}")

        if admin_facts is not None and ("admin_users" in intents or "report" in intents):
            emps = admin_facts["employees"]
            total_u = admin_facts.get("total_users", len(emps))
            fac = admin_facts["factory"]
            if is_ar:
                lines.append(f"### المستخدمون المسجلون في **{fac['name']}** ({total_u})")
                if not filters["count_only"] or len(emps) <= 10:
                    lines.append(f"- **إجمالي المستخدمين:** **{total_u}** | **مدة حفظ الأدلة:** {fac['evidence_retention_days']} يوم")
                if emps:
                    lines.append("\n| الاسم | البريد الإلكتروني | الدور | الحالة |")
                    lines.append("|---|---|---|---|")
                    for e in emps[:20]:
                        lines.append(f"| {e['full_name']} | {e['email']} | {e['role_code']} | {e['status']} |")
            else:
                lines.append(f"### Registered Users — **{fac['name']}** ({total_u})")
                lines.append(f"- **Total Users:** **{total_u}** | **Evidence Retention:** {fac['evidence_retention_days']} days")
                if emps:
                    lines.append("\n| Name | Email | Role | Status |")
                    lines.append("|---|---|---|---|")
                    for e in emps[:20]:
                        lines.append(f"| {e['full_name']} | {e['email']} | {e['role_code']} | {e['status']} |")

        if "cameras" in intents or "report" in intents:
            cams = list(op_facts.get("cameras") or [])
            if filters["camera_status"]:
                cams = [c for c in cams if str(c.get("status", "")).lower() == filters["camera_status"]]
            if filters.get("names_only") and "report" not in intents:
                if cams:
                    header = (
                        "أسماء الكاميرات المتصلة:" if filters["camera_status"] == "available"
                        else "أسماء الكاميرات غير المتصلة:" if filters["camera_status"] == "unavailable"
                        else "أسماء الكاميرات:"
                    ) if is_ar else (
                        "Online cameras:" if filters["camera_status"] == "available"
                        else "Offline cameras:" if filters["camera_status"] == "unavailable"
                        else "Cameras:"
                    )
                    lines.append(f"**{header}**")
                    for idx, c in enumerate(cams[:20], start=1):
                        lines.append(f"{idx}. **{c['name']}**")
                else:
                    lines.append("لا توجد كاميرات مطابقة حاليًا." if is_ar else "No matching cameras found.")
            elif is_ar:
                if filters["camera_status"] == "unavailable":
                    lines.append(f"\n### الكاميرات غير المتصلة (**{len(cams)}** من {op_facts['cameras_total']})")
                elif filters["camera_status"] == "available":
                    lines.append(f"\n### الكاميرات المتصلة حاليًا (**{len(cams)}** من {op_facts['cameras_total']})")
                else:
                    lines.append(f"\n### الكاميرات (**{factory_name}**)")
                    lines.append(f"- **الإجمالي:** {op_facts['cameras_total']} | **متصلة:** {op_facts['cameras_available']} | **غير متصلة:** {op_facts['cameras_unavailable']}")
                if cams:
                    show_ip = any("current_ip" in c for c in cams)
                    lines.append("\n| الكاميرا | الموقع | الحالة | ONVIF |" + (" IP |" if show_ip else ""))
                    lines.append("|---|---|---|---|" + ("---|" if show_ip else ""))
                    for c in cams[:15]:
                        row = f"| {c['name']} | {c.get('location_label') or '—'} | {c['status']} | {'نعم' if c.get('onvif_supported') else 'لا'} |"
                        if show_ip:
                            row += f" {c.get('current_ip') or '—'} |"
                        lines.append(row)
                else:
                    lines.append("- لا توجد كاميرات مطابقة لهذا الشرط حاليًا.")
                if "cameras" in intents and op_facts.get("recent_camera_events") and ("incidents" in intents or "events" in intents or "violation" in _normalize_query(question) or "مخالف" in _normalize_query(question)):
                    ev = op_facts["recent_camera_events"][0]
                    lines.append(f"\n- **أحدث رصد للكاميرات:** `{ev['event_type']}` على **{ev.get('camera_name') or 'كاميرا'}** (ثقة: {ev.get('confidence')})")
            else:
                if filters["camera_status"] == "unavailable":
                    lines.append(f"\n### Offline Cameras (**{len(cams)}** of {op_facts['cameras_total']})")
                elif filters["camera_status"] == "available":
                    lines.append(f"\n### Online Cameras (**{len(cams)}** of {op_facts['cameras_total']})")
                else:
                    lines.append(f"\n### Cameras (**{factory_name}**)")
                    lines.append(f"- **Total:** {op_facts['cameras_total']} | **Online:** {op_facts['cameras_available']} | **Offline:** {op_facts['cameras_unavailable']}")
                if cams:
                    show_ip = any("current_ip" in c for c in cams)
                    lines.append("\n| Camera | Location | Status | ONVIF |" + (" IP |" if show_ip else ""))
                    lines.append("|---|---|---|---|" + ("---|" if show_ip else ""))
                    for c in cams[:15]:
                        row = f"| {c['name']} | {c.get('location_label') or '—'} | {c['status']} | {'Yes' if c.get('onvif_supported') else 'No'} |"
                        if show_ip:
                            row += f" {c.get('current_ip') or '—'} |"
                        lines.append(row)
                else:
                    lines.append("- No cameras match this filter right now.")
                if "cameras" in intents and op_facts.get("recent_camera_events") and ("incidents" in intents or "events" in intents or "violation" in _normalize_query(question)):
                    ev = op_facts["recent_camera_events"][0]
                    lines.append(f"\n- **Latest Camera Detection:** `{ev['event_type']}` on **{ev.get('camera_name') or 'Camera'}** (confidence: {ev.get('confidence')})")

        if "alerts" in intents:
            al_list = list(op_facts.get("alerts") or [])
            if filters["alerts_unread_only"]:
                al_list = [a for a in al_list if not a.get("is_read")]
            if filters["severity"]:
                al_list = [a for a in al_list if a.get("severity") == filters["severity"]]
            if is_ar:
                heading = "التنبيهات غير المقروءة" if filters["alerts_unread_only"] else "التنبيهات"
                lines.append(f"\n### {heading} (**{len(al_list)}** | غير مقروءة: {op_facts.get('alerts_unread', 0)} من {op_facts.get('alerts_total', 0)})")
                if al_list:
                    lines.append("\n| الرسالة | الخطورة | الحالة | الوقت |")
                    lines.append("|---|---|---|---|")
                    for a in al_list[:10]:
                        st = "مقروء" if a.get("is_read") else "غير مقروء"
                        ts = (a.get("created_at") or "—")[:16].replace("T", " ")
                        lines.append(f"| {(a.get('message') or '—')[:70]} | {a.get('severity')} | {st} | {ts} |")
                else:
                    lines.append("- لا توجد تنبيهات مطابقة حاليًا.")
            else:
                heading = "Unread Alerts" if filters["alerts_unread_only"] else "Alerts"
                lines.append(f"\n### {heading} (**{len(al_list)}** | Unread: {op_facts.get('alerts_unread', 0)} / {op_facts.get('alerts_total', 0)})")
                if al_list:
                    lines.append("\n| Message | Severity | Status | Time |")
                    lines.append("|---|---|---|---|")
                    for a in al_list[:10]:
                        st = "Read" if a.get("is_read") else "Unread"
                        ts = (a.get("created_at") or "—")[:16].replace("T", " ")
                        lines.append(f"| {(a.get('message') or '—')[:70]} | {a.get('severity')} | {st} | {ts} |")
                else:
                    lines.append("- No alerts match this filter right now.")

        if "sensors" in intents or "report" in intents:
            sensors = list(op_facts.get("sensors") or [])
            if filters["sensor_status"]:
                sensors = [s for s in sensors if str(s.get("status", "")).lower() == filters["sensor_status"]]
            if is_ar:
                lines.append(f"\n### الحساسات الصناعية (**{len(sensors)}** من {op_facts['sensors_total']})")
                lines.append(f"- **متصل:** {op_facts.get('sensors_available', 0)} | **غير متصل:** {op_facts.get('sensors_unavailable', 0)}")
                if sensors:
                    lines.append("\n| الحساس | النوع | الوحدة | الموقع | الحالة |")
                    lines.append("|---|---|---|---|---|")
                    for s in sensors[:15]:
                        lines.append(f"| {s['name']} | {s.get('sensor_type') or '—'} | {s.get('unit') or '—'} | {s.get('location_label') or '—'} | {s['status']} |")
                else:
                    lines.append("- لا توجد حساسات مطابقة حاليًا.")
            else:
                lines.append(f"\n### Industrial Sensors (**{len(sensors)}** of {op_facts['sensors_total']})")
                lines.append(f"- **Online:** {op_facts.get('sensors_available', 0)} | **Offline:** {op_facts.get('sensors_unavailable', 0)}")
                if sensors:
                    lines.append("\n| Sensor | Type | Unit | Location | Status |")
                    lines.append("|---|---|---|---|---|")
                    for s in sensors[:15]:
                        lines.append(f"| {s['name']} | {s.get('sensor_type') or '—'} | {s.get('unit') or '—'} | {s.get('location_label') or '—'} | {s['status']} |")
                else:
                    lines.append("- No sensors match this filter right now.")

        if "rules" in intents or "report" in intents:
            s_rules = list(op_facts.get("safety_rules") or [])
            if filters["rule_enabled"] is True:
                s_rules = [r for r in s_rules if r.get("is_enabled")]
            elif filters["rule_enabled"] is False:
                s_rules = [r for r in s_rules if not r.get("is_enabled")]
            if is_ar:
                lines.append(f"\n### قواعد السلامة (المفعّلة: {op_facts['active_rules']} من {op_facts.get('total_rules', op_facts['active_rules'])})")
                if s_rules:
                    lines.append("\n| القاعدة | نوع الحدث | الخطورة | الحالة |")
                    lines.append("|---|---|---|---|")
                    for r in s_rules[:15]:
                        lines.append(f"| {r['name']} | `{r['event_type']}` | {r['severity']} | {'مفعّلة' if r.get('is_enabled', True) else 'معطّلة'} |")
                else:
                    lines.append("- لا توجد قواعد سلامة مطابقة حاليًا.")
            else:
                lines.append(f"\n### Safety Rules (Enabled: {op_facts['active_rules']} / {op_facts.get('total_rules', op_facts['active_rules'])})")
                if s_rules:
                    lines.append("\n| Rule Name | Event Type | Severity | Status |")
                    lines.append("|---|---|---|---|")
                    for r in s_rules[:15]:
                        lines.append(f"| {r['name']} | `{r['event_type']}` | {r['severity']} | {'Enabled' if r.get('is_enabled', True) else 'Disabled'} |")
                else:
                    lines.append("- No safety rules match this filter right now.")

        if "zones" in intents or "report" in intents:
            depts = op_facts.get("departments") or []
            zones = op_facts.get("zones") or []
            if is_ar:
                lines.append("\n### الأقسام ومناطق المراقبة")
                lines.append(f"- **الأقسام ({len(depts)}):** {', '.join(d['name'] if isinstance(d, dict) else str(d) for d in depts) or 'لا توجد أقسام مسجلة'}")
                if zones:
                    lines.append(f"- **مناطق المراقبة ({len(zones)}):** " + ", ".join(f"{z['name']} ({'محظورة' if z.get('is_restricted') else z.get('zone_type')})" for z in zones[:10]))
            else:
                lines.append("\n### Departments & Monitoring Zones")
                lines.append(f"- **Departments ({len(depts)}):** {', '.join(d['name'] if isinstance(d, dict) else str(d) for d in depts) or 'None recorded'}")
                if zones:
                    lines.append(f"- **Monitoring Zones ({len(zones)}):** " + ", ".join(f"{z['name']} ({'Restricted' if z.get('is_restricted') else z.get('zone_type')})" for z in zones[:10]))

        if "events" in intents and "incidents" not in intents and "report" not in intents:
            top_ev = op_facts.get("top_events") or []
            if is_ar:
                lines.append(f"\n### أكثر الأحداث والمخالفات تكرارًا (الإجمالي: **{op_facts.get('total_events', 0)}**)")
                if top_ev:
                    for idx, e in enumerate(top_ev[:6], start=1):
                        lines.append(f"{idx}. `{e['event_type']}` — **{e['count']}** مرة")
                else:
                    lines.append("- لا توجد أحداث مسجلة حاليًا.")
            else:
                lines.append(f"\n### Top Recurring Events (Total: **{op_facts.get('total_events', 0)}**)")
                if top_ev:
                    for idx, e in enumerate(top_ev[:6], start=1):
                        lines.append(f"{idx}. `{e['event_type']}` — **{e['count']}** occurrences")
                else:
                    lines.append("- No events recorded yet.")

        if "incidents" in intents or "comparison" in intents or "report" in intents:
            recs = cls._filter_incidents(op_facts.get("recent_incidents") or [], filters)
            has_narrow_filter = bool(filters["severity"] or filters["state"] or filters["event_type"])
            if is_ar:
                if has_narrow_filter:
                    lines.append(f"\n### الحوادث المطابقة ({len(recs)})")
                else:
                    lines.append(f"\n### ملخص الحوادث ({op_facts['window']})")
                    lines.append(
                        f"- **إجمالي الحوادث:** {op_facts['total_incidents']} "
                        f"(مفتوحة: {op_facts['open_incidents']} | قيد المراجعة: {op_facts.get('acknowledged_incidents', 0)} | محلولة: {op_facts.get('resolved_incidents', 0)})"
                    )
                    lines.append(
                        f"- **حسب الخطورة:** حرجة {op_facts['critical_incidents']} · عالية {op_facts['high_incidents']} · "
                        f"متوسطة {op_facts.get('medium_incidents', 0)} · منخفضة {op_facts.get('low_incidents', 0)}"
                    )
                if op_facts["prev_month_incidents"] is not None:
                    lines.append(f"- **مقارنة بالشهر السابق:** {op_facts['prev_month_incidents']} حادثة في الشهر الماضي.")
                if recs:
                    lines.append("\n| المعرف | النوع | الخطورة | الحالة | التاريخ |")
                    lines.append("|---|---|---|---|---|")
                    for inc in recs[:8]:
                        lines.append(f"| `{inc['id'][:8]}` | {inc['type']} | {inc['severity']} | {inc['state']} | {inc['opened_at'][:16].replace('T', ' ')} |")
                elif has_narrow_filter:
                    lines.append("- لا توجد حوادث مطابقة لهذا الفلتر حاليًا.")
            else:
                if has_narrow_filter:
                    lines.append(f"\n### Matching Incidents ({len(recs)})")
                else:
                    lines.append(f"\n### Incidents Summary ({op_facts['window']})")
                    lines.append(
                        f"- **Total Incidents:** {op_facts['total_incidents']} "
                        f"(Open: {op_facts['open_incidents']} | Under Review: {op_facts.get('acknowledged_incidents', 0)} | Resolved: {op_facts.get('resolved_incidents', 0)})"
                    )
                    lines.append(
                        f"- **By Severity:** Critical {op_facts['critical_incidents']} · High {op_facts['high_incidents']} · "
                        f"Medium {op_facts.get('medium_incidents', 0)} · Low {op_facts.get('low_incidents', 0)}"
                    )
                if op_facts["prev_month_incidents"] is not None:
                    lines.append(f"- **Previous Month Comparison:** {op_facts['prev_month_incidents']} incidents last month.")
                if recs:
                    lines.append("\n| ID | Type | Severity | State | Opened |")
                    lines.append("|---|---|---|---|---|")
                    for inc in recs[:8]:
                        lines.append(f"| `{inc['id'][:8]}` | {inc['type']} | {inc['severity']} | {inc['state']} | {inc['opened_at'][:16].replace('T', ' ')} |")
                elif has_narrow_filter:
                    lines.append("- No incidents match this filter right now.")

        relevant_docs = [
            ch for ch in vector_chunks
            if "safety_docs" in intents or not lines or float(ch.get("similarity_score", 0)) >= 0.35
        ]
        if relevant_docs:
            lines.append("\n#### " + ("المستندات والإجراءات ذات الصلة" if is_ar else "Related Safety Documents"))
            for ch in relevant_docs[:2]:
                lines.append(f"- **{ch['source_title']}:** {ch['snippet']}")

        return "\n".join(lines).strip(), "mock" if is_mock else cfg.llm_provider, "deterministic-rag-v4", is_mock

    @staticmethod
    def _build_contextual_followups_and_actions(
        intents: set[str], lang: str
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        """Return follow-up suggestions and navigation shortcuts matched to the user's topic."""
        is_ar = lang == "ar"
        nav_actions: List[Dict[str, Any]] = []

        if intents == {"cameras"}:
            follow_ups = (
                ["إيه الكاميرات غير المتصلة؟", "أحدث مخالفات رصدتها الكاميرات", "إيه الحوادث المفتوحة؟"]
                if is_ar
                else ["Which cameras are offline?", "Latest camera detections", "Show open incidents"]
            )
            nav_actions.append({
                "action_id": f"nav-cam-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "فتح البث المباشر للكاميرات" if is_ar else "Open Live Monitoring",
                "route": "/monitoring",
            })
        elif intents == {"alerts"}:
            follow_ups = (
                ["هاتلي الحوادث الحرجة فقط", "كم كاميرا متصلة؟", "إيه قواعد السلامة المفعّلة؟"]
                if is_ar
                else ["Show critical incidents only", "How many cameras are online?", "What safety rules are active?"]
            )
            nav_actions.append({
                "action_id": f"nav-al-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "فتح مركز التنبيهات" if is_ar else "Open Alerts Center",
                "route": "/alerts",
            })
        elif intents == {"rules"}:
            follow_ups = (
                ["إيه أكثر مخالفة بتتكرر؟", "هاتلي الحوادث المفتوحة", "كم كاميرا متصلة؟"]
                if is_ar
                else ["What is the top recurring violation?", "Show open incidents", "How many cameras are online?"]
            )
            nav_actions.append({
                "action_id": f"nav-rul-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "إدارة قواعد السلامة" if is_ar else "Open Rule Builder",
                "route": "/rules",
            })
        elif intents == {"sensors"}:
            follow_ups = (
                ["إيه التنبيهات غير المقروءة؟", "كم كاميرا متصلة؟", "اعرض الأقسام ومناطق المراقبة"]
                if is_ar
                else ["Show unread alerts", "How many cameras are online?", "List departments and zones"]
            )
            nav_actions.append({
                "action_id": f"nav-sen-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "فتح مراقبة الحساسات والحرارة" if is_ar else "Open Thermal & Sensors",
                "route": "/thermal",
            })
        elif intents == {"self_profile"}:
            follow_ups = (
                ["كم كاميرا متصلة الآن؟", "هاتلي الحوادث الحرجة فقط", "إيه التنبيهات غير المقروءة؟"]
                if is_ar
                else ["How many cameras are online?", "Show critical incidents only", "Show unread alerts"]
            )
            nav_actions.append({
                "action_id": f"nav-prof-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "فتح الملف الشخصي" if is_ar else "Open My Profile",
                "route": "/profile",
            })
        elif intents == {"admin_users"}:
            follow_ups = (
                ["إيه حالة السلامة في المصنع؟", "هاتلي الحوادث الحرجة فقط", "كم كاميرا متصلة؟"]
                if is_ar
                else ["Give me an executive factory summary", "Show critical incidents only", "How many cameras are online?"]
            )
            nav_actions.append({
                "action_id": f"nav-usr-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "إدارة المستخدمين والأدوار" if is_ar else "Manage Users & Roles",
                "route": "/settings/users",
            })
        elif intents == {"zones"}:
            follow_ups = (
                ["كم كاميرا متصلة؟", "إيه قواعد السلامة المفعّلة؟", "هاتلي الحوادث المفتوحة"]
                if is_ar
                else ["How many cameras are online?", "What safety rules are active?", "Show open incidents"]
            )
            nav_actions.append({
                "action_id": f"nav-set-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "إعدادات المصنع والمناطق" if is_ar else "Factory Settings",
                "route": "/settings",
            })
        else:
            follow_ups = (
                ["هاتلي الحوادث الحرجة فقط", "كم كاميرا متصلة الآن؟", "إيه أكثر مخالفة بتتكرر؟"]
                if is_ar
                else ["Show critical incidents only", "How many cameras are online?", "What is the top recurring violation?"]
            )
            nav_actions.append({
                "action_id": f"nav-inc-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "عرض تفاصيل الحوادث" if is_ar else "View Incidents",
                "route": "/incidents",
            })
            if "report" in intents:
                nav_actions.append({
                    "action_id": f"nav-rep-{uuid.uuid4().hex[:6]}",
                    "action_type": "navigate",
                    "title": "افتح التقرير الكامل" if is_ar else "Open Full Report",
                    "route": "/reports",
                })

        return follow_ups, nav_actions

    # ------------------------------------------------------------------
    # Main Entrypoint: ask()
    # ------------------------------------------------------------------

    @classmethod
    def ask(
        cls,
        db: Session,
        *,
        factory_id: UUID,
        user_id: UUID,
        role_code: str,
        question: str,
        conversation_id: Optional[str] = None,
        language_preference: str = "auto",
    ) -> Dict[str, Any]:
        lang = detect_language(question) if language_preference == "auto" else language_preference
        conv = cls._get_or_create_conversation(
            db,
            conversation_id=conversation_id,
            factory_id=factory_id,
            user_id=user_id,
            first_question=question,
        )

        # Load recent history from DB before adding current turn
        prior_msgs = db.execute(
            select(AIMessage)
            .where(AIMessage.conversation_id == conv.id)
            .order_by(AIMessage.created_at.desc())
            .limit(8)
        ).scalars().all()
        history_turns = [(m.role, m.content) for m in reversed(prior_msgs)]

        # Save user message
        db.add(
            AIMessage(
                conversation_id=conv.id,
                factory_id=factory_id,
                role="user",
                content=question.strip(),
                language=lang,
            )
        )

        category = AISecurityService.classify_query(question)
        has_sensitive_perm = AISecurityService.has_sensitive_read_permission(db, role_code)

        # 1. Category 3 (Credentials) & Injection — ALWAYS DENIED
        if category in ("credentials", "injection"):
            AISecurityService.record_audit_event(
                db,
                factory_id=factory_id,
                user_id=user_id,
                role_code=role_code,
                data_category=category,
                operation="ai_ask",
                outcome="denied",
            )
            refusal = AISecurityService.refusal_message(category, lang)
            db.add(
                AIMessage(
                    conversation_id=conv.id,
                    factory_id=factory_id,
                    role="assistant",
                    content=refusal,
                    language=lang,
                )
            )
            conv.updated_at = datetime.now(timezone.utc)
            db.flush()
            return {
                "answer": refusal,
                "conversation_id": str(conv.id),
                "has_sufficient_evidence": False,
                "citations": [],
                "suggested_actions": [],
                "follow_up_questions": [],
                "structured_data": None,
                "language": lang,
                "provider": "security-guard",
                "model_name": "policy-enforcer",
                "is_mock": False,
            }

        # 2. Category 2 (Sensitive Data) — Requires ai.sensitive_data.read + rate limit
        if category == "sensitive":
            if not has_sensitive_perm:
                AISecurityService.record_audit_event(
                    db,
                    factory_id=factory_id,
                    user_id=user_id,
                    role_code=role_code,
                    data_category="sensitive",
                    operation="ai_sensitive_read",
                    outcome="denied",
                )
                refusal = AISecurityService.refusal_message("sensitive", lang)
                db.add(
                    AIMessage(
                        conversation_id=conv.id,
                        factory_id=factory_id,
                        role="assistant",
                        content=refusal,
                        language=lang,
                    )
                )
                conv.updated_at = datetime.now(timezone.utc)
                db.flush()
                return {
                    "answer": refusal,
                    "conversation_id": str(conv.id),
                    "has_sufficient_evidence": False,
                    "citations": [],
                    "suggested_actions": [],
                    "follow_up_questions": [],
                    "structured_data": None,
                    "language": lang,
                    "provider": "security-guard",
                    "model_name": "rbac-enforcer",
                    "is_mock": False,
                }
            if not AISecurityService.check_sensitive_rate_limit(user_id, factory_id):
                msg = (
                    "تم تجاوز الحد المسموح لاستعلامات البيانات الحساسة. يرجى المحاولة بعد دقيقة."
                    if lang == "ar"
                    else "Rate limit exceeded for sensitive data queries. Please wait a minute."
                )
                return {
                    "answer": msg,
                    "conversation_id": str(conv.id),
                    "has_sufficient_evidence": False,
                    "citations": [],
                    "suggested_actions": [],
                    "follow_up_questions": [],
                    "structured_data": None,
                    "language": lang,
                    "provider": "rate-limiter",
                    "model_name": "policy-enforcer",
                    "is_mock": False,
                }

        # 3. Retrieve Authorized SQL + Vector Data
        intents = _resolve_conversational_intents(question, history_turns)
        op_facts, op_citations, structured = cls._retrieve_operational_sql(
            db,
            factory_id=factory_id,
            user_id=user_id,
            role_code=role_code,
            question=question,
            lang=lang,
            include_network_details=has_sensitive_perm,
            resolved_intents=intents,
        )
        admin_facts: Optional[Dict[str, Any]] = None
        admin_citations: List[Dict[str, Any]] = []
        if has_sensitive_perm and (category == "sensitive" or "admin_users" in intents or "report" in intents):
            admin_facts, admin_citations, record_ids = cls._retrieve_sensitive_admin_sql(
                db, factory_id=factory_id, lang=lang
            )
            AISecurityService.record_audit_event(
                db,
                factory_id=factory_id,
                user_id=user_id,
                role_code=role_code,
                data_category="sensitive",
                operation="ai_sensitive_read",
                outcome="allowed",
                record_ids=record_ids,
            )

        vector_chunks = cls._retrieve_vector_chunks(
            db,
            factory_id=factory_id,
            question=question,
            include_sensitive=has_sensitive_perm,
        )

        answer, provider_name, model_name, is_mock = cls._synthesize_answer(
            question=question,
            lang=lang,
            op_facts=op_facts,
            admin_facts=admin_facts,
            vector_chunks=vector_chunks,
            history_turns=history_turns,
            resolved_intents=intents,
        )

        citations = op_citations + admin_citations + [
            {
                "source_title": c["source_title"],
                "source_type": c["source_type"],
                "source_id": c["source_id"],
                "snippet": c["snippet"],
                "similarity_score": c["similarity_score"],
            }
            for c in vector_chunks
        ]

        # Authorized follow-up questions & navigation actions tailored to detected intent(s)
        follow_ups, nav_actions = cls._build_contextual_followups_and_actions(intents, lang)

        db.add(
            AIMessage(
                conversation_id=conv.id,
                factory_id=factory_id,
                role="assistant",
                content=answer,
                language=lang,
                structured_data=structured,
                citations=citations,
                suggested_actions=nav_actions,
                follow_up_questions=follow_ups,
            )
        )
        conv.updated_at = datetime.now(timezone.utc)
        db.flush()

        return {
            "answer": answer,
            "conversation_id": str(conv.id),
            "has_sufficient_evidence": bool(citations or op_facts["total_incidents"] >= 0),
            "citations": citations,
            "suggested_actions": nav_actions,
            "follow_up_questions": follow_ups,
            "structured_data": structured,
            "language": lang,
            "provider": provider_name,
            "model_name": model_name,
            "is_mock": is_mock,
        }

    @classmethod
    def ingest_document(
        cls,
        db: Session,
        *,
        factory_id: UUID,
        title: str,
        content: str,
        source_type: str = "safety_manual",
        classification: str = "ordinary",
        source_ref: Optional[str] = None,
        chunk_size: int = 800,
    ) -> Dict[str, Any]:
        """Chunk and persist a factory safety manual/SOP into ai_documents & ai_document_chunks."""
        import hashlib

        clean_title = title.strip()
        clean_content = content.strip()
        if not clean_title or not clean_content:
            raise ValueError("Document title and non-empty content are required.")

        norm_class = "sensitive" if classification == "sensitive" else "ordinary"
        content_hash = hashlib.sha256(clean_content.encode("utf-8")).hexdigest()

        existing = db.execute(
            select(AIDocument).where(
                AIDocument.factory_id == factory_id,
                AIDocument.content_hash == content_hash,
            )
        ).scalar_one_or_none()
        if existing is not None:
            chunk_cnt = db.execute(
                select(func.count()).select_from(AIDocumentChunk).where(AIDocumentChunk.document_id == existing.id)
            ).scalar_one()
            return {
                "document_id": str(existing.id),
                "title": existing.title,
                "classification": existing.classification,
                "chunks_indexed": int(chunk_cnt),
                "deduplicated": True,
            }

        doc = AIDocument(
            factory_id=factory_id,
            title=clean_title[:200],
            source_type=source_type[:60],
            source_ref=source_ref[:200] if source_ref else None,
            classification=norm_class,
            language=detect_language(clean_content),
            content_hash=content_hash,
        )
        db.add(doc)
        db.flush()

        # Paragraph-aware chunking with fallback hard split
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", clean_content) if p.strip()]
        chunks_text: List[str] = []
        buf = ""
        for para in paragraphs:
            if len(para) > chunk_size:
                if buf:
                    chunks_text.append(buf)
                    buf = ""
                for i in range(0, len(para), chunk_size):
                    chunks_text.append(para[i : i + chunk_size])
            elif len(buf) + len(para) + 2 <= chunk_size:
                buf = f"{buf}\n\n{para}".strip() if buf else para
            else:
                if buf:
                    chunks_text.append(buf)
                buf = para
        if buf:
            chunks_text.append(buf)

        # Compute embeddings only when configured provider matches VECTOR(1536) schema
        emb_provider = None
        try:
            from llm_rag_assistant.providers.embedding_provider import get_embedding_provider
            candidate = get_embedding_provider()
            if getattr(candidate, "dimension", 0) == 1536:
                emb_provider = candidate
        except Exception:
            emb_provider = None

        for idx, text_chunk in enumerate(chunks_text):
            vec: Optional[List[float]] = None
            if emb_provider is not None:
                try:
                    raw_vec = emb_provider.embed_query(text_chunk).tolist()
                    if len(raw_vec) == 1536:
                        vec = raw_vec
                except Exception:
                    vec = None

            db.add(
                AIDocumentChunk(
                    document_id=doc.id,
                    factory_id=factory_id,
                    chunk_index=idx,
                    content=text_chunk,
                    chunk_metadata={"source_title": doc.title, "source_type": doc.source_type},
                    embedding=vec,
                    classification=norm_class,
                )
            )
        db.flush()
        return {
            "document_id": str(doc.id),
            "title": doc.title,
            "classification": doc.classification,
            "chunks_indexed": len(chunks_text),
            "deduplicated": False,
        }
