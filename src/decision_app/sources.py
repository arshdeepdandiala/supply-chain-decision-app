"""Where the app's inputs come from: the published v2.0.0 outputs of the four core repos.

``python -m decision_app.sources`` downloads each file at its pinned ref, keeps only what the
app needs (the engine contract is cut to the 30 items at the CA DC), validates every hand-off
(``contracts.py``) and writes ``data/upstream/`` plus ``MANIFEST.json`` with each file's ref,
URL and SHA-256. The snapshot is committed, so the app, tests and CI never need the network.

Refs: every repo at its v2.0.0 tag, except the engine's DC contract, which was published after
the engine's v2.0.0 tag and is pinned to that commit.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

OWNER = "arshdeepdandiala"
TAG = "v2.0.0"
ENGINE_CONTRACT_REF = (
    "9095f75c5fa79214a969272f65e308b73a5301bc"  # engine PR #15: CA_1-4 + CA DC contract
)
OUT_DIR = Path("data/upstream")
DC_STORE = "CA"


@dataclass(frozen=True)
class Source:
    repo: str  # GitHub repo name
    path: str  # file in that repo
    name: str  # file name in data/upstream/
    step: str  # which planning step owns it
    ref: str = TAG  # tag or commit

    @property
    def url(self) -> str:
        return f"https://raw.githubusercontent.com/{OWNER}/{self.repo}/{self.ref}/{self.path}"


ENGINE = "demand-forecast-replenishment"
IOPT = "inventory-optimization"
SOURCING = "supplier-allocation-milp"
PRODUCTION = "capacitated-lot-sizing"

SOURCES = (
    # Inputs: the hand-offs the contracts check.
    Source(
        ENGINE,
        "forecasts/quantiles.csv.gz",
        "forecast_quantiles.csv",
        "forecast",
        ENGINE_CONTRACT_REF,
    ),
    Source(SOURCING, "data/v2/items.csv", "sourcing_items.csv", "sourcing"),
    Source(SOURCING, "data/v2/demand_model.csv", "sourcing_demand_model.csv", "sourcing"),
    Source(SOURCING, "data/v2/suppliers.csv", "sourcing_suppliers.csv", "sourcing"),
    Source(SOURCING, "data/v2/regions.csv", "sourcing_regions.csv", "sourcing"),
    Source(SOURCING, "data/v2/offers.csv", "sourcing_offers.csv", "sourcing"),
    Source(SOURCING, "data/v2/item_costs.csv", "sourcing_item_costs.csv", "sourcing"),
    Source(SOURCING, "results/v2_two_stage_allocation.csv", "sourcing_allocation.csv", "sourcing"),
    Source(SOURCING, "results/v2_baselines.csv", "sourcing_baselines.csv", "sourcing"),
    Source(PRODUCTION, "data/v2/skus.csv", "production_skus.csv", "production"),
    Source(PRODUCTION, "data/v2/forecasts.csv", "production_forecasts.csv", "production"),
    Source(PRODUCTION, "data/v2/sales_weekly.csv", "production_sales.csv", "production"),
    Source(PRODUCTION, "data/v2/items.csv", "production_items.csv", "production"),
    Source(PRODUCTION, "data/v2/bom.csv", "production_bom.csv", "production"),
    Source(PRODUCTION, "data/v2/resources.csv", "production_resources.csv", "production"),
    Source(PRODUCTION, "results/v2_rolling.csv", "production_rolling.csv", "production"),
    Source(PRODUCTION, "results/v2_sensitivity.csv", "production_sensitivity.csv", "production"),
    # Published results the pages show next to each step's baseline (README headline numbers).
    Source(
        ENGINE, "results/quantile_policy_summary.csv", "forecast_policy_summary.csv", "forecast"
    ),
    Source(ENGINE, "results/fva.csv", "forecast_fva.csv", "forecast"),
    Source(IOPT, "results/meio_v2.csv", "inventory_network.csv", "inventory"),
    Source(SOURCING, "results/v2_two_stage.csv", "sourcing_policies.csv", "sourcing"),
    Source(SOURCING, "results/v2_frontier.csv", "sourcing_frontier.csv", "sourcing"),
)


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 (fixed https URLs)
        return resp.read()


def read_source(source: Source, raw: bytes) -> pd.DataFrame:
    compression = "gzip" if source.path.endswith(".gz") else None
    return pd.read_csv(io.BytesIO(raw), compression=compression)


def trim_forecast(contract: pd.DataFrame, items: list[str]) -> pd.DataFrame:
    """The engine contract covers ~820 items at 5 locations; the app plans 30 items at the DC."""
    out = contract[(contract["store_id"] == DC_STORE) & contract["item_id"].isin(items)]
    return out.sort_values(["origin", "item_id"]).reset_index(drop=True)


def sync(out_dir: Path = OUT_DIR) -> dict:
    """Download, trim, validate and write the snapshot; returns the manifest."""
    from decision_app import contracts, upstream

    tables, manifest = {}, {"files": {}}
    for src in SOURCES:
        raw = fetch(src.url)
        tables[src.name] = read_source(src, raw)
        manifest["files"][src.name] = {
            "repo": src.repo,
            "path": src.path,
            "ref": src.ref,
            "url": src.url,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "step": src.step,
        }
    items = tables["production_skus.csv"]["item"].astype(str).tolist()
    tables["forecast_quantiles.csv"] = trim_forecast(tables["forecast_quantiles.csv"], items)
    contracts.validate_all(upstream.Upstream.from_tables(tables))  # refuse a bad snapshot
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out_dir / name, index=False)
    (out_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    manifest = sync(args.out)
    print(f"{len(manifest['files'])} files written to {args.out}")


if __name__ == "__main__":
    main()
