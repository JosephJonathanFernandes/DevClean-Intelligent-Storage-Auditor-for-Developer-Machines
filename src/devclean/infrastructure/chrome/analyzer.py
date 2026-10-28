from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector

from .detectors.ai_models import ChromeAIModelDetector
from .detectors.cache import ChromeCacheDetector
from .detectors.profiles import ChromeProfileDetector


class ChromeAnalyzer(Analyzer):
    """
    Reference implementation of a composite Analyzer for Chrome artifacts.
    """

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="chrome",
            category=Category.UNKNOWN,
            priority=20
        )
        self._detectors: list[Detector] = [
            ChromeAIModelDetector(),
            ChromeProfileDetector(),
            ChromeCacheDetector()
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        for detector in self._detectors:
            if context.cancelled():
                break

            try:
                items = list(detector.detect(context))
                items.sort(key=lambda i: (i.category.value, str(i.path), -i.size_bytes))
                yield from items
            except Exception as e:
                raise RuntimeError(f"Detector {detector.name} failed: {e}") from e
