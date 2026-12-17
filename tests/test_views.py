"""Each page's headline must match the number its repo's README states."""

import pytest

from decision_app import views
from decision_app.upstream import Upstream


@pytest.fixture(scope="module")
def up() -> Upstream:
    return Upstream.load()


def k(x: float) -> float:
    return round(x / 1e3, 1)


def test_forecast_matches_core1_readme(up) -> None:
    # README: "halves total cost vs today's rule ($31.4K -> $16.2K)",
    # "lifts the fill rate from 96.1% to 99.3%"
    c = views.forecast_headline(up)
    assert (k(c.baseline), k(c.model)) == (31.4, 16.2)
    assert (round(c.baseline_service, 3), round(c.model_service, 3)) == (0.961, 0.993)


def test_inventory_matches_core2_readme(up) -> None:
    # README: "94.7% fill instead of 91.9%, with 38% less inventory ($85.0K vs $136.2K)",
    # "19% lower holding cost"
    c = views.inventory_headline(up)
    assert (k(c.baseline), k(c.model)) == (136.2, 85.0)
    assert (round(c.baseline_service, 3), round(c.model_service, 3)) == (0.919, 0.947)
    assert round(c.change, 2) == -0.38
    assert round(views.inventory_holding_change(up), 2) == -0.19


def test_sourcing_matches_core3_readme(up) -> None:
    # "$8.0K more profit a quarter (+8%) ... (92.7% vs 92.4%)"; worst 5% "+$6.2K over the buyer"
    c = views.sourcing_headline(up)
    assert c.model - c.baseline == pytest.approx(8.0e3, abs=60)  # $7.95K: README rounds to $8.0K
    assert round(c.change, 2) == 0.08
    assert c.baseline_service == pytest.approx(0.924, abs=6e-4)  # 0.9235
    assert c.model_service == pytest.approx(0.927, abs=6e-4)
    # 6,259: the README truncates to $6.2K.
    assert 6.2e3 <= views.sourcing_tail_gain(up) < 6.3e3


def test_production_matches_core4_readme(up) -> None:
    # "29% less than MRP with capacity repair ($522K against $738K) ... 99.9% ... against 98.1%"
    c = views.production_headline(up)
    assert (round(c.baseline / 1e3), round(c.model / 1e3)) == (738, 522)
    assert round(c.change, 2) == -0.29
    assert (round(c.baseline_service, 3), round(c.model_service, 3)) == (0.981, 0.999)
    saving = views.production_scenarios(up)["saving"]
    assert saving.min() > 0.15 and saving.max() < 0.72  # "16-71% cheaper in every scenario"


def test_weekly_forecast_aligns_with_sales(up) -> None:
    w = views.weekly_forecast(up)
    assert len(w) == 30 * 51
    assert (w["low80"] <= w["mean"]).all() and (w["mean"] <= w["high80"]).all()
    acc = views.forecast_accuracy(up).set_index("forecast")
    assert 0.05 < acc.loc["Forecasting engine", "wape"] < 0.25
    assert 0.8 <= acc.loc["Forecasting engine", "inside_80_band"] <= 0.95


def test_dc_policy_grows_with_service(up) -> None:
    low, high = views.dc_policy(up, 0.90), views.dc_policy(up, 0.99)
    assert len(low) == 30 and low["unit_cost"].notna().all()
    assert (high["model_level"] >= low["model_level"]).all()
    assert high["model_avg_stock_value"].sum() > low["model_avg_stock_value"].sum()
    assert (low["rule_level"] == high["rule_level"]).all()  # the rule ignores the target
    with pytest.raises(ValueError):
        views.dc_policy(up, 0.5)


def test_contract_split_adds_up(up) -> None:
    split = views.contract_split(up)
    assert split["share_of_spend"].sum() == pytest.approx(1.0)
    assert split["units"].sum() == pytest.approx(up.sourcing_allocation["qty"].sum())
