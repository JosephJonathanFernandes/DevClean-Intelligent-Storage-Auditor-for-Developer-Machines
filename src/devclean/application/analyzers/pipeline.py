import time
import uuid
import threading
import queue
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed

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
        analyzer,
        context: ScanContext,
        scan_id: uuid.UUID,
        item_queue: "queue.Queue[AuditItem | None]",
    ) -> AnalyzerResult:
        """Run one analyzer, publishing events and enqueuing discovered items."""
        name = analyzer.metadata.name

        self._event_bus.publish(AnalyzerStarted(
            scan_id=scan_id,
            timestamp=time.perf_counter(),
            analyzer_name=name,
        ))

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
                self._event_bus.publish(ItemDiscovered(
                    scan_id=scan_id,
                    timestamp=time.perf_counter(),
                    analyzer_name=name,
                    item=item,
                ))
                item_queue.put(item)

        except Exception as e:  # noqa: BLE001 - fault isolation per analyzer
            error_msg = f"{type(e).__name__}: {str(e)}"
            errors.append(error_msg)

            self._event_bus.publish(AnalyzerFailed(
                scan_id=scan_id,
                timestamp=time.perf_counter(),
                analyzer_name=name,
                error=error_msg,
            ))

        duration = time.perf_counter() - start_time
        if not errors:
            self._event_bus.publish(AnalyzerCompleted(
                scan_id=scan_id,
                timestamp=time.perf_counter(),
                analyzer_name=name,
                duration_seconds=duration,
                items_found=items_found,
            ))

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

        item_queue: "queue.Queue[AuditItem | None]" = queue.Queue()
        pipeline_start = time.perf_counter()

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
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

            # Drain items as they arrive; track completed analyzers
            completed_count = 0
            total_analyzers = len(future_to_analyzer)

            while completed_count < total_analyzers:
                if context.cancelled():
                    break

                try:
                    item = item_queue.get(timeout=0.25)
                except queue.Empty:
                    # Poll for completed futures without blocking
                    for future in list(future_to_analyzer.keys()):
                        if future.done():
                            completed_count += 1
                            analyzer_name = future_to_analyzer.pop(future).metadata.name
                            try:
                                result = future.result()
                                with self._lock:
                                    self.results.append(result)
                            except Exception:  # noqa: BLE001
                                pass
                    continue

                if item is None:
                    # Sentinel - already handled via future.done() above, but
                    # keep for safety
                    continue

                yield item

            # Collect any remaining results from completed futures
            for future in future_to_analyzer:
                try:
                    result = future.result()
                    with self._lock:
                        self.results.append(result)
                except Exception:  # noqa: BLE001
                    pass

        # Drain any leftover queue items (should be rare after futures complete)
        while True:
            try:
                item = item_queue.get_nowait()
            except queue.Empty:
                break
            if item is None:
                continue
            yield item

        pipeline_duration = time.perf_counter() - pipeline_start
        analyzers_failed = sum(1 for r in self.results if r.errors)
        permission_errors = sum(
            1 for r in self.results
            if any("PermissionError" in e for e in r.errors)
        )

        self.statistics = ScanStatistics(
            total_analyzers=len(analyzers),
            analyzers_run=len(self.results),
            analyzers_failed=analyzers_failed,
            scan_duration_seconds=pipeline_duration,
            permission_errors=permission_errors,
        )
