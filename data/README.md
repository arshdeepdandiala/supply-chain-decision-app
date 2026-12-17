# Data

No employer data. Everything in `data/upstream/` is a published output of the four core repos, which build on public
Walmart M5 sales and documented synthetic generators.

`python -m decision_app.sources` refreshes the snapshot. It downloads each file at a pinned ref, cuts the engine's
forecast contract to the 30 planned items at the CA DC, checks every hand-off (`src/decision_app/contracts.py`) and
refuses to write a snapshot that fails. `MANIFEST.json` records each file's repo, ref, URL and SHA-256.

| File | From | What it is |
| --- | --- | --- |
| `forecast_quantiles.csv` | demand-forecast-replenishment (commit 9095f75: the DC contract came after v2.0.0) | Engine forecast: 10-day mean, std and quantiles for 30 items at the CA DC, 51 weekly origins |
| `sourcing_*.csv` | supplier-allocation-milp v2.0.0 | Quarterly demand model, suppliers, regions, price tiers, item costs, recommended contract, baselines |
| `production_*.csv` | capacitated-lot-sizing v2.0.0 | SKUs, weekly forecasts and sales, plant (items, BOM, resources), rolling-run and sensitivity results |
| `forecast_policy_summary.csv`, `forecast_fva.csv` | demand-forecast-replenishment v2.0.0 | Policy cost under three demand views; forecast value added step by step |
| `inventory_network.csv` | inventory-optimization v2.0.0 | DC + 4 stores: every v2 setting and the days-of-cover rule, fill vs inventory |
| `sourcing_policies.csv`, `sourcing_frontier.csv` | supplier-allocation-milp v2.0.0 | All policies on 10,000 out-of-sample quarters; CVaR and share-cap sweeps |

Units: forecasts and sales are M5 units at the CA DC. The production plant runs at 20 times that volume
(`production_resources.csv`, `volume_scale`), and core 3's quarterly level is the engine mean × 91/10.
