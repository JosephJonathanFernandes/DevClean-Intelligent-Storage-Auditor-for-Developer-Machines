from collections.abc import Iterable
from datetime import datetime

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.cleanup_plan import CleanupPlan
from devclean.domain.entities.scan_result import ScanResult
from devclean.domain.enums.risk_level import RiskLevel


class HTMLReportGenerator:
    """Generates a dedicated HTML report from audit results with treemap visualization."""

    def _format_bytes(self, size_bytes: int) -> str:
        size = float(size_bytes)
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} PB"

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
        return json.dumps(nodes)

    def generate(self, result: ScanResult, plan: CleanupPlan | None = None) -> str:
        summary = result.report.summary
        total_freed_est = plan.estimated_reclaimable_bytes if plan else summary.reclaimable_size_bytes

        # Build Findings HTML
        findings_html = "<ul>"
        for item in result.report.items:
            color = self._risk_color(item.risk_level)
            findings_html += f"""
                <li style="margin-bottom: 8px;">
                    <strong>{item.description}</strong> ({self._format_bytes(item.size_bytes)})
                    <span style="color: white; background-color: {color}; padding: 2px 6px;
                        border-radius: 4px; font-size: 0.8em; margin-left: 8px;">
                        {item.risk_level.name}
                    </span><br>
                    <small style="color: #666;">{item.path}</small>
                </li>
            """
        findings_html += "</ul>"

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
                operation = action.decision.recommendation.operation.name.replace("_", " ").capitalize()
                description = action.decision.item.description
                size_str = self._format_bytes(action.decision.item.size_bytes)
                rollback = action.decision.recommendation.rollback.name.replace("_", " ").capitalize()
                plan_html += f"""
                    <tr style='border-bottom: 1px solid #dee2e6;'>
                        <td style='padding: 8px;'>{operation} {description}</td>
                        <td style='text-align: right; padding: 8px;'>{size_str}</td>
                        <td style='padding: 8px;'>{rollback}</td>
                    </tr>
                """
            plan_html += "</table>"
        else:
            plan_html = "<p>No cleanup plan generated.</p>"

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
            </style>
        </head>
        <body>
            <h1>DevClean Audit Report</h1>
            <p>Generated on {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>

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
