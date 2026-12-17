"""Shared Streamlit pieces: cached data, the model-vs-baseline header, formats and colours."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from decision_app import live
from decision_app.upstream import Upstream
from decision_app.views import Comparison

# One colour per role on every page: the model is always blue, today's rule always orange.
MODEL_COLOR = "#257de0"
BASELINE_COLOR = "#f47230"
NEUTRAL_COLOR = "#8c8c8c"


@st.cache_resource
def upstream() -> Upstream:
    return Upstream.load()


# Live re-solves, cached per setting: a second visitor with the same settings waits for nothing.


@st.cache_data(show_spinner=False)
def dc_policy(fill: float) -> pd.DataFrame:
    return live.dc_policy_for_fill(upstream(), fill)


@st.cache_data(show_spinner=False, max_entries=20)
def sourcing(lam: float, n_scenarios: int) -> live.SourcingRun:
    return live.solve_sourcing(upstream(), lam, n_scenarios)


@st.cache_data(show_spinner=False, max_entries=20)
def production(origin_week: int, budget: float) -> live.ProductionRun:
    return live.solve_production(upstream(), origin_week, budget=budget)


@st.cache_data(show_spinner=False, max_entries=10)
def cycle(inputs: live.CycleInputs) -> live.CycleResult:
    return live.run_cycle(upstream(), inputs)


def money(x: float) -> str:
    if abs(x) >= 1e6:
        return f"${x / 1e6:,.2f}M"
    return f"${x / 1e3:,.1f}K"


def pct(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}%}"


def comparison(c: Comparison) -> None:
    """Three metrics: the model's number with its change, its fill rate, and the baseline."""
    measure = c.measure[0].upper() + c.measure[1:]
    st.caption(f"**{measure}.** {c.model_name} vs {c.baseline_name}.")
    left, mid, right = st.columns(3)
    left.metric(
        c.model_name,
        money(c.model),
        f"{c.change:+.1%} vs today's rule",
        delta_color="normal" if c.higher_is_better else "inverse",
    )
    mid.metric(
        "Fill rate",
        pct(c.model_service),
        f"{(c.model_service - c.baseline_service) * 100:+.1f} pts vs {pct(c.baseline_service)}",
    )
    right.metric(c.baseline_name, money(c.baseline))


def role_scale(model: str, baseline: str, other: str | None = None) -> alt.Scale:
    domain, colors = [model, baseline], [MODEL_COLOR, BASELINE_COLOR]
    if other:
        domain.append(other)
        colors.append(NEUTRAL_COLOR)
    return alt.Scale(domain=domain, range=colors)


# Column headers as a planner reads them.
LABELS = {
    "forecast": "Forecast",
    "wape": "Error (WAPE)",
    "bias": "Bias",
    "inside_80_band": "Weeks inside 80% band",
    "step": "Step",
    "bias_pct": "Bias",
    "fva_vs_naive_pts": "Gain vs naive (pts)",
    "item": "Item",
    "mean_10d": "Forecast, 10 days",
    "rule_level": "Rule: order up to",
    "model_level": "Model: order up to",
    "model_safety": "Model: safety stock",
    "rule_avg_stock_value": "Rule: avg stock $",
    "rule_fill": "Rule fill",
    "model_fill": "Model fill",
    "family": "Fitted distribution",
    "model_avg_stock_value": "Model: avg stock $",
    "policy": "Policy",
    "exp_profit": "Expected profit",
    "worst5_profit": "Worst 5% of quarters",
    "fill_rate": "Fill rate",
    "suppliers_used": "Suppliers",
    "contracted_units": "Units contracted",
    "scenario": "Scenario",
    "supplier": "Supplier",
    "region": "Region",
    "items": "Items",
    "units": "Units",
    "spend": "Spend per quarter",
    "share_of_spend": "Share of spend",
    "planner": "Planner",
    "total": "Planned cost, 12 weeks",
    "late": "Late orders",
    "setup": "Changeovers",
    "holding": "Holding",
    "overtime": "Overtime",
    "seconds": "Seconds",
    "measure": "Measure",
    "base_model": "Model, base",
    "scenario_model": "Model, scenario",
    "model_shift": "Shift",
    "base_edge": "Edge over rule, base",
    "scenario_edge": "Edge over rule, scenario",
    "baseline": "Today's rule",
    "model": "Model",
    "change": "Change",
    "baseline_fill": "Rule fill",
    "mrp_total": "MRP cost",
    "mip_total": "MIP cost",
    "mrp_fill": "MRP fill",
    "mip_fill": "MIP fill",
    "saving": "MIP saving",
}


def table(df: pd.DataFrame, formats: dict[str, str]) -> None:
    """A read-only table with per-column formats (`money`, `pct`, `int`, `float`)."""
    fmt = {
        "money": lambda x: money(x) if pd.notna(x) else "",
        "pct": lambda x: pct(x) if pd.notna(x) else "",
        "int": lambda x: f"{x:,.0f}" if pd.notna(x) else "",
        "float": lambda x: f"{x:,.2f}" if pd.notna(x) else "",
    }
    shown = df.copy()
    for col, kind in formats.items():
        shown[col] = shown[col].map(fmt[kind])
    st.dataframe(shown.rename(columns=LABELS), hide_index=True, width="stretch")
