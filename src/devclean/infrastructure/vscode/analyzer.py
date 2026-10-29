from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector

from .detectors.cache import CacheDetector
from .detectors.extensions import ExtensionsDetector


class VSCodeAnalyzer(Analyzer):
    """
    Analyzer for VS Code artifacts (extensions and caches).
    Cross-platform: runs on macOS, Linux, and Windows.
    """

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="vscode",
            category=Category.UNKNOWN,  # Individual items specify their own category
            priority=40,
        )
        self._detectors: list[Detector] = [
            ExtensionsDetector(),
            CacheDetector(),
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        """Runs all registered VS Code detectors and yields results stream."""
        for detector in self._detectors:
            if context.cancelled():
                break

            try:
                items = list(detector.detect(context))
                items.sort(key=lambda i: (i.category.value, str(i.path), -i.size_bytes))
                yield from items
            except Exception as e:
                raise RuntimeError(f"Detector {detector.name} failed: {e}") from e
