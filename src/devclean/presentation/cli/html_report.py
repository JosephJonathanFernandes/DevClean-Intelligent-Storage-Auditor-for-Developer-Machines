import html as html_module
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.cleanup_plan import CleanupPlan
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.enums.category import Category
from devclean.domain.enums.risk_level import RiskLevel


@dataclass
class _RiskRow:
    risk: RiskLevel
    count: int = 0
    size_bytes: int = 0
    percent: float = 0.0


@dataclass
class _CategoryRow:
    category: Category
    count: int = 0
    size_bytes: int = 0
    reclaimable_bytes: int = 0
    percent: float = 0.0


class HTMLReportGenerator:
    """Generates a dedicated HTML report from audit results with treemap visualization."""

    def _format_bytes(self, size_bytes: int) -> str:
        size = float(size_bytes)
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} PB"

    def _percent(self, part: int, total: int) -> float:
        if total <= 0:
            return 0.0
        return max(0.0, min(100.0, part / total * 100))

    def _risk_breakdown(self, items: Iterable[AuditItem]) -> list[_RiskRow]:
        rows: dict[RiskLevel, _RiskRow] = {}
        total = 0
        for item in items:
            total += item.size_bytes
            row = rows.setdefault(item.risk_level, _RiskRow(risk=item.risk_level))
            row.count += 1
            row.size_bytes += item.size_bytes
        ordered = sorted(rows.values(), key=lambda r: r.size_bytes, reverse=True)
        for row in ordered:
            row.percent = self._percent(row.size_bytes, total)
        return ordered

    def _category_breakdown(self, items: Iterable[AuditItem], limit: int = 10) -> list[_CategoryRow]:
        rows: dict[Category, _CategoryRow] = {}
        total = 0
        for item in items:
            total += item.size_bytes
            row = rows.setdefault(item.category, _CategoryRow(category=item.category))
            row.count += 1
            row.size_bytes += item.size_bytes
            if item.is_reclaimable:
                row.reclaimable_bytes += item.size_bytes
        ordered = sorted(rows.values(), key=lambda r: r.size_bytes, reverse=True)
        for row in ordered:
            row.percent = self._percent(row.size_bytes, total)
        return ordered[:limit]

    def _top_items(self, items: Iterable[AuditItem], limit: int = 10) -> list[AuditItem]:
        return sorted(items, key=lambda i: i.size_bytes, reverse=True)[:limit]

    def _insights(self, result: ScanResult, plan: CleanupPlan | None = None) -> list[str]:
        items = list(result.report.items)
        summary = result.report.summary
        insights: list[str] = []
        if not items:
            return ["No reclaimable storage was found in this scan."]
        if summary.total_size_bytes > 0:
            rate = self._percent(summary.reclaimable_size_bytes, summary.total_size_bytes)
            insights.append(
                f"{rate:.1f}% of scanned space "
                f"({self._format_bytes(summary.reclaimable_size_bytes)}) is marked reclaimable."
            )
        reclaimable = [i for i in items if i.is_reclaimable]
        if reclaimable:
            largest = max(reclaimable, key=lambda i: i.size_bytes)
            insights.append(
                f"Largest reclaimable item: {largest.description} ({self._format_bytes(largest.size_bytes)})."
            )
        safe = [i for i in reclaimable if i.risk_level == RiskLevel.SAFE]
        if safe:
            insights.append(
                f"{len(safe)} safe item(s) can free "
                f"{self._format_bytes(sum(i.size_bytes for i in safe))} with no expected side effects."
            )
        high_risk_bytes = sum(i.size_bytes for i in items if i.risk_level == RiskLevel.HIGH)
        if high_risk_bytes:
            insights.append(
                f"Review {self._format_bytes(high_risk_bytes)} of HIGH-risk findings carefully before cleanup."
            )
        categories = self._category_breakdown(items, limit=1)
        if categories:
            top = categories[0]
            label = top.category.value.replace("_", " ").title()
            insights.append(f"Top category: {label} accounts for {self._format_bytes(top.size_bytes)}.")
        if plan is not None:
            confirm = sum(1 for a in plan.actions if a.requires_confirmation)
            insights.append(f"Cleanup plan contains {len(plan.actions)} action(s); {confirm} require(s) confirmation.")
        return insights

    def _risk_color(self, risk: RiskLevel) -> str:
        match risk:
            case RiskLevel.SAFE:
                return "#28a745"
            case RiskLevel.LOW:
                return "#ffc107"
            case RiskLevel.MODERATE:
                return "#fd7e14"
            case RiskLevel.HIGH:
                return "#dc3545"
            case _:
                return "#6c757d"

    def _items_to_treemap_data(self, items: Iterable[AuditItem]) -> str:
        """Convert scan items to JSON for the treemap visualization."""
        import json

        nodes = []
        for item in items:
            nodes.append(
                {
                    "name": item.description or item.path.name,
                    "path": str(item.path),
                    "size": item.size_bytes,
                    "risk": item.risk_level.name,
                    "category": item.category.value,
                }
            )
        # Prevent a path/description containing "</script>" from breaking out.
        return json.dumps(nodes).replace("</", "<\\/")

    def generate(self, result: ScanResult, plan: CleanupPlan | None = None) -> str:
        summary = result.report.summary
        total_freed_est = plan.estimated_reclaimable_bytes if plan else summary.reclaimable_size_bytes

        items = list(result.report.items)

        # Build Findings HTML (all user-controlled text is escaped)
        if items:
            findings_html = "<ul>"
            for item in items:
                color = self._risk_color(item.risk_level)
                findings_html += f"""
                    <li style="margin-bottom: 8px;">
                        <strong>{html_module.escape(item.description)}</strong> ({self._format_bytes(item.size_bytes)})
                        <span style="color: white; background-color: {color}; padding: 2px 6px;
                            border-radius: 4px; font-size: 0.8em; margin-left: 8px;">
                            {item.risk_level.name}
                        </span><br>
                        <small style="color: #666;">{html_module.escape(str(item.path))}</small>
                    </li>
                """
            findings_html += "</ul>"
        else:
            findings_html = "<p>No findings were recorded for this scan.</p>"

        # Breakdowns, top items, insights, and analyzer stats
        risk_rows = self._risk_breakdown(items)
        risk_html = (
            "".join(
                f"<tr><td><span class='badge' style='background-color: {self._risk_color(r.risk)}'>"
                f"{r.risk.name}</span></td>"
                f"<td class='num'>{r.count}</td>"
                f"<td class='num'>{self._format_bytes(r.size_bytes)}</td>"
                f"<td><div class='bar'><span style='width: {r.percent:.1f}%'></span></div>"
                f"{r.percent:.1f}%</td></tr>"
                for r in risk_rows
            )
            or "<tr><td colspan='4'>No data</td></tr>"
        )

        category_rows = self._category_breakdown(items)
        category_html = (
            "".join(
                f"<tr><td>{html_module.escape(r.category.value.replace('_', ' ').title())}</td>"
                f"<td class='num'>{r.count}</td>"
                f"<td class='num'>{self._format_bytes(r.size_bytes)}</td>"
                f"<td class='num'>{self._format_bytes(r.reclaimable_bytes)}</td>"
                f"<td>{r.percent:.1f}%</td></tr>"
                for r in category_rows
            )
            or "<tr><td colspan='5'>No data</td></tr>"
        )

        top_html = (
            "".join(
                f"<tr><td>{idx}</td><td>{html_module.escape(item.description)}</td>"
                f"<td>{html_module.escape(str(item.category.value).replace('_', ' ').title())}</td>"
                f"<td><span class='badge' style='background-color: {self._risk_color(item.risk_level)}'>"
                f"{item.risk_level.name}</span></td>"
                f"<td class='num'>{self._format_bytes(item.size_bytes)}</td>"
                f"<td>{'Yes' if item.is_reclaimable else 'No'}</td></tr>"
                for idx, item in enumerate(self._top_items(items), start=1)
            )
            or "<tr><td colspan='6'>No items</td></tr>"
        )

        insights = self._insights(result, plan)
        insights_html = "<ul>" + "".join(f"<li>{html_module.escape(insight)}</li>" for insight in insights) + "</ul>"

        if result.analyzer_results:
            analyzer_html = "".join(
                f"<tr><td>{html_module.escape(r.analyzer_name)}</td>"
                f"<td class='num'>{r.item_count}</td>"
                f"<td class='num'>{self._format_bytes(r.total_size_bytes)}</td>"
                f"<td class='num'>{r.duration_seconds:.2f}s</td>"
                f"<td>{'OK' if r.is_success else html_module.escape('; '.join(r.errors))}</td></tr>"
                for r in sorted(result.analyzer_results, key=lambda a: a.total_size_bytes, reverse=True)
            )
        else:
            analyzer_html = "<tr><td colspan='5'>No analyzer statistics recorded.</td></tr>"

        # Build Plan HTML
        plan_html = ""
        if plan:
            plan_html = "<h3>Cleanup Recommendations</h3><table style='width: 100%; border-collapse: collapse;'>"
            plan_html += (
                "<tr style='background: #f8f9fa; border-bottom: 2px solid #dee2e6;'>"
                "<th style='text-align: left; padding: 8px;'>Action</th>"
                "<th style='text-align: right; padding: 8px;'>Size</th>"
                "<th style='text-align: left; padding: 8px;'>Rollback</th></tr>"
            )
            for action in plan.actions:
                rec = action.decision.recommendation
                operation = html_module.escape(rec.operation.name.replace("_", " ").capitalize())
                title = html_module.escape(rec.title)
                description = html_module.escape(action.decision.item.description)
                safety = html_module.escape(rec.safety_reason)
                size_str = self._format_bytes(action.decision.item.size_bytes)
                rollback = html_module.escape(rec.rollback.name.replace("_", " ").capitalize())
                confirm = "Confirmation required" if action.requires_confirmation else "No confirmation"
                plan_html += f"""
                    <tr style='border-bottom: 1px solid #dee2e6;'>
                        <td style='padding: 8px;'><strong>{title}</strong><br>
                            <small>{operation}: {description}</small><br>
                            <small style="color: #666;">{safety}</small></td>
                        <td style='text-align: right; padding: 8px;'>{size_str}</td>
                        <td style='padding: 8px;'>{rollback}<br><small>{confirm}</small></td>
                    </tr>
                """
            plan_html += "</table>"
        else:
            plan_html = "<p>No cleanup plan generated.</p>"

        reclaimable_percent = self._percent(summary.reclaimable_size_bytes, summary.total_size_bytes)

        # Treemap data
        treemap_data = self._items_to_treemap_data(result.report.items)

        # Template with treemap visualization (D3.js from CDN)
        html = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>DevClean Audit Report</title>
            <script src="https://d3js.org/d3.v7.min.js"></script>
            <style>
                body {{
                    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                    line-height: 1.6; color: #333; max-width: 1400px; margin: 0 auto; padding: 2rem;
                    background: #fafafa;
                }}
                h1, h2, h3 {{ color: #2c3e50; border-bottom: 1px solid #eee; padding-bottom: 0.3rem; }}
                .summary-card {{
                    background: #ffffff; border: 1px solid #e9ecef; border-radius: 8px;
                    padding: 1.5rem; margin-bottom: 2rem; display: flex; justify-content: space-between;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.05);
                }}
                .stat-box {{ text-align: center; }}
                .stat-value {{ font-size: 2rem; font-weight: bold; color: #007bff; }}
                .stat-label {{ color: #6c757d; font-size: 0.9rem; text-transform: uppercase; letter-spacing: 1px; }}
                .section {{
                    margin-bottom: 3rem; background: #ffffff; padding: 1.5rem;
                    border-radius: 8px; border: 1px solid #e9ecef;
                }}
                .treemap-container {{ width: 100%; height: 500px; border: 1px solid #e9ecef; border-radius: 8px; }}
                .treemap-tile {{ cursor: pointer; stroke: #fff; stroke-width: 1.5px; }}
                .treemap-title {{ font-size: 12px; fill: #333; pointer-events: none; }}
                .treemap-subtitle {{ font-size: 10px; fill: #666; pointer-events: none; }}
                .risk-safe {{ fill: #28a745; }}
                .risk-low {{ fill: #ffc107; }}
                .risk-moderate {{ fill: #fd7e14; }}
                .risk-high {{ fill: #dc3545; }}
                .risk-unknown {{ fill: #6c757d; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
                th {{ text-align: left; padding: 8px; background: #f8f9fa; border-bottom: 2px solid #dee2e6; }}
                td {{ padding: 8px; border-bottom: 1px solid #dee2e6; }}
                tr:hover {{ background: #f5f7fa; }}
                ul {{ list-style: none; padding: 0; }}
                li {{ margin-bottom: 8px; padding: 8px; background: #f8f9fa; border-radius: 4px; }}
                .legend {{ display: flex; gap: 1rem; margin-bottom: 1rem; flex-wrap: wrap; }}
                .legend-item {{ display: flex; align-items: center; gap: 0.5rem; }}
                .legend-color {{ width: 16px; height: 16px; border-radius: 3px; }}
                .filter-btn {{
                    padding: 0.4rem 0.8rem; margin: 0.2rem; border: 1px solid #ddd;
                    border-radius: 4px; background: white; cursor: pointer;
                }}
                .filter-btn.active {{ background: #007bff; color: white; border-color: #007bff; }}
                .filter-btn:hover {{ background: #f8f9fa; }}
                .badge {{ color: white; padding: 2px 6px; border-radius: 4px; font-size: 0.8em; }}
                .num {{ text-align: right; }}
                .bar {{ display: inline-block; width: 120px; height: 8px; background: #e9ecef;
                    border-radius: 4px; overflow: hidden; vertical-align: middle; margin-right: 8px; }}
                .bar span {{ display: block; height: 100%; background: #007bff; }}
                .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }}
                @media (max-width: 800px) {{ .grid {{ grid-template-columns: 1fr; }} }}
            </style>
        </head>
        <body>
            <h1>DevClean Audit Report</h1>
            <p>Generated on {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")} ·
               Scan duration {summary.scan_duration_seconds:.2f}s ·
               Reclaimable {reclaimable_percent:.1f}% of scanned size</p>

            <div class="summary-card">
                <div class="stat-box">
                    <div class="stat-value">{summary.total_items}</div>
                    <div class="stat-label">Items Found</div>
                </div>
                <div class="stat-box">
                    <div class="stat-value">{self._format_bytes(summary.total_size_bytes)}</div>
                    <div class="stat-label">Total Size Scanned</div>
                </div>
                <div class="stat-box">
                    <div class="stat-value" style="color: #28a745;">{self._format_bytes(total_freed_est)}</div>
                    <div class="stat-label">Potential Reclaim</div>
                </div>
            </div>

            <div class="section">
                <h2>Storage Treemap</h2>
                <p>Each rectangle represents a file or directory, sized by bytes. Colors indicate risk level.</p>
                <div class="legend" id="treemap-legend"></div>
                <div class="filter-controls" style="margin-bottom: 1rem;">
                    <button class="filter-btn active" data-risk="all">All</button>
                    <button class="filter-btn" data-risk="SAFE">Safe</button>
                    <button class="filter-btn" data-risk="LOW">Low</button>
                    <button class="filter-btn" data-risk="MODERATE">Moderate</button>
                    <button class="filter-btn" data-risk="HIGH">High</button>
                </div>
                <div class="treemap-container" id="treemap"></div>
            </div>

            <div class="section">
                <h2>Insights</h2>
                {insights_html}
            </div>

            <div class="section">
                <h2>Breakdowns</h2>
                <div class="grid">
                    <div>
                        <h3>By Risk</h3>
                        <table><tr><th>Risk</th><th class="num">Items</th><th class="num">Size</th><th>Share</th></tr>
                        {risk_html}</table>
                    </div>
                    <div>
                        <h3>By Category</h3>
                        <table><tr><th>Category</th><th class="num">Items</th>
                        <th class="num">Size</th><th class="num">Reclaimable</th><th>Share</th></tr>
                        {category_html}</table>
                    </div>
                </div>
                <h3>Top Findings</h3>
                <table><tr><th>#</th><th>Item</th><th>Category</th><th>Risk</th>
                <th class="num">Size</th><th>Reclaimable</th></tr>
                {top_html}</table>
                <h3>Analyzer Statistics</h3>
                <table><tr><th>Analyzer</th><th class="num">Items</th><th class="num">Size</th>
                <th class="num">Duration</th><th>Status</th></tr>
                {analyzer_html}</table>
            </div>

            <div class="section">
                <h2>Cleanup Preview</h2>
                {plan_html}
            </div>

            <div class="section">
                <h2>Detailed Findings</h2>
                {findings_html}
            </div>

            <script>
                const treemapData = {treemap_data};

                const width = document.getElementById('treemap').clientWidth || 900;
                const height = 500;

                const riskColors = {{
                    SAFE: "#28a745",
                    LOW: "#ffc107",
                    MODERATE: "#fd7e14",
                    HIGH: "#dc3545",
                    UNKNOWN: "#6c757d"
                }};

                // Build hierarchy for treemap
                const root = d3.hierarchy({{children: treemapData}})
                    .sum(d => d.size)
                    .sort((a, b) => b.value - a.value);

                // Create treemap layout
                const treemapLayout = d3.treemap()
                    .size([width, height])
                    .padding(2)
                    .round(true);

                treemapLayout(root);

                const svg = d3.select("#treemap")
                    .append("svg")
                    .attr("width", width)
                    .attr("height", height)
                    .attr("viewBox", [0, 0, width, height])
                    .style("font", "10px sans-serif");

                const leaves = root.leaves();

                // Legend
                const legend = d3.select("#treemap-legend");
                const risks = ["SAFE", "LOW", "MODERATE", "HIGH", "UNKNOWN"];
                risks.forEach(risk => {{
                    const item = legend.append("div").attr("class", "legend-item");
                    item.append("div")
                        .attr("class", "legend-color")
                        .style("background-color", riskColors[risk]);
                    item.append("span").text(risk);
                }});

                // Draw tiles
                const tile = svg.selectAll("g")
                    .data(leaves)
                    .join("g")
                    .attr("transform", d => `{{${{d.x0}},${{d.y0}}}}`);

                tile.append("rect")
                    .attr("id", d => d.data.name.replace(/[^a-zA-Z0-9]/g, "_"))
                    .attr("width", d => d.x1 - d.x0)
                    .attr("height", d => d.y1 - d.y0)
                    .attr("class", d => "treemap-tile risk-" + d.data.risk.toLowerCase())
                    .style("fill", d => riskColors[d.data.risk]);

                tile.append("text")
                    .attr("class", "treemap-title")
                    .attr("x", 4)
                    .attr("y", 14)
                    .text(d => d.data.name)
                    .each(function(d) {{
                        // Only show text if tile is large enough
                        if (d.x1 - d.x0 < 40 || d.y1 - d.y0 < 20) {{
                            d3.select(this).remove();
                        }}
                    }});

                tile.append("text")
                    .attr("class", "treemap-subtitle")
                    .attr("x", 4)
                    .attr("y", 26)
                    .text(d => d.data.size > 0 ? d3.format(".2s")(d.data.size) + "B" : "")
                    .each(function(d) {{
                        if (d.x1 - d.x0 < 60 || d.y1 - d.y0 < 20) {{
                            d3.select(this).remove();
                        }}
                    }});

                // Filter interaction
                document.querySelectorAll('.filter-btn').forEach(btn => {{
                    btn.addEventListener('click', function() {{
                        document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
                        this.classList.add('active');
                        const risk = this.dataset.risk;
                        svg.selectAll('.treemap-tile')
                            .style('opacity', d => risk === 'all' || d.data.risk === risk ? 1 : 0.15);
                    }});
                }});
            </script>
        </body>
        </html>
        """
        return html
