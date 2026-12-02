"""Quality dashboard: one static page for GitHub Pages, built from every CI job's reports.

    python -m swaglabs.dashboard --reports all-reports --history history.json --out site

``all-reports/<label>/`` holds one job's ``traceability.json``, ``run.json`` and ``perf.json``
(the ``reports-*`` artifacts). ``history.json`` is the previous page's history (fetched from the
published site, empty on the first run); this run is added and the last ``HISTORY_LIMIT`` runs
are kept. The page shows the latest quality matrix, the latest timings against their budgets,
and the history: outcomes per run and the timing trend of the standard user on Chromium.

Pure functions plus file handling, unit-tested; no third-party package, so the CI job needs
only Python. Charts are inline SVG with native tooltips; every chart has a table next to it.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from swaglabs.perf import Measurement, load_budgets, summarise

HISTORY_LIMIT = 60
TREND_LABEL = "standard-user-chromium"  # the reference run whose timings the trend follows
OUTCOMES = ("passed", "known-defect", "flaky", "failed")  # stacked in this order, bottom up
OUTCOME_NAMES = {"passed": "Passed", "known-defect": "Known defect", "flaky": "Flaky", "failed": "Failed"}
OUTCOME_ROLE = {"passed": "good", "known-defect": "serious", "flaky": "warning", "failed": "critical"}
# Status -> (colour role, icon). The icon and the word carry the meaning; colour only supports them.
STATUS = {
    "PASS": ("good", "✓"),
    "KNOWN DEFECT": ("serious", "◆"),
    "FLAKY": ("warning", "~"),
    "FAIL": ("critical", "✗"),
    "NOT COVERED": ("critical", "!"),
    "MANUAL": ("neutral", "\u2013"),  # en dash
    "NOT RUN": ("neutral", "·"),
}


@dataclass(frozen=True)
class RunReport:
    """One CI job: one persona on one browser target."""

    label: str
    traceability: Mapping[str, Any]
    record: Mapping[str, Any]
    measurements: tuple[Measurement, ...]

    @property
    def statuses(self) -> dict[str, str]:
        return {row["id"]: row["status"] for row in self.traceability["rows"]}

    @property
    def outcomes(self) -> dict[str, int]:
        return {k: int(v) for k, v in self.record.get("outcomes", {}).items()}


def load_runs(folder: Path) -> list[RunReport]:
    """Every ``<folder>/<job>/traceability.json`` with its run record and timings, sorted by label."""
    runs = []
    for trace_file in sorted(folder.glob("*/traceability.json")):
        job = trace_file.parent
        traceability = json.loads(trace_file.read_text(encoding="utf-8"))
        record = _read_json(job / "run.json", {})
        perf = _read_json(job / "perf.json", {"measurements": []})
        measurements = tuple(Measurement.from_dict(m) for m in perf.get("measurements", []))
        runs.append(RunReport(str(traceability["label"]), traceability, record, measurements))
    return sorted(runs, key=lambda run: run.label)


def _read_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def history_entry(
    runs: Sequence[RunReport], budgets: Mapping[str, float], meta: Mapping[str, str]
) -> dict[str, Any]:
    """This run in a few numbers: outcomes summed over every job, problem jobs, reference timings."""
    totals = dict.fromkeys(OUTCOMES, 0)
    for run in runs:
        for outcome in OUTCOMES:
            totals[outcome] += run.outcomes.get(outcome, 0)
    reference = next((run for run in runs if run.label == TREND_LABEL), None)
    timings = {}
    if reference is not None:
        timings = {s.action: round(s.p95_ms) for s in summarise(reference.measurements, budgets)}
    return {
        "date": meta.get("date", ""),
        "event": meta.get("event", ""),
        "sha": meta.get("sha", "")[:7],
        "run_url": meta.get("run_url", ""),
        "jobs": len(runs),
        "outcomes": totals,
        "failing_jobs": [run.label for run in runs if "FAIL" in run.statuses.values()],
        "flaky_jobs": [run.label for run in runs if run.traceability.get("flaky")],
        "known_defects": sorted({d for run in runs for d in run.traceability.get("known_defects", [])}),
        "timings": timings,
    }


def updated_history(history: Sequence[Mapping[str, Any]], entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The previous history plus this run, oldest first, at most ``HISTORY_LIMIT`` runs."""
    return [*(dict(item) for item in history), dict(entry)][-HISTORY_LIMIT:]


# --------------------------------------------------------------------------- page
def render(
    runs: Sequence[RunReport],
    history: Sequence[Mapping[str, Any]],
    budgets: Mapping[str, float],
    meta: Mapping[str, str],
) -> str:
    latest = history[-1] if history else history_entry(runs, budgets, meta)
    body = "\n".join(
        [
            _header(latest, meta),
            _tiles(runs, latest),
            _section("Quality matrix - latest run", _matrix(runs), _MATRIX_NOTE),
            _section("Response times - latest run (p95, ms)", _timings(runs, budgets), _TIMINGS_NOTE),
            _section("History - outcomes per run", _outcome_history(history), _HISTORY_NOTE),
            _section(
                f"History - response times of {TREND_LABEL} (p95, ms)", _timing_trends(history, budgets), ""
            ),
        ]
    )
    return _PAGE.format(title="Swag Labs quality", body=body)


def _escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def _header(latest: Mapping[str, Any], meta: Mapping[str, str]) -> str:
    repo = meta.get("repository_url", "")
    commit = latest.get("sha", "")
    commit_html = (
        f'<a href="{_escape(repo)}/commit/{_escape(commit)}">{_escape(commit)}</a>'
        if repo and commit
        else _escape(commit)
    )
    run_html = (
        f' &middot; <a href="{_escape(latest["run_url"])}">workflow run</a>' if latest.get("run_url") else ""
    )
    return (
        "<header><h1>Swag Labs quality dashboard</h1>"
        f'<p class="sub">Latest run {_escape(latest.get("date", ""))} '
        f"&middot; {_escape(latest.get('event', ''))} "
        f"&middot; commit {commit_html}{run_html} &middot; ATEST03 Unit 5 mock project</p></header>"
    )


def _tiles(runs: Sequence[RunReport], latest: Mapping[str, Any]) -> str:
    requirements = sorted({req for run in runs for req in run.statuses})
    holding = [
        r for r in requirements if all(run.statuses.get(r) in {"PASS", "MANUAL", "NOT RUN"} for run in runs)
    ]
    tiles = [
        ("Jobs (persona x browser)", str(len(runs)), ""),
        ("Requirements met in every job", f"{len(holding)} / {len(requirements)}", ""),
        ("Jobs with unexpected failures", str(len(latest.get("failing_jobs", []))), "critical"),
        ("Jobs with flaky tests", str(len(latest.get("flaky_jobs", []))), "warning"),
        ("Known defects reproduced", str(len(latest.get("known_defects", []))), ""),
    ]
    cells = "".join(
        f'<div class="tile"><div class="tile-label">{_escape(label)}</div>'
        f'<div class="tile-value{_emphasis(role, value)}">{_escape(value)}</div></div>'
        for label, value, role in tiles
    )
    return f'<section class="tiles">{cells}</section>'


def _emphasis(role: str, value: str) -> str:
    """A problem tile is emphasised only when it counts something (``0`` stays plain)."""
    return f" is-{role}" if role and value != "0" else ""


def _section(title: str, content: str, note: str) -> str:
    note_html = f'<p class="note">{note}</p>' if note else ""
    return f"<section><h2>{_escape(title)}</h2>{note_html}{content}</section>"


def _status_pill(status: str) -> str:
    role, icon = STATUS.get(status, ("neutral", "?"))
    return f'<span class="pill {role}"><span aria-hidden="true">{icon}</span> {_escape(status)}</span>'


def _matrix(runs: Sequence[RunReport]) -> str:
    if not runs:
        return '<p class="note">No job reports in this run.</p>'
    titles: dict[str, str] = {}
    for run in runs:
        for row in run.traceability["rows"]:
            titles.setdefault(row["id"], row["title"])
    head = "".join(f'<th scope="col">{_escape(run.label)}</th>' for run in runs)
    rows = []
    for req_id in sorted(titles):
        cells = "".join(f"<td>{_status_pill(run.statuses.get(req_id, 'NOT RUN'))}</td>" for run in runs)
        rows.append(
            f'<tr><th scope="row"><b>{_escape(req_id)}</b> {_escape(titles[req_id])}</th>{cells}</tr>'
        )
    return _table(f'<tr><th scope="col">Requirement</th>{head}</tr>', rows)


def _timings(runs: Sequence[RunReport], budgets: Mapping[str, float]) -> str:
    stats = {run.label: {s.action: s for s in summarise(run.measurements, budgets)} for run in runs}
    actions = sorted({action for per_run in stats.values() for action in per_run} | set(budgets))
    if not actions:
        return '<p class="note">No timings in this run.</p>'
    head = "".join(f'<th scope="col" class="num">{_escape(run.label)}</th>' for run in runs)
    rows = []
    for action in actions:
        budget = budgets.get(action)
        cells = []
        for run in runs:
            stat = stats[run.label].get(action)
            if stat is None:
                cells.append('<td class="num muted">-</td>')
            elif stat.within_budget is False:
                cells.append(
                    f'<td class="num over"><span aria-hidden="true">✗</span> {stat.p95_ms:,.0f}</td>'
                )
            else:
                cells.append(f'<td class="num">{stat.p95_ms:,.0f}</td>')
        budget_cell = f"{budget:,.0f}" if budget is not None else "-"
        rows.append(
            f'<tr><th scope="row">{_escape(action)}</th>'
            f'<td class="num">{budget_cell}</td>{"".join(cells)}</tr>'
        )
    return _table(f'<tr><th scope="col">Action</th><th scope="col" class="num">Budget</th>{head}</tr>', rows)


def _table(head: str, rows: Iterable[str]) -> str:
    return f'<div class="scroll"><table><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table></div>'


def _outcome_history(history: Sequence[Mapping[str, Any]]) -> str:
    if not history:
        return '<p class="note">No history yet.</p>'
    chart = _stacked_bars(history)
    rows = []
    for entry in reversed(history):
        o = entry.get("outcomes", {})
        link = entry.get("run_url")
        date = (
            f'<a href="{_escape(link)}">{_escape(entry.get("date", ""))}</a>'
            if link
            else _escape(entry.get("date", ""))
        )
        verdict = "FAIL" if entry.get("failing_jobs") else ("FLAKY" if entry.get("flaky_jobs") else "PASS")
        cells = "".join(f'<td class="num">{int(o.get(k, 0))}</td>' for k in OUTCOMES)
        rows.append(
            f'<tr><th scope="row">{date}</th><td>{_escape(entry.get("event", ""))}</td>'
            f"<td><code>{_escape(entry.get('sha', ''))}</code></td>{cells}"
            f"<td>{_status_pill(verdict)}</td></tr>"
        )
    head = (
        '<tr><th scope="col">Run</th><th scope="col">Event</th><th scope="col">Commit</th>'
        + "".join(f'<th scope="col" class="num">{_escape(OUTCOME_NAMES[k])}</th>' for k in OUTCOMES)
        + '<th scope="col">Verdict</th></tr>'
    )
    return chart + _table(head, rows)


def _stacked_bars(history: Sequence[Mapping[str, Any]]) -> str:
    """Outcomes per run as stacked bars (status colours, legend, a tooltip per segment)."""
    width, height, left, bottom, top = 720, 220, 44, 28, 12
    plot_w, plot_h = width - left - 8, height - top - bottom
    totals = [sum(int(e.get("outcomes", {}).get(k, 0)) for k in OUTCOMES) for e in history]
    peak = _nice_max(max(totals, default=1))
    slot = plot_w / max(len(history), 1)
    bar = max(min(slot * 0.6, 28.0), 3.0)
    parts = _y_axis(left, top, plot_w, plot_h, peak, ticks=4)
    for i, entry in enumerate(history):
        x = left + i * slot + (slot - bar) / 2
        y = float(top + plot_h)
        outcomes = entry.get("outcomes", {})
        stacked = [(k, int(outcomes.get(k, 0))) for k in OUTCOMES if int(outcomes.get(k, 0))]
        for n, (outcome, count) in enumerate(stacked):
            h = plot_h * count / peak
            gap = 2 if n < len(stacked) - 1 else 0  # a surface gap between stacked segments
            tip = f"{entry.get('date', '')} - {OUTCOME_NAMES[outcome]}: {count}"
            radius = 4 if n == len(stacked) - 1 else 0
            shape = _bar_path(x, y - h + gap, bar, h - gap, radius)
            parts.append(
                f'<path class="fill-{OUTCOME_ROLE[outcome]}" d="{shape}"><title>{_escape(tip)}</title></path>'
            )
            y -= h
    parts += _x_labels(history, left, slot, top + plot_h)
    legend = "".join(
        f'<span class="key"><span class="swatch fill-{OUTCOME_ROLE[k]}"></span>'
        f"{_escape(OUTCOME_NAMES[k])}</span>"
        for k in OUTCOMES
    )
    svg = (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Test outcomes per run, '
        f'{len(history)} runs; the table below has the numbers">{"".join(parts)}</svg>'
    )
    return f'<div class="chart"><div class="legend">{legend}</div><div class="scroll">{svg}</div></div>'


def _timing_trends(history: Sequence[Mapping[str, Any]], budgets: Mapping[str, float]) -> str:
    """Small multiples, one per action: p95 over the runs, the budget as a dashed line."""
    actions = sorted({a for entry in history for a in entry.get("timings", {})})
    if not actions:
        return f'<p class="note">No timings of {_escape(TREND_LABEL)} yet.</p>'
    charts = "".join(_sparkline(action, history, budgets.get(action)) for action in actions)
    return f'<div class="multiples">{charts}</div>'


def _sparkline(action: str, history: Sequence[Mapping[str, Any]], budget: float | None) -> str:
    width, height, left, top, bottom = 300, 120, 40, 10, 18
    plot_w, plot_h = width - left - 44, height - top - bottom
    points = [
        (i, float(e["timings"][action])) for i, e in enumerate(history) if action in e.get("timings", {})
    ]
    peak = _nice_max(max([v for _, v in points] + ([budget] if budget else []), default=1.0))
    step = plot_w / max(len(history) - 1, 1)

    def to_point(i: int, value: float) -> tuple[float, float]:
        return left + i * step, top + plot_h - plot_h * value / peak

    parts = _y_axis(left, top, plot_w, plot_h, peak, ticks=2)
    if budget:
        _, by = to_point(0, budget)
        parts.append(f'<line class="budget" x1="{left}" x2="{left + plot_w}" y1="{by:.1f}" y2="{by:.1f}"/>')
        parts.append(f'<text class="axis" x="{left + plot_w + 4}" y="{by + 4:.1f}">budget</text>')
    coords = [to_point(i, v) for i, v in points]
    if len(coords) > 1:
        path = " ".join(f"{'M' if n == 0 else 'L'}{x:.1f},{y:.1f}" for n, (x, y) in enumerate(coords))
        parts.append(f'<path class="line" d="{path}"/>')
    for (i, value), (x, y) in zip(points, coords, strict=True):
        tip = f"{history[i].get('date', '')}: {value:,.0f} ms"
        parts.append(
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="4"><title>{_escape(tip)}</title></circle>'
        )
        parts.append(
            f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="10"><title>{_escape(tip)}</title></circle>'
        )
    if points:
        (_, last), (lx, ly) = points[-1], coords[-1]
        parts.append(f'<text class="value" x="{lx + 8:.1f}" y="{ly + 4:.1f}">{last:,.0f}</text>')
    over = budget is not None and points and points[-1][1] > budget
    flag = ' <span class="pill critical"><span aria-hidden="true">✗</span> over budget</span>' if over else ""
    return (
        f'<figure class="small"><figcaption>{_escape(action)}{flag}</figcaption>'
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{_escape(action)}: p95 per run in ms">'
        f"{''.join(parts)}</svg></figure>"
    )


def _y_axis(left: float, top: float, plot_w: float, plot_h: float, peak: float, *, ticks: int) -> list[str]:
    parts = []
    for n in range(ticks + 1):
        value = peak * n / ticks
        y = top + plot_h - plot_h * n / ticks
        css = "baseline" if n == 0 else "grid"
        parts.append(f'<line class="{css}" x1="{left}" x2="{left + plot_w}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(
            f'<text class="axis" x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{value:,.0f}</text>'
        )
    return parts


def _x_labels(history: Sequence[Mapping[str, Any]], left: float, slot: float, y: float) -> list[str]:
    if not history:
        return []
    picks = {0, len(history) - 1}
    return [
        f'<text class="axis" x="{left + i * slot + slot / 2:.1f}" y="{y + 18:.1f}" text-anchor="middle">'
        f"{_escape(str(history[i].get('date', ''))[:10])}</text>"
        for i in sorted(picks)
    ]


def _bar_path(x: float, y: float, w: float, h: float, radius: float) -> str:
    """A bar with its top corners rounded by ``radius`` (the data end), square at the baseline."""
    h = max(h, 0.0)
    r = min(radius, w / 2, h)
    return (
        f"M{x:.1f},{y + h:.1f} L{x:.1f},{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
        f"L{x + w - r:.1f},{y:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} L{x + w:.1f},{y + h:.1f} Z"
    )


def _nice_max(value: float) -> float:
    """A round axis maximum at or above ``value`` (1, 2, 2.5 or 5 x a power of ten)."""
    if value <= 0:
        return 1.0
    magnitude = 10 ** (len(str(int(value))) - 1)
    for factor in (1, 2, 2.5, 5, 10):
        if factor * magnitude >= value:
            return float(factor * magnitude)
    return float(10 * magnitude)


_MATRIX_NOTE = (
    "One column per CI job. KNOWN DEFECT = a registered finding still reproduces (strict expected "
    "failure); FLAKY = failed, then passed on its rerun; FAIL = an unexpected failure."
)
_TIMINGS_NOTE = "From click to visible result, in a real browser, one user. Over budget is marked ✗."
_HISTORY_NOTE = "Every published run on main (pushes, nightly at 03:17 UTC, full manual runs), oldest left."

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10); --series-1: #257de0;
  --good: #0aac23; --warning: #fbb315; --serious: #f18a59; --critical: #dc3c3d; --neutral: #9c9c9c;
  --on-status: #ffffff; --on-warning: #0b0b0b; --link: #1b64be;
}}
@media (prefers-color-scheme: dark) {{
  :root:where(:not([data-theme="light"])) {{
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10); --series-1: #338ced;
    --neutral: #5c5c5c; --link: #84b9f3;
  }}
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10); --series-1: #338ced;
  --neutral: #5c5c5c; --link: #84b9f3;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--page); color: var(--text-primary);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width: 1200px; margin: 0 auto; padding: 24px 16px 48px; }}
a {{ color: var(--link); }}
h1 {{ font-size: 24px; margin: 0 0 4px; }}
h2 {{ font-size: 18px; margin: 0 0 8px; }}
.sub, .note, .axis, figcaption {{ color: var(--text-secondary); }}
.sub {{ margin: 0 0 20px; }}
.note {{ margin: 0 0 12px; font-size: 13px; }}
section {{ background: var(--surface-1); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px; margin-bottom: 16px; }}
section.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px;
  background: none; border: 0; padding: 0; }}
.tile {{ background: var(--surface-1); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }}
.tile-label {{ color: var(--text-secondary); font-size: 13px; }}
.tile-value {{ font-size: 28px; font-weight: 650; margin-top: 4px; }}
.tile-value.is-critical {{ color: var(--critical); }}
.tile-value.is-warning {{ color: var(--text-primary); text-decoration: underline wavy var(--warning); }}
.scroll {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
th, td {{ padding: 6px 8px; border-bottom: 1px solid var(--grid); text-align: left; vertical-align: middle; }}
thead th {{ color: var(--text-secondary); font-weight: 600; white-space: nowrap; }}
tbody th {{ font-weight: 400; min-width: 220px; }}
.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.muted {{ color: var(--text-secondary); }}
td.over {{ color: var(--critical); font-weight: 600; }}
.pill {{ display: inline-block; border-radius: 999px; padding: 1px 8px; font-size: 12px; font-weight: 600;
  white-space: nowrap; color: var(--on-status); }}
.pill.good {{ background: var(--good); }} .pill.serious {{ background: var(--serious); }}
.pill.critical {{ background: var(--critical); }} .pill.neutral {{ background: var(--neutral); }}
.pill.warning {{ background: var(--warning); color: var(--on-warning); }}
.chart svg, .small svg {{ width: 100%; height: auto; display: block; }}
.chart svg {{ min-width: 560px; }}
.legend {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; color: var(--text-secondary);
  margin-bottom: 6px; }}
.key {{ display: inline-flex; align-items: center; gap: 6px; }}
.swatch {{ width: 12px; height: 12px; border-radius: 3px; display: inline-block; }}
.fill-good {{ fill: var(--good); background: var(--good); }}
.fill-serious {{ fill: var(--serious); background: var(--serious); }}
.fill-warning {{ fill: var(--warning); background: var(--warning); }}
.fill-critical {{ fill: var(--critical); background: var(--critical); }}
.grid {{ stroke: var(--grid); stroke-width: 1; }}
.baseline {{ stroke: var(--axis); stroke-width: 1; }}
.budget {{ stroke: var(--text-secondary); stroke-width: 1.5; stroke-dasharray: 4 4; }}
.line {{ fill: none; stroke: var(--series-1); stroke-width: 2; stroke-linejoin: round; }}
.dot {{ fill: var(--series-1); stroke: var(--surface-1); stroke-width: 2; }}
.hit {{ fill: transparent; }}
svg text {{ font-size: 11px; fill: var(--text-secondary); }}
svg text.value {{ fill: var(--text-primary); font-weight: 600; }}
.chart {{ margin-bottom: 12px; }}
.multiples {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }}
figure.small {{ margin: 0; }}
figcaption {{ font-size: 13px; margin-bottom: 2px; }}
code {{ font-size: 12px; }}
</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""


def _meta(environ: Mapping[str, str]) -> dict[str, str]:
    server, repo, run_id = environ.get("GITHUB_SERVER_URL", ""), environ.get("GITHUB_REPOSITORY", ""), ""
    run_id = environ.get("GITHUB_RUN_ID", "")
    repository_url = f"{server}/{repo}" if server and repo else ""
    return {
        "date": datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "event": environ.get("GITHUB_EVENT_NAME", "local"),
        "sha": environ.get("GITHUB_SHA", ""),
        "repository_url": repository_url,
        "run_url": f"{repository_url}/actions/runs/{run_id}" if repository_url and run_id else "",
    }


def build(
    reports: Path, history_file: Path | None, budgets_file: Path, out: Path, environ: Mapping[str, str]
) -> Path:
    """Write ``index.html`` and ``history.json`` into ``out``; return the page's path."""
    runs = load_runs(reports)
    budgets = load_budgets(budgets_file)
    meta = _meta(environ)
    previous = _read_json(history_file, []) if history_file else []
    history = updated_history(
        previous if isinstance(previous, list) else [], history_entry(runs, budgets, meta)
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "history.json").write_text(json.dumps(history, indent=1), encoding="utf-8")
    page = out / "index.html"
    page.write_text(render(runs, history, budgets, meta), encoding="utf-8")
    return page


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reports", type=Path, required=True, help="folder with one subfolder per CI job")
    parser.add_argument("--history", type=Path, default=None, help="history.json of the published page")
    parser.add_argument("--budgets", type=Path, default=Path("perf-budgets.toml"))
    parser.add_argument("--out", type=Path, required=True, help="folder for the site")
    args = parser.parse_args(argv)
    page = build(args.reports, args.history, args.budgets, args.out, os.environ)
    sys.stdout.write(f"dashboard written to {page}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
