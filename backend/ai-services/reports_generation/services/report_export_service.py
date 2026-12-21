"""
reports_generation/services/report_export_service.py
Renders and persists report artifacts to disk.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional, Union
from uuid import UUID, uuid4

from ..config import get_reports_storage_dir
from ..exceptions import InvalidReportFormatError, ReportExportError

if TYPE_CHECKING:
    from ..generators.excel_generator import ExcelReportGenerator
    from ..generators.pdf_generator import PDFReportGenerator
from ..schemas import (
    CameraCoverageReportData,
    ComprehensiveSafetyReportData,
    IncidentReportData,
    ReportFormat,
    ReportMetadata,
    ReportType,
    WorkforceReportData,
)

ReportDataUnion = Union[
    WorkforceReportData,
    IncidentReportData,
    CameraCoverageReportData,
    ComprehensiveSafetyReportData,
]


class ReportExportService:
    """Dispatches report data to target rendering generator and writes artifact to disk."""

    def __init__(
        self,
        storage_dir: Optional[Path] = None,
        pdf_generator: Optional[Any] = None,
        excel_generator: Optional[Any] = None,
    ) -> None:
        self.storage_dir = (storage_dir or get_reports_storage_dir()).resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_generator = pdf_generator
        self.excel_generator = excel_generator

    def _get_pdf_generator(self) -> Any:
        if self.pdf_generator is None:
            try:
                from ..generators.pdf_generator import PDFReportGenerator
            except ImportError as exc:
                raise ReportExportError(
                    f"PDF report export is unavailable because a required dependency is missing: {exc}"
                ) from exc
            self.pdf_generator = PDFReportGenerator()
        return self.pdf_generator

    def _get_excel_generator(self) -> Any:
        if self.excel_generator is None:
            try:
                from ..generators.excel_generator import ExcelReportGenerator
            except ImportError as exc:
                raise ReportExportError(
                    f"Excel report export is unavailable because a required dependency is missing: {exc}"
                ) from exc
            self.excel_generator = ExcelReportGenerator()
        return self.excel_generator

    def export(
        self,
        report_type: ReportType,
        export_format: ReportFormat,
        data: ReportDataUnion,
        factory_id: UUID,
    ) -> ReportMetadata:
        """Render data to requested format under factory-scoped directory and return ReportMetadata."""
        report_id = f"REP-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        file_ext = "xlsx" if export_format == ReportFormat.EXCEL else export_format.value
        filename = f"{report_type.value}_{report_id}.{file_ext}"
        factory_dir = (self.storage_dir / str(factory_id)).resolve()
        if not factory_dir.is_relative_to(self.storage_dir):
            raise ReportExportError("Invalid factory storage path.")
        factory_dir.mkdir(parents=True, exist_ok=True)
        target_path = (factory_dir / filename).resolve()
        if not target_path.is_relative_to(factory_dir):
            raise ReportExportError("Path traversal detected in report export target.")

        mime_types = {
            ReportFormat.PDF: "application/pdf",
            ReportFormat.EXCEL: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ReportFormat.JSON: "application/json",
        }

        try:
            if export_format == ReportFormat.PDF:
                pdf_gen = self._get_pdf_generator()
                if report_type == ReportType.WORKFORCE:
                    pdf_gen.generate_workforce_pdf(data, target_path)  # type: ignore
                elif report_type == ReportType.INCIDENT:
                    pdf_gen.generate_incident_pdf(data, target_path)  # type: ignore
                elif report_type == ReportType.CAMERA_COVERAGE:
                    pdf_gen.generate_camera_coverage_pdf(data, target_path)  # type: ignore
                elif report_type == ReportType.COMPREHENSIVE_SAFETY:
                    pdf_gen.generate_comprehensive_safety_pdf(data, target_path)  # type: ignore

            elif export_format == ReportFormat.EXCEL:
                excel_gen = self._get_excel_generator()
                if report_type == ReportType.WORKFORCE:
                    excel_gen.generate_workforce_excel(data, target_path)  # type: ignore
                elif report_type == ReportType.INCIDENT:
                    excel_gen.generate_incident_excel(data, target_path)  # type: ignore
                elif report_type == ReportType.CAMERA_COVERAGE:
                    excel_gen.generate_camera_coverage_excel(data, target_path)  # type: ignore
                elif report_type == ReportType.COMPREHENSIVE_SAFETY:
                    excel_gen.generate_comprehensive_safety_excel(data, target_path)  # type: ignore

            elif export_format == ReportFormat.JSON:
                with open(target_path, "w", encoding="utf-8") as f:
                    json.dump(data.model_dump(mode="json"), f, indent=2)

            else:
                raise InvalidReportFormatError(f"Unsupported format: {export_format}")

            size_bytes = target_path.stat().st_size if target_path.exists() else 0

            return ReportMetadata(
                report_id=report_id,
                report_type=report_type,
                format=export_format,
                factory_id=factory_id,
                title=f"{report_type.value.replace('_', ' ').title()} Report",
                file_path=str(target_path),
                file_name=filename,
                file_size_bytes=size_bytes,
                mime_type=mime_types.get(export_format, "application/octet-stream"),
                date_from=getattr(data, "date_from", None),
                date_to=getattr(data, "date_to", None),
            )
        except Exception as exc:
            if not isinstance(exc, (InvalidReportFormatError, ReportExportError)):
                raise ReportExportError(f"Export processing failed: {exc}") from exc
            raise
