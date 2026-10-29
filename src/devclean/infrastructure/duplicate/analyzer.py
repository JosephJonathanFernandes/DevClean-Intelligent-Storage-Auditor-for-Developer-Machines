from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector

from .detectors.duplicate_files import DuplicateFileDetector


class DuplicateAnalyzer(Analyzer):
    """Analyzer for duplicate files across the system."""

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="duplicate",
            category=Category.DUPLICATE_FILE,
            priority=30,
            requires_admin=False,
        )
        self._detectors: list[Detector] = [
            DuplicateFileDetector(),
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        """Runs duplicate detection and yields results stream."""
        for detector in self._detectors:
            if context.cancelled():
                break
            try:
                items = list(detector.detect(context))
                items.sort(key=lambda i: (i.category.value, str(i.path), -i.size_bytes))
                yield from items
            except Exception as e:
                raise RuntimeError(f"Detector {detector.name} failed: {e}") from e
