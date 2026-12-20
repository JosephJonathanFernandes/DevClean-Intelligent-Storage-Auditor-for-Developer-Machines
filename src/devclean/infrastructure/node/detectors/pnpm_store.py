from collections.abc import Iterable
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class PNPMStoreDetector(Detector):
    """Detects pnpm global store directories."""

    @property
    def name(self) -> str:
        return "pnpm_store"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        candidates = []

        pnpm_store_env = context.services.env.get("PNPM_STORE")
        if pnpm_store_env:
            candidates.append(Path(pnpm_store_env))

        # Platform defaults
        candidates.append(Path.home() / ".local" / "share" / "pnpm" / "store")
        candidates.append(Path.home() / "AppData" / "Local" / "pnpm" / "store")

        for store_path in candidates:
            if context.cancelled():
                break

            if not store_path.exists() or not store_path.is_dir():
                continue

            try:
                size = calculate_directory_size(store_path, context.cancelled)

                if size > 0:
                    yield AuditItem(
                        path=store_path,
                        size_bytes=size,
                        category=Category.PNPM_STORE,
                        risk_level=RiskLevel.SAFE,
                        description="pnpm global store",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                        metadata={"cache_type": "pnpm"},
                    )
            except (PermissionError, FileNotFoundError):
                continue
