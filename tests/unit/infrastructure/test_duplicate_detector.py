from pathlib import Path

from devclean.domain.entities.scan_context import ScanContext, ScanSettings
from devclean.domain.enums.platform import Platform
from devclean.infrastructure.duplicate.detectors.duplicate_files import DuplicateFileDetector
from tests.unit.infrastructure.test_python_detectors import MockPlatformServices


def _context(tmp_path: Path, cancelled=lambda: False) -> ScanContext:
    return ScanContext(
        root_paths=(tmp_path,),
        settings=ScanSettings(),
        platform=Platform.WINDOWS,
        services=MockPlatformServices(tmp_path),
        cancelled=cancelled,
    )


def test_detects_duplicate_files(tmp_path: Path):
    (tmp_path / "a.txt").write_text("same content")
    (tmp_path / "b.txt").write_text("same content")
    (tmp_path / "unique.txt").write_text("different")

    items = list(DuplicateFileDetector().detect(_context(tmp_path)))

    assert len(items) == 1
    assert items[0].metadata["original_path"] == str(tmp_path / "a.txt")
    assert items[0].path == tmp_path / "b.txt"


def test_ignores_excluded_and_empty_directories(tmp_path: Path):
    excluded = tmp_path / ".git"
    excluded.mkdir()
    (excluded / "x.txt").write_text("same content")
    (tmp_path / "y.txt").write_text("same content")
    (tmp_path / "empty.txt").write_text("")

    items = list(DuplicateFileDetector().detect(_context(tmp_path)))

    assert items == []


def test_skips_files_above_max_size(tmp_path: Path, monkeypatch):
    (tmp_path / "a.bin").write_bytes(b"x" * 10)
    (tmp_path / "b.bin").write_bytes(b"x" * 10)
    monkeypatch.setattr(DuplicateFileDetector, "MAX_FILE_SIZE_FOR_HASH", 1)

    assert list(DuplicateFileDetector().detect(_context(tmp_path))) == []


def test_unreadable_files_are_skipped(tmp_path: Path, monkeypatch):
    (tmp_path / "a.bin").write_bytes(b"x" * 10)
    (tmp_path / "b.bin").write_bytes(b"x" * 10)

    monkeypatch.setattr(
        "devclean.infrastructure.duplicate.detectors.duplicate_files._hash_file",
        lambda path, chunk_size=65536: None,
    )

    assert list(DuplicateFileDetector().detect(_context(tmp_path))) == []


def test_cancellation_stops_scan(tmp_path: Path):
    (tmp_path / "a.txt").write_text("same content")
    (tmp_path / "b.txt").write_text("same content")

    assert list(DuplicateFileDetector().detect(_context(tmp_path, cancelled=lambda: True))) == []


def test_missing_root_is_ignored(tmp_path: Path):
    context = ScanContext(
        root_paths=(tmp_path / "missing",),
        settings=ScanSettings(),
        platform=Platform.WINDOWS,
        services=MockPlatformServices(tmp_path),
        cancelled=lambda: False,
    )
    assert list(DuplicateFileDetector().detect(context)) == []
