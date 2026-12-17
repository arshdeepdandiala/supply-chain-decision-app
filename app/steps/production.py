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
                legend=alt.Legend(orient="bottom", title=None),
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

st.divider()
st.subheader("Plan the next 12 weeks live")
st.write(
    "Runs core 4's planner now: relax-and-fix then fix-and-optimize with HiGHS on a time "
    "budget, next to MRP with capacity repair, from one week's forecast. The plant starts with "
    "a week of stock and holds back 95% safety stock, as in the rolling study."
)
dates = up.production_sales.drop_duplicates("week").set_index("week")["date"]
c1, c2 = st.columns(2)
week = c1.selectbox("Forecast made in the week of", dates.index, format_func=lambda w: dates[w])
budget = c2.select_slider("MIP time budget (seconds)", options=[10, 20, 30], value=20)
if st.button("Plan 12 weeks", type="primary"):
    with st.spinner(f"Solving the MIP (about {budget} s)..."):
        st.session_state["production_run"] = ui.production(int(week), float(budget))
run = st.session_state.get("production_run")
if run is not None:
    costs = run.costs.pivot(index="planner", columns="component", values="cost")
    costs["total"] = costs.sum(axis=1)
    costs = costs.loc[["MRP + repair", "MIP"], [*views.COST_PARTS, "total"]].reset_index()
    ui.table(costs, {c: "money" for c in [*views.COST_PARTS, "total"]})
    note = f" The MIP found no plan in time and used the {run.fallback}." if run.fallback else ""
    st.caption(
        f"Planned cost on the forecast; MIP solved in {run.seconds['MIP']:.0f} s.{note} "
        "One plan from a standing start flatters the MIP: MRP cannot build bulk ahead for the "
        "first weeks, so most of its gap is late orders. Re-planned every week for a year, the "
        "saving is the 29% above."
    )
    tabs = st.tabs(["MIP plan", "MRP + repair plan"])
    for tab, name in zip(tabs, ["MIP", "MRP + repair"], strict=True):
        grid = run.plans[name].melt(
            id_vars=["item", "resource", "level"], var_name="week", value_name="qty"
        )
        grid = grid[grid["qty"] > 0]
        grid["row"] = grid["resource"] + " · " + grid["item"]
        order = run.plans[name].sort_values(["resource", "item"])
        rows = (order["resource"] + " · " + order["item"]).tolist()
        heat = (
            alt.Chart(grid)
            .mark_rect(stroke="white", strokeWidth=1)
            .encode(
                x=alt.X(
                    "week:O",
                    title=None,
                    sort=list(run.plans[name].columns[3:]),
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y("row:N", title=None, sort=rows, axis=alt.Axis(labelLimit=220)),
                color=alt.Color(
                    "qty:Q", title="Units or kg", scale=alt.Scale(scheme="blues", type="sqrt")
                ),
                tooltip=[
                    "resource:N",
                    "item:N",
                    "level:N",
                    "week:O",
                    alt.Tooltip("qty:Q", format=",.0f"),
                ],
            )
            .properties(height=alt.Step(14))
        )
        tab.altair_chart(heat, width="stretch")
        tab.caption("Each cell is one changeover: a batch made on that tank or line that week.")
