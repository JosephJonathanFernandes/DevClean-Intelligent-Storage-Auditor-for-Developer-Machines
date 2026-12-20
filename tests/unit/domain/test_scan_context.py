from pathlib import Path

from devclean.domain.entities.scan_context import ScanContext, ScanSettings
from devclean.domain.enums.platform import Platform
from devclean.domain.services.cancellation_token import CancellationToken
from tests.unit.infrastructure.test_python_detectors import MockPlatformServices


def _context(tmp_path: Path, **kwargs) -> ScanContext:
    return ScanContext(
        root_paths=(tmp_path,),
        settings=ScanSettings(),
        platform=Platform.WINDOWS,
        services=MockPlatformServices(tmp_path),
        **kwargs,
    )


def test_is_excluded_matches_name_and_full_path():
    settings = ScanSettings(exclude_patterns=("*.log", "build/*"))
    assert settings.is_excluded(Path("logs") / "debug.log")
    assert settings.is_excluded(Path("build") / "output.bin")
    assert not settings.is_excluded(Path("src") / "main.py")
    assert settings.is_excluded_dir(Path("logs") / "debug.log")


def test_is_excluded_without_patterns():
    assert not ScanSettings().is_excluded(Path("anything.log"))


def test_should_auto_exclude_platform_dirs(tmp_path: Path):
    context = _context(tmp_path)
    assert context.should_auto_exclude(Path("C:/Windows/System32"))
    assert not context.should_auto_exclude(Path("C:/projects/app"))


def test_should_auto_exclude_disabled(tmp_path: Path):
    context = ScanContext(
        root_paths=(tmp_path,),
        settings=ScanSettings(auto_exclude_system_dirs=False),
        platform=Platform.WINDOWS,
        services=MockPlatformServices(tmp_path),
    )
    assert not context.should_auto_exclude(Path("C:/Windows/System32"))


def test_should_auto_exclude_allows_app_data_under_root(tmp_path: Path, monkeypatch):
    from devclean.domain.entities import scan_context as scan_context_module

    monkeypatch.setitem(scan_context_module.DEFAULT_SYSTEM_EXCLUDES, Platform.WINDOWS, ("AppData",))
    app_data = tmp_path / "AppData" / "Local"
    context = _context(tmp_path)
    assert not context.should_auto_exclude(app_data)


def test_should_auto_exclude_app_data_outside_root(tmp_path: Path, monkeypatch):
    from devclean.domain.entities import scan_context as scan_context_module

    monkeypatch.setitem(scan_context_module.DEFAULT_SYSTEM_EXCLUDES, Platform.WINDOWS, ("AppData",))
    context = _context(tmp_path)
    assert context.should_auto_exclude(Path("C:/Users/Someone/AppData/Local"))


def test_cancellation_token_wiring(tmp_path: Path):
    token = CancellationToken()
    context = _context(tmp_path, cancellation_token=token)
    assert not context.is_cancelled()
    token.cancel()
    assert context.is_cancelled()


def test_explicit_cancelled_callable_takes_precedence(tmp_path: Path):
    token = CancellationToken()
    token.cancel()
    context = _context(tmp_path, cancellation_token=token, cancelled=lambda: False)
    assert not context.is_cancelled()


def test_default_cancellation_is_disabled(tmp_path: Path):
    context = _context(tmp_path)
    assert not context.is_cancelled()
