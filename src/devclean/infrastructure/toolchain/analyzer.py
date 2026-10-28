from typing import Iterable

from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.enums.category import Category

from .detectors.go_module_cache import GoModuleCacheDetector
from .detectors.rust_cargo_cache import RustCargoCacheDetector
from .detectors.dotnet_nuget_cache import DotNetNuGetCacheDetector
from .detectors.jetbrains_cache import JetBrainsCacheDetector


class ToolchainAnalyzer(Analyzer):
    """Analyzer for language toolchain caches: Go, Rust, .NET, JetBrains."""

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="toolchain",
            category=Category.UNKNOWN,  # Individual items specify their own category
            priority=18,
        )
        self._detectors: list[Detector] = [
            GoModuleCacheDetector(),
            RustCargoCacheDetector(),
            DotNetNuGetCacheDetector(),
            JetBrainsCacheDetector(),
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        """Runs all registered toolchain detectors and yields results stream."""
        for detector in self._detectors:
            if context.cancelled():
                break
            try:
                items = list(detector.detect(context))
                items.sort(key=lambda i: (i.category.value, str(i.path), -i.size_bytes))
                yield from items
            except Exception as e:
                raise RuntimeError(f"Detector {detector.name} failed: {e}") from e
