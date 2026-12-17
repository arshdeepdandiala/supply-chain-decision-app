"""What-if scenarios: change one assumption, re-run the whole cycle, compare with the base case.

Each preset moves one knob of ``live.CycleInputs``. ``compare`` lines up the two cycles step by
step, and ``explain`` turns the differences into sentences for the page.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from decision_app import live
from decision_app.upstream import Upstream

PLANT_BASE_LOAD = 0.70  # core 4's plant runs at 70% of regular hours on average


@dataclass(frozen=True)
class Scenario:
    name: str
    knob: str  # the assumption that changes, in plain words
    touches: str  # which steps read that assumption, and how
    inputs: live.CycleInputs


def largest_supplier(up: Upstream) -> str:
    """The supplier with the most spend in core 3's recommended contract."""
    a = up.sourcing_allocation
    return str((a["qty"] * a["unit_price"]).groupby(a["supplier"]).sum().idxmax())


def presets(up: Upstream, base: live.CycleInputs | None = None) -> list[Scenario]:
    base = base or live.CycleInputs()
    big = largest_supplier(up)
    return [
        Scenario(
            "Higher service: 98% fill",
            "Target fill rate 95% → 98%",
            "Inventory: higher order-up-to levels. Production: safety factor z 1.64 → 2.05.",
            replace(base, fill_target=0.98),
        ),
        Scenario(
            "Promotion: demand +20%",
            "Forecast × 1.2 on every item",
            "Every step: more stock at the DC, larger contracts, a fuller plant.",
            replace(base, demand_factor=1.2),
        ),
        Scenario(
            f"Supplier outage: {big} unavailable",
            f"{big}, the largest supplier in the recommended contract, takes no orders",
            "Sourcing only: both the buyer and the model re-plan without it.",
            replace(base, outage_supplier=big),
        ),
        Scenario(
            "Busier plant: load 70% → 85%",
            "Other customers fill the co-packer: plant demand × 85/70",
            "Production only: fewer free hours, so more overtime and late orders.",
            replace(base, plant_load_factor=0.85 / PLANT_BASE_LOAD),
        ),
        Scenario(
            "Changeovers cost twice as much",
            "Setup cost × 2 on every tank and line",
            "Production only: longer runs pay off, so lots get bigger.",
            replace(base, setup_cost_factor=2.0),
        ),
    ]


def compare(base: live.CycleResult, scen: live.CycleResult) -> pd.DataFrame:
    """Per step: model and baseline under both cases, and the model's edge in each."""
    a, b = live.cycle_table(base), live.cycle_table(scen)
    out = pd.DataFrame(
        {
            "step": a["step"],
            "measure": a["measure"],
            "base_model": a["model"],
            "scenario_model": b["model"],
            "base_rule": a["baseline"],
            "scenario_rule": b["baseline"],
            "base_model_fill": a["model_fill"],
            "scenario_model_fill": b["model_fill"],
        }
    )
    out["model_shift"] = out["scenario_model"] / out["base_model"] - 1
    # The model's edge over the rule: saving for costs, gain for profit.
    sign = np.where(out["step"] == "Sourcing", 1.0, -1.0)
    out["base_edge"] = sign * (out["base_model"] - out["base_rule"])
    out["scenario_edge"] = sign * (out["scenario_model"] - out["scenario_rule"])
    return out


def _k(x: float) -> str:
    return f"${x / 1e3:,.1f}K"


def explain(table: pd.DataFrame, base: live.CycleResult, scen: live.CycleResult) -> list[str]:
    """One sentence per step that moved, from the numbers alone."""
    lines = []
    for row in table.itertuples():
        if abs(row.model_shift) < 0.005 and abs(row.scenario_edge - row.base_edge) < 50:
            lines.append(f"**{row.step}:** no material change.")
            continue
        edge = "gain" if row.step == "Sourcing" else "saving"
        lines.append(
            f"**{row.step}:** {row.measure} {_k(row.base_model)} → {_k(row.scenario_model)} "
            f"({row.model_shift:+.0%}). The model's {edge} over today's rule goes from "
            f"{_k(row.base_edge)} to {_k(row.scenario_edge)}."
        )
    used = set(scen.sourcing.allocation["supplier"]) - set(base.sourcing.allocation["supplier"])
    if used:
        lines.append(f"The contract now also uses {', '.join(sorted(used))}.")
    return lines
