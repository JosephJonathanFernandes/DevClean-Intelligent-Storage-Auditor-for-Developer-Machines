from pathlib import Path

from devclean.application.cleanup.planner import CleanupPlanner
from devclean.application.cleanup.recommendation_engine import RecommendationEngine
from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.audit_report import AuditReport
from devclean.domain.entities.cleanup_policy import BalancedPolicy
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.entities.scan_statistics import ScanStatistics
from devclean.domain.entities.scan_summary import ScanSummary
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.presentation.cli.html_report import HTMLReportGenerator


def _result(tmp_path: Path) -> ScanResult:
    item = AuditItem(
        path=tmp_path / "pip-cache",
        size_bytes=4096,
        category=Category.PYTHON_CACHE,
        risk_level=RiskLevel.SAFE,
        description="Pip package cache",
        confidence=ConfidenceLevel.VERIFIED,
        is_reclaimable=True,
    )
    report = AuditReport(
        items=(item,),
        summary=ScanSummary(
            total_items=1,
            safe_items=1,
            total_size_bytes=4096,
            reclaimable_size_bytes=4096,
        ),
    )
    return ScanResult(report=report, statistics=ScanStatistics(), analyzer_results=())


def test_generate_html_report_with_plan(tmp_path: Path):
    result = _result(tmp_path)
    decisions = RecommendationEngine().generate_recommendations(result.report)
    plan = CleanupPlanner().create_plan(decisions, BalancedPolicy)

    html = HTMLReportGenerator().generate(result, plan)

    assert "<!DOCTYPE html>" in html
    assert "DevClean Audit Report" in html
    assert "Pip package cache" in html
    assert "Cleanup Recommendations" in html
    assert "Purge pip download cache" not in html  # plan table shows operation, not rule title
    assert "treemapData" in html


def test_generate_html_report_without_plan(tmp_path: Path):
    html = HTMLReportGenerator().generate(_result(tmp_path))
    assert "No cleanup plan generated." in html
