"""Visual regression: the page on screen against its approved baseline (swaglabs/visual.py)."""

from __future__ import annotations

import pytest
from pytest_bdd import parsers, then, when

from swaglabs.app import SwagLabs


@when(parsers.parse('I open the product page of "{name}" by its address'))
def open_product_directly(shop: SwagLabs, name: str) -> None:
    """Straight to /inventory-item.html?id=..., so a broken card link cannot decide what is shown."""
    product = shop.catalogue.by_name(name)
    shop.visit(f"/inventory-item.html?id={product.id}")
    shop.product().wait_until_loaded()


@then(parsers.parse('the "{name}" page looks as approved'))
def looks_as_approved(shop: SwagLabs, name: str) -> None:
    reason = shop.visual_check_skip_reason()
    if reason:
        pytest.skip(reason)
    diff = shop.check_appearance(name)
    if diff is None:  # --approve-visual: saved as a baseline candidate, nothing to compare
        return
    assert diff.matches, f"{diff.describe()}; actual, baseline and diff images in reports/visual/"
