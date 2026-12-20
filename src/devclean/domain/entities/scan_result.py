from dataclasses import dataclass

from .analyzer_result import AnalyzerResult
from .audit_report import AuditReport
from .scan_statistics import ScanStatistics


@dataclass(frozen=True)
class ScanResult:
    """The final result of a complete application scan."""

    report: AuditReport
    statistics: ScanStatistics
    analyzer_results: tuple[AnalyzerResult, ...]
