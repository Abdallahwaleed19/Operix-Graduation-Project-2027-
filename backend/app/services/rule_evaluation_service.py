"""
app/services/rule_evaluation_service.py
Deterministic Safety Rule Evaluation Engine for real-time safety events.
Supports both fixed EventTypes AND dynamic custom AI classes (`custom_class_name`)
plus composite condition graphs (`IF class == X AND inside_zone == Y FOR > N seconds`).
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.logging import logger
from ..models.enums import EventType, SeverityLevel
from ..models.incidents import Event
from ..models.operational import Camera, SafetyRule
from ..schemas.rules import RuleExecutionRecord, RuleViolation


@dataclass
class RuleMatchDetail:
    """Details of a single matched SafetyRule."""
    rule_id: uuid.UUID
    rule_name: str
    rule_version: int
    severity: SeverityLevel
    notify: bool
    scope_type: str  # 'global', 'zone', 'department', 'sensor'
    min_confidence: Optional[float]
    min_duration_s: Optional[int]
    threshold_value: Optional[Decimal]


@dataclass
class RuleEvaluationResult:
    """
    Standard typed result contract for Safety Rule evaluation.
    Can be consumed by EventService, WebSocket distribution,
    Workforce Analytics, RAG Assistant, and Reports.
    """
    event_id: uuid.UUID
    factory_id: uuid.UUID
    event_type: EventType
    evaluated_rule_ids: List[uuid.UUID] = field(default_factory=list)
    matched_rule_ids: List[uuid.UUID] = field(default_factory=list)
    unmatched_rule_ids: List[uuid.UUID] = field(default_factory=list)
    matches: List[RuleMatchDetail] = field(default_factory=list)
    execution_records: List[RuleExecutionRecord] = field(default_factory=list)
    violations: List[RuleViolation] = field(default_factory=list)
    evaluation_status: str = "evaluated"  # "evaluated", "no_rules_configured", "skipped"
    matched_highest_severity: Optional[SeverityLevel] = None
    event_context: Dict[str, Any] = field(default_factory=dict)


class RuleEvaluationService:
    """
    Deterministic rule evaluation engine.
    Follows shared session and transaction ownership:
      - Uses existing caller-owned SQLAlchemy Session.
      - Never commits, rolls back, or closes caller-owned sessions.
      - Operates strictly within tenant factory boundaries.
    """

    @classmethod
    def evaluate_event(
        cls,
        db: Session,
        factory_id: uuid.UUID,
        event: Event,
    ) -> RuleEvaluationResult:
        """
        Evaluate an ingested and persisted Event against all active SafetyRules for the tenant.

        Scope hierarchy:
          - Sensor-scoped: matches if rule.sensor_id == event.sensor_id
          - Zone-scoped: matches if rule.zone_id == event.zone_id
          - Department-scoped: matches if rule.department_id == camera.department_id (via event.camera)
          - Global: matches if rule has no zone, department, or sensor specified.
        """
        result = RuleEvaluationResult(
            event_id=event.id,
            factory_id=factory_id,
            event_type=event.event_type,
            event_context={
                "confidence": event.confidence,
                "camera_id": str(event.camera_id) if event.camera_id else None,
                "zone_id": str(event.zone_id) if event.zone_id else None,
                "sensor_id": str(event.sensor_id) if event.sensor_id else None,
                "detected_at": event.detected_at.isoformat() if event.detected_at else None,
            },
        )

        # 1. Fetch enabled rules matching either event_type OR dynamic custom_class_name
        event_class_name = cls._extract_custom_class_name(event)
        if event_class_name:
            stmt = select(SafetyRule).where(
                SafetyRule.factory_id == factory_id,
                SafetyRule.is_enabled.is_(True),
                or_(
                    SafetyRule.event_type == event.event_type,
                    SafetyRule.custom_class_name == event_class_name,
                ),
            )
        else:
            stmt = select(SafetyRule).where(
                SafetyRule.factory_id == factory_id,
                SafetyRule.event_type == event.event_type,
                SafetyRule.is_enabled.is_(True),
            )
        rules: List[SafetyRule] = list(db.execute(stmt).scalars().all())

        if not rules:
            result.evaluation_status = "no_rules_configured"
            return result

        result.evaluated_rule_ids = [r.id for r in rules]

        # 2. Resolve camera department if camera_id is present on event
        camera_department_id: Optional[uuid.UUID] = None
        if event.camera_id is not None:
            cam = db.execute(
                select(Camera.department_id).where(
                    Camera.id == event.camera_id,
                    Camera.factory_id == factory_id,
                )
            ).scalar_one_or_none()
            camera_department_id = cam

        # 3. Evaluate each rule deterministically
        now_utc = datetime.now(timezone.utc)
        for rule in rules:
            matched, scope_type, rejection_reason = cls._matches_rule(
                rule=rule,
                event=event,
                camera_department_id=camera_department_id,
            )

            threshold_summary = {
                "min_confidence": rule.min_confidence,
                "min_duration_s": rule.min_duration_s,
                "threshold_value": str(rule.threshold_value) if rule.threshold_value is not None else None,
                "custom_class_name": rule.custom_class_name,
            }

            exec_record = RuleExecutionRecord(
                event_id=event.id,
                factory_id=factory_id,
                rule_id=rule.id,
                rule_name=rule.name,
                rule_version=rule.version,
                evaluated_at=now_utc,
                is_matched=matched,
                rejection_reason=rejection_reason,
                scope_type=scope_type,
                severity=rule.severity,
                threshold_values=threshold_summary,
                execution_status="completed",
            )
            result.execution_records.append(exec_record)

            if matched:
                result.matched_rule_ids.append(rule.id)
                match_detail = RuleMatchDetail(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    rule_version=rule.version,
                    severity=rule.severity,
                    notify=rule.notify,
                    scope_type=scope_type,
                    min_confidence=rule.min_confidence,
                    min_duration_s=rule.min_duration_s,
                    threshold_value=rule.threshold_value,
                )
                result.matches.append(match_detail)

                violation = RuleViolation(
                    event_id=event.id,
                    factory_id=factory_id,
                    rule_id=rule.id,
                    rule_name=rule.name,
                    rule_version=rule.version,
                    incident_id=event.incident_id,
                    event_type=event.event_type,
                    severity=rule.severity,
                    violation_status="detected",
                    detected_at=event.detected_at,
                    scope_type=scope_type,
                    camera_id=event.camera_id,
                    zone_id=event.zone_id,
                    sensor_id=event.sensor_id,
                    confidence=event.confidence,
                    details=event.details if isinstance(event.details, dict) else {},
                )
                result.violations.append(violation)

                result.matched_highest_severity = cls._select_higher_severity(
                    result.matched_highest_severity,
                    rule.severity,
                )
            else:
                result.unmatched_rule_ids.append(rule.id)

        # 4. Link primary (highest severity) rule to event if none linked yet
        if result.matches and event.rule_id is None:
            primary_match = result.matches[0]
            for m in result.matches:
                if m.severity == result.matched_highest_severity:
                    primary_match = m
                    break
            event.rule_id = primary_match.rule_id
            db.flush()

        logger.info(
            f"Evaluated event {event.id} [{event.event_type.value}]: "
            f"{len(result.matched_rule_ids)}/{len(rules)} rules matched."
        )
        return result

    @classmethod
    def _matches_rule(
        cls,
        rule: SafetyRule,
        event: Event,
        camera_department_id: Optional[uuid.UUID],
    ) -> tuple[bool, str, Optional[str]]:
        """
        Check if an event satisfies all criteria of a safety rule:
        1. Scope match
        2. Confidence threshold
        3. Duration threshold
        4. Dynamic custom_class_name match (Item 2)
        5. Composite conditions graph (Item 2)
        6. Sensor threshold value
        """
        scope_matched = False
        scope_type = "global"

        if rule.sensor_id is not None:
            scope_type = "sensor"
            if event.sensor_id is not None and event.sensor_id == rule.sensor_id:
                scope_matched = True
        elif rule.zone_id is not None:
            scope_type = "zone"
            if event.zone_id is not None and event.zone_id == rule.zone_id:
                scope_matched = True
        elif rule.department_id is not None:
            scope_type = "department"
            if camera_department_id is not None and camera_department_id == rule.department_id:
                scope_matched = True
        else:
            scope_type = "global"
            scope_matched = True

        if not scope_matched:
            return False, scope_type, "scope_mismatch"

        if rule.min_confidence is not None:
            if event.confidence is None or event.confidence < rule.min_confidence:
                return False, scope_type, "confidence_below_threshold"

        if rule.min_duration_s is not None and rule.min_duration_s > 0:
            duration_s = cls._extract_duration_seconds(event)
            if duration_s is None or duration_s < rule.min_duration_s:
                return False, scope_type, "duration_insufficient"

        if rule.custom_class_name:
            ev_cls = cls._extract_custom_class_name(event)
            expected_cls = rule.custom_class_name.strip().lower().replace("-", "_").replace(" ", "_")
            if ev_cls != expected_cls:
                return False, scope_type, "custom_class_mismatch"

        if rule.composite_conditions and isinstance(rule.composite_conditions, dict):
            comp_ok, comp_reason = cls._evaluate_composite(rule.composite_conditions, event)
            if not comp_ok:
                return False, scope_type, comp_reason or "composite_condition_unmet"

        if rule.threshold_value is not None:
            measured_val = cls._extract_threshold_metric(event)
            if measured_val is None or measured_val < rule.threshold_value:
                return False, scope_type, "threshold_metric_unmet"

        return True, scope_type, None

    @staticmethod
    def _extract_duration_seconds(event: Event) -> Optional[float]:
        if not event.details or not isinstance(event.details, dict):
            return None
        for key in ("duration_s", "duration_seconds", "duration", "fall_duration_s"):
            val = event.details.get(key)
            if val is not None:
                try:
                    return float(val)
                except (ValueError, TypeError):
                    pass
        return None

    @staticmethod
    def _extract_threshold_metric(event: Event) -> Optional[Decimal]:
        if not event.details or not isinstance(event.details, dict):
            return None
        for key in ("reading_value", "value", "temperature", "metric_value", "level"):
            val = event.details.get(key)
            if val is not None:
                try:
                    return Decimal(str(val))
                except Exception:
                    pass
        return None

    @staticmethod
    def _extract_custom_class_name(event: Event) -> Optional[str]:
        """Extract normalized custom AI class name from event.details."""
        if not event.details or not isinstance(event.details, dict):
            return None
        for key in ("class_name", "custom_class_name", "label", "detected_class"):
            val = event.details.get(key)
            if val is not None and str(val).strip():
                return str(val).strip().lower().replace("-", "_").replace(" ", "_")
        return None

    @classmethod
    def _evaluate_composite(
        cls,
        composite: Dict[str, Any],
        event: Event,
    ) -> tuple[bool, Optional[str]]:
        """Evaluate AND/OR composite constraints over class_name, inside_zone_id, duration_s, confidence."""
        conditions = composite.get("conditions")
        if not isinstance(conditions, list) or not conditions:
            return True, None
        op = str(composite.get("operator") or "AND").upper()
        outcomes: List[bool] = []
        first_fail: Optional[str] = None

        ev_cls = cls._extract_custom_class_name(event)
        ev_dur = cls._extract_duration_seconds(event)
        ev_zone = str(event.zone_id) if event.zone_id else (
            str(event.details.get("zone_id"))
            if isinstance(event.details, dict) and event.details.get("zone_id")
            else None
        )

        for cond in conditions:
            if not isinstance(cond, dict):
                continue
            field = str(cond.get("field") or "").lower()
            cmp_op = str(cond.get("op") or "eq").lower()
            target = cond.get("value")
            ok = True
            reason = f"composite_{field}_failed"
            if field in ("class_name", "label"):
                norm_target = str(target or "").strip().lower().replace("-", "_").replace(" ", "_")
                ok = (ev_cls == norm_target) if cmp_op == "eq" else (ev_cls != norm_target)
            elif field in ("inside_zone", "inside_zone_id", "zone_id"):
                ok = (ev_zone == str(target)) if cmp_op == "eq" else (ev_zone != str(target))
            elif field in ("duration_s", "min_duration_s"):
                try:
                    t_num = float(target)
                    ok = ev_dur is not None and ((ev_dur >= t_num) if cmp_op in ("gte", ">=") else (ev_dur > t_num))
                except (TypeError, ValueError):
                    ok = False
            elif field in ("confidence", "min_confidence"):
                try:
                    t_num = float(target)
                    ok = event.confidence is not None and (event.confidence >= t_num)
                except (TypeError, ValueError):
                    ok = False
            outcomes.append(ok)
            if not ok and first_fail is None:
                first_fail = reason

        if not outcomes:
            return True, None
        passed = any(outcomes) if op == "OR" else all(outcomes)
        return passed, None if passed else first_fail

    @staticmethod
    def _select_higher_severity(
        current: Optional[SeverityLevel],
        candidate: SeverityLevel,
    ) -> SeverityLevel:
        severity_rank = {
            SeverityLevel.LOW: 1,
            SeverityLevel.MEDIUM: 2,
            SeverityLevel.HIGH: 3,
            SeverityLevel.CRITICAL: 4,
        }
        if current is None:
            return candidate
        curr_rank = severity_rank.get(current, 0)
        cand_rank = severity_rank.get(candidate, 0)
        return candidate if cand_rank > curr_rank else current
