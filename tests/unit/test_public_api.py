from pathlib import Path

import pytest

import devclean
from devclean.application.use_cases.scan import ScanUseCase
from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.audit_report import AuditReport
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.entities.scan_statistics import ScanStatistics
from devclean.domain.entities.scan_summary import ScanSummary
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel


def _item(path: Path, category: Category, risk: RiskLevel) -> AuditItem:
    return AuditItem(
        path=path,
        size_bytes=1024,
        category=category,
        risk_level=risk,
        description=f"{category.value} artifact",
        confidence=ConfidenceLevel.VERIFIED,
        is_reclaimable=True,
    )


def _result(tmp_path: Path) -> ScanResult:
    items = (
        _item(tmp_path / "pip", Category.PYTHON_CACHE, RiskLevel.SAFE),
        _item(tmp_path / "npm", Category.NPM_CACHE, RiskLevel.LOW),
        _item(tmp_path / "nm", Category.NODE_MODULES, RiskLevel.MODERATE),
    )
    report = AuditReport(
        items=items,
        summary=ScanSummary(total_items=3, total_size_bytes=3072, reclaimable_size_bytes=3072),
    )
    return ScanResult(report=report, statistics=ScanStatistics(), analyzer_results=())


class FakeUseCase:
    def __init__(self, result: ScanResult):
        self.result = result
        self.context = None

    def execute(self, context):
        self.context = context
        return self.result


def test_version_exposed():
    assert devclean.__version__ == "1.1.0"


def test_build_use_case_returns_scan_use_case():
    assert isinstance(devclean._build_use_case(), ScanUseCase)


def test_scan_builds_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake = FakeUseCase(_result(tmp_path))
    monkeypatch.setattr(devclean, "_build_use_case", lambda: fake)

    result = devclean.scan(
        tmp_path,
        exclude_patterns=("*.log",),
        exclude_globs=("temp/*",),
        auto_exclude_system_dirs=False,
    )

    assert result is fake.result
    assert fake.context.root_paths == (tmp_path,)
    assert fake.context.settings.exclude_patterns == ("*.log",)
    assert fake.context.settings.exclude_globs == ("temp/*",)
    assert fake.context.settings.auto_exclude_system_dirs is False


@pytest.mark.parametrize(
    ("policy", "expected_actions"),
    [
        ("conservative", 1),
        ("balanced", 2),
        ("aggressive", 3),
        ("unknown", 2),
    ],
)
def test_cleanup_applies_policy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
    expected_actions: int,
):
    monkeypatch.setattr(devclean, "scan", lambda *args, **kwargs: _result(tmp_path))

    plan = devclean.cleanup(tmp_path, policy=policy)

    assert len(plan.actions) == expected_actions
