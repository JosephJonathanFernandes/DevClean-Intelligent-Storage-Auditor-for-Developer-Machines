from pathlib import Path

from devclean.application.cleanup.explainability import ExplainabilityService
from devclean.application.cleanup.planner import CleanupPlanner
from devclean.application.cleanup.recommendation_engine import RecommendationEngine
from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.audit_report import AuditReport
from devclean.domain.entities.cleanup_policy import BalancedPolicy
from devclean.domain.entities.scan_summary import ScanSummary
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel


def _item(path: Path, category: Category, description: str) -> AuditItem:
    return AuditItem(
        path=path,
        size_bytes=2048,
        category=category,
        risk_level=RiskLevel.SAFE,
        description=description,
        confidence=ConfidenceLevel.VERIFIED,
        is_reclaimable=True,
    )


def test_generate_previews_groups_by_category(tmp_path: Path):
    cache_dir = tmp_path / "pip-cache"
    cache_dir.mkdir()
    npm_file = tmp_path / "npm-cache.bin"
    npm_file.write_bytes(b"x" * 10)

    items = (
        _item(cache_dir, Category.PYTHON_CACHE, "Pip cache"),
        _item(npm_file, Category.NPM_CACHE, "npm cache"),
    )
    report = AuditReport(items=items, summary=ScanSummary())
    decisions = RecommendationEngine().generate_recommendations(report)
    plan = CleanupPlanner().create_plan(decisions, BalancedPolicy)

    previews = ExplainabilityService().generate_previews(plan)

    assert len(previews) == 2
    names = {p.category_name for p in previews}
    assert names == {"Python Cache", "Npm Cache"}

    python_preview = next(p for p in previews if p.category_name == "Python Cache")
    assert python_preview.estimated_reclaim == 2048
    assert python_preview.directories_affected == 1
    assert python_preview.confidence_levels == ("verified",)
    assert python_preview.rollback_strategy


def test_generate_previews_empty_plan():
    import uuid

    from devclean.domain.entities.cleanup_plan import CleanupPlan

    plan = CleanupPlan(id=uuid.uuid4(), actions=(), estimated_reclaimable_bytes=0, risk_summary={})
    assert ExplainabilityService().generate_previews(plan) == []
