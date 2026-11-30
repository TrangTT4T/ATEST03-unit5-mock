"""Flaky tests: a test that failed, was run again in a fresh browser context, and then passed.

pytest-rerunfailures (``--reruns 1`` in pyproject.toml) runs every failed test once more with
new fixtures - a new browser context, so no state survives from the first try. A pass on the
second try does NOT make the test green here: it is recorded as **flaky**, a separate outcome in
the traceability matrix and the run record, with the first failure kept as evidence.
A failure on both tries is a plain failure (and now a reproducible one).

Pure logic, unit-tested; swaglabs/plugins/reporting.py feeds it the test reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

FLAKY = "flaky"
RERUN = "rerun"  # the outcome pytest-rerunfailures gives a failed try that is run again


@dataclass
class FlakyTracker:
    first_failures: dict[str, str] = field(default_factory=dict)  # test id -> first failure, one line
    flaky: dict[str, str] = field(default_factory=dict)  # test id -> that failure, for flaky tests

    def failed_once(self, nodeid: str, failure: str) -> None:
        """A try of ``nodeid`` failed and will be run again; keep the FIRST failure."""
        self.first_failures.setdefault(nodeid, first_line(failure))

    def final_outcome(self, nodeid: str, outcome: str) -> str:
        """The outcome to count for the last try: ``flaky`` when it passed after a failed try."""
        if outcome == "passed" and nodeid in self.first_failures:
            self.flaky[nodeid] = self.first_failures[nodeid]
            return FLAKY
        return outcome


def first_line(failure: str) -> str:
    """The line that says what went wrong: the first ``E   ...`` line (the exception and its
    message), else the last non-empty line."""
    lines = [line.strip() for line in failure.splitlines() if line.strip()]
    errors = [line.removeprefix("E").strip() for line in lines if line.startswith("E ")]
    text = errors[0] if errors else (lines or ["(no message)"])[-1]
    return text[:300]
