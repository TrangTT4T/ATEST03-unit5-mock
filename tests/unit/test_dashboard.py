"""The quality dashboard: history kept and capped, numbers right, page safe to publish."""

import json
from pathlib import Path

from swaglabs import dashboard
from swaglabs.dashboard import HISTORY_LIMIT, TREND_LABEL, build, history_entry, load_runs, updated_history

BUDGETS = "[budgets]\nlogin = 2500\nsort = 2000\n"


def _job(
    folder: Path,
    label: str,
    statuses: dict[str, str],
    outcomes: dict[str, int],
    *,
    defects: list[str] | None = None,
    flaky: dict[str, str] | None = None,
    timings: list[tuple[str, float]] | None = None,
    name: str | None = None,
) -> None:
    job = folder / (name or label)
    job.mkdir(parents=True)
    rows = [{"id": r, "title": f"title {r}", "status": s} for r, s in statuses.items()]
    trace = {"label": label, "rows": rows, "known_defects": defects or [], "flaky": flaky or {}}
    (job / "traceability.json").write_text(json.dumps(trace), encoding="utf-8")
    (job / "run.json").write_text(json.dumps({"outcomes": outcomes}), encoding="utf-8")
    samples = [
        {"action": a, "duration_ms": ms, "network_busy_ms": 0, "requests": 0} for a, ms in timings or []
    ]
    (job / "perf.json").write_text(json.dumps({"measurements": samples}), encoding="utf-8")


def _reports(tmp_path: Path) -> Path:
    reports = tmp_path / "all-reports"
    _job(
        reports,
        TREND_LABEL,
        {"REQ-1": "PASS", "REQ-2": "KNOWN DEFECT"},
        {"passed": 40, "known-defect": 1},
        defects=["SL-12"],
        timings=[("login", 180.0), ("sort", 30.0)],
    )
    _job(
        reports,
        "problem-user-chromium",
        {"REQ-1": "FAIL", "REQ-2": "FLAKY"},
        {"passed": 20, "failed": 1, "flaky": 1, "known-defect": 3},
        flaky={"t": "TimeoutError"},
        defects=["SL-01", "SL-12"],
    )
    return reports


def test_a_history_entry_sums_every_job(tmp_path: Path) -> None:
    runs = load_runs(_reports(tmp_path))
    entry = history_entry(runs, {"login": 2500}, {"date": "d", "event": "schedule", "sha": "abcdef123"})
    assert entry["outcomes"] == {"passed": 60, "known-defect": 4, "flaky": 1, "failed": 1}
    assert entry["failing_jobs"] == ["problem-user-chromium"]
    assert entry["flaky_jobs"] == ["problem-user-chromium"]
    assert entry["known_defects"] == ["SL-01", "SL-12"]
    assert entry["timings"] == {"login": 180, "sort": 30}  # from the reference job only
    assert entry["sha"] == "abcdef1"


def test_history_keeps_the_newest_runs() -> None:
    history = [{"date": str(i)} for i in range(HISTORY_LIMIT)]
    updated = updated_history(history, {"date": "new"})
    assert len(updated) == HISTORY_LIMIT
    assert updated[0]["date"] == "1"
    assert updated[-1]["date"] == "new"


def test_build_writes_the_page_and_the_history(tmp_path: Path) -> None:
    reports = _reports(tmp_path)
    budgets = tmp_path / "perf-budgets.toml"
    budgets.write_text(BUDGETS, encoding="utf-8")
    previous = tmp_path / "history.json"
    previous.write_text(
        json.dumps([{"date": "earlier", "outcomes": {"passed": 1}, "timings": {"login": 900}}])
    )
    environ = {
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_RUN_ID": "42",
        "GITHUB_SHA": "1234567890",
        "GITHUB_EVENT_NAME": "schedule",
    }
    page = build(reports, previous, budgets, tmp_path / "site", environ)
    history = json.loads((tmp_path / "site" / "history.json").read_text(encoding="utf-8"))
    assert history[0]["date"] == "earlier"
    assert history[-1]["run_url"] == "https://github.com/owner/repo/actions/runs/42"
    text = page.read_text(encoding="utf-8")
    for expected in ("Quality matrix", "problem-user-chromium", "KNOWN DEFECT", "FLAKY", "<svg", "budget"):
        assert expected in text
    assert "https://github.com/owner/repo/commit/1234567" in text


def test_a_missing_history_starts_a_new_one(tmp_path: Path) -> None:
    budgets = tmp_path / "perf-budgets.toml"
    budgets.write_text(BUDGETS, encoding="utf-8")
    build(_reports(tmp_path), tmp_path / "absent.json", budgets, tmp_path / "site", {})
    assert len(json.loads((tmp_path / "site" / "history.json").read_text(encoding="utf-8"))) == 1


def test_text_from_reports_is_escaped(tmp_path: Path) -> None:
    reports = tmp_path / "all-reports"
    _job(reports, "<script>alert(1)</script>", {"REQ-1": "PASS"}, {"passed": 1}, name="evil")
    runs = load_runs(reports)
    page = dashboard.render(runs, [history_entry(runs, {}, {})], {}, {})
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_nice_axis_maximum() -> None:
    assert [dashboard._nice_max(v) for v in (0, 7, 12, 230, 2600)] == [1.0, 10.0, 20.0, 250.0, 5000.0]
