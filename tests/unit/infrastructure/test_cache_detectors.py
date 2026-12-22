from pathlib import Path

import pytest

from devclean.domain.entities.scan_context import ScanContext, ScanSettings
from devclean.domain.enums.platform import Platform
from devclean.infrastructure.linux.detectors.thumbnail_cache import ThumbnailCacheDetector
from devclean.infrastructure.macos.detectors.homebrew_cache import HomebrewCacheDetector
from devclean.infrastructure.macos.detectors.ios_device_support import IOSDeviceSupportDetector
from devclean.infrastructure.macos.detectors.xcode_derived_data import XcodeDerivedDataDetector
from devclean.infrastructure.node.detectors.node_modules import NodeModulesDetector
from devclean.infrastructure.node.detectors.npm_cache import NPMCacheDetector
from devclean.infrastructure.node.detectors.pnpm_store import PNPMStoreDetector
from devclean.infrastructure.node.detectors.yarn_cache import YarnCacheDetector
from devclean.infrastructure.toolchain.detectors.dotnet_nuget_cache import DotNetNuGetCacheDetector
from devclean.infrastructure.toolchain.detectors.go_module_cache import GoModuleCacheDetector
from devclean.infrastructure.toolchain.detectors.jetbrains_cache import JetBrainsCacheDetector
from devclean.infrastructure.toolchain.detectors.rust_cargo_cache import RustCargoCacheDetector
from devclean.infrastructure.vscode.detectors.cache import CacheDetector
from devclean.infrastructure.vscode.detectors.extensions import ExtensionsDetector
from tests.unit.infrastructure.test_python_detectors import MockPlatformServices


@pytest.fixture
def context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ScanContext:
    # Detectors resolve user-home paths via Path.home().
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return ScanContext(
        root_paths=(tmp_path,),
        settings=ScanSettings(),
        platform=Platform.WINDOWS,
        services=MockPlatformServices(tmp_path),
        cancelled=lambda: False,
    )


def _populate(path: Path, size: int = 128) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "data.bin").write_bytes(b"x" * size)
    return path


def test_npm_cache_detected(context: ScanContext):
    path = _populate(context.services.paths.local_app_data / "npm" / "_cache")
    items = list(NPMCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_npm_cache_from_env(context: ScanContext, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = _populate(tmp_path / "custom-npm")
    monkeypatch.setattr(
        context.services.env,
        "get",
        lambda key, default=None: str(path) if key == "npm_config_cache" else default,
    )
    items = list(NPMCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_pnpm_store_detected(context: ScanContext, tmp_path: Path):
    path = _populate(tmp_path / "AppData" / "Local" / "pnpm" / "store")
    items = list(PNPMStoreDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_yarn_cache_detected(context: ScanContext, tmp_path: Path):
    path = _populate(tmp_path / ".cache" / "yarn")
    items = list(YarnCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_go_module_cache_detected(context: ScanContext, tmp_path: Path):
    path = _populate(tmp_path / "go" / "pkg" / "mod")
    items = list(GoModuleCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_go_module_cache_permission_error(context: ScanContext, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _populate(tmp_path / "go" / "pkg" / "mod")

    def boom(*args, **kwargs):
        raise PermissionError

    monkeypatch.setattr("devclean.infrastructure.toolchain.detectors.go_module_cache.calculate_directory_size", boom)
    assert list(GoModuleCacheDetector().detect(context)) == []


def test_dotnet_nuget_cache_detected(context: ScanContext, tmp_path: Path):
    path = _populate(tmp_path / ".nuget" / "packages")
    items = list(DotNetNuGetCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_jetbrains_cache_detected(context: ScanContext):
    path = _populate(context.services.paths.local_app_data / "JetBrains")
    items = list(JetBrainsCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_rust_cargo_cache_detected(context: ScanContext, tmp_path: Path):
    path = _populate(tmp_path / ".cargo" / "registry")
    items = list(RustCargoCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_vscode_cache_detected(context: ScanContext):
    path = _populate(context.services.paths.user_profile / ".vscode" / "CachedData")
    items = list(CacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_vscode_extensions_detected(context: ScanContext):
    path = _populate(context.services.paths.user_profile / ".vscode" / "extensions")
    items = list(ExtensionsDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_thumbnail_cache_detected(context: ScanContext):
    path = _populate(context.services.paths.user_profile / ".cache" / "thumbnails")
    items = list(ThumbnailCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_ios_device_support_detected(context: ScanContext):
    path = _populate(context.services.paths.user_profile / "Library" / "Developer" / "CoreSimulator" / "Devices")
    items = list(IOSDeviceSupportDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_xcode_derived_data_detected(context: ScanContext):
    path = _populate(context.services.paths.user_profile / "Library" / "Developer" / "Xcode" / "DerivedData")
    items = list(XcodeDerivedDataDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_homebrew_cache_detected(context: ScanContext):
    path = _populate(context.services.paths.user_profile / "Library" / "Caches" / "Homebrew")
    items = list(HomebrewCacheDetector().detect(context))
    assert [i.path for i in items] == [path]


def test_node_modules_detected(context: ScanContext, tmp_path: Path):
    project = tmp_path / "project"
    modules = project / "node_modules" / "pkg"
    modules.mkdir(parents=True)
    (modules / "index.js").write_text("console.log(1)")
    (project / "package.json").write_text("{}")

    items = list(NodeModulesDetector().detect(context))

    assert len(items) == 1
    assert items[0].path == project / "node_modules"
    assert items[0].metadata["has_package_json"] is True


def test_node_modules_respects_exclusions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    project = tmp_path / "project"
    (project / "node_modules" / "pkg").mkdir(parents=True)
    (project / "package.json").write_text("{}")

    context = ScanContext(
        root_paths=(tmp_path,),
        settings=ScanSettings(exclude_patterns=("node_modules",)),
        platform=Platform.WINDOWS,
        services=MockPlatformServices(tmp_path),
        cancelled=lambda: False,
    )

    assert list(NodeModulesDetector().detect(context)) == []
