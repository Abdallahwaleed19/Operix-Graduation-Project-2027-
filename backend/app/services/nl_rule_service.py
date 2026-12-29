"""
app/services/nl_rule_service.py
Item 3: Natural Language -> Safety Rules converter (Arabic + English).
Translates factory manager plain-language constraints into structured `SafetyRuleCreate` JSON
with optional composite conditions (`custom_class_name`, `zone_id`, `min_duration_s`, `min_confidence`).
Uses configured LLM (Groq/OpenAI) when available, with a deterministic bilingual parser fallback.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional
import urllib.request
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.logging import logger
from ..models.enums import EventType, SeverityLevel
from ..models.operational import Department, MonitoringZone
from ..schemas.rules import SafetyRuleCreate

_AR_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670]")


def _norm(text: str) -> str:
    t = _AR_DIACRITICS.sub("", (text or "").strip().lower())
    return t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")


_CUSTOM_CLASS_MAP = [
    (("جوانتي", "قفاز", "قفازات", "gloves", "no gloves", "no_gloves"), ("no_gloves", EventType.PPE_VIOLATION, "Missing Safety Gloves")),
    (("نظار", "نضار", "goggles", "glasses", "no goggles", "no_goggles"), ("no_goggles", EventType.PPE_VIOLATION, "Missing Safety Goggles")),
    (("خوذ", "helmet", "hardhat", "no helmet", "no_helmet"), ("no_helmet", EventType.PPE_VIOLATION, "Missing Hardhat")),
    (("فيست", "ستره", "جاكت", "vest", "no vest", "no_vest"), ("no_vest", EventType.PPE_VIOLATION, "Missing Safety Vest")),
    (("كمام", "ماسك", "mask", "hairnet", "شبكه شعر"), ("no_mask", EventType.PPE_VIOLATION, "Missing Mask / Hairnet")),
    (("فوركلفت", "رافعه", "كلارك", "forklift"), ("forklift", EventType.RESTRICTED_ZONE_INTRUSION, "Forklift Proximity")),
    (("حريق", "نار", "لهب", "fire", "flame"), ("fire", EventType.FIRE, "Fire Detection")),
    (("دخان", "smoke"), ("smoke", EventType.SMOKE, "Smoke Detection")),
    (("سقوط", "وقع", "طاح", "fall"), ("fall", EventType.FALL, "Worker Fall")),
    (("تعب", "ارهاق", "نوم", "fatigue", "drowsy"), ("fatigue", EventType.POTENTIAL_FATIGUE, "Worker Fatigue")),
    (("خدش", "عيب", "تالف", "جوده", "defect", "scratch", "crack", "quality"), ("product_defect", EventType.PPE_VIOLATION, "Product Quality Defect")),
    (("سجائر", "سجاره", "تدخين", "smoking", "cigarette"), ("smoking", EventType.FIRE, "Smoking Prohibited")),
    (("حرار", "سخون", "temperature", "overheat", "thermal"), ("temperature_anomaly", EventType.TEMPERATURE_ANOMALY, "Temperature Anomaly")),
    (("دخول", "محظور", "منطقه خطر", "intrusion", "restricted", "trespass"), ("restricted_entry", EventType.RESTRICTED_ZONE_INTRUSION, "Restricted Zone Entry")),
]


def _extract_duration_seconds(q_norm: str) -> Optional[int]:
    # Arabic/English seconds or minutes
    m_sec = re.search(r"(\d+)\s*(?:seconds?|secs?|sec|s\b|ثانيه|ثواني|ثوان)", q_norm)
    if m_sec:
        return int(m_sec.group(1))
    m_min = re.search(r"(\d+)\s*(?:minutes?|mins?|min\b|دقيقه|دقائق|دقايق)", q_norm)
    if m_min:
        return int(m_min.group(1)) * 60
    return None


def _extract_confidence(q_norm: str) -> Optional[float]:
    m_pct = re.search(r"(\d{2,3})\s*%", q_norm)
    if m_pct:
        val = int(m_pct.group(1))
        if 10 <= val <= 100:
            return round(val / 100.0, 2)
    m_dec = re.search(r"(?:confidence|conf|ثقه)\s*(?:>=|>|above|over|اكبر من|فوق)?\s*(0\.\d+)", q_norm)
    if m_dec:
        return round(float(m_dec.group(1)), 2)
    return 0.60


def _extract_severity(q_norm: str, event_type: EventType) -> SeverityLevel:
    if any(w in q_norm for w in ("critical", "urgent", "emergency", "حرج", "عاجل", "طوارئ", "خطير جدا")):
        return SeverityLevel.CRITICAL
    if any(w in q_norm for w in ("high", "عالي", "مرتفع", "شديد", "مهم")):
        return SeverityLevel.HIGH
    if any(w in q_norm for w in ("low", "منخفض", "بسيط", "تنويه")):
        return SeverityLevel.LOW
    if event_type in (EventType.FIRE, EventType.FALL):
        return SeverityLevel.CRITICAL
    if event_type in (EventType.PPE_VIOLATION, EventType.RESTRICTED_ZONE_INTRUSION, EventType.SMOKE):
        return SeverityLevel.HIGH
    return SeverityLevel.MEDIUM


def _try_llm_extract(
    prompt: str,
    zones: List[Dict[str, str]],
    departments: List[Dict[str, str]],
) -> Optional[Dict[str, Any]]:
    api_key = (os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key:
        return None
    is_groq = bool(os.getenv("GROQ_API_KEY")) or api_key.startswith("gsk_")
    base_url = (
        os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
        if is_groq
        else os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    ).rstrip("/")
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile") if is_groq else os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    sys_prompt = (
        "You convert factory safety instructions (Arabic or English) into strict JSON matching Operix SafetyRuleCreate. "
        "Return ONLY valid JSON with keys: name (<=120 chars), event_type (one of ppe_violation, fall, restricted_zone_intrusion, "
        "potential_fatigue, fire, smoke, temperature_anomaly, source_failure), severity (low, medium, high, critical), "
        "custom_class_name (snake_case string or null), zone_id (UUID from provided zones or null), "
        "department_id (UUID from provided departments or null; NEVER set both zone_id and department_id), "
        "min_confidence (0.0-1.0), min_duration_s (int or null), notify (bool), explanation (concise string in user language). "
        f"Available zones: {json.dumps(zones)}. Available departments: {json.dumps(departments)}."
    )
    body = json.dumps({
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            content = raw["choices"][0]["message"]["content"]
            return json.loads(content)
    except Exception as exc:
        logger.debug("NL rule LLM extraction fallback triggered: %s", exc)
        return None


class NaturalLanguageRuleService:
    """Converts natural-language safety constraints into structured Operix SafetyRule previews."""

    @classmethod
    def parse_prompt(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        prompt: str,
    ) -> Dict[str, Any]:
        text = (prompt or "").strip()
        is_ar = any("\u0600" <= ch <= "\u06FF" for ch in text)
        q = _norm(text)

        zones = db.execute(
            select(MonitoringZone).where(MonitoringZone.factory_id == factory_id)
        ).scalars().all()
        depts = db.execute(
            select(Department).where(Department.factory_id == factory_id)
        ).scalars().all()

        zones_ctx = [{"id": str(z.id), "name": z.name} for z in zones]
        depts_ctx = [{"id": str(d.id), "name": d.name} for d in depts]

        # 1. Try live LLM parser if API key is active
        llm_data = _try_llm_extract(text, zones_ctx, depts_ctx)
        parser_mode = "deterministic_bilingual"

        matched_zone_id: Optional[uuid.UUID] = None
        matched_dept_id: Optional[uuid.UUID] = None
        for z in zones:
            if _norm(z.name) and _norm(z.name) in q:
                matched_zone_id = z.id
                break
        if matched_zone_id is None:
            for d in depts:
                if _norm(d.name) and _norm(d.name) in q:
                    matched_dept_id = d.id
                    break

        custom_class: Optional[str] = None
        event_type = EventType.PPE_VIOLATION
        label_title = "Custom Safety Constraint"
        for keywords, (cls_name, ev_type, title) in _CUSTOM_CLASS_MAP:
            if any(k in q for k in keywords):
                custom_class = cls_name
                event_type = ev_type
                label_title = title
                break

        duration_s = _extract_duration_seconds(q)
        min_conf = _extract_confidence(q)
        severity = _extract_severity(q, event_type)
        notify = not any(w in q for w in ("silent", "no alert", "بدون تنبيه", "صامت"))

        if llm_data and isinstance(llm_data, dict):
            try:
                ev_str = str(llm_data.get("event_type") or event_type.value)
                event_type = EventType(ev_str)
            except ValueError:
                pass
            try:
                sev_str = str(llm_data.get("severity") or severity.value)
                severity = SeverityLevel(sev_str)
            except ValueError:
                pass
            if llm_data.get("custom_class_name"):
                custom_class = str(llm_data["custom_class_name"]).strip().lower().replace(" ", "_")
            if llm_data.get("min_duration_s") is not None:
                try:
                    duration_s = max(0, int(llm_data["min_duration_s"]))
                except (TypeError, ValueError):
                    pass
            if llm_data.get("min_confidence") is not None:
                try:
                    min_conf = max(0.0, min(1.0, float(llm_data["min_confidence"])))
                except (TypeError, ValueError):
                    pass
            if llm_data.get("zone_id"):
                try:
                    cand_z = uuid.UUID(str(llm_data["zone_id"]))
                    if any(z.id == cand_z for z in zones):
                        matched_zone_id = cand_z
                        matched_dept_id = None
                except ValueError:
                    pass
            elif llm_data.get("department_id") and matched_zone_id is None:
                try:
                    cand_d = uuid.UUID(str(llm_data["department_id"]))
                    if any(d.id == cand_d for d in depts):
                        matched_dept_id = cand_d
                except ValueError:
                    pass
            parser_mode = "llm_structured"

        conditions: List[Dict[str, Any]] = []
        if custom_class:
            conditions.append({"field": "class_name", "op": "eq", "value": custom_class})
        if matched_zone_id:
            conditions.append({"field": "inside_zone_id", "op": "eq", "value": str(matched_zone_id)})
        if duration_s is not None and duration_s > 0:
            conditions.append({"field": "duration_s", "op": "gte", "value": duration_s})
        if min_conf is not None:
            conditions.append({"field": "confidence", "op": "gte", "value": min_conf})

        composite = {"operator": "AND", "conditions": conditions} if conditions else None
        rule_name = (
            str(llm_data.get("name") or "").strip()[:120]
            if isinstance(llm_data, dict) and llm_data.get("name")
            else f"AI Rule: {label_title}" + (f" (> {duration_s}s)" if duration_s else "")
        )[:120]

        preview = SafetyRuleCreate(
            name=rule_name,
            event_type=event_type,
            severity=severity,
            zone_id=matched_zone_id,
            department_id=matched_dept_id if matched_zone_id is None else None,
            min_confidence=min_conf,
            min_duration_s=duration_s,
            notify=notify,
            is_enabled=True,
            custom_class_name=custom_class,
            composite_conditions=composite,
            nl_source_prompt=text,
        )

        if isinstance(llm_data, dict) and llm_data.get("explanation"):
            explanation = str(llm_data["explanation"])
        elif is_ar:
            explanation = (
                f"تم تحويل النص إلى قاعدة ديناميكية لنوع الحدث ({event_type.value})"
                + (f" والكلاس ({custom_class})" if custom_class else "")
                + (f" لمدة أطول من {duration_s} ثانية" if duration_s else "")
                + f" بخطورة ({severity.value}). راجع المعاينة واضغط حفظ لتفعيلها."
            )
        else:
            explanation = (
                f"Compiled natural-language constraint into dynamic rule ({event_type.value}"
                + (f", class='{custom_class}'" if custom_class else "")
                + (f", duration>={duration_s}s" if duration_s else "")
                + f", severity={severity.value}). Review and approve in one click."
            )

        return {
            "parser_mode": parser_mode,
            "explanation": explanation,
            "rule_preview": preview,
        }
