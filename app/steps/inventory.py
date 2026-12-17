"""Step 2: how much stock, and where, for a target fill rate."""

import altair as alt
import streamlit as st

from decision_app import live, ui, views

up = ui.upstream()

st.title("2. Inventory policy: how much stock, and where?")
st.write(
    "The inventory library (core repo 2) turns the forecast quantiles into safety stock and "
    "order-up-to levels, and decides how much buffer the DC holds versus the stores."
)
headline = views.inventory_headline(up)
ui.comparison(headline)
st.caption(
    f"Network of one DC and four California stores, 823 items, simulated on a held-out year. "
    f"Holding cost changes by {views.inventory_holding_change(up):+.0%}: less stock, but more of "
    "it sits in the stores, where holding a unit costs more."
)

st.subheader("Fill rate against inventory")
frontier = views.inventory_frontier(up)
chart = (
    alt.Chart(frontier)
    .mark_point(filled=True, size=90)
    .encode(
        x=alt.X("inventory:Q", title="Inventory value ($)", scale=alt.Scale(zero=False)),
        y=alt.Y(
            "fill_rate:Q", title="Fill rate", axis=alt.Axis(format="%"), scale=alt.Scale(zero=False)
        ),
        color=alt.Color(
            "policy:N",
            scale=ui.role_scale("v2 guaranteed-service", "Today's rule", "v1 at the same fill"),
            legend=alt.Legend(orient="top", title=None),
        ),
        shape=alt.Shape("policy:N", legend=None),
        tooltip=[
            "policy:N",
            alt.Tooltip("fill_rate:Q", format=".1%"),
            alt.Tooltip("inventory:Q", format="$,.0f"),
        ],
    )
)
st.altair_chart(chart, width="stretch")
st.caption(
    "Up and to the left is better. Each blue point is one DC service level and store fill target."
)

st.subheader("Order-up-to levels for the 30 planned items at the DC (live)")
fill = st.select_slider(
    "Target fill rate (share of demand served from stock)",
    options=[0.90, 0.92, 0.95, 0.97, 0.98, 0.99],
    value=0.95,
    format_func=lambda x: f"{x:.0%}",
)
policy = ui.dc_policy(fill)
rule_value, model_value = (
    policy["rule_avg_stock_value"].sum(),
    policy["model_avg_stock_value"].sum(),
)
c1, c2 = st.columns(2)
c1.metric(
    f"Inventory library, {fill:.0%} fill target",
    ui.money(model_value),
    f"{model_value / rule_value - 1:+.0%} vs today's rule",
    delta_color="inverse",
)
c2.metric(
    "Today's rule: 17 days of cover",
    ui.money(rule_value),
    f"expected fill {ui.pct(live.demand_weighted_fill(policy, 'rule'))}",
    delta_color="off",
)
st.caption(
    "Computed now with `inventory_optimization`: each item's engine quantiles are fitted with a "
    "normal, gamma or negative binomial distribution over the 10-day risk period (weekly "
    "review, 3-day lead time), and the order-up-to level is the smallest that reaches the "
    "target. Average stock is safety stock plus half a week's demand, at unit cost. The rule "
    "over-protects these steady sellers: it buys about 99.9% fill. Core 2 found the fill "
    "formula slightly optimistic under lost sales, which its simulation corrects."
)
ui.table(
    policy[
        [
            "item",
            "family",
            "mean_10d",
            "rule_level",
            "model_level",
            "model_fill",
            "rule_avg_stock_value",
            "model_avg_stock_value",
        ]
    ],
    {
        "mean_10d": "int",
        "rule_level": "int",
        "model_level": "int",
        "model_fill": "pct",
        "rule_avg_stock_value": "money",
        "model_avg_stock_value": "money",
    },
)
