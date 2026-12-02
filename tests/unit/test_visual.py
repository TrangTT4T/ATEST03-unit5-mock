"""Visual comparison: tolerant to anti-aliasing noise, strict about real changes."""

import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from swaglabs.visual import BASELINES, DIFF_COLOUR, MissingBaselineError, VisualCheck, compare


def png(*, draw: bool = False, size: tuple[int, int] = (200, 100), dot: bool = False) -> bytes:
    image = Image.new("RGB", size, "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((10, 10, 60, 40), fill="black")  # the "page"
    if draw:
        pen.rectangle((100, 20, 190, 90), fill="red")  # a moved button, a wrong picture ...
    if dot:
        image.putpixel((30, 50), (200, 200, 200))  # one anti-aliased pixel
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_the_same_page_matches() -> None:
    diff = compare("login", png(), png())
    assert diff.matches
    assert diff.changed == 0


def test_one_pixel_of_anti_aliasing_is_tolerated() -> None:
    assert compare("login", png(dot=True), png()).matches


def test_a_real_change_fails_and_is_marked_in_the_diff_image() -> None:
    diff = compare("cart", png(draw=True), png())
    assert not diff.matches
    assert diff.changed > 0.3
    assert "cart: " in diff.describe()
    marked = Image.open(io.BytesIO(diff.diff_png)).convert("RGB")
    assert marked.getpixel((150, 50)) == DIFF_COLOUR
    assert marked.getpixel((5, 95)) != DIFF_COLOUR  # unchanged areas are only faded


def test_a_different_page_size_fails() -> None:
    diff = compare("products", png(size=(200, 120)), png())
    assert not diff.same_size
    assert not diff.matches
    assert "page size" in diff.describe()


def test_approving_saves_a_candidate_and_compares_nothing(tmp_path: Path) -> None:
    check = VisualCheck(tmp_path, tmp_path / "reports", "chromium", approve=True)
    assert check.compare_with_baseline("login", png()) is None
    assert (tmp_path / "reports" / BASELINES / "chromium" / "login.png").read_bytes() == png()
    assert not (tmp_path / BASELINES).exists()  # the repository's baselines are never touched


def test_a_mismatch_leaves_actual_baseline_and_diff_as_evidence(tmp_path: Path) -> None:
    check = VisualCheck(tmp_path, tmp_path / "reports", "webkit")
    check.baseline("cart").parent.mkdir(parents=True)
    check.baseline("cart").write_bytes(png())
    assert check.target_approved
    diff = check.compare_with_baseline("cart", png(draw=True))
    assert diff is not None
    assert not diff.matches
    evidence = tmp_path / "reports" / "visual" / "webkit"
    assert sorted(p.name for p in evidence.iterdir()) == [
        "cart-actual.png",
        "cart-baseline.png",
        "cart-diff.png",
    ]


def test_a_missing_baseline_is_a_set_up_gap_not_a_defect(tmp_path: Path) -> None:
    check = VisualCheck(tmp_path, tmp_path / "reports", "firefox")
    assert not check.target_approved
    with pytest.raises(MissingBaselineError, match="--approve-visual") as error:
        check.compare_with_baseline("login", png())
    assert not isinstance(error.value, AssertionError)  # a strict xfail must never swallow it
