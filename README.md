# supply-chain-decision-app

[![CI](https://github.com/arshdeepdandiala/supply-chain-decision-app/actions/workflows/ci.yml/badge.svg)](https://github.com/arshdeepdandiala/supply-chain-decision-app/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://supply-chain-decision-app-imjx6uvyz7mwkwbltap2mj.streamlit.app)

A Streamlit decision-support app that runs one weekly planning cycle end to end: forecast, inventory policy,
supplier contracts and the co-packer's production plan. Each step is a tested model from its own repo, run on the same
30 Walmart M5 food items and shown next to the rule a planner uses today. A planner can re-solve any step live, run the
whole cycle in about 25 seconds, and ask "what if?" (a higher service target, a promotion, a supplier outage, a busier
plant, dearer changeovers).

> **Result:** every step beats today's rule on the same data. Forecast-driven stock halves total cost
> ($31.4K → $16.2K) at a higher fill rate; the inventory network holds **38% less stock** at 94.7% fill instead of
> 91.9%; stochastic contracts earn **8% more profit** a quarter than a careful buyer; and the multi-level production
> MIP costs **29% less** than MRP with capacity repair. The app shows where each edge holds up and where it shrinks:
> losing the largest supplier cuts the sourcing edge from $7.8K to $5.5K a quarter.

**Try it: [supply-chain-decision-app-imjx6uvyz7mwkwbltap2mj.streamlit.app](https://supply-chain-decision-app-imjx6uvyz7mwkwbltap2mj.streamlit.app)** (the free tier sleeps when idle; the first load takes a minute).

![Walkthrough](docs/figures/walkthrough.gif)

This is core repo 5 of a connected portfolio:

| Step | Repo | Question | Live in the app |
| --- | --- | --- | --- |
| 1. Forecast | [demand-forecast-replenishment](https://github.com/arshdeepdandiala/demand-forecast-replenishment) | How much will each item sell, and how sure are we? | Published quantiles (precomputed) |
| 2. Inventory policy | [inventory-optimization](https://github.com/arshdeepdandiala/inventory-optimization) | How much stock, and where, for a target fill rate? | `inventory_optimization`, ~1 s |
| 3. Sourcing | [supplier-allocation-milp](https://github.com/arshdeepdandiala/supplier-allocation-milp) | Which suppliers, and how much to contract, given disruptions? | Two-stage MILP, ~5 s |
| 4. Production | [capacitated-lot-sizing](https://github.com/arshdeepdandiala/capacitated-lot-sizing) | What should each tank and line make each week? | MIP heuristic vs MRP, ~20 s |

## 1. Business problem

A planner at a food distributor (and its co-packer) runs the same cycle every week in spreadsheets and the ERP:
refresh the forecast, set stock targets, adjust supplier contracts, approve a production plan. Each step uses the
previous step's output, but the tools do not talk to each other, so a change in one assumption is never traced through
to cost and service. The app answers: **given this week's forecast and the planner's assumptions, what should be
approved, what does it cost against today's rules, and what changes if an assumption changes?**

## 2. Formulation: the hand-offs

No new optimisation model: each step's model is formulated in its own repo. The capstone's work is the **contracts
between the steps**, each a validated table (`src/decision_app/contracts.py`), checked on every snapshot refresh and
shown live on the overview page.

Let $\mu_{j,o}$ be the engine's 10-day mean forecast of item $j$ at the CA DC from origin week $o$, $\sigma_{j,o}$ its
standard deviation, and $Q_{j,o}(p)$ its quantiles ($p \in \{0.5, 0.8, 0.9, 0.95, 0.98, 0.99\}$).

| Hand-off | Rule checked | Tolerance (rounding in the files) |
| --- | --- | --- |
| Forecast contract | one horizon, full item × origin grid, consecutive weeks, $Q_{j,o}(p)$ non-decreasing in $p$, values $\ge 0$ | 0.011 units |
| Forecast → sourcing | quarterly level $L_j = \mu_{j,o_0} \cdot 91/10$, 10-day spread $= \sigma_{j,o_0}$ | 0.06 units |
| Forecast → production | weekly forecast $d_{j,o,1} = \mu_{j,o} \cdot 7/10$; sales weeks = forecast origins; one recipe per SKU | 0.06 units |
| Sourcing ↔ production | both plan the same demand: $13 \cdot d_{j,o_0,1} = L_j$ | 0.7 units |

The live cycle shares one set of assumptions (`live.CycleInputs`). The fill target $\beta$ sets both the DC's
order-up-to levels and the plant's safety factor:

$$S_j = \min\{S \in \mathbb{Z}_{\ge 0} : \text{fill}(S;\ D_j^{R+L}) \ge \beta\}, \qquad z = \Phi^{-1}(\beta),$$

where $D_j^{R+L}$ is the distribution `inventory_optimization` fits to the engine's quantiles over the 10-day risk
period (weekly review $R = 7$, lead time $L = 3$) and $z$ multiplies the plant's forecast error over its exposure
period, as in core 4.

## 3. Approach

- **Streamlit, multipage** (`app/`): an overview, one page per step and a "What if?" page. Pages only lay out; the
  logic is plain pandas in `src/decision_app/` (`views.py`, `live.py`, `scenarios.py`) and is unit tested.
- **Two speeds.** Every page opens on the repos' published results, held to each README's numbers by
  `tests/test_views.py`. A button re-solves the step live with the repo's own package, on a smaller budget:

  | Step | Live budget | The repo's study |
  | --- | --- | --- |
  | Sourcing (two-stage SAA, HiGHS) | 60 planning / 2,000 scoring quarters, 20 s | 200 / 10,000, 600 s |
  | Production (relax-and-fix + fix-and-optimize, HiGHS) | 20 s for one 12-week plan | 25 s per weekly re-plan × 51 |

- **Committed snapshot** (`data/upstream/`, 0.86 MB): each repo's outputs at a pinned tag, with SHA-256 in
  `MANIFEST.json`, refreshed and validated by `python -m decision_app.sources`. The app and CI never need the network.
- **Free solvers only** (HiGHS through Pyomo). Results are cached per setting, so a repeated question is instant.

## 4. Results

| Step | Today's rule | Model | Change | Fill: rule → model |
| --- | --- | --- | --- | --- |
| Forecast (CA_1 store, held-out year) | $31.4K total cost | $16.2K | −48% | 96.1% → 99.3% |
| Inventory (DC + 4 stores) | $136.2K stock | $85.0K | −38% | 91.9% → 94.7% |
| Sourcing (per quarter) | $99.9K profit | $107.9K | +8% | 92.4% → 92.7% |
| Production (51 weeks, rolling) | $738K cost | $522K | −29% | 98.1% → 99.9% on time |

![The live cycle](docs/figures/app_cycle.png)

What the app adds on top of the four repos:

- **At the DC, a naive forecast is hard to beat.** For these 30 steady sellers, last week's sales gives a 12.3%
  next-week error against the engine's 13.6%. The engine earns its keep at store level, where most items are
  intermittent, and in its uncertainty band, which the inventory step needs. The forecast page says so.
- **Today's 17-days-of-cover rule over-protects steady sellers.** At the DC it delivers about 99.9% expected fill; the
  library reaches a 95% target with **54% less stock** ($11.8K vs $25.7K).
- **The live sourcing re-solve lands within $0.4K** of the published study on a third of the scenarios.

![A 12-week tank and line plan](docs/figures/app_production_plan.png)

## 5. Scenarios

Each preset changes one assumption and re-runs the whole cycle against the base case (forecast of the week of
2016-02-29):

| Scenario | What moves | The model's edge over today's rule |
| --- | --- | --- |
| Fill target 95% → 98% | DC stock +23%, plant safety factor 1.64 → 2.05 | Inventory saving $12.2K → $9.5K (the rule ignores the target) |
| Demand +20% | DC stock +20%, profit +19%, plant cost +30% | Sourcing gain $7.8K → $5.7K; the contract adds a supplier |
| Largest supplier (S5) unavailable | Profit −2% | Sourcing gain $7.8K → $5.5K |
| Plant load 70% → 85% | Plant cost +42% | Production saving grows: MRP has no slack to repair into |
| Changeovers × 2 | Plant cost +61% | Production saving grows |

![What if the largest supplier is out?](docs/figures/app_scenarios.png)

## 6. Limitations and next steps

- **One region, 30 items, files not a database.** The steps are chained by validated tables, not one integrated
  model; the sourcing ↔ production hand-off checks that both plan the same demand, not that contracts cover the plant.
- **A single live 12-week plan flatters the MIP** (about −55% vs MRP from a standing start). The number to quote is
  the rolling study's −29%, which the page shows.
- **Live budgets are smaller than the studies'**, so live sourcing profits move by a few hundred dollars between
  scenario samples; compare scenarios on the same sample (the app does).
- The forecast step is precomputed: re-fitting the engine needs the 50 MB M5 download. A promo knob scales the
  forecast instead.
- Next: a supplier outage that strikes after signing (core 3's disruption model with one supplier forced down), and
  a store-level view that reuses core 2's network.

## 7. How to run

The quickest test is the [live app](https://supply-chain-decision-app-imjx6uvyz7mwkwbltap2mj.streamlit.app). To run it on your own machine:

```bash
git clone https://github.com/arshdeepdandiala/supply-chain-decision-app && cd supply-chain-decision-app
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"            # installs the core repos' packages from their release tags
streamlit run app/streamlit_app.py # opens http://localhost:8501
pytest                             # 41 tests, about 1.5 minutes
```

Data: no employer data. Everything in `data/upstream/` comes from the four repos, which build on public Walmart M5
sales and documented synthetic generators (see [data/README.md](data/README.md)). Design notes:
[docs/plan.md](docs/plan.md).
