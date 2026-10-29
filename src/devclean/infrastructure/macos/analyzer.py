from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.platform import Platform
from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector

from .detectors.homebrew_cache import HomebrewCacheDetector
from .detectors.ios_device_support import IOSDeviceSupportDetector
from .detectors.xcode_derived_data import XcodeDerivedDataDetector


class MacOSAnalyzer(Analyzer):
    """
    Analyzer for macOS-specific artifacts (Xcode, Homebrew, iOS device support).
    Only produces items when running on macOS.
    """

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="macos",
            category=Category.UNKNOWN,  # Individual items specify their own category
            priority=30,
        )
        self._detectors: list[Detector] = [
            XcodeDerivedDataDetector(),
            HomebrewCacheDetector(),
            IOSDeviceSupportDetector(),
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        """Runs all registered macOS detectors and yields results stream."""
        if context.platform != Platform.MACOS:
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
