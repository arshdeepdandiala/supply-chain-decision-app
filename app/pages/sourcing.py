"""Step 3: which suppliers, and how much to contract, given disruptions."""

import altair as alt
import streamlit as st

from decision_app import ui, views

up = ui.upstream()

st.title("3. Sourcing: which suppliers, and how much to contract?")
st.write(
    "The sourcing model (core repo 3) signs quarterly contracts with 8 suppliers in 3 regions. "
    "Demand is uncertain and suppliers sometimes ship only part of an order, so it plans against "
    "200 sampled quarters and is scored on 10,000 new ones."
)
ui.comparison(views.sourcing_headline(up))
st.caption(
    f"A small weight on the worst 5% of quarters (CVaR, λ = 0.25) lifts those quarters by "
    f"{ui.money(views.sourcing_tail_gain(up))} over the buyer, for $0.4K of expected profit."
)

st.subheader("Every policy on the same 10,000 quarters")
ui.table(
    views.sourcing_policies(up),
    {
        "exp_profit": "money",
        "worst5_profit": "money",
        "fill_rate": "pct",
        "contracted_units": "int",
    },
)

left, right = st.columns(2)
with left:
    st.subheader("Recommended contract by supplier")
    split = views.contract_split(up)
    bars = (
        alt.Chart(split)
        .mark_bar(color=ui.MODEL_COLOR, cornerRadiusEnd=4)
        .encode(
            y=alt.Y("supplier:N", sort="-x", title=None),
            x=alt.X("spend:Q", title="Contract spend per quarter ($)"),
            tooltip=[
                "supplier:N",
                "region:N",
                "items:Q",
                alt.Tooltip("spend:Q", format="$,.0f"),
                alt.Tooltip("share_of_spend:Q", format=".0%"),
                alt.Tooltip("fail_prob:Q", title="disruption odds", format=".1%"),
            ],
        )
    )
    st.altair_chart(bars, width="stretch")
    st.caption("Four suppliers in two regions; the cheapest tiers win, spot buys cover shortfalls.")
with right:
    st.subheader("Expected profit vs the worst quarters")
    fr = views.sourcing_frontier(up)
    points = (
        alt.Chart(fr)
        .mark_line(point=alt.OverlayMarkDef(size=70, filled=True), strokeWidth=2)
        .encode(
            x=alt.X(
                "worst5_profit:Q",
                title="Average profit, worst 5% of quarters ($)",
                scale=alt.Scale(zero=False),
            ),
            y=alt.Y("exp_profit:Q", title="Expected profit ($)", scale=alt.Scale(zero=False)),
            color=alt.Color(
                "family:N",
                scale=ui.role_scale("CVaR", "Share cap"),
                legend=alt.Legend(orient="top", title=None),
            ),
            order="sweep:Q",
            tooltip=[
                "setting:N",
                alt.Tooltip("exp_profit:Q", format="$,.0f"),
                alt.Tooltip("worst5_profit:Q", format="$,.0f"),
            ],
        )
    )
    st.altair_chart(points, width="stretch")
    st.caption(
        'Tighter share caps ("always dual-source") lose expected profit and make the bad '
        "quarters worse: the bad quarters come from low demand, not supplier failures."
    )
