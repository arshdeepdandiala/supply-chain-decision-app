"""What each page shows, as plain tables and numbers (no Streamlit here, so it is tested).

Every step returns the model next to its baseline. The ``*_headline`` functions reproduce the
headline numbers in each core repo's README from the published results in the snapshot; the
tests hold them to those numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from decision_app.upstream import Upstream

REVIEW_DAYS = 7  # weekly review at the DC
LEAD_DAYS = 3  # supplier lead time; R + L = 10 days = the engine's forecast horizon
RULE_DAYS = 17  # today's rule (core 1): stock up to 17 days of average demand
SERVICE_QUANTILES = {0.90: "q90", 0.95: "q95", 0.98: "q98", 0.99: "q99"}
FORECAST_VIEW = "Short stock-outs filled (runs up to 28 days)"  # core 1's headline demand view
Z80 = 1.2816  # half-width of a normal 80% band, in standard deviations


@dataclass(frozen=True)
class Comparison:
    """One step's answer: the model's plan next to today's rule, on the same measure."""

    step: str
    measure: str  # what is compared, e.g. "total cost per year"
    baseline_name: str
    model_name: str
    baseline: float
    model: float
    baseline_service: float  # fill rate
    model_service: float
    unit: str = "$"
    higher_is_better: bool = False

    @property
    def change(self) -> float:
        """Relative change of the model vs the baseline (negative = lower)."""
        return self.model / self.baseline - 1


# 1. Forecast ------------------------------------------------------------------------------


def forecast_headline(up: Upstream) -> Comparison:
    """Core 1: cleaned-history ES quantile policy vs today's 17-days rule, at minimum cost."""
    t = up.forecast_policy_summary
    t = t[t["demand_view"] == FORECAST_VIEW].set_index("policy")
    rule, model = t.loc["Today's rule"], t.loc["Cleaned ES + error quantiles"]
    return Comparison(
        step="Forecast",
        measure="total cost, holding + lost margin (CA_1 store, held-out year)",
        baseline_name="Today's rule: 17 days of 28-day average",
        model_name="Cleaned-history forecast + error quantiles",
        baseline=float(rule["min_total_cost"]),
        model=float(model["min_total_cost"]),
        baseline_service=float(rule["fill_at_min_cost"]),
        model_service=float(model["fill_at_min_cost"]),
    )


def weekly_forecast(up: Upstream) -> pd.DataFrame:
    """Next-week forecast (engine mean, weekly) with an 80% band and the week's actual sales.

    Origin k's h=1 forecast covers the week starting the day after origin k, which is sales
    week k (core 4's alignment). The band is normal: mean +- 1.28 std of core 4's h=1 error.
    """
    fc = up.production_forecasts.query("h == 1").rename(columns={"origin_week": "week"})
    out = fc.merge(up.production_sales[["week", "date", "item", "sales"]], on=["week", "item"])
    out["low80"] = (out["mean"] - Z80 * out["std"]).clip(lower=0)
    out["high80"] = out["mean"] + Z80 * out["std"]
    out["naive"] = out.groupby("item")["sales"].shift(1)  # last week's sales
    return out.sort_values(["item", "week"]).reset_index(drop=True)


def wape(actual: pd.Series, forecast: pd.Series) -> float:
    return float((actual - forecast).abs().sum() / actual.sum())


def forecast_accuracy(up: Upstream) -> pd.DataFrame:
    """Next-week WAPE, bias and 80% band coverage of the engine vs a naive forecast, 30 items."""
    w = weekly_forecast(up).dropna(subset=["naive"])  # week 0 has no naive forecast
    inside = ((w["sales"] >= w["low80"]) & (w["sales"] <= w["high80"])).mean()
    rows = [
        ("Naive: last week's sales", wape(w["sales"], w["naive"]), w["naive"], np.nan),
        ("Forecasting engine", wape(w["sales"], w["mean"]), w["mean"], inside),
    ]
    return pd.DataFrame(
        [
            {
                "forecast": name,
                "wape": err,
                "bias": float(fc.sum() / w["sales"].sum() - 1),
                "inside_80_band": cover,
            }
            for name, err, fc, cover in rows
        ]
    )


# 2. Inventory policy ----------------------------------------------------------------------


def inventory_headline(up: Upstream) -> Comparison:
    """Core 2: cheapest v2 network policy that beats the days-of-cover rule's fill rate."""
    net = up.inventory_network[up.inventory_network["view"] == "sales"]
    rule = net[net["variant"] == "today's rule"].iloc[0]
    v2 = net[(net["variant"] == "v2") & (net["fill_rate"] >= rule["fill_rate"])]
    best = v2.loc[v2["total_inventory"].idxmin()]
    return Comparison(
        step="Inventory policy",
        measure="inventory value, DC + 4 stores",
        baseline_name="Days of cover (DC 7, stores 3)",
        model_name="Guaranteed-service model, tuned by simulation",
        baseline=float(rule["total_inventory"]),
        model=float(best["total_inventory"]),
        baseline_service=float(rule["fill_rate"]),
        model_service=float(best["fill_rate"]),
    )


def inventory_holding_change(up: Upstream) -> float:
    net = up.inventory_network[up.inventory_network["view"] == "sales"]
    rule = net[net["variant"] == "today's rule"].iloc[0]
    v2 = net[(net["variant"] == "v2") & (net["fill_rate"] >= rule["fill_rate"])]
    best = v2.loc[v2["total_inventory"].idxmin()]
    return float(best["holding_cost"] / rule["holding_cost"] - 1)


def inventory_frontier(up: Upstream) -> pd.DataFrame:
    """Fill rate vs inventory value for every v2 setting, v1 at the same fill, and the rule."""
    net = up.inventory_network[up.inventory_network["view"] == "sales"]
    v2 = net[net["variant"] == "v2"]
    rule = net[net["variant"] == "today's rule"]
    parts = [
        pd.DataFrame(
            {
                "policy": "v2 guaranteed-service",
                "fill_rate": v2["fill_rate"],
                "inventory": v2["total_inventory"],
            }
        ),
        pd.DataFrame(
            {
                "policy": "v1 at the same fill",
                "fill_rate": v2["fill_rate"],
                "inventory": v2["v1_inventory_at_same_fill"],
            }
        ),
        pd.DataFrame(
            {
                "policy": "Today's rule",
                "fill_rate": rule["fill_rate"],
                "inventory": rule["total_inventory"],
            }
        ),
    ]
    return pd.concat(parts, ignore_index=True).dropna()


def dc_policy(up: Upstream, service: float = 0.95, origin: str | None = None) -> pd.DataFrame:
    """Order-up-to levels for the 30 planned items at the CA DC from the engine's quantiles.

    Weekly review (R = 7 days) with a 3-day lead time, so one order must cover R + L = 10 days:
    exactly the engine's horizon. The model's level is the forecast quantile at the chosen
    cycle service level; today's rule is 17 days of average demand. Average stock on hand is
    approximated as safety stock plus half a week's demand.
    """
    if service not in SERVICE_QUANTILES:
        raise ValueError(f"service must be one of {sorted(SERVICE_QUANTILES)}")
    q = up.forecast_quantiles
    origin = origin or max(q["origin"].astype(str))
    q = q[q["origin"].astype(str) == origin].set_index("item_id")
    cost = up.production_skus.set_index("item")["unit_cost"]
    horizon = float(q["horizon_days"].iloc[0])
    mean = q["mean"]
    out = pd.DataFrame(
        {
            "mean_10d": mean,
            "rule_level": mean * RULE_DAYS / horizon,
            "model_level": q[SERVICE_QUANTILES[service]],
            "unit_cost": cost.reindex(q.index),
        }
    )
    half_week = 0.5 * mean * REVIEW_DAYS / horizon
    for name in ("rule", "model"):
        out[f"{name}_safety"] = out[f"{name}_level"] - mean
        out[f"{name}_avg_stock_value"] = (out[f"{name}_safety"].clip(lower=0) + half_week) * out[
            "unit_cost"
        ]
    out.index.name = "item"
    return out.reset_index()


# 3. Sourcing ------------------------------------------------------------------------------


def _policy_row(up: Upstream, prefix: str) -> pd.Series:
    t = up.sourcing_policies
    return t[t["policy"].str.startswith(prefix)].iloc[0]


def sourcing_headline(up: Upstream) -> Comparison:
    """Core 3: two-stage stochastic contract vs a careful rule-following buyer, per quarter."""
    buyer, model = _policy_row(up, "Careful buyer"), _policy_row(up, "Two-stage")
    return Comparison(
        step="Sourcing",
        measure="expected profit per quarter (10,000 out-of-sample quarters)",
        baseline_name="Careful buyer (50% share cap)",
        model_name="Two-stage stochastic MILP",
        baseline=float(buyer["exp_profit"]),
        model=float(model["exp_profit"]),
        baseline_service=float(buyer["fill_rate"]),
        model_service=float(model["fill_rate"]),
        higher_is_better=True,
    )


def sourcing_policies(up: Upstream) -> pd.DataFrame:
    """Buyer, EV, capped EV, two-stage, and the recommended small CVaR weight (lambda 0.25)."""
    cols = [
        "policy",
        "exp_profit",
        "worst5_profit",
        "fill_rate",
        "suppliers_used",
        "contracted_units",
    ]
    fr = up.sourcing_frontier
    cvar = fr[(fr["family"] == "CVaR") & np.isclose(fr["lam"], 0.25)].assign(
        policy="Two-stage + CVaR (λ = 0.25)"
    )
    return pd.concat([up.sourcing_policies[cols], cvar[cols]], ignore_index=True)


def sourcing_tail_gain(up: Upstream) -> float:
    """Worst-5% quarter profit of the CVaR plan minus the buyer's."""
    t = sourcing_policies(up).set_index("policy")
    return float(
        t.loc["Two-stage + CVaR (λ = 0.25)", "worst5_profit"]
        - t.filter(like="Careful", axis=0)["worst5_profit"].iloc[0]
    )


def contract_split(up: Upstream) -> pd.DataFrame:
    """The recommended contract: units and spend per supplier, with region and reliability."""
    a = up.sourcing_allocation.assign(spend=lambda d: d["qty"] * d["unit_price"])
    by = a.groupby("supplier").agg(
        items=("product", "nunique"), units=("qty", "sum"), spend=("spend", "sum")
    )
    sup = up.sourcing_suppliers.set_index("supplier")[["region", "fail_prob", "lead_time_mean"]]
    out = by.join(sup)
    out["share_of_spend"] = out["spend"] / out["spend"].sum()
    return out.sort_values("spend", ascending=False).reset_index()


def sourcing_frontier(up: Upstream) -> pd.DataFrame:
    """Both sweeps, each in sweep order: CVaR weight up, or share cap down."""
    fr = up.sourcing_frontier
    is_cvar = fr["family"] == "CVaR"
    cap = "Share cap " + (fr["alpha"] * 100).round().astype(int).astype(str) + "%"
    return fr.assign(
        setting=np.where(is_cvar, "CVaR λ = " + fr["lam"].map("{:g}".format), cap),
        sweep=np.where(is_cvar, fr["lam"], 1 - fr["alpha"]),
    )[["family", "setting", "sweep", "exp_profit", "worst5_profit", "fill_rate"]]


# 4. Production ----------------------------------------------------------------------------

MRP = "MRP + CRP"
MIP = "MIP (R&F + F&O)"
COST_PARTS = ["setup", "holding", "overtime", "late"]


def _best(up: Upstream, policy: str) -> pd.Series:
    r = up.production_rolling[up.production_rolling["policy"] == policy]
    return r.loc[r["total"].idxmin()]


def production_headline(up: Upstream) -> Comparison:
    """Core 4: the MIP plan vs MRP with capacity repair, each at its best frozen window."""
    mrp, mip = _best(up, MRP), _best(up, MIP)
    return Comparison(
        step="Production",
        measure="plant cost over 51 weeks of weekly re-planning",
        baseline_name=f"MRP + capacity repair (frozen {int(mrp['frozen_weeks'])} wk)",
        model_name=f"Multi-level MIP (frozen {int(mip['frozen_weeks'])} wk)",
        baseline=float(mrp["total"]),
        model=float(mip["total"]),
        baseline_service=float(mrp["fill_rate"]),
        model_service=float(mip["fill_rate"]),
    )


def production_cost_split(up: Upstream) -> pd.DataFrame:
    """Cost by component for the best run of each planner (long format for a stacked bar)."""
    rows = []
    for policy, name in ((MRP, "MRP + repair"), (MIP, "MIP")):
        best = _best(up, policy)
        rows += [{"planner": name, "component": c, "cost": float(best[c])} for c in COST_PARTS]
    return pd.DataFrame(rows)


def production_frozen(up: Upstream) -> pd.DataFrame:
    """Total cost and fill by frozen window, both planners."""
    r = up.production_rolling
    return r[["policy", "frozen_weeks", "total", "fill_rate", "near_nervousness"]].copy()


def production_scenarios(up: Upstream) -> pd.DataFrame:
    """MIP saving vs MRP in each sensitivity scenario (both at a 1-week frozen window)."""
    s = up.production_sensitivity
    wide = s.pivot_table(
        index="scenario", columns="policy", values=["total", "fill_rate"], sort=False
    )
    out = pd.DataFrame(
        {
            "mrp_total": wide[("total", MRP)],
            "mip_total": wide[("total", MIP)],
            "mrp_fill": wide[("fill_rate", MRP)],
            "mip_fill": wide[("fill_rate", MIP)],
        }
    )
    out["saving"] = 1 - out["mip_total"] / out["mrp_total"]
    return out.reset_index()


# Overview ---------------------------------------------------------------------------------


def all_headlines(up: Upstream) -> list[Comparison]:
    return [
        forecast_headline(up),
        inventory_headline(up),
        sourcing_headline(up),
        production_headline(up),
    ]
