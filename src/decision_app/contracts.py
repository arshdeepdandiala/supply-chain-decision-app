"""The hand-offs between the four planning steps, checked as data contracts.

Each repo publishes plain CSV files. The app chains them, so a silent change upstream (a renamed
column, a different item set, a forecast scaled differently) would give wrong answers without an
error. Every check here raises ``ContractError`` naming the hand-off and what broke.

1. **Forecast** (engine): one row per item and weekly origin, quantiles in order.
2. **Forecast -> sourcing** (core 3): the quarterly level is the engine's mean at the first
   origin scaled from its 10-day horizon to 91 days; the 10-day std is the engine's.
3. **Forecast -> production** (core 4): each origin's weekly forecast is the engine's mean scaled
   to 7 days; sales weeks start the day after each origin; the plant's BOM is complete.
4. **Sourcing <-> production:** both plan the same items on the same demand (a quarter of the
   production forecast equals the sourcing level).
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from decision_app.upstream import Upstream

QUANTILES = ("q50", "q80", "q90", "q95", "q98", "q99")
FORECAST_COLUMNS = ("item_id", "store_id", "origin", "horizon_days", "mean", "std", *QUANTILES)
QUARTER_DAYS = 91
WEEK_DAYS = 7
WEEKS_PER_QUARTER = QUARTER_DAYS // WEEK_DAYS
ROUNDING = 0.011  # upstream files are written with 1-2 decimals


class ContractError(ValueError):
    """An upstream table breaks a hand-off the app relies on."""

    def __init__(self, contract: str, problem: str):
        super().__init__(f"[{contract}] {problem}")
        self.contract = contract


def require_columns(df: pd.DataFrame, columns: Iterable[str], contract: str, table: str) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ContractError(contract, f"{table} is missing columns {missing}")


def require(condition: bool, contract: str, problem: str) -> None:
    if not condition:
        raise ContractError(contract, problem)


def _mismatch(left: Iterable[str], right: Iterable[str]) -> str:
    a, b = set(map(str, left)), set(map(str, right))
    return f"only left: {sorted(a - b)[:5]}, only right: {sorted(b - a)[:5]}"


def engine_scaled(up: Upstream, days: float) -> pd.DataFrame:
    """Engine mean per (origin, item), scaled from its horizon to ``days``."""
    fq = up.forecast_quantiles
    out = fq[["origin", "item_id"]].copy()
    out["value"] = fq["mean"] * days / fq["horizon_days"]
    return out.set_index(["origin", "item_id"])["value"]


# ---------------------------------------------------------------- 1. forecast


def validate_forecast(up: Upstream) -> None:
    c, fq = "forecast", up.forecast_quantiles
    require_columns(fq, FORECAST_COLUMNS, c, "forecast_quantiles")
    require(fq["store_id"].astype(str).eq("CA").all(), c, "rows for stores other than the CA DC")
    require(fq["horizon_days"].nunique() == 1, c, "more than one horizon_days")
    require(set(fq["item_id"]) == set(up.items), c, _mismatch(fq["item_id"], up.items))
    n = fq["item_id"].nunique() * fq["origin"].nunique()
    require(
        len(fq) == n and not fq.duplicated(["item_id", "origin"]).any(),
        c,
        "not exactly one row per item and origin",
    )
    days = pd.to_datetime(pd.Series(up.origins)).diff().dt.days.dropna()
    require(days.eq(WEEK_DAYS).all(), c, "origins are not consecutive weeks")
    q = fq[list(QUANTILES)].to_numpy()
    require(bool((np.diff(q, axis=1) >= -ROUNDING).all()), c, "quantiles out of order")
    require(bool((fq[["mean", "std"]] >= 0).all().all()), c, "negative mean or std")


# ---------------------------------------------------------------- 2. forecast -> sourcing


def validate_sourcing(up: Upstream) -> None:
    c = "forecast->sourcing"
    items, sup, offers = up.sourcing_items, up.sourcing_suppliers, up.sourcing_offers
    require_columns(items, ("item", "price", "level", "sigma", "std10"), c, "sourcing_items")
    require_columns(sup, ("supplier", "region", "fail_prob", "lead_time_mean"), c, "suppliers")
    require_columns(
        offers, ("supplier", "item", "tier", "min_qty", "max_qty", "unit_price"), c, "offers"
    )
    require(set(items["item"]) == set(up.items), c, _mismatch(items["item"], up.items))

    first = up.origins[0]
    origin = up.forecast_quantiles["origin"].astype(str) == first
    engine = up.forecast_quantiles[origin].set_index("item_id")
    level = engine_scaled(up, QUARTER_DAYS).loc[first].reindex(items["item"]).to_numpy()
    gap = np.abs(items["level"].to_numpy() - level)
    require(
        bool((gap <= 0.05 + ROUNDING).all()),
        c,
        f"quarterly level != engine x 91/10 (max gap {gap.max():.2f})",
    )
    std = engine.loc[items["item"], "std"].to_numpy()
    require(
        bool((np.abs(items["std10"].to_numpy() - std) <= 0.005 + ROUNDING).all()),
        c,
        "std10 differs from the engine's std",
    )

    require(sup["fail_prob"].between(0, 1).all(), c, "fail_prob outside [0, 1]")
    require(bool((sup["lead_time_mean"] > 0).all()), c, "non-positive lead time")
    require(set(offers["supplier"]) <= set(sup["supplier"]), c, "offers from unknown suppliers")
    require(set(offers["item"]) <= set(up.items), c, "offers for unknown items")
    require(bool((offers["min_qty"] < offers["max_qty"]).all()), c, "a tier with min >= max")
    tiers = offers.sort_values(["supplier", "item", "tier"]).groupby(["supplier", "item"])
    require(
        bool((tiers["unit_price"].diff().dropna() <= 1e-9).all()),
        c,
        "a higher tier is dearer (quantity discounts must not rise)",
    )
    alloc = up.sourcing_allocation
    require_columns(alloc, ("supplier", "product", "qty"), c, "sourcing_allocation")
    require(set(alloc["supplier"]) <= set(sup["supplier"]), c, "allocation to unknown suppliers")
    require(set(alloc["product"]) <= set(up.items), c, "allocation of unknown items")
    require(bool((alloc["qty"] >= -1e-6).all()), c, "negative contracted quantity")


# ---------------------------------------------------------------- 3. forecast -> production


def validate_production(up: Upstream) -> None:
    c = "forecast->production"
    fc, sales = up.production_forecasts, up.production_sales
    require_columns(fc, ("origin_week", "item", "h", "mean", "std"), c, "production_forecasts")
    require_columns(sales, ("week", "date", "item", "sales"), c, "production_sales")
    require(
        fc["origin_week"].nunique() == len(up.origins),
        c,
        f"{fc['origin_week'].nunique()} origins, engine has {len(up.origins)}",
    )
    origin_of = dict(enumerate(up.origins))
    h1 = fc[fc["h"] == 1].assign(origin=lambda d: d["origin_week"].map(origin_of))
    weekly = engine_scaled(up, WEEK_DAYS)
    want = weekly.reindex(pd.MultiIndex.from_frame(h1[["origin", "item"]])).to_numpy()
    gap = np.abs(h1["mean"].to_numpy() - want)
    require(
        bool(np.isfinite(want).all() and (gap <= 0.05 + ROUNDING).all()),
        c,
        f"weekly forecast != engine mean x 7/10 (max gap {np.nanmax(gap):.2f})",
    )
    dates = sales.drop_duplicates("week").sort_values("week")["date"].astype(str).tolist()
    require(dates == up.origins[: len(dates)], c, "sales weeks do not follow the engine origins")

    plant, bom = up.production_items, up.production_bom
    skus = set(plant.loc[plant["is_sku"].astype(bool), "item"])
    recipes = set(plant.loc[~plant["is_sku"].astype(bool), "item"])
    require(skus == set(up.items), c, _mismatch(skus, up.items))
    require(set(bom["parent"]) == skus, c, "a SKU without a recipe in the BOM")
    require(set(bom["child"]) <= recipes, c, "the BOM uses an unknown recipe")
    require(not bom["parent"].duplicated().any(), c, "a SKU with more than one recipe")
    require(
        set(plant["resource"]) <= set(up.production_resources["resource"]),
        c,
        "an item on an unknown resource",
    )


# ---------------------------------------------------------------- 4. sourcing <-> production


def validate_consistency(up: Upstream) -> None:
    """Sourcing's quarter and production's first 13 weekly forecasts come from the same
    engine numbers, so 13 x the weekly mean must equal the quarterly level."""
    c = "sourcing<->production"
    fc = up.production_forecasts
    first = fc[(fc["origin_week"] == 0) & (fc["h"] == 1)].set_index("item")["mean"]
    level = up.sourcing_items.set_index("item")["level"]
    quarter = first.reindex(level.index) * QUARTER_DAYS / WEEK_DAYS
    gap = (quarter - level).abs()
    # The weekly mean is rounded to 0.1: x 13 that is up to 0.65 units, plus level rounding.
    require(
        bool((gap <= 0.7).all()),
        c,
        f"quarter of weekly forecast != sourcing level (max {gap.max():.2f})",
    )


def validate_all(up: Upstream) -> None:
    validate_forecast(up)
    validate_sourcing(up)
    validate_production(up)
    validate_consistency(up)
