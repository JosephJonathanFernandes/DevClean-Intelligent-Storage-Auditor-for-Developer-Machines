from typing import Iterable
from pathlib import Path

from devclean.domain.services.detector import Detector
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.entities.audit_item import AuditItem

from devclean.domain.enums.category import Category
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.cleanup import RollbackStrategy, CleanupOperation
from devclean.infrastructure.filesystem.size import calculate_directory_size


class RustCargoCacheDetector(Detector):
    """Detects Rust cargo registry and git checkouts cache."""

    @property
    def name(self) -> str:
        return "rust_cargo_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        home = Path.home()
        candidates = [
            home / ".cargo" / "registry",
            home / ".cargo" / "git",
        ]

        for cache_path in candidates:
            if context.cancelled():
                break

            if not cache_path.exists() or not cache_path.is_dir():
                continue

            try:
                size = calculate_directory_size(cache_path, context.cancelled)

                if size > 0:
                    yield AuditItem(
                        path=cache_path,
                        size_bytes=size,
                        category=Category.RUST_CARGO_CACHE,
                        risk_level=RiskLevel.SAFE,
                        description=f"Rust cargo cache ({cache_path.name})",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                        metadata={"cache_type": "cargo"},
                    )
            except (PermissionError, FileNotFoundError):
                continue
