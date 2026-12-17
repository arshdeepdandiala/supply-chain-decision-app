"""Overview: the weekly planning cycle, each step's result against today's rule."""

import streamlit as st

from decision_app import contracts, ui, views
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
