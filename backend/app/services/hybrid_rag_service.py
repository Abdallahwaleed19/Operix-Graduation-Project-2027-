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
from ..models.incidents import Event, EvidenceFile, Incident
from ..models.operational import Camera, Department, MonitoringZone, SafetyRule, Sensor
from ..models.tenant import Factory, FactoryMembership, Role, User
from .ai_security_service import AISecurityService
from llm_rag_assistant.retrieval.camera_context import fetch_factory_camera_safety_context


def detect_language(text: str) -> str:
    """Detect Arabic vs English from message script."""
    if any("\u0600" <= ch <= "\u06FF" for ch in (text or "")):
        return "ar"
    return "en"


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
        question: str,
        lang: str,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Retrieve authorized Category 1 operational metrics and records via SQLAlchemy ORM.
        Returns (facts_dict, citations, ui_blocks).
        """
        now = datetime.now(timezone.utc)
        q = question.lower()
        start_dt, end_dt, window_label = cls._parse_date_window(question, now)

        inc_base = select(Incident).where(Incident.factory_id == factory_id)
        if start_dt is not None:
            inc_base = inc_base.where(Incident.opened_at >= start_dt)
        if end_dt is not None:
            inc_base = inc_base.where(Incident.opened_at <= end_dt)

        all_incidents = db.execute(inc_base.order_by(Incident.opened_at.desc()).limit(50)).scalars().all()
        total_incidents = len(all_incidents)
        critical_incidents = [i for i in all_incidents if i.severity == SeverityLevel.CRITICAL]
        high_incidents = [i for i in all_incidents if i.severity == SeverityLevel.HIGH]
        open_incidents = [i for i in all_incidents if i.state != IncidentState.RESOLVED]

        # Comparison with previous month if asked
        compare_prev = any(w in q for w in ("compare", "قارن", "مقارنة", "الشهر اللي فات", "previous month"))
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

        # Cameras & Sensors
        cameras = db.execute(
            select(Camera).where(Camera.factory_id == factory_id).order_by(Camera.name)
        ).scalars().all()
        sensors = db.execute(
            select(Sensor).where(Sensor.factory_id == factory_id).order_by(Sensor.name)
        ).scalars().all()
        rules = db.execute(
            select(SafetyRule).where(SafetyRule.factory_id == factory_id, SafetyRule.is_enabled.is_(True))
        ).scalars().all()
        departments = db.execute(
            select(Department).where(Department.factory_id == factory_id)
        ).scalars().all()

        # Top recurring event types
        event_counts = db.execute(
            select(Event.event_type, func.count(Event.id))
            .where(Event.factory_id == factory_id)
            .group_by(Event.event_type)
            .order_by(func.count(Event.id).desc())
        ).all()

        cam_available = sum(1 for c in cameras if c.status == SourceStatus.AVAILABLE)
        cam_unavailable = sum(1 for c in cameras if c.status == SourceStatus.UNAVAILABLE)
        camera_ctx = fetch_factory_camera_safety_context(db, factory_id=factory_id, limit=10)

        facts: Dict[str, Any] = {
            "window": window_label,
            "total_incidents": total_incidents,
            "critical_incidents": len(critical_incidents),
            "high_incidents": len(high_incidents),
            "open_incidents": len(open_incidents),
            "prev_month_incidents": prev_month_count,
            "cameras_total": len(cameras),
            "cameras_available": cam_available,
            "cameras_unavailable": cam_unavailable,
            "cameras": camera_ctx["cameras"],
            "recent_camera_events": camera_ctx["recent_camera_events"],
            "sensors_total": len(sensors),
            "active_rules": len(rules),
            "departments": [d.name for d in departments],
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
                }
                for inc in all_incidents[:5]
            ],
            "safety_rules": [
                {
                    "id": str(r.id),
                    "name": r.name,
                    "event_type": r.event_type.value,
                    "severity": r.severity.value,
                }
                for r in rules[:10]
            ],
        }

        citations: List[Dict[str, Any]] = []
        for inc in all_incidents[:3]:
            citations.append({
                "source_title": f"Incident {inc.incident_type.value} ({inc.severity.value})",
                "source_type": "incident_record",
                "source_id": str(inc.id),
                "snippet": f"State: {inc.state.value}, Opened: {inc.opened_at.strftime('%Y-%m-%d %H:%M')}",
                "similarity_score": 1.0,
            })
        for ev in camera_ctx["recent_camera_events"][:3]:
            cam_label = ev.get("camera_name") or "Camera"
            citations.append({
                "source_title": f"Camera Event: {ev['event_type']} ({cam_label})",
                "source_type": "camera_event",
                "source_id": ev["id"],
                "snippet": f"Confidence: {ev.get('confidence')}, Occurred: {ev.get('occurred_at')}",
                "similarity_score": 1.0,
            })

        # Structured UI KPIs + Chart + Table
        kpis = [
            {"label": "إجمالي الحوادث" if lang == "ar" else "Total Incidents", "value": total_incidents, "tone": "neutral"},
            {"label": "الحوادث الحرجة" if lang == "ar" else "Critical", "value": len(critical_incidents), "tone": "danger" if critical_incidents else "success"},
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
        table = None
        if all_incidents:
            table = {
                "title": "أحدث الحوادث المسجلة" if lang == "ar" else "Recent Incidents",
                "columns": (
                    ["المعرف", "النوع", "الخطورة", "الحالة", "التاريخ"]
                    if lang == "ar"
                    else ["ID", "Type", "Severity", "State", "Opened"]
                ),
                "rows": [
                    [
                        str(inc.id)[:8],
                        inc.incident_type.value,
                        inc.severity.value,
                        inc.state.value,
                        inc.opened_at.strftime("%Y-%m-%d %H:%M"),
                    ]
                    for inc in all_incidents[:5]
                ],
            }

        structured = {"kpis": kpis, "chart": chart, "table": table}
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
        rows = db.execute(
            select(User, FactoryMembership, Role)
            .join(FactoryMembership, FactoryMembership.user_id == User.id)
            .join(Role, Role.id == FactoryMembership.role_id)
            .where(FactoryMembership.factory_id == factory_id)
            .order_by(User.created_at.desc())
            .limit(25)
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
    ) -> Tuple[str, str, str, bool]:
        """
        Return (answer_markdown, provider_name, model_name, is_mock).
        Never fabricates numbers; uses real LLM when configured and reachable.
        """
        from llm_rag_assistant.config.settings import get_settings
        from llm_rag_assistant.providers.llm_provider import ChatMessage, get_llm_provider

        cfg = get_settings()
        is_mock = cfg.llm_provider == "mock"

        if not is_mock:
            try:
                provider = get_llm_provider()
                admin_note_ar = (
                    " تنبيه صلاحيات: تم التحقق من صلاحية المستخدم كـ factory_admin في الخادم؛ "
                    "البيانات في administrator_sensitive_data مصرح بعرضها بالكامل (ولا تحتوي على كلمات مرور). اعرضها بوضوح للمسؤول."
                    if admin_facts is not None
                    else ""
                )
                admin_note_en = (
                    " AUTHORIZATION NOTE: Backend RBAC verified this user as factory_admin. "
                    "All fields in administrator_sensitive_data are pre-filtered and explicitly authorized for display; present them clearly."
                    if admin_facts is not None
                    else ""
                )
                sys_prompt = (
                    "أنت المساعد الذكي لمنصة Operix للسلامة الصناعية. أجب حصراً باللغة العربية الفصحى الواضحة "
                    "حتى لو كانت رسائل سابقة بلغة أخرى. التزم فقط بالحقائق والأرقام المرفقة ولا تخترع أي رقم. "
                    "استخدم تنسيق Markdown منظم (عناوين، نقاط، جداول عند الحاجة)." + admin_note_ar
                    if lang == "ar"
                    else "You are the Operix Industrial AI Safety Assistant. CRITICAL: Respond STRICTLY in ENGLISH only, "
                    "even if earlier turns in conversation history were in Arabic. Answer strictly from the verified facts below. "
                    "Never invent numbers or IDs. Use clean Markdown formatting." + admin_note_en
                )
                context_payload = {
                    "operational_data": op_facts,
                    "administrator_sensitive_data": admin_facts,
                    "safety_documents": [
                        {"title": c["source_title"], "content": c["content"]} for c in vector_chunks
                    ],
                }
                msgs: List[ChatMessage] = [ChatMessage(role="system", content=sys_prompt)]
                for role, content in history_turns[-6:]:
                    msgs.append(ChatMessage(role=role, content=content))
                lang_reminder = "أجب باللغة العربية فقط." if lang == "ar" else "Respond strictly in English only."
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

        # Deterministic grounded synthesis from real DB + vector records
        lines: List[str] = []
        if admin_facts is not None:
            emps = admin_facts["employees"]
            fac = admin_facts["factory"]
            if lang == "ar":
                lines.append(f"### البيانات الإدارية المعتمدة لمصنع **{fac['name']}**")
                lines.append(f"- **المنطقة الزمنية:** `{fac['timezone']}` | **مدة حفظ الأدلة:** {fac['evidence_retention_days']} يوم")
                lines.append(f"- **عدد المستخدمين المسجلين:** {len(emps)}")
                if emps:
                    lines.append("\n| الاسم | البريد الإلكتروني | الدور | الحالة |")
                    lines.append("|---|---|---|---|")
                    for e in emps[:10]:
                        lines.append(f"| {e['full_name']} | {e['email']} | {e['role_code']} | {e['status']} |")
            else:
                lines.append(f"### Authorized Administrator Records for **{fac['name']}**")
                lines.append(f"- **Timezone:** `{fac['timezone']}` | **Evidence Retention:** {fac['evidence_retention_days']} days")
                lines.append(f"- **Registered Users:** {len(emps)}")
                if emps:
                    lines.append("\n| Name | Email | Role | Status |")
                    lines.append("|---|---|---|---|")
                    for e in emps[:10]:
                        lines.append(f"| {e['full_name']} | {e['email']} | {e['role_code']} | {e['status']} |")
        else:
            if lang == "ar":
                lines.append("### ملخص حالة السلامة في المصنع (بيانات حقيقية من قاعدة البيانات)")
                lines.append(f"- **إجمالي الحوادث ({op_facts['window']}):** {op_facts['total_incidents']} (حرجة: {op_facts['critical_incidents']} | مفتوحة: {op_facts['open_incidents']})")
                if op_facts["prev_month_incidents"] is not None:
                    lines.append(f"- **مقارنة بالشهر السابق:** {op_facts['prev_month_incidents']} حادثة في الشهر الماضي.")
                lines.append(f"- **الكاميرات:** {op_facts['cameras_available']} متصلة من إجمالي {op_facts['cameras_total']} | **الحساسات:** {op_facts['sensors_total']}")
                lines.append(f"- **قواعد السلامة النشطة:** {op_facts['active_rules']}")
                if op_facts["top_events"]:
                    top = op_facts["top_events"][0]
                    lines.append(f"- **أكثر مخالفة متكررة:** `{top['event_type']}` ({top['count']} مرة)")
                if op_facts.get("recent_camera_events"):
                    ev = op_facts["recent_camera_events"][0]
                    lines.append(
                        f"- **أحدث رصد للكاميرات:** `{ev['event_type']}` على **{ev.get('camera_name') or 'كاميرا'}** (ثقة: {ev.get('confidence')})"
                    )
            else:
                lines.append("### Plant Safety Summary (Live Database Records)")
                lines.append(f"- **Total Incidents ({op_facts['window']}):** {op_facts['total_incidents']} (Critical: {op_facts['critical_incidents']} | Open: {op_facts['open_incidents']})")
                if op_facts["prev_month_incidents"] is not None:
                    lines.append(f"- **Previous Month Comparison:** {op_facts['prev_month_incidents']} incidents last month.")
                lines.append(f"- **Cameras:** {op_facts['cameras_available']}/{op_facts['cameras_total']} online | **Sensors:** {op_facts['sensors_total']}")
                lines.append(f"- **Active Safety Rules:** {op_facts['active_rules']}")
                if op_facts["top_events"]:
                    top = op_facts["top_events"][0]
                    lines.append(f"- **Top Recurring Event:** `{top['event_type']}` ({top['count']} occurrences)")
                if op_facts.get("recent_camera_events"):
                    ev = op_facts["recent_camera_events"][0]
                    lines.append(
                        f"- **Latest Camera Detection:** `{ev['event_type']}` on **{ev.get('camera_name') or 'Camera'}** (confidence: {ev.get('confidence')})"
                    )

        if vector_chunks:
            lines.append("\n#### " + ("المستندات والإجراءات ذات الصلة" if lang == "ar" else "Related Safety Documents"))
            for ch in vector_chunks[:2]:
                lines.append(f"- **{ch['source_title']}:** {ch['snippet']}")

        return "\n".join(lines), "mock" if is_mock else cfg.llm_provider, "deterministic-rag-v2", is_mock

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
        op_facts, op_citations, structured = cls._retrieve_operational_sql(
            db, factory_id=factory_id, question=question, lang=lang
        )
        admin_facts: Optional[Dict[str, Any]] = None
        admin_citations: List[Dict[str, Any]] = []
        if category == "sensitive" and has_sensitive_perm:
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

        # Authorized follow-up questions & navigation actions
        follow_ups = (
            ["هاتلي الحوادث الحرجة", "قارنها بالشهر اللي فات", "إيه أكتر مخالفة بتتكرر؟"]
            if lang == "ar"
            else ["Show critical incidents", "Compare with last month", "What is the top recurring violation?"]
        )
        nav_actions: List[Dict[str, Any]] = [
            {
                "action_id": f"nav-inc-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "عرض تفاصيل الحوادث" if lang == "ar" else "View Incidents",
                "route": "/incidents",
            },
            {
                "action_id": f"nav-rep-{uuid.uuid4().hex[:6]}",
                "action_type": "navigate",
                "title": "افتح التقرير الكامل" if lang == "ar" else "Open Full Report",
                "route": "/reports",
            },
        ]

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
