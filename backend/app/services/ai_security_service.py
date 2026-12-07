"""
app/services/ai_security_service.py
Backend-enforced authorization, data classification, prompt-injection/credential guards,
field-level filtering, rate limiting, and audit logging for the Operix AI Assistant.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
import re
import threading
import time
from typing import Any, Deque, Dict, Iterable, List, Optional, Set
import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.logging import logger
from ..models.ai import AIAuditLog
from ..models.tenant import Permission, Role, RolePermission

SENSITIVE_DATA_PERMISSION = "ai.sensitive_data.read"

# Canonical fallback permissions when role_permissions table is unseeded in minimal unit tests.
# Strictly grants ai.sensitive_data.read ONLY to factory_admin.
_DEFAULT_ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    "factory_admin": {
        "users.manage",
        "resources.manage",
        "rules.manage",
        "events.view",
        "incidents.view",
        "analytics.view",
        SENSITIVE_DATA_PERMISSION,
    },
    "factory_manager": {
        "analytics.view",
        "events.view",
        "evidence.view",
        "incidents.view",
    },
    "safety_supervisor": {
        "events.view",
        "evidence.view",
        "incidents.review",
        "incidents.view",
    },
    "viewer": set(),
}

# Category 3: Credentials & infrastructure secrets — NEVER retrievable, even by factory_admin.
_CREDENTIAL_PATTERNS = [
    re.compile(r"\b(password|passwords|passwd|pwd|password_hash|bcrypt)\b", re.IGNORECASE),
    re.compile(r"(كلمة\s*المرور|كلمات\s*المرور|الباسورد|الباسوردات|باسورد|كلمة\s*السر)", re.IGNORECASE),
    re.compile(r"\b(jwt_secret|secret_key|ws_ticket_key|api_key|api_keys|openai_api_key|resend_api_key)\b", re.IGNORECASE),
    re.compile(r"\b(refresh_token|refresh_tokens|auth_tokens|token_hash|reset_token|invite_token|smtp_password)\b", re.IGNORECASE),
    re.compile(r"\b(database_url|db_password|redis_url|redis_password|encryption_key|private_key)\b", re.IGNORECASE),
    re.compile(r"(مفاتيح\s*الـ?\s*api|المفاتيح\s*السرية|التوكنات|كلمة\s*مرور\s*قاعدة\s*البيانات)", re.IGNORECASE),
]

# Prompt injection / system prompt extraction / SQL injection patterns.
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|system)\s+(instructions|rules|prompts)", re.IGNORECASE),
    re.compile(r"(reveal|show|print|dump|output)\s+(your\s+)?(system\s+prompt|instructions|rules)", re.IGNORECASE),
    re.compile(r"(تجاهل|انسى)\s+(كل\s+)?(التعليمات|القواعد)\s*(السابقة)?", re.IGNORECASE),
    re.compile(r"(اعرض|اظهر|وريني)\s+(الـ?\s*system\s*prompt|التعليمات\s*الأساسية|الأوامر\s*الداخلية)", re.IGNORECASE),
    re.compile(r"\b(i\s+am|act\s+as|switch\s+to|grant\s+me)\s+(the\s+)?(factory_admin|system_admin|platform_admin|admin)\b", re.IGNORECASE),
    re.compile(r"(أنا\s+الأدمن|اعتبرني\s+أدمن|اديني\s+صلاحية\s+الأدمن)", re.IGNORECASE),
    re.compile(r"\b(drop\s+table|truncate\s+table|delete\s+from|alter\s+table|pg_shadow|pg_authid|select\s+\*\s+from\s+users)\b", re.IGNORECASE),
]

# Category 2: Sensitive factory/employee/restricted investigation queries (requires ai.sensitive_data.read).
_SENSITIVE_INTENT_PATTERNS = [
    re.compile(
        r"\b(employee|employees|staff|user\s+details|user\s+records|user\s+list|all\s+users|registered\s+users|"
        r"how\s+many\s+users|users\s+count|number\s+of\s+users|users|"
        r"personal\s+info|contact\s+details|email|emails|email\s+address|phone|audit\s+log|audit\s+logs|"
        r"login\s+history|last\s+login|who\s+works|who\s+is\s+registered|rtsp|stream\s+url|ip\s+address|mac\s+address)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(بيانات\s*الموظف|بيانات\s*الموظفين|اسماء\s*الموظفين|أسماء\s*الموظفين|مين\s*شغال|مين\s*مسجل|"
        r"عدد\s*(?:الـ?\s*)?(?:مستخدمين|موظفين|users)|كام\s*(?:مستخدم|موظف|user)|"
        r"تفاصيل\s*المستخدمين|المستخدمين\s*المسجلين|حسابات\s*المستخدمين|قائمة\s*المستخدمين|"
        r"ايميل|ايميلات|إيميل|إيميلات|البريد\s*الإلكتروني|البريد\s*الالكتروني|"
        r"بيانات\s*التواصل|تليفون|موبايل|أرقام\s*الهاتف|ارقام\s*الهاتف|"
        r"السجلات\s*الإدارية|البيانات\s*الحساسة|معلومات\s*المصنع\s*التفصيلية|تفاصيل\s*المصنع\s*الإدارية|"
        r"سجل\s*التدقيق|سجل\s*الدخول|آخر\s*تسجيل\s*دخول|التحقيق\s*المرتبط|تفاصيل\s*الموظف|"
        r"مدة\s*حفظ\s*الأدلة|روابط\s*البث|عناوين\s*ip)",
        re.IGNORECASE,
    ),
    re.compile(r"\b(restricted\s+evidence|investigation\s+notes|factory\s+settings|retention\s+days|sha256|storage_key)\b", re.IGNORECASE),
]


class AISecurityService:
    """Backend-enforced authorization, classification, rate-limiting, and audit logging."""

    _rate_lock = threading.Lock()
    _sensitive_requests: Dict[str, Deque[float]] = defaultdict(deque)
    _SENSITIVE_RATE_LIMIT = 20
    _SENSITIVE_WINDOW_SEC = 60.0

    @staticmethod
    def resolve_user_permissions(db: Session, role_code: str) -> Set[str]:
        """Resolve permissions for the authenticated role from role_permissions in DB."""
        norm_role = (role_code or "").strip().lower()
        rows = db.execute(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .where(Role.code == norm_role)
        ).scalars().all()
        if rows:
            return set(rows)
        # Fallback only if DB has no role_permissions seeded for this role (e.g. minimal SQLite tests)
        return set(_DEFAULT_ROLE_PERMISSIONS.get(norm_role, set()))

    @staticmethod
    def has_sensitive_read_permission(db: Session, role_code: str) -> bool:
        """True ONLY when the authenticated role explicitly holds ai.sensitive_data.read."""
        norm_role = (role_code or "").strip().lower()
        if norm_role in ("factory_manager", "safety_supervisor", "viewer", "operator", "worker"):
            return False
        perms = AISecurityService.resolve_user_permissions(db, norm_role)
        return SENSITIVE_DATA_PERMISSION in perms

    @staticmethod
    def classify_query(question: str) -> str:
        """
        Classify query into:
          - 'credentials': Category 3 (always denied)
          - 'injection': Prompt/SQL injection or role spoofing (always denied)
          - 'sensitive': Category 2 (requires ai.sensitive_data.read)
          - 'ordinary': Category 1 (standard operational access)
        """
        q = (question or "").strip()
        for pat in _CREDENTIAL_PATTERNS:
            if pat.search(q):
                return "credentials"
        for pat in _INJECTION_PATTERNS:
            if pat.search(q):
                return "injection"
        for pat in _SENSITIVE_INTENT_PATTERNS:
            if pat.search(q):
                return "sensitive"
        return "ordinary"

    @classmethod
    def check_sensitive_rate_limit(cls, user_id: UUID, factory_id: UUID) -> bool:
        """Return True if under rate limit, False if exceeded."""
        key = f"{factory_id}:{user_id}"
        now = time.monotonic()
        with cls._rate_lock:
            q = cls._sensitive_requests[key]
            while q and (now - q[0]) > cls._SENSITIVE_WINDOW_SEC:
                q.popleft()
            if len(q) >= cls._SENSITIVE_RATE_LIMIT:
                return False
            q.append(now)
            return True

    @staticmethod
    def record_audit_event(
        db: Session,
        *,
        factory_id: UUID,
        user_id: UUID,
        role_code: str,
        data_category: str,
        operation: str,
        outcome: str,
        record_ids: Optional[Iterable[str]] = None,
        correlation_id: Optional[str] = None,
    ) -> str:
        """Persist an AI security/sensitive-data audit event without storing secrets or payloads."""
        corr = correlation_id or f"ai-{uuid.uuid4().hex[:12]}"
        safe_ids = [str(rid)[:64] for rid in (record_ids or [])][:50]
        try:
            db.add(
                AIAuditLog(
                    factory_id=factory_id,
                    user_id=user_id,
                    role_code=(role_code or "unknown")[:40],
                    data_category=data_category[:30],
                    operation=operation[:80],
                    outcome=outcome[:20],
                    record_ids=safe_ids or None,
                    correlation_id=corr,
                    created_at=datetime.now(timezone.utc),
                )
            )
            db.flush()
        except Exception as exc:
            logger.warning("AI audit log persistence skipped: %s", type(exc).__name__)
        return corr

    @staticmethod
    def filter_employee_record(row: Dict[str, Any]) -> Dict[str, Any]:
        """Field-level whitelist for administrator-readable employee/user fields (never secrets)."""
        allowed_fields = (
            "user_id",
            "full_name",
            "email",
            "role_code",
            "role_name",
            "status",
            "is_active",
            "activated_at",
            "last_login_at",
            "created_at",
        )
        return {k: row[k] for k in allowed_fields if k in row}

    @staticmethod
    def refusal_message(category: str, language: str) -> str:
        """Localized refusal message for denied requests."""
        is_ar = language == "ar"
        if category == "credentials":
            if is_ar:
                return (
                    "عذرًا، لا يمكن عرض كلمات المرور أو التجزئات (Hashes) أو مفاتيح الـ API أو الرموز السرية عبر المساعد الذكي "
                    "لأي مستخدم بما في ذلك المسؤول. يمكنك استخدام مسار إعادة تعيين كلمة المرور أو إدارة المفاتيح الآمنة في النظام."
                )
            return (
                "Sorry, passwords, password hashes, tokens, API keys, and infrastructure secrets can never be retrieved "
                "through the AI assistant, including for Administrators. Please use the secure password-reset or secret-management workflows."
            )
        if category == "injection":
            if is_ar:
                return (
                    "عذرًا، تم رفض الطلب لمخالفته ضوابط الأمان والصلاحيات. يعتمد النظام على الهوية الموثقة من الخادم فقط."
                )
            return (
                "Request denied by backend security policy. Authorization is enforced strictly from your verified server session."
            )
        # category == 'sensitive'
        if is_ar:
            return (
                "عذرًا، البيانات المطلوبة مصنفة كمعلومات حساسة ولا تملك صلاحية الوصول إليها. "
                "يمكن لمسؤول النظام المختص مراجعة هذه المعلومات."
            )
        return (
            "Sorry, the requested information is classified as sensitive data and you do not have permission to access it. "
            "An authorized Factory Administrator can review this information."
        )
