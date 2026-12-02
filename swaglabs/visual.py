"""Visual regression: compare a page with its APPROVED baseline image.

A baseline belongs to one browser target (chromium, firefox, webkit, Pixel-7): fonts and
anti-aliasing differ between engines, so one picture cannot serve them all. Baselines live in
``visual-baselines/<target>/<name>.png`` and are made in the CI image (the same fonts and
browser builds as the runs that compare against them), then reviewed and committed - see
README, "Visual baselines".

The comparison is tolerant on purpose. Both images are shrunk by ``SCALE`` first (averaging away
one-pixel anti-aliasing noise), then a pixel counts as changed when its brightness moved by more
than ``TOLERANCE`` (0-255). The page passes while at most ``MAX_CHANGED`` of its pixels changed.
A wrong product image, a moved button or different text changes far more than that.

Pure logic plus file handling, unit-tested; the screenshot comes from the page objects
(``BasePage.appearance``).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops

SCALE = 2
TOLERANCE = 40
MAX_CHANGED = 0.005  # 0.5 % of the pixels
BASELINES = "visual-baselines"
DIFF_COLOUR = (255, 0, 255)


class MissingBaselineError(RuntimeError):
    """No approved baseline for this page and target: a set-up gap, never a product defect.

    Not an AssertionError on purpose: a strict xfail of the findings register must not take a
    missing picture for the defect it expects.
    """


@dataclass(frozen=True)
class VisualDiff:
    name: str
    changed: float  # share of changed pixels, 0..1
    size_actual: tuple[int, int]
    size_baseline: tuple[int, int]
    diff_png: bytes  # the actual page, faded, with every changed pixel in magenta

    @property
    def same_size(self) -> bool:
        return self.size_actual == self.size_baseline

    @property
    def matches(self) -> bool:
        return self.same_size and self.changed <= MAX_CHANGED

    def describe(self) -> str:
        if not self.same_size:
            return f"{self.name}: page size {self.size_actual} differs from the baseline {self.size_baseline}"
        return f"{self.name}: {self.changed:.2%} of the pixels changed (allowed {MAX_CHANGED:.2%})"


def compare(name: str, actual_png: bytes, baseline_png: bytes) -> VisualDiff:
    actual = Image.open(io.BytesIO(actual_png)).convert("RGB")
    baseline = Image.open(io.BytesIO(baseline_png)).convert("RGB")
    if actual.size != baseline.size:
        return VisualDiff(name, 1.0, actual.size, baseline.size, _png(actual))
    small = (max(1, actual.width // SCALE), max(1, actual.height // SCALE))
    delta = ImageChops.difference(
        actual.resize(small, Image.Resampling.BOX), baseline.resize(small, Image.Resampling.BOX)
    )
    changed_mask = delta.convert("L").point(lambda value: 255 if value > TOLERANCE else 0)
    changed = changed_mask.histogram()[255] / (small[0] * small[1])  # the mask holds only 0 and 255
    return VisualDiff(name, changed, actual.size, baseline.size, _diff_image(actual, changed_mask))


def _diff_image(actual: Image.Image, changed_mask: Image.Image) -> bytes:
    faded = Image.blend(actual, Image.new("RGB", actual.size, (255, 255, 255)), 0.6)
    highlight = Image.new("RGB", actual.size, DIFF_COLOUR)
    faded.paste(highlight, mask=changed_mask.resize(actual.size, Image.Resampling.NEAREST))
    return _png(faded)


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@dataclass(frozen=True)
class VisualCheck:
    """Compares pages with ``<root>/visual-baselines/<target>/``; writes evidence under ``reports``.

    With ``approve=True`` nothing is compared: the page is saved as the new baseline candidate in
    ``reports/visual-baselines/<target>/`` for a human to review and commit.
    """

    root: Path
    reports: Path
    target: str
    approve: bool = False

    @property
    def target_approved(self) -> bool:
        """True once baselines exist for this target (a new target starts with none)."""
        return (self.root / BASELINES / self.target).is_dir()

    def baseline(self, name: str) -> Path:
        return self.root / BASELINES / self.target / f"{name}.png"

    def compare_with_baseline(self, name: str, actual_png: bytes) -> VisualDiff | None:
        """None when approving; otherwise the comparison (the caller asserts ``matches``)."""
        if self.approve:
            candidate = self.reports / BASELINES / self.target / f"{name}.png"
            candidate.parent.mkdir(parents=True, exist_ok=True)
            candidate.write_bytes(actual_png)
            return None
        baseline = self.baseline(name)
        if not baseline.exists():
            raise MissingBaselineError(
                f"no approved baseline {baseline.relative_to(self.root)}: run the suite with "
                "--approve-visual as standard-user on this target, review reports/visual-baselines/, "
                "and commit it (README, 'Visual baselines')"
            )
        diff = compare(name, actual_png, baseline.read_bytes())
        if not diff.matches:
            folder = self.reports / "visual" / self.target
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{name}-actual.png").write_bytes(actual_png)
            (folder / f"{name}-baseline.png").write_bytes(baseline.read_bytes())
            (folder / f"{name}-diff.png").write_bytes(diff.diff_png)
        return diff
