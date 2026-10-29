"""
DevClean: Intelligent Storage Auditor for developer machines.

Public library API. Example usage:

    from devclean import scan, cleanup, ScanSettings

    result = scan(
        "/Users/me/projects",
        exclude_patterns=("node_modules", ".git"),
        auto_exclude_system_dirs=True,
    )
    print(result.report.summary.total_size_bytes)

    plan = cleanup("/Users/me/projects", policy="balanced")
    print(f"{len(plan.actions)} cleanup actions planned")
"""

from pathlib import Path

from devclean.application import (
    AnalyzerPipeline,
    CleanupPlanner,
    RecommendationEngine,
    ScanUseCase,
)
from devclean.domain import ScanContext, ScanSettings
from devclean.domain.entities.cleanup_plan import CleanupPlan
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.services.cancellation_token import CancellationToken
from devclean.infrastructure import CleanupExecutor
from devclean.infrastructure.system.platform import detect_platform
from devclean.infrastructure.system.services import DefaultPlatformServices

__version__ = "1.1.0"

__all__ = [
    "ScanSettings",
    "ScanContext",
    "ScanResult",
    "AnalyzerPipeline",
    "ScanUseCase",
    "RecommendationEngine",
    "CleanupPlanner",
    "CleanupExecutor",
    "scan",
    "cleanup",
    "__version__",
]


def _build_use_case() -> ScanUseCase:
    """Build the scan use case with every built-in analyzer registered.

    Analyzer implementations are imported lazily so that ``import devclean``
    stays light and platform-specific analyzer dependencies are only required
    when a scan is actually executed.
    """
    from devclean.application.analyzers.registry import AnalyzerRegistry
    from devclean.application.events.event_bus import EventBus
    from devclean.infrastructure.chrome.analyzer import ChromeAnalyzer
    from devclean.infrastructure.docker.analyzer import DockerAnalyzer
    from devclean.infrastructure.duplicate.analyzer import DuplicateAnalyzer
    from devclean.infrastructure.linux.analyzer import LinuxAnalyzer
    from devclean.infrastructure.macos.analyzer import MacOSAnalyzer
    from devclean.infrastructure.node.analyzer import NodeAnalyzer
    from devclean.infrastructure.python.analyzer import PythonAnalyzer
    from devclean.infrastructure.toolchain.analyzer import ToolchainAnalyzer
    from devclean.infrastructure.vscode.analyzer import VSCodeAnalyzer
    from devclean.infrastructure.wsl.analyzer import WSLAnalyzer

    event_bus = EventBus()
    registry = AnalyzerRegistry()
    # Ensure built-ins are registered even if entry points fail
    registry.register(PythonAnalyzer())
    registry.register(ChromeAnalyzer())
    registry.register(DockerAnalyzer())
    registry.register(WSLAnalyzer())
    registry.register(NodeAnalyzer())
    registry.register(DuplicateAnalyzer())
    registry.register(ToolchainAnalyzer())
    registry.register(MacOSAnalyzer())
    registry.register(LinuxAnalyzer())
    registry.register(VSCodeAnalyzer())

    # Load plugins via entry points
    registry.load_plugins()
    registry.freeze()

    pipeline = AnalyzerPipeline(registry, event_bus)
    return ScanUseCase(pipeline)


def scan(
    path: str | Path,
    *,
    exclude_patterns: tuple[str, ...] = (),
    exclude_globs: tuple[str, ...] = (),
    auto_exclude_system_dirs: bool = True,
    cancel_token: CancellationToken | None = None,
) -> ScanResult:
    """
    Scan ``path`` for reclaimable space and return the results.

    Parameters
    ----------
    path:
        Root directory to scan (str or :class:`pathlib.Path`).
    exclude_patterns:
        Directory/file name patterns matched against each entry (fnmatch
        style). Patterns containing path separators are also matched against
        the full path.
    exclude_globs:
        Additional glob patterns excluded from the scan.
    auto_exclude_system_dirs:
        When ``True`` (default), platform system directories such as
        ``/usr``, ``C:\\Windows`` or ``/proc`` are skipped automatically.
    cancel_token:
        Optional :class:`~devclean.domain.services.cancellation_token.CancellationToken`
        used to request cooperative cancellation of the scan.

    Returns
    -------
    ScanResult
        The aggregated scan result containing the audit report, statistics
        and per-analyzer results.
    """
    root = Path(path)
    settings = ScanSettings(
        exclude_patterns=tuple(exclude_patterns),
        exclude_globs=tuple(exclude_globs),
        auto_exclude_system_dirs=auto_exclude_system_dirs,
    )
    context = ScanContext(
        root_paths=(root,),
        settings=settings,
        platform=detect_platform(),
        services=DefaultPlatformServices(),
        cancellation_token=cancel_token,
    )

    use_case = _build_use_case()
    return use_case.execute(context)


def cleanup(
    path: str | Path,
    *,
    exclude_patterns: tuple[str, ...] = (),
    exclude_globs: tuple[str, ...] = (),
    auto_exclude_system_dirs: bool = True,
    cancel_token: CancellationToken | None = None,
    policy: str = "balanced",
) -> CleanupPlan:
    """
    Scan ``path`` and plan which findings are safe to clean up.

    This is a convenience wrapper around :func:`scan` followed by the
    recommendation engine and cleanup planner. It does not execute any
    file operations; it returns a :class:`~devclean.domain.entities.cleanup_plan.CleanupPlan`
    describing the actions to take.

    Parameters
    ----------
    path:
        Root directory to scan (str or :class:`pathlib.Path`).
    exclude_patterns:
        Name patterns excluded from the scan (fnmatch style).
    exclude_globs:
        Additional glob patterns excluded from the scan.
    auto_exclude_system_dirs:
        When ``True`` (default), platform system directories are skipped.
    cancel_token:
        Optional cancellation token for cooperative scan cancellation.
    policy:
        Cleanup risk policy: ``"conservative"``, ``"balanced"`` (default)
        or ``"aggressive"``.

    Returns
    -------
    CleanupPlan
        The planned cleanup actions with estimated reclaimable space.
    """
    from devclean.domain.entities.cleanup_policy import (
        AggressivePolicy,
        BalancedPolicy,
        CleanupPolicy,
        ConservativePolicy,
    )

    policies: dict[str, type[CleanupPolicy]] = {
        "conservative": ConservativePolicy,
        "balanced": BalancedPolicy,
        "aggressive": AggressivePolicy,
    }
    cleanup_policy = policies.get(str(policy).lower(), BalancedPolicy)

    result = scan(
        path,
        exclude_patterns=exclude_patterns,
        exclude_globs=exclude_globs,
        auto_exclude_system_dirs=auto_exclude_system_dirs,
        cancel_token=cancel_token,
    )

    engine = RecommendationEngine()
    decisions = engine.generate_recommendations(result.report)

    planner = CleanupPlanner()
    return planner.create_plan(decisions, cleanup_policy)
