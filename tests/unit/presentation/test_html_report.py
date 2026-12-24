from pathlib import Path

from devclean.application.cleanup.planner import CleanupPlanner
from devclean.application.cleanup.recommendation_engine import RecommendationEngine
from devclean.domain.entities.analyzer_result import AnalyzerResult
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


def _item(
    tmp_path: Path, name: str, size: int, category: Category, risk: RiskLevel, reclaimable: bool = True
) -> AuditItem:
    return AuditItem(
        path=tmp_path / name,
        size_bytes=size,
        category=category,
        risk_level=risk,
        description=f"{name} description",
        confidence=ConfidenceLevel.VERIFIED,
        is_reclaimable=reclaimable,
    )


def _result(tmp_path: Path, items: tuple[AuditItem, ...] | None = None) -> ScanResult:
    if items is None:
        items = (_item(tmp_path, "pip-cache", 4096, Category.PYTHON_CACHE, RiskLevel.SAFE),)
    total = sum(i.size_bytes for i in items)
    report = AuditReport(
        items=items,
        summary=ScanSummary(
            total_items=len(items),
            safe_items=sum(1 for i in items if i.risk_level == RiskLevel.SAFE),
            total_size_bytes=total,
            reclaimable_size_bytes=sum(i.size_bytes for i in items if i.is_reclaimable),
            scan_duration_seconds=1.5,
        ),
    )
    return ScanResult(
        report=report,
        statistics=ScanStatistics(total_analyzers=1, analyzers_run=1, scan_duration_seconds=1.5),
        analyzer_results=(
            AnalyzerResult(analyzer_name="python", item_count=len(items), total_size_bytes=total, duration_seconds=1.5),
        ),
    )


def test_generate_html_report_with_plan(tmp_path: Path):
    result = _result(tmp_path)
    decisions = RecommendationEngine().generate_recommendations(result.report)
    plan = CleanupPlanner().create_plan(decisions, BalancedPolicy)

    html = HTMLReportGenerator().generate(result, plan)

    assert "<!DOCTYPE html>" in html
    assert "DevClean Audit Report" in html
    assert "Pip package cache" in html or "pip-cache description" in html
    assert "Cleanup Recommendations" in html
    assert "Purge pip download cache" in html
    assert "treemapData" in html
    assert "Insights" in html
    assert "By Risk" in html
    assert "By Category" in html
    assert "Top Findings" in html
    assert "Analyzer Statistics" in html
    assert "python" in html


def test_generate_html_report_without_plan(tmp_path: Path):
    html = HTMLReportGenerator().generate(_result(tmp_path))
    assert "No cleanup plan generated." in html


def test_breakdowns_and_insights(tmp_path: Path):
    gen = HTMLReportGenerator()
    items = (
        _item(tmp_path, "a", 3000, Category.PYTHON_CACHE, RiskLevel.SAFE),
        _item(tmp_path, "b", 1000, Category.PYTHON_CACHE, RiskLevel.HIGH, reclaimable=False),
        _item(tmp_path, "c", 2000, Category.NPM_CACHE, RiskLevel.LOW),
    )
    result = _result(tmp_path, items)

    risks = gen._risk_breakdown(items)
    assert risks[0].risk == RiskLevel.SAFE
    assert risks[0].percent == 50.0

    categories = gen._category_breakdown(items)
    assert categories[0].category == Category.PYTHON_CACHE
    assert categories[0].reclaimable_bytes == 3000

    assert [i.path.name for i in gen._top_items(items, limit=2)] == ["a", "c"]

    insights = gen._insights(result)
    assert any("83.3%" in text for text in insights)
    assert any("Largest reclaimable item" in text for text in insights)
    assert any("HIGH-risk" in text for text in insights)

    html = gen.generate(result)
    assert "75.0%" in html or "By Category" in html
    assert "Python Cache" in html


def test_empty_report(tmp_path: Path):
    result = _result(tmp_path, items=())
    html = HTMLReportGenerator().generate(result)
    assert "No findings were recorded" in html
    assert "No reclaimable storage was found" in html
    assert HTMLReportGenerator()._percent(10, 0) == 0.0


def test_report_escapes_user_text(tmp_path: Path):
    evil = _item(tmp_path, "evil", 10, Category.PYTHON_CACHE, RiskLevel.SAFE)
    object.__setattr__(evil, "description", "<script>alert(1)</script>")
    html = HTMLReportGenerator().generate(_result(tmp_path, (evil,)))
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
