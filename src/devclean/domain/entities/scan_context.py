from collections.abc import Callable
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from devclean.domain.enums.platform import Platform
from devclean.domain.services.cancellation_token import CancellationToken
from devclean.domain.services.platform_services import PlatformServices

# Platform-specific system directory names that should be auto-excluded.
DEFAULT_SYSTEM_EXCLUDES: dict[Platform, tuple[str, ...]] = {
    Platform.WINDOWS: (
        "Windows",
        "Program Files",
        "Program Files (x86)",
    ),
    Platform.MACOS: (
        "System",
        "usr",
        "bin",
        "sbin",
        "etc",
        "var",
    ),
    Platform.LINUX: (
        "proc",
        "sys",
        "dev",
        "run",
        "tmp",
        "var",
        "etc",
        "usr",
        "bin",
        "sbin",
        "boot",
        "lib",
        "lib64",
    ),
}


@dataclass(frozen=True)
class ScanSettings:
    """Configuration for the scan operation."""
    exclude_patterns: tuple[str, ...] = ()
    exclude_globs: tuple[str, ...] = ()
    include_hidden: bool = False
    follow_symlinks: bool = False
    auto_exclude_system_dirs: bool = True

    def is_excluded(self, path: Path) -> bool:
        """Check if a path matches any exclude glob pattern."""
        if not self.exclude_patterns:
            return False
        name = path.name
        for pattern in self.exclude_patterns:
            if fnmatch(name, pattern):
                return True
            # Also match against the full relative path if pattern contains separators
            if "/" in pattern or "\\" in pattern:
                try:
                    rel = str(path)
                    if fnmatch(rel, pattern):
                        return True
                except Exception:
                    pass
        return False

    def is_excluded_dir(self, path: Path) -> bool:
        """Check if a directory should be excluded (pruned from traversal)."""
        return self.is_excluded(path)


@dataclass(frozen=True)
class ScanContext:
    """Explicit context provided to analyzers to avoid global state dependencies."""
    root_paths: tuple[Path, ...]
    settings: ScanSettings
    platform: Platform
    services: PlatformServices

    # Cancellation: analyzers should check this periodically and return if True.
    # ``cancelled`` is a callable check (backward compatible). ``cancellation_token``
    # is the newer, thread-safe CancellationToken. If both are given, ``cancelled``
    # takes precedence; if neither is given, cancellation is disabled.
    cancelled: Callable[[], bool] | None = None
    cancellation_token: CancellationToken | None = None

    def __post_init__(self) -> None:
        # Ensure ``cancelled`` is always a callable for backward compatibility.
        # Analyzers access ``context.cancelled`` directly as a callable.
        if self.cancelled is None:
            if self.cancellation_token is not None:
                object.__setattr__(
                    self, "cancelled", self.cancellation_token.is_cancelled
                )
            else:
                object.__setattr__(self, "cancelled", lambda: False)

    def is_cancelled(self) -> bool:
        """Return ``True`` if cancellation has been requested via either mechanism."""
        return self.cancelled()

    def should_auto_exclude(self, path: Path) -> bool:
        """Return ``True`` if ``path`` is under a platform system directory.

        Auto-exclusion protects operating-system directories from being scanned.
        It is enabled by default via ``settings.auto_exclude_system_dirs`` and
        can be disabled with ``auto_exclude_system_dirs=False``.

        On Windows, ``AppData`` and ``LocalAppData`` are not auto-excluded when
        the path lies under one of the root paths being scanned, since those
        directories live inside the user profile a user may intentionally scan.
        """
        if not self.settings.auto_exclude_system_dirs:
            return False

        excludes = DEFAULT_SYSTEM_EXCLUDES.get(self.platform, ())
        if not excludes:
            return False

        under_root = any(self._is_under(path, root) for root in self.root_paths)

        for part in path.parts:
            if part not in excludes:
                continue
            if (
                self.platform == Platform.WINDOWS
                and part in ("AppData", "LocalAppData")
                and under_root
            ):
                continue
            return True
        return False

    @staticmethod
    def _is_under(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False
