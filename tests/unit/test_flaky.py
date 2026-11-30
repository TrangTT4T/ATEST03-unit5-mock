from swaglabs.flaky import FLAKY, FlakyTracker, first_line


def test_a_pass_after_a_failed_try_is_flaky() -> None:
    tracker = FlakyTracker()
    tracker.failed_once("t1", "def test():\n>   assert x\nE   AssertionError: badge shows 2\n")
    tracker.failed_once("t1", "E   AssertionError: a later message")  # the FIRST failure is kept
    assert tracker.final_outcome("t1", "passed") == FLAKY
    assert tracker.flaky == {"t1": "AssertionError: badge shows 2"}


def test_without_a_failed_try_outcomes_are_unchanged() -> None:
    tracker = FlakyTracker()
    assert tracker.final_outcome("t2", "passed") == "passed"
    tracker.failed_once("t3", "boom")
    assert tracker.final_outcome("t3", "failed") == "failed"
    assert tracker.flaky == {}


def test_first_line_picks_the_error() -> None:
    assert (
        first_line("a\nE   TimeoutError: 10000 ms\nE   waiting for locator\nfile.py:3")
        == "TimeoutError: 10000 ms"
    )
    assert first_line("only text\n") == "only text"
    assert first_line("") == "(no message)"
