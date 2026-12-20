import json
import platform
import signal
import uuid
from pathlib import Path
from typing import Any

import typer

from devclean import __version__
from devclean.application.analyzers.pipeline import AnalyzerPipeline
from devclean.application.analyzers.registry import AnalyzerRegistry
from devclean.application.cleanup.planner import CleanupPlanner
from devclean.application.cleanup.recommendation_engine import RecommendationEngine
from devclean.application.events.event_bus import EventBus
from devclean.application.use_cases.scan import ScanUseCase
from devclean.domain.entities.cleanup_plan import CleanupPlan
from devclean.domain.entities.cleanup_policy import AggressivePolicy, BalancedPolicy, CleanupPolicy, ConservativePolicy
from devclean.domain.entities.scan_context import ScanContext, ScanSettings
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.enums.cleanup import CleanupMode
from devclean.domain.services.cancellation_token import CancellationToken
from devclean.infrastructure.chrome.analyzer import ChromeAnalyzer
from devclean.infrastructure.cleanup.executor import CleanupExecutor
from devclean.infrastructure.config.settings import Settings
from devclean.infrastructure.docker.analyzer import DockerAnalyzer
from devclean.infrastructure.duplicate.analyzer import DuplicateAnalyzer
from devclean.infrastructure.linux.analyzer import LinuxAnalyzer
from devclean.infrastructure.macos.analyzer import MacOSAnalyzer
from devclean.infrastructure.node.analyzer import NodeAnalyzer

# Analyzers (fallback for direct registration if needed, but registry handles loading via entry points now)
from devclean.infrastructure.python.analyzer import PythonAnalyzer
from devclean.infrastructure.system.platform import detect_platform
from devclean.infrastructure.system.platform import is_admin as check_is_admin
from devclean.infrastructure.system.services import DefaultPlatformServices
from devclean.infrastructure.toolchain.analyzer import ToolchainAnalyzer
from devclean.infrastructure.vscode.analyzer import VSCodeAnalyzer
from devclean.infrastructure.wsl.analyzer import WSLAnalyzer
from devclean.presentation.cli.exit_codes import ExitCode
from devclean.presentation.cli.html_report import HTMLReportGenerator

# CLI specifics
from devclean.presentation.cli.presenter import ConsolePresenter
from devclean.presentation.cli.progress import ProgressSubscriber
from devclean.presentation.formatters.json_encoder import DevCleanJSONEncoder

app = typer.Typer(help="DevClean: Intelligent Storage Auditor")
presenter = ConsolePresenter()

# Load layered settings
try:
    settings = Settings.load()
except Exception:
    settings = Settings()


def _build_pipeline(event_bus: EventBus) -> AnalyzerRegistry:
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
    return registry


def _handle_json_output(data: dict[str, Any], json_fmt: bool, ndjson_fmt: bool) -> bool:
    if isinstance(data, dict):
        data["schema_version"] = "1.0"
        data["engine_version"] = __version__

    if json_fmt:
        print(json.dumps(data, cls=DevCleanJSONEncoder, indent=2))
        return True
    if ndjson_fmt:
        metadata = {"schema_version": "1.0", "engine_version": __version__}
        print(json.dumps(metadata))

        if "summary" in data:
            print(json.dumps({"summary": data["summary"]}, cls=DevCleanJSONEncoder))
        if "items" in data:
            for item in data["items"]:
                print(json.dumps({"item": item}, cls=DevCleanJSONEncoder))
        if "recommendations" in data:
            for rec in data["recommendations"]:
                print(json.dumps({"recommendation": rec}, cls=DevCleanJSONEncoder))
        return True
    return False


def _install_signal_handlers(cancel_token: CancellationToken) -> None:
    def _handle_signal(signum: int, frame: object) -> None:
        cancel_token.cancel()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)


def _build_scan_context(path: Path, cancel_token: CancellationToken) -> ScanContext:
    scan_settings = ScanSettings(
        exclude_patterns=tuple(settings.scan.exclude),
        exclude_globs=tuple(settings.scan.exclude_globs),
        auto_exclude_system_dirs=settings.scan.auto_exclude_system_dirs,
    )
    return ScanContext(
        root_paths=(path,),
        settings=scan_settings,
        platform=detect_platform(),
        services=DefaultPlatformServices(),
        cancellation_token=cancel_token,
    )


def _run_scan(
    path: Path,
    event_bus: EventBus,
    progress: ProgressSubscriber,
    cancel_token: CancellationToken,
    show_progress: bool,
) -> ScanResult:
    registry = _build_pipeline(event_bus)
    pipeline = AnalyzerPipeline(registry, event_bus)
    use_case = ScanUseCase(pipeline)
    context = _build_scan_context(path, cancel_token)
    if show_progress:
        with progress.run():
            return use_case.execute(context)
    return use_case.execute(context)


def _resolve_policy(policy_name: str) -> CleanupPolicy:
    match policy_name.lower():
        case "conservative":
            return ConservativePolicy
        case "aggressive":
            return AggressivePolicy
        case _:
            return BalancedPolicy


def _emit_cleanup_result(
    result: ScanResult,
    plan: CleanupPlan,
    preview: bool,
    json_fmt: bool,
    ndjson_fmt: bool,
) -> None:
    actions_data = [a.decision for a in plan.actions]
    _handle_json_output(
        {"summary": result.report.summary, "items": result.report.items, "recommendations": actions_data},
        json_fmt,
        ndjson_fmt,
    )
    if preview and plan.actions:
        raise typer.Exit(code=ExitCode.CLEANUP_ACTIONS_AVAILABLE)
    raise typer.Exit(code=ExitCode.SUCCESS)


def _execute_selected_actions(
    path: Path,
    plan: CleanupPlan,
    policy_name: str,
    assume_yes: bool = False,
) -> None:
    if assume_yes:
        selected_actions = list(plan.actions)
    else:
        selected_actions = presenter.prompt_interactive_selection(plan.actions)
        if not selected_actions:
            return
        if not presenter.prompt_confirmation(plan, selected_actions):
            return

    if not selected_actions:
        return

    executor = CleanupExecutor(allowed_roots=(path,))
    filtered_plan = CleanupPlan(
        id=uuid.uuid4(),
        actions=tuple(selected_actions),
        estimated_reclaimable_bytes=sum(a.decision.item.size_bytes for a in selected_actions),
        risk_summary=plan.risk_summary,
    )
    exec_report = executor.execute(filtered_plan, mode=CleanupMode.EXECUTE, policy_name=policy_name)
    presenter.show_execution_results(
        success_count=exec_report.succeeded,
        failure_count=exec_report.failed,
        bytes_freed=exec_report.total_freed_bytes,
    )


@app.command()
def scan(
    path: Path = typer.Argument(Path.home(), help="The root path to scan"),
    json_fmt: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
    ndjson_fmt: bool = typer.Option(False, "--ndjson", help="Output streaming NDJSON"),
) -> None:
    """Scan the system for reclaimable space."""
    try:
        event_bus = EventBus()
        progress = ProgressSubscriber()
        cancel_token = CancellationToken()
        _install_signal_handlers(cancel_token)

        show_progress = not (json_fmt or ndjson_fmt)
        if show_progress:
            event_bus.subscribe_all(progress.handle)

        result = _run_scan(path, event_bus, progress, cancel_token, show_progress)

        if json_fmt or ndjson_fmt:
            _handle_json_output({"summary": result.report.summary, "items": result.report.items}, json_fmt, ndjson_fmt)
        else:
            presenter.show_scan_summary(result.report)

        raise typer.Exit(code=ExitCode.SUCCESS)

    except typer.Exit:
        raise
    except Exception as e:
        if not (json_fmt or ndjson_fmt):
            presenter.console.print(f"[bold red]Scan failed: {e}[/bold red]")
        raise typer.Exit(code=ExitCode.EXECUTION_FAILURE) from e


@app.command()
def cleanup(
    path: Path = typer.Argument(Path.home(), help="The root path to scan"),
    preview: bool = typer.Option(False, "--preview", help="Show cleanup preview without executing"),
    policy_name: str = typer.Option("", "--policy", help="Policy to use: conservative, balanced, aggressive"),
    json_fmt: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
    ndjson_fmt: bool = typer.Option(False, "--ndjson", help="Output streaming NDJSON"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Execute all planned actions without prompts"),
) -> None:
    """Run a scan and interactively clean up space."""
    try:
        selected_policy_name = policy_name or settings.cleanup.policy
        policy = _resolve_policy(selected_policy_name)
        event_bus = EventBus()
        progress = ProgressSubscriber()
        cancel_token = CancellationToken()
        _install_signal_handlers(cancel_token)

        show_progress = not (json_fmt or ndjson_fmt)
        if show_progress:
            event_bus.subscribe_all(progress.handle)

        result = _run_scan(path, event_bus, progress, cancel_token, show_progress)

        engine = RecommendationEngine()
        decisions = engine.generate_recommendations(result.report)

        planner = CleanupPlanner()
        plan = planner.create_plan(decisions, policy)

        if json_fmt or ndjson_fmt:
            _emit_cleanup_result(result, plan, preview, json_fmt, ndjson_fmt)

        presenter.show_cleanup_preview(plan)

        if preview:
            if plan.actions:
                raise typer.Exit(code=ExitCode.CLEANUP_ACTIONS_AVAILABLE)
            raise typer.Exit(code=ExitCode.SUCCESS)

        _execute_selected_actions(path, plan, selected_policy_name, assume_yes=yes)
        raise typer.Exit(code=ExitCode.SUCCESS)

    except typer.Exit:
        raise
    except PermissionError:
        if not (json_fmt or ndjson_fmt):
            presenter.console.print("[bold red]Permission denied during cleanup.[/bold red]")
        raise typer.Exit(code=ExitCode.PERMISSION_REQUIRED) from None
    except Exception as e:
        if not (json_fmt or ndjson_fmt):
            presenter.console.print(f"[bold red]Cleanup failed: {e}[/bold red]")
        raise typer.Exit(code=ExitCode.EXECUTION_FAILURE) from e


@app.command()
def report(
    path: Path = typer.Argument(Path.home(), help="The root path to scan"),
    html: str = typer.Option("", "--html", help="Path to save HTML report"),
    json_out: str = typer.Option("", "--json", help="Path to save JSON report"),
) -> None:
    """Generate reports of findings."""
    try:
        # If neither is provided, fallback to default format from config
        if not html and not json_out:
            if settings.reports.default_format == "html":
                html = "report.html"
            elif settings.reports.default_format == "json":
                json_out = "report.json"
            else:
                html = "report.html"

        event_bus = EventBus()
        progress = ProgressSubscriber()
        cancel_token = CancellationToken()
        _install_signal_handlers(cancel_token)
        event_bus.subscribe_all(progress.handle)

        result = _run_scan(path, event_bus, progress, cancel_token, show_progress=True)

        engine = RecommendationEngine()
        decisions = engine.generate_recommendations(result.report)
        planner = CleanupPlanner()
        plan = planner.create_plan(decisions, BalancedPolicy)

        if html:
            generator = HTMLReportGenerator()
            html_content = generator.generate(result, plan)
            out_path = Path(html)
            out_path.write_text(html_content, encoding="utf-8")
            presenter.console.print(f"[bold green]HTML Report generated at {out_path.absolute()}[/bold green]")

        if json_out:
            out_path = Path(json_out)
            from datetime import datetime, timezone

            data = {
                "schema_version": "1.0",
                "engine_version": __version__,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "scan_id": str(result.report.id),
                "summary": result.report.summary,
                "items": result.report.items,
            }
            out_path.write_text(json.dumps(data, cls=DevCleanJSONEncoder, indent=2), encoding="utf-8")
            presenter.console.print(f"[bold green]JSON Report generated at {out_path.absolute()}[/bold green]")

        raise typer.Exit(code=ExitCode.SUCCESS)
    except typer.Exit:
        raise
    except Exception as e:
        presenter.console.print(f"[bold red]Report generation failed: {e}[/bold red]")
        raise typer.Exit(code=ExitCode.EXECUTION_FAILURE) from e


@app.command()
def history(
    json_fmt: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
) -> None:
    """View past cleanup executions from the audit log."""
    try:
        log_dir = Path.home() / ".devclean" / "history"
        if not log_dir.exists():
            if json_fmt:
                print("[]")
            else:
                presenter.console.print("No history found.")
            raise typer.Exit(code=ExitCode.SUCCESS)

        entries = []
        parsed = []
        for log_file in sorted(log_dir.glob("*.json"), reverse=True):
            content = log_file.read_text(encoding="utf-8")
            entries.append(content)
            parsed.append(json.loads(content))

        if json_fmt:
            print(json.dumps(parsed, indent=2))
        else:
            presenter.show_history(entries)

        raise typer.Exit(code=ExitCode.SUCCESS)
    except typer.Exit:
        raise
    except Exception:
        raise typer.Exit(code=ExitCode.EXECUTION_FAILURE) from None


@app.command()
def undo(
    all: bool = typer.Option(False, "--all", help="Undo all recorded cleanups, not just the last"),
) -> None:
    """Undo the last cleanup by restoring files from the trash folder."""
    import shutil

    log_dir = Path.home() / ".devclean" / "history"

    if not log_dir.exists():
        presenter.console.print("[yellow]No cleanup history found. Nothing to undo.[/yellow]")
        raise typer.Exit(code=ExitCode.SUCCESS)

    log_files = sorted(log_dir.glob("*.json"), reverse=True)

    if not log_files:
        presenter.console.print("[yellow]No cleanup history found. Nothing to undo.[/yellow]")
        raise typer.Exit(code=ExitCode.SUCCESS)

    if all:
        logs_to_undo = log_files
    else:
        logs_to_undo = log_files[:1]

    total_restored = 0
    total_failed = 0

    for log_file in logs_to_undo:
        try:
            data = json.loads(log_file.read_text(encoding="utf-8"))
            rollback_info = data.get("rollback", {})
            trash_entries = rollback_info.get("trash_entries", [])

            if not trash_entries:
                presenter.console.print(f"[yellow]No rollback data in {log_file.name}[/yellow]")
                continue

            presenter.console.print(f"\n[bold]Undoing: {log_file.name}[/bold]")
            presenter.console.print(f"  Policy: {data.get('policy', 'unknown')}")
            presenter.console.print(f"  Mode: {data.get('mode', 'unknown')}")

            for entry in trash_entries:
                trash_path = Path(entry["trash_path"])
                original_path = Path(entry["original_path"])

                if not trash_path.exists():
                    presenter.console.print(f"  [red]Skip[/red] {original_path} (trash file missing)")
                    total_failed += 1
                    continue

                original_path.parent.mkdir(parents=True, exist_ok=True)

                try:
                    shutil.move(str(trash_path), str(original_path))
                    presenter.console.print(f"  [green]Restored[/green] {original_path}")
                    total_restored += 1
                except Exception as e:
                    presenter.console.print(f"  [red]Failed[/red] {original_path}: {e}")
                    total_failed += 1

        except (json.JSONDecodeError, KeyError) as e:
            presenter.console.print(f"[red]Error reading {log_file.name}: {e}[/red]")
            total_failed += 1

    presenter.console.print(f"\n[bold]Undo complete:[/bold] {total_restored} restored, {total_failed} failed")
    raise typer.Exit(code=ExitCode.SUCCESS if total_failed == 0 else ExitCode.EXECUTION_FAILURE)


@app.command()
def explain(category: str) -> None:
    """Explain the provenance, risk, and rollback strategy for a cleanup category."""
    from devclean.application.cleanup.recommendation_rules import ALL_RULES, DefaultRule
    from devclean.domain.entities.audit_item import AuditItem
    from devclean.domain.enums.category import Category
    from devclean.domain.enums.confidence_level import ConfidenceLevel
    from devclean.domain.enums.risk_level import RiskLevel

    try:
        cat = Category(category.replace("-", "_").lower())
    except ValueError:
        presenter.show_explanation(category)
        raise typer.Exit(code=ExitCode.SUCCESS) from None

    item = AuditItem(
        path=Path(f"<example>/{cat.value}"),
        size_bytes=1_000_000_000,
        category=cat,
        risk_level=RiskLevel.MODERATE,
        description=f"Example {cat.value.replace('_', ' ')} item",
        confidence=ConfidenceLevel.VERIFIED,
    )
    rule = next((r for r in ALL_RULES if r.applies(item)), DefaultRule())
    recommendation = rule.recommend(item)
    score, _ = rule.score(item)
    reason = rule.reason(item)

    presenter.show_recommendation_explanation(item, recommendation, score, reason)
    raise typer.Exit(code=ExitCode.SUCCESS)


@app.command()
def config_init(
    force: bool = typer.Option(False, "--force", help="Overwrite existing config file"),
) -> None:
    """Generate a default configuration file at ~/.devclean/config.toml."""
    config_path = Path.home() / ".devclean" / "config.toml"

    if config_path.exists() and not force:
        presenter.console.print(f"[yellow]Config already exists at {config_path}. Use --force to overwrite.[/yellow]")
        raise typer.Exit(code=ExitCode.SUCCESS)

    config_path.parent.mkdir(parents=True, exist_ok=True)

    default_config = """# DevClean Configuration
# Edit this file to customize scan and cleanup behavior.

[scan]
# Directory/file names or glob patterns to exclude from scanning
exclude = [".git", "node_modules", "Library", "Caches"]
exclude_globs = ["*.log", "*.tmp"]
# Skip OS system directories automatically (recommended)
auto_exclude_system_dirs = true

[cleanup]
# Default policy: conservative, balanced, or aggressive
policy = "balanced"

[reports]
# Default report format: html or json
default_format = "html"
"""

    config_path.write_text(default_config, encoding="utf-8")
    presenter.console.print(f"[bold green]Config generated at {config_path.absolute()}[/bold green]")
    presenter.console.print("Edit this file to customize scan exclusions, cleanup policy, and report format.")
    raise typer.Exit(code=ExitCode.SUCCESS)


@app.command()
def version(verbose: bool = typer.Option(False, "--verbose", help="Show diagnostic version details")) -> None:
    """Show version information."""
    ver_str = __version__
    if not verbose:
        print(f"DevClean {ver_str}")
    else:
        registry = AnalyzerRegistry()
        registry.load_plugins()
        plugins = [a.metadata.name for a in registry.get_all()]
        failed = registry.get_failed_plugins()

        info = {
            "Version": ver_str,
            "Python": platform.python_version(),
            "Platform": platform.platform(),
            "Config": str(settings.config_path) if settings.config_path else "None",
            "Plugins Loaded": ", ".join(plugins),
            "Plugins Failed": str(failed) if failed else "None",
            "Schema Version": "1.0",
        }
        for k, v in info.items():
            print(f"{k}: {v}")


@app.command()
def diff(
    before: Path = typer.Argument(..., help="Path to 'before' JSON report"),
    after: Path = typer.Argument(..., help="Path to 'after' JSON report"),
) -> None:
    """Diff two JSON reports to show reclaimed space and changed findings."""
    from devclean.application.reporting.differ import ReportDiffer

    try:
        b_data = json.loads(before.read_text(encoding="utf-8"))
        a_data = json.loads(after.read_text(encoding="utf-8"))

        differ = ReportDiffer()
        result = differ.diff(b_data, a_data)

        from rich.table import Table

        def format_size(size_bytes: int) -> str:
            size = float(size_bytes)
            for unit in ["B", "KB", "MB", "GB", "TB"]:
                if size < 1024:
                    return f"{size:.2f} {unit}"
                size /= 1024
            return f"{size:.2f} PB"

        table = Table(title="Report Diff Summary")
        table.add_column("Metric")
        table.add_column("Value", justify="right")

        table.add_row("Total Reclaimed Space", f"[bold green]{format_size(result.reclaimed_bytes)}[/bold green]")
        table.add_row("Removed Findings", f"{result.removed_count} ({format_size(result.removed_bytes)})")
        table.add_row("New Findings", f"{result.new_count} ({format_size(result.new_bytes)})")
        table.add_row("Size Increased", str(result.changed_increased_count))
        table.add_row("Size Decreased", str(result.changed_decreased_count))

        presenter.console.print(table)

        if result.categories:
            cat_table = Table(title="Reclaimed by Category")
            cat_table.add_column("Category")
            cat_table.add_column("Space Reclaimed", justify="right")
            for cat, b in sorted(result.categories.items(), key=lambda x: x[1], reverse=True):
                cat_table.add_row(cat, format_size(b))
            presenter.console.print(cat_table)

        raise typer.Exit(code=ExitCode.SUCCESS)
    except typer.Exit:
        raise
    except Exception as e:
        presenter.console.print(f"[bold red]Diff failed: {e}[/bold red]")
        raise typer.Exit(code=ExitCode.EXECUTION_FAILURE) from e


@app.command()
def doctor() -> None:
    """Run diagnostics to verify system health, permissions, and plugin integrity."""
    import os

    from rich.table import Table

    registry = AnalyzerRegistry()
    registry.load_plugins()
    failed = registry.get_failed_plugins()

    log_dir = Path.home() / ".devclean" / "history"
    # Check the nearest existing ancestor, since the directory may not exist yet.
    probe = log_dir
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    log_writable = os.access(probe, os.W_OK)

    admin_status = check_is_admin()

    table = Table(title="DevClean Diagnostics")
    table.add_column("Category", style="cyan")
    table.add_column("Check", style="magenta")
    table.add_column("Status", justify="right")

    table.add_row("Environment", "Python Version", platform.python_version())
    table.add_row(
        "Environment",
        "Config Loaded",
        str(settings.config_path) if settings.config_path else "[yellow]Defaults Only[/yellow]",
    )
    table.add_row("Permissions", "History Writable", "[green]Yes[/green]" if log_writable else "[red]No[/red]")
    table.add_row("Permissions", "Administrator", "[green]Yes[/green]" if admin_status else "[yellow]No[/yellow]")
    table.add_row("Plugins", "Total Loaded", str(len(registry.get_all())))
    table.add_row("Plugins", "Failed Plugins", f"[red]{len(failed)}[/red]" if failed else "[green]0[/green]")

    presenter.console.print(table)
    if failed:
        presenter.console.print("\n[bold red]Failed Plugins:[/bold red]")
        for p, err in failed.items():
            presenter.console.print(f"  {p}: {err}")

    raise typer.Exit(code=ExitCode.SUCCESS)


@app.command()
def watch(
    interval: int = typer.Option(60, "--interval", "-i", help="Rescan interval in seconds"),
    path: Path = typer.Argument(Path.home(), help="The root path to watch"),
) -> None:
    """Watch mode: periodically re-scan and report changes in reclaimable space."""
    import signal
    import time

    from devclean.application.analyzers.pipeline import AnalyzerPipeline
    from devclean.application.events.event_bus import EventBus
    from devclean.application.use_cases.scan import ScanUseCase
    from devclean.domain.entities.scan_context import ScanContext, ScanSettings
    from devclean.infrastructure.system.platform import detect_platform
    from devclean.infrastructure.system.services import DefaultPlatformServices

    registry = _build_pipeline(EventBus())
    pipeline = AnalyzerPipeline(registry, EventBus())
    use_case = ScanUseCase(pipeline)

    scan_settings = ScanSettings(
        exclude_patterns=tuple(settings.scan.exclude),
        exclude_globs=tuple(settings.scan.exclude_globs),
        auto_exclude_system_dirs=settings.scan.auto_exclude_system_dirs,
    )

    running = True

    def signal_handler(signum: int, frame: object) -> None:
        nonlocal running
        running = False
        presenter.console.print("\n[yellow]Watch mode stopped.[/yellow]")

    signal.signal(signal.SIGINT, signal_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, signal_handler)

    presenter.console.print(f"[bold]Watch mode active[/bold] - scanning {path} every {interval}s")
    presenter.console.print("Press Ctrl+C to stop\n")

    previous_summary = None
    scan_count = 0

    while running:
        scan_count += 1
        context = ScanContext(
            root_paths=(path,),
            settings=scan_settings,
            platform=detect_platform(),
            services=DefaultPlatformServices(),
            cancelled=lambda: False,
        )

        try:
            result = use_case.execute(context)
            summary = result.report.summary

            if previous_summary is None:
                presenter.console.print(
                    f"\\[scan #{scan_count}] Items: {summary.total_items} | "
                    f"Total: {presenter._format_bytes(summary.total_size_bytes)} | "
                    f"Reclaimable: [cyan]{presenter._format_bytes(summary.reclaimable_size_bytes)}[/cyan]"
                )
            else:
                items_delta = summary.total_items - previous_summary.total_items
                size_delta = summary.total_size_bytes - previous_summary.total_size_bytes
                reclaim_delta = summary.reclaimable_size_bytes - previous_summary.reclaimable_size_bytes

                items_str = f"{items_delta:+d}" if items_delta != 0 else "0"
                size_str = presenter._format_bytes(abs(size_delta))
                size_prefix = "+" if size_delta > 0 else ("-" if size_delta < 0 else "")
                reclaim_str = f"{reclaim_delta:+d}" if reclaim_delta != 0 else "0"
                reclaimable = presenter._format_bytes(summary.reclaimable_size_bytes)

                presenter.console.print(
                    f"\\[scan #{scan_count}] Items: {summary.total_items} ({items_str}) | "
                    f"Total: {presenter._format_bytes(summary.total_size_bytes)} ({size_prefix}{size_str}) | "
                    f"Reclaimable: [cyan]{reclaimable}[/cyan] ({reclaim_str})"
                )

            previous_summary = summary

        except Exception as e:
            presenter.console.print(f"[bold red]Scan error: {e}[/bold red]")

        # Sleep in small increments so Ctrl+C is responsive
        slept = 0
        while slept < interval and running:
            time.sleep(min(1, interval - slept))
            slept += min(1, interval - slept)

    raise typer.Exit(code=ExitCode.SUCCESS)


if __name__ == "__main__":
    app()
