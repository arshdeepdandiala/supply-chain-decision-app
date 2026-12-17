"""Step 4: what each tank and line makes each week."""

import altair as alt
import streamlit as st

from decision_app import ui, views

up = ui.upstream()

st.title("4. Production: what should each tank and line make each week?")
st.write(
    "The production planner (core repo 4) plans a co-packer's two mixing tanks and two packing "
    "lines in one MIP, re-planned every week for 51 weeks on the engine's forecasts and real "
    "sales. The baseline is what an ERP does: MRP level by level, then capacity repair."
)
ui.comparison(views.production_headline(up))

left, right = st.columns(2)
with left:
    st.subheader("Where the money goes")
    split = views.production_cost_split(up)
    bars = (
        alt.Chart(split)
        .mark_bar(stroke="white", strokeWidth=2)
        .encode(
            x=alt.X(
                "planner:N", title=None, sort=["MRP + repair", "MIP"], axis=alt.Axis(labelAngle=0)
            ),
            y=alt.Y("cost:Q", title="Cost over 51 weeks ($)"),
            color=alt.Color(
                "component:N",
                sort=views.COST_PARTS,
                scale=alt.Scale(
                    domain=views.COST_PARTS, range=["#257de0", "#f47230", "#00b894", "#f2a600"]
                ),
                legend=alt.Legend(orient="top", title=None),
            ),
            order=alt.Order("component_order:Q"),
            tooltip=["planner:N", "component:N", alt.Tooltip("cost:Q", format="$,.0f")],
        )
        .transform_calculate(component_order=f"indexof({views.COST_PARTS}, datum.component)")
    )
    st.altair_chart(bars, width="stretch")
    st.caption(
        "The MIP spends more on changeovers and almost nothing on overtime and late orders: "
        "it builds ahead of busy weeks, which MRP's lot-by-lot sizing cannot see."
    )
with right:
    st.subheader("Frozen window: how many weeks are locked")
    frozen = views.production_frozen(up)
    line = (
        alt.Chart(frozen)
        .mark_line(point=alt.OverlayMarkDef(size=70, filled=True), strokeWidth=2)
        .encode(
            x=alt.X(
                "frozen_weeks:O",
                title="Weeks frozen before re-planning",
                axis=alt.Axis(labelAngle=0),
            ),
            y=alt.Y("total:Q", title="Cost over 51 weeks ($)"),
            color=alt.Color(
                "policy:N",
                scale=ui.role_scale(views.MIP, views.MRP),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=[
                "policy:N",
                "frozen_weeks:O",
                alt.Tooltip("total:Q", format="$,.0f"),
                alt.Tooltip("fill_rate:Q", format=".1%"),
            ],
        )
    )
    st.altair_chart(line, width="stretch")
    st.caption("Freezing weeks calms the plan for the floor but costs money for both planners.")

st.subheader("Does the saving hold up? Six scenarios, both at a 1-week frozen window")
ui.table(
    views.production_scenarios(up),
    {
        "mrp_total": "money",
        "mip_total": "money",
        "mrp_fill": "pct",
        "mip_fill": "pct",
        "saving": "pct",
    },
)
st.caption("A week-by-week tank and line plan comes with live re-solving, the next milestone.")
