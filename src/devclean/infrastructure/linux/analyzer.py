from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.platform import Platform
from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector

from .detectors.apt_cache import AptCacheDetector
from .detectors.dnf_cache import DnfCacheDetector
from .detectors.thumbnail_cache import ThumbnailCacheDetector


class LinuxAnalyzer(Analyzer):
    """
    Analyzer for Linux-specific artifacts (APT/DNF caches, thumbnails).
    Only produces items when running on Linux.
    """

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="linux",
            category=Category.UNKNOWN,  # Individual items specify their own category
            priority=35,
        )
        self._detectors: list[Detector] = [
            AptCacheDetector(),
            DnfCacheDetector(),
            ThumbnailCacheDetector(),
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        """Runs all registered Linux detectors and yields results stream."""
        if context.platform != Platform.LINUX:
            return

        for detector in self._detectors:
            if context.cancelled():
                break

            try:
                items = list(detector.detect(context))
                items.sort(key=lambda i: (i.category.value, str(i.path), -i.size_bytes))
                yield from items
            except Exception as e:
                raise RuntimeError(f"Detector {detector.name} failed: {e}") from e
