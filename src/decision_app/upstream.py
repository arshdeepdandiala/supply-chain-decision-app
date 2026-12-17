"""The snapshot of the four repos' outputs as one object the app and the contracts use."""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

import pandas as pd

from decision_app.sources import OUT_DIR, SOURCES

_FIELDS = {src.name: src.name.removesuffix(".csv") for src in SOURCES}


@dataclass(frozen=True)
class Upstream:
    forecast_quantiles: pd.DataFrame  # engine contract, 30 items at the CA DC, 51 weekly origins
    sourcing_items: pd.DataFrame  # core 3: quarterly demand model per item
    sourcing_demand_model: pd.DataFrame  # core 3: common shock mu, correlation rho
    sourcing_suppliers: pd.DataFrame
    sourcing_regions: pd.DataFrame
    sourcing_offers: pd.DataFrame  # price tiers per supplier and item
    sourcing_item_costs: pd.DataFrame
    sourcing_allocation: pd.DataFrame  # core 3's recommended two-stage contract
    sourcing_baselines: pd.DataFrame
    production_skus: pd.DataFrame  # core 4: SKU table (M5 units)
    production_forecasts: pd.DataFrame  # weekly forecasts by origin and horizon (M5 units)
    production_sales: pd.DataFrame  # actual weekly sales
    production_items: pd.DataFrame  # plant: SKUs and recipes
    production_bom: pd.DataFrame
    production_resources: pd.DataFrame
    production_rolling: pd.DataFrame  # core 4 M4 results
    production_sensitivity: pd.DataFrame  # core 4 M5 results

    @classmethod
    def from_tables(cls, tables: dict[str, pd.DataFrame]) -> Upstream:
        return cls(**{_FIELDS[name]: table for name, table in tables.items()})

    @classmethod
    def load(cls, in_dir: Path = OUT_DIR) -> Upstream:
        return cls(**{f.name: pd.read_csv(in_dir / f"{f.name}.csv") for f in fields(cls)})

    @property
    def items(self) -> list[str]:
        """The 30 planned SKUs, in core 4's order."""
        return self.production_skus["item"].astype(str).tolist()

    @property
    def origins(self) -> list[str]:
        """Weekly forecast origins (ISO dates), oldest first."""
        return sorted(self.forecast_quantiles["origin"].astype(str).unique())
