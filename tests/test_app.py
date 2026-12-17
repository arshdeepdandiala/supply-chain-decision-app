"""Smoke tests: every page renders without an exception, and its controls work."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PAGES = Path(__file__).resolve().parents[1] / "app" / "steps"


@pytest.mark.parametrize("page", sorted(p.name for p in PAGES.glob("*.py")))
def test_page_renders(page: str) -> None:
    at = AppTest.from_file(str(PAGES / page), default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.title, "every page has a title"


def test_overview_shows_four_steps_and_passing_contracts() -> None:
    at = AppTest.from_file(str(PAGES / "overview.py"), default_timeout=60).run()
    assert [s.value for s in at.subheader][:4] == [
        "Forecast",
        "Inventory policy",
        "Sourcing",
        "Production",
    ]
    assert sum("passes" in m.value for m in at.markdown) == 4


def test_forecast_item_picker() -> None:
    at = AppTest.from_file(str(PAGES / "forecast.py"), default_timeout=60).run()
    at.selectbox[0].select(at.selectbox[0].options[-1]).run()
    assert not at.exception


def test_inventory_service_slider_changes_stock() -> None:
    at = AppTest.from_file(str(PAGES / "inventory.py"), default_timeout=60).run()
    before = at.metric[-2].value
    at.select_slider[0].set_value(0.99).run()
    assert not at.exception
    assert at.metric[-2].value != before


def test_sourcing_resolve_button() -> None:
    at = AppTest.from_file(str(PAGES / "sourcing.py"), default_timeout=120).run()
    at.select_slider[1].set_value(30)
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert any("Solved in" in c.value for c in at.caption)


def test_scenario_page_lists_presets() -> None:
    at = AppTest.from_file(str(PAGES / "scenarios.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.radio[0].options) == 5
