"""Step 1: the forecasting engine's next-week forecast and its accuracy against a naive one."""

import altair as alt
import streamlit as st

from decision_app import ui, views

up = ui.upstream()

st.title("1. Forecast: how much will each item sell, and how sure are we?")
st.write(
    "The forecasting engine (core repo 1) cleans stock-outs out of the sales history, then "
    "forecasts each item with exponential smoothing and wraps it in quantiles from its own past "
    "errors. Every later step reads those quantiles."
)
ui.comparison(views.forecast_headline(up))
st.caption(
    "Headline from core 1, at the CA_1 store over a held-out year, with short stock-outs counted "
    "as lost demand: the same policy pair at each one's lowest total cost."
)

st.subheader("This week's view at the DC")
weekly = views.weekly_forecast(up)
item = st.selectbox("Item", up.items)
one = weekly[weekly["item"] == item]
base = alt.Chart(one).encode(x=alt.X("date:T", title="Week starting"))
band = base.mark_area(opacity=0.18, color=ui.MODEL_COLOR).encode(
    y=alt.Y("low80:Q", title="Units per week"), y2="high80:Q"
)
lines = one.melt(
    id_vars=["date"], value_vars=["mean", "sales"], var_name="series", value_name="units"
).replace({"series": {"mean": "Forecast", "sales": "Actual sales"}})
line_chart = (
    alt.Chart(lines)
    .mark_line(strokeWidth=2)
    .encode(
        x="date:T",
        y="units:Q",
        color=alt.Color(
            "series:N",
            scale=ui.role_scale("Forecast", "Actual sales"),
            legend=alt.Legend(orient="top", title=None),
        ),
        tooltip=["date:T", "series:N", alt.Tooltip("units:Q", format=",.0f")],
    )
)
st.altair_chart(band + line_chart, width="stretch")
st.caption("Shaded: the forecast's 80% band. Each week's forecast was made before the week began.")

st.subheader("Next-week accuracy, 30 items, 50 weeks")
acc = views.forecast_accuracy(up)
ui.table(acc, {"wape": "pct", "bias": "pct", "inside_80_band": "pct"})
naive, engine = acc["wape"].tolist()
st.info(
    f"At the DC, last week's sales is a hard benchmark for these 30 steady sellers: "
    f"{ui.pct(naive)} error against the engine's {ui.pct(engine)}. The engine earns its keep "
    "elsewhere: at store level, where most items are intermittent (table below), and in the "
    "uncertainty band, which a naive forecast does not give and the inventory step needs. "
    "The band holds about 88% of weeks against 80% intended, so it is slightly wide."
)

st.subheader("Forecast value added at the store (core 1)")
fva = up.forecast_fva[["step", "wape", "bias_pct", "fva_vs_naive_pts"]]
ui.table(fva, {"wape": "pct", "bias_pct": "pct", "fva_vs_naive_pts": "float"})
st.caption(
    "Each row is scored against recorded sales. The cleaned-history model looks worst here on "
    "purpose: it forecasts demand that stock-outs hid, which recorded sales never show. On "
    "weeks without a stock-out it is as accurate as LightGBM with almost no bias."
)
