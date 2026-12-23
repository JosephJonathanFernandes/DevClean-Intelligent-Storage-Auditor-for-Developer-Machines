import json
import uuid
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devclean.application.cleanup.planner import CleanupPlanner
from devclean.application.cleanup.recommendation_engine import RecommendationEngine
from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.audit_report import AuditReport
from devclean.domain.entities.cleanup_plan import CleanupPlan
from devclean.domain.entities.cleanup_policy import BalancedPolicy
from devclean.domain.entities.cleanup_result import CleanupExecutionReport
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.entities.scan_statistics import ScanStatistics
from devclean.domain.entities.scan_summary import ScanSummary
from devclean.domain.enums.category import Category
from devclean.domain.enums.cleanup import CleanupMode
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.cancellation_token import CancellationToken
from devclean.presentation.cli import main

runner = CliRunner()


def _result(tmp_path: Path, items: tuple[AuditItem, ...] | None = None) -> ScanResult:
    if items is None:
        items = (
            AuditItem(
                path=tmp_path / "pip-cache",
                size_bytes=1024,
                category=Category.PYTHON_CACHE,
                risk_level=RiskLevel.SAFE,
                description="Pip cache",
                confidence=ConfidenceLevel.VERIFIED,
                is_reclaimable=True,
            ),
        )
    report = AuditReport(
        items=items,
        summary=ScanSummary(
            total_items=len(items),
            safe_items=sum(1 for i in items if i.risk_level == RiskLevel.SAFE),
            total_size_bytes=sum(i.size_bytes for i in items),
            reclaimable_size_bytes=sum(i.size_bytes for i in items if i.is_reclaimable),
        ),
    )
    return ScanResult(report=report, statistics=ScanStatistics(), analyzer_results=())


@pytest.fixture
def fake_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ScanResult:
    result = _result(tmp_path)
    monkeypatch.setattr(main, "_run_scan", lambda *args, **kwargs: result)
    return result


def test_scan_plain(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["scan", str(tmp_path)])
    assert result.exit_code == 0
    assert "Scan complete" in result.stdout
    assert "Potential reclaim" in result.stdout


def test_scan_json(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["scan", str(tmp_path), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == "1.0"
    assert payload["engine_version"] == "1.1.0"
    assert payload["summary"]["total_items"] == 1


def test_scan_ndjson(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["scan", str(tmp_path), "--ndjson"])
    assert result.exit_code == 0
    lines = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    assert lines[0]["schema_version"] == "1.0"
    assert "summary" in lines[1]
    assert "item" in lines[2]


def test_scan_failure_plain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def boom(*args, **kwargs):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(main, "_run_scan", boom)
    result = runner.invoke(main.app, ["scan", str(tmp_path)])
    assert result.exit_code == 1
    assert "Scan failed" in result.stdout


def test_scan_failure_json_is_quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def boom(*args, **kwargs):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(main, "_run_scan", boom)
    result = runner.invoke(main.app, ["scan", str(tmp_path), "--json"])
    assert result.exit_code == 1
    assert "Scan failed" not in result.stdout


def test_cleanup_preview_actions_available(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["cleanup", str(tmp_path), "--preview"])
    assert result.exit_code == 3
    assert "Cleanup Preview" in result.stdout


def test_cleanup_preview_nothing_to_do(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main, "_run_scan", lambda *args, **kwargs: _result(tmp_path, items=()))
    result = runner.invoke(main.app, ["cleanup", str(tmp_path), "--preview"])
    assert result.exit_code == 0
    assert "No cleanup actions" in result.stdout


def test_cleanup_json_preview(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["cleanup", str(tmp_path), "--preview", "--json"])
    assert result.exit_code == 3
    payload = json.loads(result.stdout)
    assert payload["recommendations"]


def test_cleanup_executes_selected_actions(tmp_path: Path, fake_scan: ScanResult, monkeypatch: pytest.MonkeyPatch):
    called = {}

    def fake_execute(path, plan, policy_name, assume_yes=False):
        called["path"] = path
        called["actions"] = len(plan.actions)
        called["policy"] = policy_name
        called["assume_yes"] = assume_yes

    monkeypatch.setattr(main, "_execute_selected_actions", fake_execute)
    result = runner.invoke(main.app, ["cleanup", str(tmp_path), "--policy", "aggressive"])

    assert result.exit_code == 0
    assert called == {"path": tmp_path, "actions": 1, "policy": "aggressive", "assume_yes": False}


def test_cleanup_permission_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def boom(*args, **kwargs):
        raise PermissionError

    monkeypatch.setattr(main, "_run_scan", boom)
    result = runner.invoke(main.app, ["cleanup", str(tmp_path)])
    assert result.exit_code == 4


def test_cleanup_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def boom(*args, **kwargs):
        raise RuntimeError("nope")

    monkeypatch.setattr(main, "_run_scan", boom)
    result = runner.invoke(main.app, ["cleanup", str(tmp_path)])
    assert result.exit_code == 1


def test_report_writes_html_and_json(tmp_path: Path, fake_scan: ScanResult):
    html_path = tmp_path / "report.html"
    json_path = tmp_path / "report.json"

    result = runner.invoke(
        main.app,
        ["report", str(tmp_path), "--html", str(html_path), "--json", str(json_path)],
    )

    assert result.exit_code == 0
    assert "<!DOCTYPE html>" in html_path.read_text(encoding="utf-8")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.0"
    assert payload["summary"]["total_items"] == 1


def test_report_default_format_html(tmp_path: Path, fake_scan: ScanResult, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(main.app, ["report", str(tmp_path)])
    assert result.exit_code == 0
    assert (tmp_path / "report.html").exists()


def test_report_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def boom(*args, **kwargs):
        raise RuntimeError("nope")

    monkeypatch.setattr(main, "_run_scan", boom)
    result = runner.invoke(main.app, ["report", str(tmp_path)])
    assert result.exit_code == 1
    assert "Report generation failed" in result.stdout


def test_history_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = runner.invoke(main.app, ["history"])
    assert result.exit_code == 0
    assert "No history found" in result.stdout


def test_history_json_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = runner.invoke(main.app, ["history", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == []


def test_history_entries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    log_dir = tmp_path / ".devclean" / "history"
    log_dir.mkdir(parents=True)
    entry = {"timestamp": "2026-01-01T00:00:00Z", "freed_bytes": 100, "policy": "balanced", "mode": "EXECUTE"}
    (log_dir / "2026-01-01.json").write_text(json.dumps(entry), encoding="utf-8")

    plain = runner.invoke(main.app, ["history"])
    assert plain.exit_code == 0
    assert "2026-01-01" in plain.stdout

    machine = runner.invoke(main.app, ["history", "--json"])
    assert machine.exit_code == 0
    assert json.loads(machine.stdout)[0]["policy"] == "balanced"


def test_history_malformed_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    log_dir = tmp_path / ".devclean" / "history"
    log_dir.mkdir(parents=True)
    (log_dir / "broken.json").write_text("{not json", encoding="utf-8")
    result = runner.invoke(main.app, ["history"])
    assert result.exit_code == 1


def test_undo_without_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = runner.invoke(main.app, ["undo"])
    assert result.exit_code == 0
    assert "Nothing to undo" in result.stdout


def test_undo_restores_trash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    log_dir = home / ".devclean" / "history"
    log_dir.mkdir(parents=True)

    trash_file = tmp_path / "trash" / "file.txt"
    trash_file.parent.mkdir()
    trash_file.write_text("restored content")
    original = tmp_path / "original" / "file.txt"

    log = {
        "policy": "balanced",
        "mode": "EXECUTE",
        "rollback": {
            "trash_entries": [{"trash_path": str(trash_file), "original_path": str(original)}],
        },
    }
    (log_dir / "log.json").write_text(json.dumps(log), encoding="utf-8")

    result = runner.invoke(main.app, ["undo"])

    assert result.exit_code == 0
    assert original.read_text() == "restored content"
    assert not trash_file.exists()


def test_config_init_creates_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config = tmp_path / ".devclean" / "config.toml"

    first = runner.invoke(main.app, ["config-init"])
    assert first.exit_code == 0
    assert config.exists()

    second = runner.invoke(main.app, ["config-init"])
    assert second.exit_code == 0
    assert "already exists" in second.stdout

    forced = runner.invoke(main.app, ["config-init", "--force"])
    assert forced.exit_code == 0
    assert "Config generated" in forced.stdout


def test_version_commands():
    plain = runner.invoke(main.app, ["version"])
    assert plain.exit_code == 0
    assert "DevClean 1.1.0" in plain.stdout

    verbose = runner.invoke(main.app, ["version", "--verbose"])
    assert verbose.exit_code == 0
    assert "Plugins Loaded" in verbose.stdout


def test_explain_unknown_category_falls_back():
    result = runner.invoke(main.app, ["explain", "not-a-real-category"])
    assert result.exit_code == 0
    assert "Not A Real Category" in result.stdout


def test_scan_forwards_exclude_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    captured = {}
    result = _result(tmp_path)

    def fake_run(path, event_bus, progress, cancel_token, show_progress, exclude=(), exclude_globs=(), profile=None):
        captured["exclude"] = exclude
        captured["exclude_globs"] = exclude_globs
        return result

    monkeypatch.setattr(main, "_run_scan", fake_run)
    invoked = runner.invoke(
        main.app,
        [
            "scan",
            str(tmp_path),
            "--exclude",
            "*.log",
            "--exclude",
            "tmp",
            "--exclude-glob",
            "build/*",
        ],
    )

    assert invoked.exit_code == 0
    assert captured == {"exclude": ("*.log", "tmp"), "exclude_globs": ("build/*",)}


def test_build_scan_context_applies_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main.settings.scan, "exclude", [])
    monkeypatch.setattr(main.settings.scan, "exclude_globs", [])
    monkeypatch.setattr(main.settings.scan, "auto_exclude_system_dirs", True)
    monkeypatch.setattr(
        main.settings,
        "profiles",
        {
            "ci": {
                "exclude": ["node_modules"],
                "exclude_globs": ["*.log"],
                "auto_exclude_system_dirs": False,
            }
        },
    )

    profile = main._load_profile("ci")
    context = main._build_scan_context(
        tmp_path,
        CancellationToken(),
        exclude=("dist",),
        exclude_globs=("build/*",),
        profile=profile,
    )

    assert context.settings.exclude_patterns == ("node_modules", "dist")
    assert context.settings.exclude_globs == ("*.log", "build/*")
    assert context.settings.auto_exclude_system_dirs is False


def test_unknown_profile_exits_with_validation_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main.settings, "profiles", {"ci": {}})

    result = runner.invoke(main.app, ["scan", str(tmp_path), "--profile", "nope"])

    assert result.exit_code == 2
    assert "Unknown profile" in result.stdout


@pytest.mark.parametrize(
    "profile_data",
    [
        {"policy": "yolo"},
        {"format": "xml"},
        {"exclude": "node_modules"},
        {"exclude_globs": [1]},
        {"auto_exclude_system_dirs": "yes"},
    ],
)
def test_invalid_profile_exits_with_validation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, profile_data: dict
):
    monkeypatch.setattr(main.settings, "profiles", {"bad": profile_data})

    result = runner.invoke(main.app, ["scan", str(tmp_path), "--profile", "bad"])

    assert result.exit_code == 2
    assert "Profile 'bad'" in result.stdout


def test_empty_profile_is_valid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main.settings, "profiles", {"empty": {}})
    assert main._load_profile("empty") == {}


def test_cleanup_profile_sets_policy(tmp_path: Path, fake_scan: ScanResult, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main.settings, "profiles", {"ci": {"policy": "aggressive"}})
    seen = {}
    monkeypatch.setattr(
        main,
        "_execute_selected_actions",
        lambda path, plan, policy, assume_yes=False: seen.update(policy=policy),
    )

    result = runner.invoke(main.app, ["cleanup", str(tmp_path), "--profile", "ci", "--yes"])

    assert result.exit_code == 0
    assert seen["policy"] == "aggressive"


def test_report_profile_selects_format(tmp_path: Path, fake_scan: ScanResult, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main.settings, "profiles", {"machine": {"format": "json"}})
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(main.app, ["report", str(tmp_path), "--profile", "machine"])

    assert result.exit_code == 0
    assert (tmp_path / "report.json").exists()


def test_watch_profile_is_applied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    captured = {}
    result = _result(tmp_path)

    def fake_run(path, event_bus, progress, cancel_token, show_progress, exclude=(), exclude_globs=(), profile=None):
        captured["profile"] = profile
        return result

    monkeypatch.setattr(main, "_run_scan", fake_run)
    monkeypatch.setattr(main.settings, "profiles", {"ci": {"exclude": ["dist"]}})

    invoked = runner.invoke(main.app, ["watch", "--once", "--json", str(tmp_path), "--profile", "ci"])

    assert invoked.exit_code == 0
    assert captured["profile"] == {"exclude": ["dist"]}


def test_watch_once_json(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["watch", "--once", "--json", str(tmp_path)])

    assert result.exit_code == 0
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["scan"] == 1
    assert payload["summary"]["total_items"] == 1
    assert payload["delta"] is None


def test_watch_once_human(tmp_path: Path, fake_scan: ScanResult):
    result = runner.invoke(main.app, ["watch", "--once", str(tmp_path)])

    assert result.exit_code == 0
    assert "[scan #1]" in result.stdout
    assert "Items: 1" in result.stdout
    assert "Reclaimable" in result.stdout


def test_watch_error_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def boom(*args, **kwargs):
        raise RuntimeError("bad scan")

    monkeypatch.setattr(main, "_run_scan", boom)

    human = runner.invoke(main.app, ["watch", "--once", str(tmp_path)])
    assert human.exit_code == 0
    assert "Scan error" in human.stdout

    machine = runner.invoke(main.app, ["watch", "--once", "--json", str(tmp_path)])
    payload = json.loads(machine.stdout.strip().splitlines()[-1])
    assert payload == {"scan": 1, "error": "bad scan"}


def test_watch_delta_and_summary_formatting(monkeypatch: pytest.MonkeyPatch):
    previous = ScanSummary(total_items=2, total_size_bytes=1000, reclaimable_size_bytes=500)
    current = ScanSummary(total_items=1, total_size_bytes=800, reclaimable_size_bytes=400)

    delta = main._summary_delta(current, previous)
    assert delta == {"items": -1, "total_size_bytes": -200, "reclaimable_size_bytes": -100}

    lines = []
    fake_console = type("FakeConsole", (), {"print": staticmethod(lambda text: lines.append(text))})()
    monkeypatch.setattr(main.presenter, "console", fake_console)

    main._print_watch_summary(2, current, delta)

    assert "(-1)" in lines[0]
    assert "(-" in lines[0]
    assert "[scan #2]" in lines[0]


def test_sleep_interruptibly_honors_cancellation():
    import time

    token = CancellationToken()
    token.cancel()
    start = time.monotonic()
    main._sleep_interruptibly(5, token)
    assert time.monotonic() - start < 1


def test_history_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    log_dir = home / ".devclean" / "history"
    log_dir.mkdir(parents=True)
    for index, timestamp in enumerate(
        ["2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z", "2026-01-03T00:00:00Z"], start=1
    ):
        entry = {"timestamp": timestamp, "freed_bytes": index, "policy": "balanced", "mode": "EXECUTE"}
        (log_dir / f"2026-01-0{index}.json").write_text(json.dumps(entry), encoding="utf-8")

    result = runner.invoke(main.app, ["history", "--limit", "1"])

    assert result.exit_code == 0
    assert "2026-01-03" in result.stdout
    assert "2026-01-02" not in result.stdout


def test_diff_failure(tmp_path: Path):
    result = runner.invoke(main.app, ["diff", str(tmp_path / "missing.json"), str(tmp_path / "other.json")])
    assert result.exit_code == 1
    assert "Diff failed" in result.stdout


def _plan(tmp_path: Path) -> CleanupPlan:
    result = _result(tmp_path)
    decisions = RecommendationEngine().generate_recommendations(result.report)
    return CleanupPlanner().create_plan(decisions, BalancedPolicy)


class FakeExecutor:
    instances: list["FakeExecutor"] = []

    def __init__(self, allowed_roots):
        self.allowed_roots = allowed_roots
        self.calls = []
        FakeExecutor.instances.append(self)

    def execute(self, plan, mode, policy_name):
        self.calls.append((plan, mode, policy_name))
        return CleanupExecutionReport(
            succeeded=1,
            failed=0,
            skipped=0,
            total_freed_bytes=1024,
            duration_ms=1.0,
            results=(),
        )


def test_cleanup_yes_flag_forwarded(tmp_path: Path, fake_scan: ScanResult, monkeypatch: pytest.MonkeyPatch):
    seen = {}

    def fake_execute(path, plan, policy_name, assume_yes=False):
        seen.update(path=path, assume_yes=assume_yes)

    monkeypatch.setattr(main, "_execute_selected_actions", fake_execute)
    result = runner.invoke(main.app, ["cleanup", str(tmp_path), "--yes"])

    assert result.exit_code == 0
    assert seen == {"path": tmp_path, "assume_yes": True}


def test_execute_selected_actions_yes_skips_prompts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plan = _plan(tmp_path)
    shown = {}
    monkeypatch.setattr(main, "CleanupExecutor", FakeExecutor)
    monkeypatch.setattr(main.presenter, "prompt_interactive_selection", lambda actions: pytest.fail("prompted"))
    monkeypatch.setattr(main.presenter, "prompt_confirmation", lambda *args: pytest.fail("prompted"))
    monkeypatch.setattr(main.presenter, "show_execution_results", lambda **kwargs: shown.update(kwargs))

    main._execute_selected_actions(tmp_path, plan, "balanced", assume_yes=True)

    executor = FakeExecutor.instances[-1]
    assert executor.allowed_roots == (tmp_path,)
    assert executor.calls[0][1] == CleanupMode.EXECUTE
    assert executor.calls[0][2] == "balanced"
    assert shown == {"success_count": 1, "failure_count": 0, "bytes_freed": 1024}


def test_execute_selected_actions_empty_selection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plan = _plan(tmp_path)
    monkeypatch.setattr(main.presenter, "prompt_interactive_selection", lambda actions: [])
    monkeypatch.setattr(main, "CleanupExecutor", lambda **kwargs: pytest.fail("executed"))

    main._execute_selected_actions(tmp_path, plan, "balanced")


def test_execute_selected_actions_declined_confirmation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plan = _plan(tmp_path)
    monkeypatch.setattr(main.presenter, "prompt_interactive_selection", lambda actions: list(actions))
    monkeypatch.setattr(main.presenter, "prompt_confirmation", lambda plan, actions: False)
    monkeypatch.setattr(main, "CleanupExecutor", lambda **kwargs: pytest.fail("executed"))

    main._execute_selected_actions(tmp_path, plan, "balanced")


def test_execute_selected_actions_yes_with_empty_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plan = CleanupPlan(id=uuid.uuid4(), actions=(), estimated_reclaimable_bytes=0, risk_summary={})
    monkeypatch.setattr(main, "CleanupExecutor", lambda **kwargs: pytest.fail("executed"))

    main._execute_selected_actions(tmp_path, plan, "balanced", assume_yes=True)
