"""Each scenario knob moves the step it should, in the direction it should."""

import pytest

from decision_app import live, scenarios
from decision_app.upstream import Upstream

SMALL = {"n_scenarios": 20, "n_eval": 300, "time_limit": 15}


@pytest.fixture(scope="module")
def up() -> Upstream:
    return Upstream.load()


def test_presets_each_change_one_knob(up) -> None:
    base = live.CycleInputs(origin_week=40)
    presets = scenarios.presets(up, base)
    assert len(presets) == 5
    for s in presets:
        changed = [f for f in base.__dataclass_fields__ if getattr(s.inputs, f) != getattr(base, f)]
        assert len(changed) == 1, (s.name, changed)
    assert scenarios.largest_supplier(up) in {s.inputs.outage_supplier for s in presets}


def test_outage_removes_the_supplier(up) -> None:
    big = scenarios.largest_supplier(up)
    run = live.solve_sourcing(up, outage=big, **SMALL)
    assert big not in set(run.allocation["supplier"])
    assert run.summary["exp_profit"].iloc[1] > 0


def test_costlier_setups_raise_plant_cost(up) -> None:
    base = live.solve_production(up, origin_week=40, budget=5)
    dear = live.solve_production(up, origin_week=40, budget=5, setup_cost_factor=2.0)
    cost = lambda r: r.costs.query("planner == 'MRP + repair'")["cost"].sum()  # noqa: E731
    assert cost(dear) > cost(base)  # MRP's lots do not depend on budget, so this is exact


def test_compare_and_explain(up) -> None:
    kw = {"production_seconds": 10, "sourcing_scenarios": 20, "eval_scenarios": 300}
    base = live.run_cycle(up, live.CycleInputs(origin_week=40), **kw)
    high = live.run_cycle(up, live.CycleInputs(origin_week=40, fill_target=0.98), **kw)
    table = scenarios.compare(base, high)
    inv = table.set_index("step").loc["Inventory policy"]
    assert inv["model_shift"] > 0  # a higher target needs more stock
    lines = scenarios.explain(table, base, high)
    assert lines[0].startswith("**Inventory policy:**")
