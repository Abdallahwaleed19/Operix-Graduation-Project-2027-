"""
reports_generation/services/report_data_service.py
Data assembly and normalization service for reports.
Reuses WorkforceAnalyticsService to guarantee zero calculation duplication.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from workforce_analytics.services.analytics_service import WorkforceAnalyticsService

from ..exceptions import InvalidDateRangeError, ReportDataExtractionError
from ..repositories import ReportRepository
from ..schemas import (
    CameraCoverageReportData,
    ComprehensiveSafetyReportData,
    IncidentReportData,
    WorkforceReportData,
)


class ReportDataService:
    """
    Coordinates data retrieval for all report types by orchestrating
    WorkforceAnalyticsService and ReportRepository.
    """

    def __init__(
        self,
        analytics_service: Optional[WorkforceAnalyticsService] = None,
        repository: Optional[ReportRepository] = None,
        engine: Optional[sa.Engine] = None,
        session: Optional[Session] = None,
    ) -> None:
        self.session = session
        self.analytics_service = analytics_service or WorkforceAnalyticsService(session=session)
        self.repository = repository or ReportRepository(engine=engine, session=session)

    def _validate_date_range(self, date_from: Optional[date], date_to: Optional[date]) -> None:
        """Ensure date_from is not after date_to."""
        if date_from and date_to and date_from > date_to:
            raise InvalidDateRangeError(
                f"Invalid date range: start date ({date_from}) cannot be after end date ({date_to})."
            )

    @staticmethod
    def _normalize_overview(raw: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(raw)
        by_role = out.get("by_role") or {}
        if "active_admins" not in out:
            out["active_admins"] = by_role.get("factory_admin", 0)
        if "active_managers" not in out:
            out["active_managers"] = by_role.get("factory_manager", 0)
        if "inactive_users" not in out:
            out["inactive_users"] = out.get("inactive_workers", 0)
        return out

    @staticmethod
    def _normalize_attendance(raw: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(raw)
        if "activity_rate" not in out:
            out["activity_rate"] = out.get("activity_rate_pct", 0.0)
        return out

    @staticmethod
    def _normalize_productivity(raw: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(raw)
        if "avg_actions_per_worker" not in out:
            out["avg_actions_per_worker"] = out.get("avg_handled_per_worker", 0.0)
        return out

    @staticmethod
    def _normalize_incidents(raw: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(raw)
        sev = out.get("severity_breakdown") if out.get("severity_breakdown") is not None else out.get("by_severity", {})
        state = out.get("state_breakdown") if out.get("state_breakdown") is not None else out.get("by_state", {})
        if out.get("resolution_rate") is not None:
            raw_rate = float(out["resolution_rate"])
            res_ratio = raw_rate / 100.0 if raw_rate > 1.0 else raw_rate
        elif out.get("resolution_rate_pct") is not None:
            res_ratio = float(out["resolution_rate_pct"]) / 100.0
        else:
            res_ratio = 0.0
        if out.get("avg_resolution_time_minutes") is not None:
            avg_mins = float(out["avg_resolution_time_minutes"])
        elif out.get("avg_time_to_resolve_hrs") is not None:
            avg_mins = round(float(out["avg_time_to_resolve_hrs"]) * 60.0, 2)
        else:
            avg_mins = 0.0
        out["severity_breakdown"] = sev
        out["state_breakdown"] = state
        out["resolution_rate"] = res_ratio
        out["avg_resolution_time_minutes"] = avg_mins
        return out

    @staticmethod
    def _normalize_coverage(raw: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(raw)
        cov_pct = (
            float(out["overall_coverage_pct"])
            if out.get("overall_coverage_pct") is not None
            else float(out.get("coverage_percentage", 0.0))
        )
        raw_cams = out.get("per_camera") if out.get("per_camera") is not None else out.get("per_camera_status", [])
        norm_cams = []
        for cam in raw_cams:
            c = dict(cam)
            if "name" not in c:
                c["name"] = c.get("camera_name", "Unknown")
            if "status" not in c:
                c["status"] = "active" if c.get("is_active") else "inactive"
            norm_cams.append(c)
        out["coverage_percentage"] = cov_pct
        out["per_camera_status"] = norm_cams
        return out

    def get_workforce_report_data(
        self,
        factory_id: UUID,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> WorkforceReportData:
        """Assemble complete data package for Workforce Report."""
        self._validate_date_range(date_from, date_to)
        now = datetime.now(tz=timezone.utc)
        factory_info = self.repository.get_factory_info(factory_id)

        try:
            overview = self._normalize_overview(
                self.analytics_service.get_workforce_overview(factory_id=factory_id).model_dump()
            )
            attendance = self._normalize_attendance(
                self.analytics_service.get_attendance_metrics(
                    factory_id=factory_id, start_date=date_from, end_date=date_to
                ).model_dump()
            )
            productivity = self._normalize_productivity(
                self.analytics_service.get_productivity_metrics(factory_id=factory_id).model_dump()
            )
            incident_analytics = self._normalize_incidents(
                self.analytics_service.get_incident_analytics(
                    factory_id=factory_id, start_date=date_from, end_date=date_to
                ).model_dump()
            )

            return WorkforceReportData(
                factory_info=factory_info,
                generated_at=now,
                date_from=date_from,
                date_to=date_to,
                overview=overview,
                attendance_proxy=attendance,
                productivity_proxy=productivity,
                incident_workforce={
                    "total_incidents": incident_analytics.get("total_incidents", 0),
                    "resolution_rate": incident_analytics.get("resolution_rate", 0.0),
                },
            )
        except Exception as exc:
            raise ReportDataExtractionError(f"Failed to gather workforce report data: {exc}") from exc

    def get_incident_report_data(
        self,
        factory_id: UUID,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> IncidentReportData:
        """Assemble data package for Incident Report."""
        self._validate_date_range(date_from, date_to)
        now = datetime.now(tz=timezone.utc)
        factory_info = self.repository.get_factory_info(factory_id)

        try:
            incidents = self._normalize_incidents(
                self.analytics_service.get_incident_analytics(
                    factory_id=factory_id, start_date=date_from, end_date=date_to
                ).model_dump()
            )
            detailed_list = self.repository.get_detailed_incidents(factory_id=factory_id)

            return IncidentReportData(
                factory_info=factory_info,
                generated_at=now,
                date_from=date_from,
                date_to=date_to,
                total_incidents=incidents.get("total_incidents", 0),
                severity_breakdown=incidents.get("severity_breakdown", {}),
                state_breakdown=incidents.get("state_breakdown", {}),
                resolution_rate=incidents.get("resolution_rate", 0.0),
                avg_resolution_time_minutes=incidents.get("avg_resolution_time_minutes", 0.0),
                incidents_list=detailed_list,
            )
        except Exception as exc:
            raise ReportDataExtractionError(f"Failed to gather incident report data: {exc}") from exc

    def get_camera_coverage_report_data(
        self,
        factory_id: UUID,
    ) -> CameraCoverageReportData:
        """Assemble data package for Camera Coverage Report."""
        now = datetime.now(tz=timezone.utc)
        factory_info = self.repository.get_factory_info(factory_id)

        try:
            coverage = self._normalize_coverage(
                self.analytics_service.get_camera_coverage(factory_id=factory_id).model_dump()
            )
            gaps = self.repository.get_unobserved_gaps(factory_id=factory_id)

            return CameraCoverageReportData(
                factory_info=factory_info,
                generated_at=now,
                total_cameras=coverage.get("total_cameras", 0),
                active_cameras=coverage.get("active_cameras", 0),
                coverage_percentage=coverage.get("coverage_percentage", 0.0),
                per_camera_status=coverage.get("per_camera_status", []),
                unobserved_gaps=gaps,
            )
        except Exception as exc:
            raise ReportDataExtractionError(f"Failed to gather camera coverage report data: {exc}") from exc

    def get_comprehensive_safety_report_data(
        self,
        factory_id: UUID,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> ComprehensiveSafetyReportData:
        """Synthesize unified factory safety assessment."""
        self._validate_date_range(date_from, date_to)
        now = datetime.now(tz=timezone.utc)
        factory_info = self.repository.get_factory_info(factory_id)

        try:
            summary = self.analytics_service.get_workforce_summary(
                factory_id=factory_id, start_date=date_from, end_date=date_to
            ).model_dump()
            rules_count = self.repository.get_active_safety_rules_count(factory_id=factory_id)

            wf_norm = self._normalize_overview(summary.get("workforce", {}))
            inc_norm = self._normalize_incidents(summary.get("incidents", {}))
            cov_norm = self._normalize_coverage(summary.get("camera_coverage", {}))

            cov_pct = cov_norm.get("coverage_percentage", 0.0)
            res_rate = inc_norm.get("resolution_rate", 0.0) * 100.0
            health_score = round(min(100.0, max(0.0, (cov_pct * 0.6) + (res_rate * 0.4))), 1)

            return ComprehensiveSafetyReportData(
                factory_info=factory_info,
                generated_at=now,
                date_from=date_from,
                date_to=date_to,
                safety_health_score=health_score,
                workforce_overview=wf_norm,
                incident_analytics=inc_norm,
                camera_coverage=cov_norm,
                active_safety_rules_count=rules_count,
            )
        except Exception as exc:
            raise ReportDataExtractionError(f"Failed to gather comprehensive safety report data: {exc}") from exc
