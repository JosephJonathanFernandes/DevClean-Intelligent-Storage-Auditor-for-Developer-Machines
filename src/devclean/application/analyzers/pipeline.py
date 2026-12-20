import queue
import threading
import time
import uuid
from collections.abc import Iterable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor

from devclean.application.analyzers.registry import AnalyzerRegistry
from devclean.application.events.event_bus import EventBus
from devclean.domain.entities.analyzer_result import AnalyzerResult
from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.entities.scan_statistics import ScanStatistics
from devclean.domain.events import (
    AnalyzerCompleted,
    AnalyzerFailed,
    AnalyzerStarted,
    ItemDiscovered,
)
from devclean.domain.services.analyzer import Analyzer


class AnalyzerPipeline:
    """
    Orchestrates the execution of analyzers, ensuring fault isolation,
    timing, and event emission without coupling to the reporting logic.

    Analyzers run in parallel by default (ThreadPoolExecutor) since they are
    I/O-bound filesystem operations. A thread-safe item queue collects results
    from all workers so the caller receives a unified stream of AuditItems.
    """

    def __init__(self, registry: AnalyzerRegistry, event_bus: EventBus) -> None:
        self._registry = registry
        self._event_bus = event_bus
        self.results: list[AnalyzerResult] = []
        self.statistics: ScanStatistics = ScanStatistics()
        self._lock = threading.Lock()
        self._max_workers: int = min(8, max(len(self._registry.get_all()), 1))

    def set_max_workers(self, count: int) -> None:
        """Override the default number of parallel analyzer workers."""
        self._max_workers = max(1, count)

    def _run_single_analyzer(
        self,
        analyzer: Analyzer,
        context: ScanContext,
        scan_id: uuid.UUID,
        item_queue: "queue.Queue[AuditItem | None]",
    ) -> AnalyzerResult:
        """Run one analyzer, publishing events and enqueuing discovered items."""
        name = analyzer.metadata.name

        self._event_bus.publish(
            AnalyzerStarted(
                scan_id=scan_id,
                timestamp=time.perf_counter(),
                analyzer_name=name,
            )
        )

        start_time = time.perf_counter()
        items_found = 0
        total_size = 0
        errors: list[str] = []

        try:
            for item in analyzer.scan(context):
                if context.cancelled():
                    break

                items_found += 1
                total_size += item.size_bytes

                # Publish event on the shared bus (subscribers must be thread-safe)
                self._event_bus.publish(
                    ItemDiscovered(
                        scan_id=scan_id,
                        timestamp=time.perf_counter(),
                        analyzer_name=name,
                        item=item,
                    )
                )
                item_queue.put(item)

        except Exception as e:  # noqa: BLE001 - fault isolation per analyzer
            error_msg = f"{type(e).__name__}: {str(e)}"
            errors.append(error_msg)

            self._event_bus.publish(
                AnalyzerFailed(
                    scan_id=scan_id,
                    timestamp=time.perf_counter(),
                    analyzer_name=name,
                    error=error_msg,
                )
            )

        duration = time.perf_counter() - start_time
        if not errors:
            self._event_bus.publish(
                AnalyzerCompleted(
                    scan_id=scan_id,
                    timestamp=time.perf_counter(),
                    analyzer_name=name,
                    duration_seconds=duration,
                    items_found=items_found,
                )
            )

        # Sentinel to signal this analyzer is done
        item_queue.put(None)

        return AnalyzerResult(
            analyzer_name=name,
            item_count=items_found,
            total_size_bytes=total_size,
            duration_seconds=duration,
            errors=tuple(errors),
        )

    def run(self, context: ScanContext, scan_id: uuid.UUID) -> Iterable[AuditItem]:
        """
        Executes all registered analyzers in parallel and yields items as they
        are found. This must be fully consumed to populate self.results and
        self.statistics.
        """
        self.results = []
        analyzers = self._registry.get_all()

        if not analyzers:
            self.statistics = ScanStatistics(
                total_analyzers=0,
                analyzers_run=0,
                analyzers_failed=0,
                scan_duration_seconds=0.0,
                permission_errors=0,
            )
            return

        item_queue: queue.Queue[AuditItem | None] = queue.Queue()
        pipeline_start = time.perf_counter()

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            future_to_analyzer = self._submit_analyzers(executor, analyzers, context, scan_id, item_queue)
            yield from self._drain_items(item_queue, future_to_analyzer, context)
            self._collect_remaining_results(future_to_analyzer)

        yield from self._drain_leftover_items(item_queue)
        self._finalize_statistics(analyzers, pipeline_start)

    def _submit_analyzers(
        self,
        executor: ThreadPoolExecutor,
        analyzers: Sequence[Analyzer],
        context: ScanContext,
        scan_id: uuid.UUID,
        item_queue: "queue.Queue[AuditItem | None]",
    ) -> dict[Future[AnalyzerResult], Analyzer]:
        """Submit each analyzer to the executor, returning a future-to-analyzer map."""
        future_to_analyzer = {}
        for analyzer in analyzers:
            if context.cancelled():
                break
            future = executor.submit(
                self._run_single_analyzer,
                analyzer,
                context,
                scan_id,
                item_queue,
            )
            future_to_analyzer[future] = analyzer
        return future_to_analyzer

    def _collect_completed(self, future_to_analyzer: dict[Future[AnalyzerResult], Analyzer]) -> int:
        """Record results of finished futures and remove them from the map."""
        completed = 0
        for future in list(future_to_analyzer.keys()):
            if not future.done():
                continue
            completed += 1
            future_to_analyzer.pop(future)
            try:
                result = future.result()
                with self._lock:
                    self.results.append(result)
            except Exception:  # noqa: BLE001
                pass
        return completed

    def _drain_items(
        self,
        item_queue: "queue.Queue[AuditItem | None]",
        future_to_analyzer: dict[Future[AnalyzerResult], Analyzer],
        context: ScanContext,
    ) -> Iterable[AuditItem]:
        """Yield items as analyzers produce them until all analyzers are done."""
        completed_count = 0
        total_analyzers = len(future_to_analyzer)

        while completed_count < total_analyzers:
            if context.cancelled():
                break

            try:
                item = item_queue.get(timeout=0.25)
            except queue.Empty:
                completed_count += self._collect_completed(future_to_analyzer)
                continue

            if item is None:
                # Sentinel - completion is tracked via future.done()
                continue

            yield item

    def _collect_remaining_results(self, future_to_analyzer: dict[Future[AnalyzerResult], Analyzer]) -> None:
        """Collect results from futures that are still in the map."""
        for future in future_to_analyzer:
            try:
                result = future.result()
                with self._lock:
                    self.results.append(result)
            except Exception:  # noqa: BLE001
                pass

    def _drain_leftover_items(self, item_queue: "queue.Queue[AuditItem | None]") -> Iterable[AuditItem]:
        """Drain any queue items left after all futures completed."""
        while True:
            try:
                item = item_queue.get_nowait()
            except queue.Empty:
                break
            if item is None:
                continue
            yield item

    def _finalize_statistics(self, analyzers: Sequence[Analyzer], pipeline_start: float) -> None:
        """Aggregate per-analyzer results into scan statistics."""
        analyzers_failed = sum(1 for r in self.results if r.errors)
        permission_errors = sum(1 for r in self.results if any("PermissionError" in e for e in r.errors))

        self.statistics = ScanStatistics(
            total_analyzers=len(analyzers),
            analyzers_run=len(self.results),
            analyzers_failed=analyzers_failed,
            scan_duration_seconds=time.perf_counter() - pipeline_start,
            permission_errors=permission_errors,
        )
