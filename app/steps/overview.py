"""Overview: the weekly planning cycle, each step's result against today's rule."""

import streamlit as st

from decision_app import contracts, live, ui, views
from decision_app.contracts import ContractError
from decision_app.upstream import manifest

up = ui.upstream()

st.title("One weekly planning cycle, four decisions")
st.write(
    "A food distributor's planner refreshes the forecast, sets stock targets, signs supplier "
    "contracts and approves the co-packer's production plan. Each step below is a separate, "
    "tested model from this portfolio, run on the same 30 Walmart M5 food items, and each is "
    "shown next to the rule a planner would use today."
)

st.graphviz_chart(
    """
    digraph {
      rankdir=LR; node [shape=box, style=rounded, fontname=Helvetica, fontsize=16];
      edge [fontname=Helvetica, fontsize=13];
      F [label="1. Forecast\\nquantiles per item"];
      I [label="2. Inventory policy\\nsafety stock, order-up-to"];
      S [label="3. Sourcing\\nquarterly contracts"];
      P [label="4. Production\\nweekly tank + line plan"];
      F -> I [label="10-day quantiles"];
      I -> S [label="quarterly demand,\\nlead-time cost"];
      I -> P [label="weekly forecast,\\nsafety stock"];
      S -> P [label="same demand\\n(checked)", style=dashed, dir=both];
    }
    """
)

for c in views.all_headlines(up):
    st.subheader(c.step)
    ui.comparison(c)

st.divider()
st.subheader("Run this week's cycle live")
st.write(
    "Re-solves inventory policy, sourcing and production with the core repos' own code, on one "
    "forecast and the same assumptions, each against today's rule. Takes about half a minute."
)
c1, c2, c3 = st.columns(3)
fill = c1.select_slider(
    "Target fill rate", options=[0.90, 0.95, 0.98], value=0.95, format_func=lambda x: f"{x:.0%}"
)
lam = c2.select_slider("Sourcing: weight on worst quarters (λ)", options=[0.0, 0.25], value=0.0)
dates = up.production_sales.drop_duplicates("week").set_index("week")["date"]
week = c3.selectbox("Forecast of the week of", dates.index, format_func=lambda w: dates[w])
if st.button("Run the cycle", type="primary"):
    inputs = live.CycleInputs(fill_target=fill, cvar_weight=lam, origin_week=int(week))
    with st.spinner("Policy, then sourcing, then production..."):
        st.session_state["cycle"] = ui.cycle(inputs)
res = st.session_state.get("cycle")
if res is not None:
    table = live.cycle_table(res)
    ui.table(
        table[
            [
                "step",
                "measure",
                "baseline",
                "model",
                "change",
                "baseline_fill",
                "model_fill",
                "seconds",
            ]
        ],
        {
            "baseline": "money",
            "model": "money",
            "change": "pct",
            "baseline_fill": "pct",
            "model_fill": "pct",
            "seconds": "float",
        },
    )
    st.caption(
        f"Fill target {res.inputs.fill_target:.0%} sets the DC's order-up-to levels and the "
        f"plant's safety factor (z = {live.z_for_fill(res.inputs.fill_target):.2f}). Total "
        f"{sum(res.seconds.values()):.0f} s. The step pages show the detail."
    )

st.divider()
st.subheader("Hand-offs between the steps")
checks = [
    ("Forecast contract", contracts.validate_forecast),
    ("Forecast → sourcing", contracts.validate_sourcing),
    ("Forecast → production", contracts.validate_production),
    ("Sourcing ↔ production (same demand)", contracts.validate_consistency),
]
for name, check in checks:
    try:
        check(up)
        st.markdown(f"✅ **{name}**: passes")
    except ContractError as err:
        st.markdown(f"❌ **{name}**: {err}")

with st.expander("Where the numbers come from"):
    st.write(
        "Each page reads a committed snapshot of the four repos' published outputs, pinned to "
        "a release tag and checked before it is written. Today's results are precomputed; "
        "re-solving a step live comes next."
    )
    rows = [
        {"file": name, "repo": f["repo"], "ref": f["ref"][:12], "step": f["step"]}
        for name, f in manifest()["files"].items()
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
