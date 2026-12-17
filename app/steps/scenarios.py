"""Scenarios: change one assumption, re-run the whole cycle, see what moves and why."""

import streamlit as st

from decision_app import live, scenarios, ui

up = ui.upstream()

st.title("What if? Change one assumption, re-run the cycle")
st.write(
    "Each scenario changes one assumption and re-solves inventory policy, sourcing and "
    "production on the same forecast week, then compares them with the base case. Every step "
    "is still shown against today's rule, so you can see whether the model's edge holds up. "
    "Each run takes about half a minute; repeated runs are instant."
)

dates = up.production_sales.drop_duplicates("week").set_index("week")["date"]
c1, c2 = st.columns([2, 1])
week = c2.selectbox(
    "Forecast of the week of", dates.index, index=40, format_func=lambda w: dates[w]
)
base_inputs = live.CycleInputs(origin_week=int(week))
options = scenarios.presets(up, base_inputs)
choice = c1.radio("Scenario", [s.name for s in options])
scen = next(s for s in options if s.name == choice)
st.markdown(f"**What changes:** {scen.knob}.  \n**Where it acts:** {scen.touches}")

if st.button("Run base and scenario", type="primary"):
    with st.spinner("Base case, then the scenario..."):
        st.session_state["scenario"] = (scen, ui.cycle(base_inputs), ui.cycle(scen.inputs))

done = st.session_state.get("scenario")
if done is not None:
    scen, base, result = done
    table = scenarios.compare(base, result)
    st.subheader(scen.name)
    for line in scenarios.explain(table, base, result):
        st.markdown(f"- {line}")
    ui.table(
        table[
            [
                "step",
                "measure",
                "base_model",
                "scenario_model",
                "model_shift",
                "base_edge",
                "scenario_edge",
            ]
        ],
        {
            "base_model": "money",
            "scenario_model": "money",
            "model_shift": "pct",
            "base_edge": "money",
            "scenario_edge": "money",
        },
    )
    st.caption(
        "Edge = the model's saving over today's rule (inventory, production) or its extra "
        "profit (sourcing). Production compares one 12-week plan, which overstates the "
        "rolling saving; read it for direction, not size."
    )
