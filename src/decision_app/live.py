"""Re-solve each step live with the core repos' own packages, on smaller budgets.

The pages show precomputed results by default. These functions re-run a step with the user's
settings: the inventory policy with ``inventory_optimization`` (under a second), the sourcing
contract with ``supplier_allocation``'s two-stage MILP on fewer scenarios, and a 12-week
production plan with ``lot_sizing``'s relax-and-fix + fix-and-optimize and its MRP baseline.
``run_cycle`` chains them on the same forecast.
"""

from __future__ import annotations

import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from decision_app.upstream import Upstream
from decision_app.views import LEAD_DAYS, REVIEW_DAYS, RULE_DAYS

# Reduced budgets for the free Streamlit tier (the repos' own studies use the larger numbers).
SAA_SCENARIOS = 60  # core 3 plans on 200
EVAL_SCENARIOS = 2000  # core 3 scores on 10,000
SOURCING_SECONDS = 20.0  # core 3 allows 600
PRODUCTION_SECONDS = 20.0  # core 4 gives each weekly re-plan 25
EVAL_SEED = 2024  # out-of-sample scenarios differ from the planning sample (seed 0)


# 2. Inventory policy ----------------------------------------------------------------------


def dc_policy_for_fill(up: Upstream, fill: float = 0.95, origin: str | None = None) -> pd.DataFrame:
    """Order-up-to levels for the 30 items at the CA DC that reach a target fill rate.

    ``inventory_optimization`` fits a distribution to each item's engine quantiles (normal,
    gamma or negative binomial, whichever fits best) over the 10-day risk period R + L, then
    finds the smallest whole level whose expected fill rate per weekly cycle reaches ``fill``.
    Today's rule is 17 days of average demand. Expected fill comes from the same formula, which
    core 2 found slightly optimistic under lost sales.
    """
    from inventory_optimization import demand, policy, service

    q = up.forecast_quantiles
    origin = origin or max(q["origin"].astype(str))
    q = q[q["origin"].astype(str) == origin].reset_index(drop=True)
    dist, _ = demand.fit_quantiles(q)
    horizon = float(q["horizon_days"].iloc[0])
    cycle = dist.mean * REVIEW_DAYS / (REVIEW_DAYS + LEAD_DAYS)
    model_level = policy.order_up_to_for_fill(dist, cycle, fill)
    rule_level = np.ceil(dist.mean * RULE_DAYS / horizon)
    cost = up.production_skus.set_index("item")["unit_cost"].reindex(q["item_id"]).to_numpy()
    out = pd.DataFrame(
        {
            "item": q["item_id"],
            "family": dist.family,
            "mean_10d": dist.mean,
            "rule_level": rule_level,
            "rule_fill": service.fill_rate(dist, rule_level, cycle),
            "model_level": model_level,
            "model_fill": service.fill_rate(dist, model_level, cycle),
            "unit_cost": cost,
        }
    )
    half_cycle = 0.5 * cycle
    for name in ("rule", "model"):
        safety = np.maximum(out[f"{name}_level"] - out["mean_10d"], 0.0)
        out[f"{name}_avg_stock_value"] = (safety + half_cycle) * out["unit_cost"]
    return out


def demand_weighted_fill(policy: pd.DataFrame, name: str) -> float:
    return float(np.average(policy[f"{name}_fill"], weights=policy["mean_10d"]))


# 3. Sourcing ------------------------------------------------------------------------------

# Snapshot table -> the file name supplier_allocation.load_risk_instance reads.
_SOURCING_FILES = {
    "sourcing_items": "items.csv",
    "sourcing_demand_model": "demand_model.csv",
    "sourcing_suppliers": "suppliers.csv",
    "sourcing_regions": "regions.csv",
    "sourcing_offers": "offers.csv",
    "sourcing_item_costs": "item_costs.csv",
}


def risk_instance(up: Upstream):
    """Core 3's instance, with the lead-time safety-stock cost g_ij attached."""
    from supplier_allocation import evaluate as ev
    from supplier_allocation.suppliers import load_risk_instance

    with tempfile.TemporaryDirectory() as tmp:
        for table, name in _SOURCING_FILES.items():
            getattr(up, table).to_csv(Path(tmp) / name, index=False)
        inst = load_risk_instance(Path(tmp))
    return ev.with_lead_time_costs(inst)


@dataclass
class SourcingRun:
    summary: pd.DataFrame  # one row per policy, scored on the same out-of-sample quarters
    allocation: pd.DataFrame  # the two-stage contract: supplier, product, tier, qty, unit_price
    status: str
    mip_gap: float | None
    seconds: float  # solve time of the two-stage model


def solve_sourcing(
    up: Upstream,
    lam: float = 0.0,
    n_scenarios: int = SAA_SCENARIOS,
    n_eval: int = EVAL_SCENARIOS,
    time_limit: float = SOURCING_SECONDS,
    level_factor: float = 1.0,
    outage: str | None = None,
) -> SourcingRun:
    """Two-stage stochastic contract (CVaR weight ``lam``) vs the careful buyer.

    ``level_factor`` scales every item's demand level (a promo or a lost customer), so the
    buyer, the plan and the scoring all see the same demand. ``outage`` names a supplier that
    cannot take orders this quarter (known before contracting): its offers are removed for
    both the buyer and the model.
    """
    from dataclasses import replace

    from supplier_allocation import evaluate as ev
    from supplier_allocation.baseline import careful_buyer
    from supplier_allocation.scenarios import draw
    from supplier_allocation.stochastic import solve_two_stage

    if outage is not None:
        offers = up.sourcing_offers
        up = _with(up, sourcing_offers=offers[offers["supplier"] != outage])
    inst = risk_instance(up)
    if level_factor != 1.0:
        model = replace(inst.demand_model, level=inst.demand_model.level * level_factor)
        mean = dict(zip(model.items, model.mean, strict=True))
        base = replace(inst.base, demand={j: round(float(m), 1) for j, m in mean.items()})
        inst = replace(inst, demand_model=model, base=base)
    sample = draw(inst, n_scenarios, seed=0)
    res = solve_two_stage(inst, sample, lam=lam, time_limit=time_limit)
    if res.objective is None:
        raise RuntimeError(f"two-stage model found no plan: {res.status}")
    scen = draw(inst, n_eval, seed=EVAL_SEED)
    plans = {
        "Careful buyer (50% cap)": careful_buyer(replace(inst.base, alpha=0.5)),
        f"Two-stage (λ = {lam:g})": res.allocation,
    }
    rows = []
    for name, alloc in plans.items():
        contract = ev.to_contract(inst, alloc)
        row = {"policy": name, **ev.summarize(ev.scenario_costs(inst, contract, scen))}
        row["suppliers_used"] = int((contract.qty.sum(axis=1) > 0).sum())
        row["contracted_units"] = float(contract.qty.sum())
        rows.append(row)
    return SourcingRun(
        pd.DataFrame(rows), res.allocation, res.status, res.mip_gap, res.solve_seconds
    )


# 4. Production ----------------------------------------------------------------------------


def plant(up: Upstream):
    from lot_sizing.bom import load_plant

    with tempfile.TemporaryDirectory() as tmp:
        for table, name in (
            ("production_items", "items.csv"),
            ("production_bom", "bom.csv"),
            ("production_resources", "resources.csv"),
        ):
            getattr(up, table).to_csv(Path(tmp) / name, index=False)
        return load_plant(Path(tmp))


@dataclass
class ProductionRun:
    costs: pd.DataFrame  # planner x cost component
    plans: dict[str, pd.DataFrame] = field(default_factory=dict)  # planner -> item x week grid
    seconds: dict[str, float] = field(default_factory=dict)
    fallback: str = ""  # set when the MIP heuristic found no plan in its budget


def _plan_grid(p, production: np.ndarray, start: str) -> pd.DataFrame:
    weeks = pd.date_range(start, periods=production.shape[1], freq="7D").strftime("%b %d")
    grid = pd.DataFrame(production, index=p.items, columns=weeks)
    grid.insert(0, "resource", [p.resources[k] for k in p.resource])
    grid.insert(1, "level", np.where(p.is_sku, "SKU (pack)", "Bulk (mix)"))
    return grid.rename_axis("item").reset_index()


def solve_production(
    up: Upstream,
    origin_week: int = 0,
    service_z: float = 1.65,
    budget: float = PRODUCTION_SECONDS,
    demand_factor: float = 1.0,
    setup_cost_factor: float = 1.0,
) -> ProductionRun:
    """One 12-week plan from a forecast origin: the MIP heuristic vs MRP + capacity repair.

    As in core 4's rolling run: demand is the engine forecast in plant units, the plant starts
    with one week of average stock, and safety stock (z times the forecast error over the
    current week and the bulk lead time) is held back. ``service_z`` is set by the inventory
    step's service target, so a higher target buys more buffer here too. ``demand_factor``
    scales the plant's demand (a promo, or other customers filling the plant) and
    ``setup_cost_factor`` every changeover's cost.
    """
    from lot_sizing import ml_rolling as mr
    from lot_sizing import mrp
    from lot_sizing import multilevel as ml

    p = plant(up)
    if setup_cost_factor != 1.0:
        from dataclasses import replace

        p = replace(p, setup_cost=p.setup_cost * setup_cost_factor)
    mean, std = mr.forecast_tables(p, up.production_forecasts)
    mean, std = mean[origin_week] * demand_factor, std[origin_week] * demand_factor
    buffer = mr.safety_stock(std, frozen=0, z=service_z)
    external, initial = mr.planning_demand(
        p, mean, np.zeros(p.n_items), p.initial_inventory, buffer
    )
    p = p.with_initial(initial)
    start = str(up.production_sales.query("week == @origin_week")["date"].iloc[0])

    t0 = time.perf_counter()
    mrp_plan = ml.evaluate(p, external, mrp.mrp_plan(p, external))
    t_mrp = time.perf_counter() - t0
    t0 = time.perf_counter()
    planner = mr.MipPlanner(budget=budget)  # falls back to the natural model, then MRP
    mip_plan = ml.evaluate(p, external, planner(p, external))
    t_mip = time.perf_counter() - t0

    rows = []
    for name, plan in (("MRP + repair", mrp_plan), ("MIP", mip_plan)):
        rows += [
            {"planner": name, "component": "setup", "cost": plan.setup_cost},
            {"planner": name, "component": "holding", "cost": plan.holding_cost},
            {"planner": name, "component": "overtime", "cost": plan.overtime_cost},
            {"planner": name, "component": "late", "cost": plan.backlog_cost},
        ]
    return ProductionRun(
        costs=pd.DataFrame(rows),
        plans={
            "MRP + repair": _plan_grid(p, mrp_plan.production, start),
            "MIP": _plan_grid(p, mip_plan.production, start),
        },
        seconds={"MRP + repair": t_mrp, "MIP": t_mip},
        fallback="natural model"
        if planner.fallbacks and not planner.mrp_fallbacks
        else ("MRP plan" if planner.mrp_fallbacks else ""),
    )


# The whole cycle --------------------------------------------------------------------------


@dataclass(frozen=True)
class CycleInputs:
    """The planner's assumptions, shared by every step."""

    fill_target: float = 0.95  # inventory step; also sets the plant's safety-stock z
    cvar_weight: float = 0.0  # sourcing: weight on the worst 5% of quarters
    origin_week: int = 0  # which week's forecast the plant plans from
    demand_factor: float = 1.0  # scales the forecast in every step (1.0 = as forecast)
    outage_supplier: str | None = None  # sourcing: a supplier that cannot take orders
    plant_load_factor: float = 1.0  # production only: other customers' load on the plant
    setup_cost_factor: float = 1.0  # production only: cost of every changeover


@dataclass
class CycleResult:
    inputs: CycleInputs
    policy: pd.DataFrame
    sourcing: SourcingRun
    production: ProductionRun
    seconds: dict[str, float]


def z_for_fill(fill: float) -> float:
    """The plant's safety factor for a fill target: the normal quantile, as core 4 uses 1.65."""
    from scipy.stats import norm

    return float(norm.ppf(fill))


def run_cycle(
    up: Upstream,
    inputs: CycleInputs = CycleInputs(),
    production_seconds: float = PRODUCTION_SECONDS,
    sourcing_scenarios: int = SAA_SCENARIOS,
    eval_scenarios: int = EVAL_SCENARIOS,
) -> CycleResult:
    """Policy, sourcing and production on one forecast, each against its baseline."""
    seconds = {}
    t0 = time.perf_counter()
    q = up.forecast_quantiles
    if inputs.demand_factor != 1.0:
        cols = ["mean", "std", "q50", "q80", "q90", "q95", "q98", "q99"]
        q = q.assign(**{c: q[c] * inputs.demand_factor for c in cols})
    origin = up.origins[inputs.origin_week]
    policy = dc_policy_for_fill(_with(up, forecast_quantiles=q), inputs.fill_target, origin)
    seconds["Inventory policy"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    sourcing = solve_sourcing(
        up,
        inputs.cvar_weight,
        n_scenarios=sourcing_scenarios,
        n_eval=eval_scenarios,
        level_factor=inputs.demand_factor,
        outage=inputs.outage_supplier,
    )
    seconds["Sourcing"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    production = solve_production(
        up,
        inputs.origin_week,
        z_for_fill(inputs.fill_target),
        budget=production_seconds,
        demand_factor=inputs.demand_factor * inputs.plant_load_factor,
        setup_cost_factor=inputs.setup_cost_factor,
    )
    seconds["Production"] = time.perf_counter() - t0
    return CycleResult(inputs, policy, sourcing, production, seconds)


def _with(up: Upstream, **tables) -> Upstream:
    from dataclasses import replace

    return replace(up, **tables)


def cycle_table(res: CycleResult) -> pd.DataFrame:
    """One row per step: today's rule, the model, the change, and how long the step took."""
    pol, src = res.policy, res.sourcing.summary.set_index("policy")
    buyer, plan = src.iloc[0], src.iloc[1]
    prod = res.production.costs.groupby("planner")["cost"].sum()
    rows = [
        {
            "step": "Inventory policy",
            "measure": "avg stock value at the DC",
            "baseline": pol["rule_avg_stock_value"].sum(),
            "model": pol["model_avg_stock_value"].sum(),
            "baseline_fill": demand_weighted_fill(pol, "rule"),
            "model_fill": demand_weighted_fill(pol, "model"),
        },
        {
            "step": "Sourcing",
            "measure": "expected profit per quarter",
            "baseline": buyer["exp_profit"],
            "model": plan["exp_profit"],
            "baseline_fill": buyer["fill_rate"],
            "model_fill": plan["fill_rate"],
        },
        {
            "step": "Production",
            "measure": "planned plant cost, 12 weeks",
            "baseline": prod["MRP + repair"],
            "model": prod["MIP"],
            "baseline_fill": np.nan,
            "model_fill": np.nan,
        },
    ]
    out = pd.DataFrame(rows)
    out["change"] = out["model"] / out["baseline"] - 1
    out["seconds"] = out["step"].map(res.seconds)
    return out
