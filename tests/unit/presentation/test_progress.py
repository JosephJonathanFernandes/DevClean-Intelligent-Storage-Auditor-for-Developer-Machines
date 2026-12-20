import uuid
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.events import AnalyzerCompleted, AnalyzerStarted, ItemDiscovered
from devclean.presentation.cli.progress import ProgressSubscriber


def _item(size: int) -> AuditItem:
    return AuditItem(
        path=Path("cache"),
        size_bytes=size,
        category=Category.PYTHON_CACHE,
        risk_level=RiskLevel.SAFE,
        description="cache",
        confidence=ConfidenceLevel.VERIFIED,
    )


def test_handle_ignored_before_run():
    subscriber = ProgressSubscriber()
    # No active task yet: must not raise.
    subscriber.handle(AnalyzerStarted(scan_id=uuid.uuid4(), timestamp=0.0, analyzer_name="python"))


def test_handle_updates_counters():
    subscriber = ProgressSubscriber()
    scan_id = uuid.uuid4()

    with subscriber.run():
        subscriber.handle(AnalyzerStarted(scan_id=scan_id, timestamp=0.0, analyzer_name="python"))
        subscriber.handle(ItemDiscovered(scan_id=scan_id, timestamp=0.0, analyzer_name="python", item=_item(100)))
        subscriber.handle(ItemDiscovered(scan_id=scan_id, timestamp=0.0, analyzer_name="python", item=_item(50)))
        subscriber.handle(
            AnalyzerCompleted(
                scan_id=scan_id,
                timestamp=0.0,
                analyzer_name="python",
                duration_seconds=0.1,
                items_found=2,
            )
        )

    assert subscriber.items_found == 2
    assert subscriber.bytes_found == 150
