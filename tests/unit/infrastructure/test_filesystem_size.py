from pathlib import Path

from devclean.infrastructure.filesystem.size import (
    DirectorySizeCache,
    calculate_directory_size,
)


def _make_tree(root: Path) -> Path:
    (root / "sub").mkdir(parents=True)
    (root / "a.bin").write_bytes(b"a" * 100)
    (root / "sub" / "b.bin").write_bytes(b"b" * 50)
    return root


def test_calculate_directory_size_sums_files(tmp_path: Path):
    root = _make_tree(tmp_path / "tree")
    assert calculate_directory_size(root, lambda: False) == 150


def test_calculate_directory_size_missing_path(tmp_path: Path):
    assert calculate_directory_size(tmp_path / "missing", lambda: False) == 0


def test_calculate_directory_size_cancellation(tmp_path: Path):
    root = _make_tree(tmp_path / "tree")
    assert calculate_directory_size(root, lambda: True) == 0


def test_size_cache_hit_and_invalidate(tmp_path: Path):
    root = _make_tree(tmp_path / "tree")
    cache = DirectorySizeCache()

    assert cache.get(root) is None
    first = calculate_directory_size(root, lambda: False, cache=cache)
    assert first == 150
    assert cache.get(root) == 150

    cache.invalidate(root)
    assert cache.get(root) is None


def test_size_cache_invalidated_when_directory_changes(tmp_path: Path):
    root = _make_tree(tmp_path / "tree")
    cache = DirectorySizeCache()
    assert calculate_directory_size(root, lambda: False, cache=cache) == 150

    (root / "c.bin").write_bytes(b"c" * 25)

    # mtime changed, so the cached entry is stale and the size is recomputed
    assert cache.get(root) is None
    assert calculate_directory_size(root, lambda: False, cache=cache) == 175


def test_size_cache_ignores_missing_path(tmp_path: Path):
    cache = DirectorySizeCache()
    missing = tmp_path / "missing"
    cache.set(missing, 123)
    assert cache.get(missing) is None


def test_cancelled_result_is_not_cached(tmp_path: Path):
    root = _make_tree(tmp_path / "tree")
    cache = DirectorySizeCache()
    calls = {"n": 0}

    def cancelled() -> bool:
        calls["n"] += 1
        return calls["n"] > 1

    calculate_directory_size(root, cancelled, cache=cache)
    assert cache.get(root) is None
