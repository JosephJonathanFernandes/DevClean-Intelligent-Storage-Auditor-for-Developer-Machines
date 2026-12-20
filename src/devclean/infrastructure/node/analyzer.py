from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.services.analyzer import Analyzer, AnalyzerMetadata
from devclean.domain.services.detector import Detector

from .detectors.node_modules import NodeModulesDetector
from .detectors.npm_cache import NPMCacheDetector
from .detectors.pnpm_store import PNPMStoreDetector
from .detectors.yarn_cache import YarnCacheDetector


class NodeAnalyzer(Analyzer):
    """Analyzer for Node.js artifacts: node_modules, npm/pnpm/yarn caches."""

    def __init__(self) -> None:
        self._metadata = AnalyzerMetadata(
            name="node",
            category=Category.UNKNOWN,  # Individual items specify their own category
            priority=15,
        )
        self._detectors: list[Detector] = [
            NodeModulesDetector(),
            NPMCacheDetector(),
            PNPMStoreDetector(),
            YarnCacheDetector(),
        ]

    @property
    def metadata(self) -> AnalyzerMetadata:
        return self._metadata

    def scan(self, context: ScanContext) -> Iterable[AuditItem]:
        """Runs all registered Node.js detectors and yields results stream."""
        for detector in self._detectors:
            if context.cancelled():
                break

            try:
                items = list(detector.detect(context))
                items.sort(key=lambda i: (i.category.value, str(i.path), -i.size_bytes))
                yield from items
            except Exception as e:
                raise RuntimeError(f"Detector {detector.name} failed: {e}") from e
