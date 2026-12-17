"""Live re-solves with the core repos' packages, on small budgets so CI stays fast."""

import pytest

from decision_app import live
from decision_app.upstream import Upstream


@pytest.fixture(scope="module")
def up() -> Upstream:
    return Upstream.load()


def test_policy_reaches_its_fill_target(up) -> None:
    low, high = live.dc_policy_for_fill(up, 0.90), live.dc_policy_for_fill(up, 0.99)
    assert len(low) == 30 and low["unit_cost"].notna().all()
    assert (low["model_fill"] >= 0.90 - 1e-9).all() and (high["model_fill"] >= 0.99 - 1e-9).all()
    assert (high["model_level"] >= low["model_level"]).all()
    assert high["model_avg_stock_value"].sum() > low["model_avg_stock_value"].sum()
    # The 17-days rule over-protects these steady sellers and costs more stock at 95%.
    mid = live.dc_policy_for_fill(up, 0.95)
    assert live.demand_weighted_fill(mid, "rule") > 0.99
    assert mid["model_avg_stock_value"].sum() < mid["rule_avg_stock_value"].sum()


def test_sourcing_beats_the_buyer(up) -> None:
    run = live.solve_sourcing(up, n_scenarios=20, n_eval=500, time_limit=15)
    assert run.status in ("optimal", "maxTimeLimit")
    buyer, plan = run.summary["exp_profit"].tolist()
    assert plan > buyer
    assert set(run.allocation["supplier"]) <= set(up.sourcing_suppliers["supplier"])


def test_sourcing_level_factor_scales_demand(up) -> None:
    base = live.risk_instance(up)
    run = live.solve_sourcing(up, n_scenarios=20, n_eval=300, time_limit=15, level_factor=1.2)
    # the buyer buys mean demand, so its units follow the level
    assert run.summary["contracted_units"].iloc[0] == pytest.approx(
        1.2 * sum(base.base.demand.values()), rel=0.02
    )


def test_production_plan_grid_and_costs(up) -> None:
    run = live.solve_production(up, origin_week=40, budget=10)
    assert set(run.plans) == {"MIP", "MRP + repair"}
    grid = run.plans["MIP"]
    assert len(grid) == len(up.production_items) and grid.shape[1] == 3 + 12
    total = run.costs.groupby("planner")["cost"].sum()
    assert total["MIP"] < total["MRP + repair"]


def test_cycle_table_has_three_steps() -> None:
    up = Upstream.load()
    res = live.run_cycle(up, live.CycleInputs(origin_week=40), production_seconds=10)
    table = live.cycle_table(res)
    assert table["step"].tolist() == ["Inventory policy", "Sourcing", "Production"]
    assert table["seconds"].notna().all()
    assert live.z_for_fill(0.95) == pytest.approx(1.645, abs=1e-3)
