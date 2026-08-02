from __future__ import annotations

import html
import json
from pathlib import Path

from app.evaluation.models import EvaluationReport


def write_json_report(report: EvaluationReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def write_html_report(report: EvaluationReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    failed = (
        "".join(
            "<tr>"
            f"<td>{html.escape(str(item.get('example_id', '')))}</td>"
            f"<td>{html.escape(str(item.get('category', '')))}</td>"
            f"<td>{html.escape(', '.join(item.get('failures', [])))}</td>"
            "</tr>"
            for item in report.failed_examples
        )
        or "<tr><td colspan='3'>No failed examples</td></tr>"
    )
    metrics = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{value:.4f}</td></tr>"
        for name, value in sorted(report.metrics.items())
    )
    thresholds = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('metric')))}</td>"
        f"<td>{html.escape(str(item.get('severity')))}</td>"
        f"<td>{'PASS' if item.get('passed') else 'FAIL'}</td>"
        f"<td>{html.escape(str(item.get('reason')))}</td>"
        "</tr>"
        for item in report.thresholds.get("results", [])
    )
    safe_config = html.escape(json.dumps(report.configuration, indent=2))
    document = (  # noqa: E501
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>PolicyLens RAG Evaluation</title>
<style>
body{{font-family:system-ui;margin:2rem;color:#172033}}
.pass{{color:#087f5b}} .fail{{color:#c92a2a}}
table{{border-collapse:collapse;width:100%;margin:1rem 0}}
th,td{{border:1px solid #dbe2ea;padding:.55rem;text-align:left}}
code,pre{{background:#f4f6f8;padding:.75rem;white-space:pre-wrap}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem}}
.card{{padding:1rem;border:1px solid #dbe2ea;border-radius:.75rem}}
</style></head><body>
<h1>PolicyLens AI RAG evaluation</h1>
<p class="{"pass" if report.status == "passed" else "fail"}">
<strong>{report.status.upper()}</strong></p>
<div class="grid"><div class="card">Run<br><strong>{html.escape(report.run_id)}</strong></div>
<div class="card">Dataset<br><strong>{html.escape(report.dataset_version)}</strong></div>
<div class="card">Suite<br><strong>{html.escape(report.suite)}</strong></div></div>
<h2>Metrics</h2><table><tr><th>Metric</th><th>Value</th></tr>{metrics}</table>
<h2>Thresholds and baseline</h2><table>
<tr><th>Metric</th><th>Severity</th><th>Status</th><th>Reason</th></tr>
{thresholds}</table>
<pre>{html.escape(json.dumps(report.baseline_comparison, indent=2))}</pre>
<h2>Failed examples</h2><table>
<tr><th>ID</th><th>Category</th><th>Failures</th></tr>{failed}</table>
<h2>Reproducibility configuration</h2><pre>{safe_config}</pre>
<p>Heuristic and model-judge scores are diagnostic signals, not guarantees of correctness.</p>
</body></html>"""
    )
    path.write_text(document, encoding="utf-8")
    return path
