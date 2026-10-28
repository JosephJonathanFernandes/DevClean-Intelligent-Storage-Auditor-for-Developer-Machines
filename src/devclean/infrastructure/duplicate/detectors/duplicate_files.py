from typing import Iterable
from pathlib import Path
import hashlib
import os
import time

from devclean.domain.services.detector import Detector
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.entities.audit_item import AuditItem

from devclean.domain.enums.category import Category
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.cleanup import RollbackStrategy, CleanupOperation
from devclean.infrastructure.filesystem.size import calculate_directory_size


def _hash_file(path: Path, chunk_size: int = 65536) -> str | None:
    """Compute SHA-256 hash of a file. Returns None if unreadable."""
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(chunk_size), b""):
                h.update(chunk)
        return h.hexdigest()
    except (PermissionError, FileNotFoundError, OSError):
        return None


class DuplicateFileDetector(Detector):
    """Detects duplicate files (identical content) across the scanned roots."""

    # Skip very large files for hashing to keep scan fast
    MAX_FILE_SIZE_FOR_HASH = 500 * 1024 * 1024  # 500 MB

    # Common directories to skip during duplicate scan
    SKIP_DIRS = {
        ".git", ".svn", ".hg",
        "node_modules", ".venv", "venv", "__pycache__",
        ".next", "dist", "build", "target",
        ".pytest_cache", ".mypy_cache", ".hypothesis",
    }

    @property
    def name(self) -> str:
        return "duplicate_files"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        # Hash files by size first (quick filter), then by content
        size_to_paths: dict[int, list[Path]] = {}

        for root in context.root_paths:
            if context.cancelled():
                break
            if not root.exists() or not root.is_dir():
                continue

            yield from self._scan_directory(root, context, size_to_paths)

        # Now check files with the same size for content hash matches
        hash_to_paths: dict[str, list[Path]] = {}

        for size, paths in size_to_paths.items():
            if len(paths) < 2:
                continue
            if context.cancelled():
                break

            for path in paths:
                if context.cancelled():
                    break
                try:
                    if path.stat().st_size > self.MAX_FILE_SIZE_FOR_HASH:
                        continue
                    file_hash = _hash_file(path)
                    if file_hash is None:
                        continue
                    hash_to_paths.setdefault(file_hash, []).append(path)
                except (PermissionError, FileNotFoundError, OSError):
                    continue

        # Yield duplicates (all but the first occurrence in each group)
        for file_hash, paths in hash_to_paths.items():
            if context.cancelled():
                break
            if len(paths) < 2:
                continue

            # Sort paths so the "primary" is the shortest/first one
            paths.sort(key=lambda p: (len(str(p)), str(p)))
            primary = paths[0]
            duplicates = paths[1:]

            total_duplicate_size = sum(
                p.stat().st_size for p in duplicates if p.exists()
            )

            if total_duplicate_size == 0:
                continue

            # Yield one item per duplicate file, pointing to its path
            for dup_path in duplicates:
                if not dup_path.exists():
                    continue

                yield AuditItem(
                    path=dup_path,
                    size_bytes=dup_path.stat().st_size,
                    category=Category.DUPLICATE_FILE,
                    risk_level=RiskLevel.SAFE,
                    description=f"Duplicate of {primary} ({dup_path.stat().st_size} bytes)",
                    confidence=ConfidenceLevel.VERIFIED,
                    is_reclaimable=True,
                    metadata={
                        "is_duplicate": True,
                        "original_path": str(primary),
                        "content_hash": file_hash,
                    },
                )

    def _scan_directory(
        self,
        path: Path,
        context: ScanContext,
        size_to_paths: dict[int, list[Path]],
    ) -> None:
        """Walk a directory tree collecting file sizes for duplicate detection."""
        stack = [path]

        while stack:
            if context.cancelled():
                break

            current = stack.pop()
            try:
                for item in current.iterdir():
                    if context.cancelled():
                        break

                    if item.is_symlink():
                        continue

                    if item.is_dir():
                        if not context.settings.is_excluded_dir(item):
                            stack.append(item)
                    elif item.is_file():
                        try:
                            size = item.stat(follow_symlinks=False).st_size
                            if size > 0:
                                size_to_paths.setdefault(size, []).append(item)
                        except (PermissionError, FileNotFoundError, OSError):
                            continue
            except (PermissionError, FileNotFoundError, OSError):
                continue
