from dataclasses import replace

import pytest

from decision_app import contracts
from decision_app.contracts import ContractError
from decision_app.sources import SOURCES, trim_forecast
from decision_app.upstream import Upstream


@pytest.fixture(scope="module")
def up() -> Upstream:
    return Upstream.load()


def test_snapshot_has_every_source_and_passes(up) -> None:
    assert len(up.items) == 30
    assert len(up.origins) == 51
    contracts.validate_all(up)
    assert {s.name.removesuffix(".csv") for s in SOURCES} == set(up.__dataclass_fields__)


def _broken(up: Upstream, table: str, change) -> Upstream:
    return replace(up, **{table: change(getattr(up, table).copy())})


def _set(df, col, row, value):
    df.loc[df.index[row], col] = value
    return df


CASES = [
    # (contract that must fail, table, change)
    ("forecast", "forecast_quantiles", lambda d: d.drop(columns="q90")),
    ("forecast", "forecast_quantiles", lambda d: d.iloc[1:]),
    ("forecast", "forecast_quantiles", lambda d: _set(d, "q99", 0, -1.0)),
    ("forecast->sourcing", "sourcing_items", lambda d: d.assign(level=d["level"] * 1.1)),
    ("forecast->sourcing", "sourcing_items", lambda d: d.iloc[:-1]),
    ("forecast->sourcing", "sourcing_offers", lambda d: d.assign(unit_price=d["tier"] * 1.0)),
    ("forecast->sourcing", "sourcing_allocation", lambda d: _set(d, "supplier", 0, "S99")),
    ("forecast->production", "production_forecasts", lambda d: d.assign(mean=d["mean"] * 20)),
    ("forecast->production", "production_sales", lambda d: d.assign(date="2015-01-01")),
    ("forecast->production", "production_bom", lambda d: d.iloc[1:]),
    ("sourcing<->production", "production_forecasts", lambda d: d.assign(mean=d["mean"] + 1)),
]


@pytest.mark.parametrize(("contract", "table", "change"), CASES)
def test_each_break_names_its_contract(up, contract, table, change) -> None:
    bad = _broken(up, table, change)
    with pytest.raises(ContractError) as err:
        contracts.validate_all(bad)
    # The first contract in chain order that sees the break raises. A shifted weekly forecast
    # also breaks the engine check, which runs first; the consistency check is tested alone below.
    if contract != "sourcing<->production":
        assert err.value.contract == contract


def test_consistency_check_on_its_own(up) -> None:
    fc = up.production_forecasts.copy()
    first = (fc["origin_week"] == 0) & (fc["h"] == 1)
    contracts.validate_consistency(up)
    fc.loc[first, "mean"] += 1.0  # 13 units a quarter more than sourcing plans for
    with pytest.raises(ContractError, match="sourcing<->production"):
        contracts.validate_consistency(replace(up, production_forecasts=fc))


def test_trim_forecast_keeps_the_dc_and_the_items() -> None:
    import pandas as pd

    raw = pd.DataFrame(
        {
            "item_id": ["A", "A", "B", "C"],
            "store_id": ["CA", "CA_1", "CA", "CA"],
            "origin": ["2015-06-01", "2015-06-01", "2015-05-25", "2015-05-25"],
        }
    )
    out = trim_forecast(raw, ["A", "B"])
    assert out[["item_id", "store_id"]].values.tolist() == [["B", "CA"], ["A", "CA"]]
