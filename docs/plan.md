# Plan: supply-chain decision app (core 5, capstone)

Status: proposal for review. This PR contains only this plan and the empty scaffold.

The four core repos each answer one planning question on the same 30 Walmart M5 food items. This app runs them as
one weekly planning cycle, the way a planner or an S&OP meeting would, and lets a non-technical user change the
assumptions and see the cost, service and schedule effects.

| Step | Question | Repo (package) | What the app shows |
| --- | --- | --- | --- |
| 1. Forecast | How much will each item sell, and how sure are we? | [demand-forecast-replenishment](https://github.com/arshdeepdandiala/demand-forecast-replenishment) (`demand_replenishment`) | Forecast and 80% band per item and DC, accuracy vs a naive forecast |
| 2. Inventory policy | How much stock, and where, for a target fill rate? | [inventory-optimization](https://github.com/arshdeepdandiala/inventory-optimization) (`inventory_optimization`) | Safety stock and base stock per item, fill vs inventory $ curve |
| 3. Sourcing | Which suppliers, and how much to contract, given disruptions? | [supplier-allocation-milp](https://github.com/arshdeepdandiala/supplier-allocation-milp) (`supplier_allocation`) | Contract split, expected profit, worst 5% of quarters |
| 4. Production | What should each tank and line make each week? | [capacitated-lot-sizing](https://github.com/arshdeepdandiala/capacitated-lot-sizing) (`lot_sizing`) | 12-week plan as a Gantt-style grid, cost split, vs MRP |

## 1. Business problem

A planner at a food distributor (and its co-packer) runs the same cycle every week in spreadsheets and the ERP:
refresh the forecast, set stock targets, place or adjust supplier contracts, and approve a production plan. Each step
uses the previous step's output, but the tools do not talk to each other, so a change in one assumption (a promo, a
supplier outage, a higher service target) is not traced through to cost and service.

**Question:** given this week's data and the planner's assumptions, what forecast, stock targets, contracts and
production plan should be approved, what do they cost against today's rules, and what changes if an assumption
changes?

## 2. Decision chain and interfaces

No new optimisation model. The capstone's work is the **contracts between the steps**, each a typed, validated
table, so every step can be swapped or re-run alone:

1. **Forecast → policy:** the engine's quantile contract (`forecasts/quantiles.csv.gz`: item, store, origin,
   horizon, mean, quantiles). Already published by core 1 and read by core 2.
2. **Policy → sourcing:** quarterly demand scenarios plus the safety-stock cost per day of supplier lead time
   ($g_{ij}$), as core 3 already uses.
3. **Policy → production:** weekly SKU demand forecast and its error by horizon, the safety stock per SKU.
4. **Sourcing ↔ production:** a capacity check: do the contracted volumes cover the production plan's material
   needs? (Reported, not optimised: an integrated model is out of scope.)

Each contract gets a schema (`pandera` or plain checks) and a test that the upstream repo's published output passes it.

## 3. Approach

- **Streamlit**, multipage: Overview (one week's plan, KPIs vs today's rules), one page per step, and a Scenario page
  (change one assumption, re-run the chain, compare side by side).
- **Two speeds.** Precomputed results from each repo load instantly. A "re-solve" button re-runs a step live with the
  user's settings: forecasting and policy in seconds; the stochastic MILP and the production MIP with a reduced
  scenario count and time budget (HiGHS, under 30 s each), and the app says so.
- **Baselines everywhere.** Every page shows the model next to today's rule (weeks-of-supply stock, careful buyer,
  MRP + repair), so each screen answers "how much better, in $ and service".
- **Deployment:** Streamlit Community Cloud (free), pinned dependencies, the four packages installed from their
  v2.0.0 tags. Caching with `st.cache_data`.
- **Quality:** the core logic lives in `src/decision_app/` (pure functions, tested); the Streamlit pages only lay
  out. Smoke test that every page renders (`streamlit.testing.AppTest`). Ruff, pytest, CI on 3.11/3.12.

## 4. Milestones

| Milestone | Delivers | Done when |
| --- | --- | --- |
| **M1 contracts** | Schemas for the four hand-offs; loaders that read each repo's published v2 outputs; tests | All four contracts validated on real outputs |
| **M2 pages** | Overview + 4 step pages on precomputed results, each with its baseline | `AppTest` renders every page; numbers match each repo's README |
| **M3 live re-solve** | Re-run buttons with reduced budgets; the cycle chained end to end | One full cycle re-solves in under 2 minutes on Streamlit Cloud |
| **M4 scenarios** | Scenario page: service target, promo uplift, supplier outage, plant load, setup cost | Each scenario changes the chain's outputs and is explained on screen |
| **M5 ship** | Deployed app, README with screenshots and a 2-minute walkthrough GIF, v1.0.0, career kit | Public URL works; CI green |

## 5. Scope guard

- No new models and no integrated "one big MILP": the value is the connected workflow and the explanation.
- One region (CA), 30 items, weekly cycle. No user accounts, no database: files and caching only.
- If live re-solve is too slow on the free tier, precomputed scenarios replace it and the README says so.

## 6. Open decisions

1. **Repo name:** `supply-chain-decision-app` (decided).
2. **Live solves on the free tier:** keep them with reduced budgets (recommended) or precomputed only.
3. **Package name:** `decision_app` (recommended) or match the repo name.

## Changes after M1

- **Hand-off 4 is a demand-consistency check, not a capacity check.** Core 3 buys finished items for one DC, while
  core 4's co-packer makes them for about 20 DCs, so contracted volumes and the plant's material needs are not the
  same quantity. The check that matters is that both steps plan the same items on the same engine demand: 13 weeks
  of core 4's weekly forecast must equal core 3's quarterly level.
- **Inputs are a committed snapshot** (`data/upstream/`, 0.8 MB), refreshed by `python -m decision_app.sources` and
  validated before it is written. The app and CI need no network.
- **The engine's DC contract is pinned to a commit**, not to v2.0.0: it was published after that tag (engine PR #15).
- **Contracts are plain pandas checks**, not `pandera`: one fewer dependency, and each check reads as the rule it
  enforces.

## Changes after M2

- **The snapshot also carries each repo's headline results** (5 more files), so every page shows the published number
  next to its baseline and `tests/test_views.py` holds it to the README.
- **Inventory at the DC is computed in the app**, not published by core 2: order-up-to levels for the 30 items from
  the engine's 10-day quantiles (R + L = 10 days), against the 17-days-of-cover rule. Core 2's own headline is its
  DC + 4 stores network.
- **At the DC, a naive forecast is hard to beat.** For the 30 steady sellers, last week's sales gives 12.3% next-week
  WAPE against the engine's 13.6%. The forecast page says so; the engine's value is at store level and in its band.
- **The week-by-week tank and line grid moves to M3**: it needs a live plan, which core 4 does not publish.

## Changes after M3

- **Live re-solves use the core repos' packages**, installed from their v2.0.0 tags: `inventory_optimization` for
  the DC policy (now a fill-rate target, not a cycle service level), `supplier_allocation`'s two-stage MILP on 60
  sampled quarters scored on 2,000 (the study: 200 and 10,000), and `lot_sizing`'s relax-and-fix + fix-and-optimize
  with a 20 s budget next to MRP. A whole cycle takes about 25 s here.
- **The chain is one set of assumptions** (`live.CycleInputs`): the fill target sets the DC's order-up-to levels and
  the plant's safety factor; all steps read the same forecast week. M4 adds the scenario knobs.
- **A single 12-week plan from a standing start flatters the MIP** (about −55% vs MRP, mostly MRP's late orders in
  the first weeks). The page says so and points to the rolling study's −29% as the number to quote.

## Changes after M4

- **Five preset scenarios, one knob each** (`scenarios.py`), each re-running the whole cycle against the base case on
  the same forecast week (week of 2016-02-29 by default). Results there:

  | Scenario | What moves | Model's edge over today's rule |
  | --- | --- | --- |
  | Fill 95% → 98% | DC stock +23%; plant safety stock up | Inventory saving $12.2K → $9.5K (the rule ignores the target) |
  | Demand +20% | DC stock +20%, profit +19%, plant cost +30% | Sourcing gain $7.8K → $5.7K; contract adds a supplier |
  | Largest supplier (S5) out | Profit −2% | Sourcing gain $7.8K → $5.5K |
  | Plant load 70% → 85% | Plant cost +42% | Saving grows (MRP has no slack to repair into) |
  | Setup cost × 2 | Plant cost +61% | Saving grows |

- **A supplier outage is known before contracting**: both the buyer and the model plan without it. An outage that
  strikes after signing is core 3's disruption model, already inside every scored quarter.
- Scenario answers are cached per setting, so a repeated what-if costs nothing.

## M5: ship

- README in the portfolio template, with screenshots and a 35-second walkthrough GIF (`docs/figures/`), version 1.0.0.
- `requirements.txt` installs the package (and its pinned core packages) for Streamlit Community Cloud, which reads it
  ahead of `pyproject.toml`. Deploying needs the owner's sign-in at share.streamlit.io: main file
  `app/streamlit_app.py`, Python 3.12.
