from collections.abc import Callable
from pathlib import Path


class DirectorySizeCache:
    """Cache for directory sizes keyed by path modification time.

    Each entry stores a directory's size together with the
    :meth:`Path.stat` ``st_mtime`` observed when it was computed. A cached
    size is only returned when the path's current mtime matches the stored
    mtime, so entries are automatically invalidated when the directory
    changes.
    """

    def __init__(self) -> None:
        self._entries: dict[Path, tuple[float, int]] = {}

    def _mtime(self, path: Path) -> float | None:
        try:
            return path.stat().st_mtime
        except OSError:
            # Path does not exist or is inaccessible; nothing to cache.
            return None

    def get(self, path: Path) -> int | None:
        """Return the cached size for ``path`` if still valid, else ``None``."""
        mtime = self._mtime(path)
        if mtime is None:
            return None

        entry = self._entries.get(path)
        if entry is None:
            return None

        stored_mtime, size = entry
        if stored_mtime != mtime:
            # Directory has changed since the size was cached.
            return None
        return size

    def set(self, path: Path, size: int) -> None:
        """Cache ``size`` for ``path`` using its current mtime as the key."""
        mtime = self._mtime(path)
        if mtime is None:
            return
        self._entries[path] = (mtime, size)

    def invalidate(self, path: Path) -> None:
        """Remove any cached entry for ``path``."""
        self._entries.pop(path, None)


def calculate_directory_size(
    path: Path,
    is_cancelled: Callable[[], bool],
    cache: DirectorySizeCache | None = None,
) -> int:
    """
    Safely calculates the total size of a directory in bytes.
    - Prevents symlink loops by not following symlinks by default.
    - Gracefully handles permission errors (skips inaccessible files).
    - Checks for cancellation during long traversals.
    - Optionally consults and populates a :class:`DirectorySizeCache`.
    """
    if cache is not None:
        cached = cache.get(path)
        if cached is not None:
            return cached

    total_size, cancelled = _traverse_directory_size(path, is_cancelled)

    # Only cache fully-computed results; a cancellation leaves a partial size.
    if not cancelled and cache is not None:
        cache.set(path, total_size)

    return total_size


def _traverse_directory_size(
    path: Path, is_cancelled: Callable[[], bool]
) -> tuple[int, bool]:
    """Iteratively traverse ``path`` summing file sizes.

    Returns ``(total_size, cancelled)`` where ``cancelled`` is True if
    traversal was interrupted by ``is_cancelled``.
    """
    total_size = 0
    cancelled = False

    if not path.exists():
        return total_size, cancelled

    # Avoid recursive os.walk if we want better symlink control and memory footprint
    # We use a stack for an iterative DFS traversal
    stack = [path]

    while stack:
        if is_cancelled():
            cancelled = True
            break

        current_dir = stack.pop()
        size_added, dir_cancelled = _scan_directory_contents(
            current_dir, is_cancelled, stack
        )
        total_size += size_added
        if dir_cancelled:
            cancelled = True
            break

    return total_size, cancelled


def _scan_directory_contents(
    current_dir: Path, is_cancelled: Callable[[], bool], stack: list[Path]
) -> tuple[int, bool]:
    """Return ``(size_added, cancelled)`` for one directory's immediate contents.

    Sub-directories are pushed onto ``stack`` for later traversal. Symlinks are
    skipped and permission errors are ignored.
    """
    size_added = 0
    cancelled = False

    try:
        items = list(current_dir.iterdir())
    except (PermissionError, FileNotFoundError):
        # Can't read this directory's contents
        return 0, False

    for item in items:
        if is_cancelled():
            cancelled = True
            break

        try:
            # Do not follow symlinks
            if item.is_symlink():
                continue

            if item.is_dir():
                stack.append(item)
                continue

            if item.is_file():
                size_added += item.stat(follow_symlinks=False).st_size
        except (PermissionError, FileNotFoundError):
            # File might have been deleted mid-scan, or we don't have access
            continue

    return size_added, cancelled
