"""Entry point: `streamlit run app/streamlit_app.py`."""

import streamlit as st

st.set_page_config(page_title="Supply chain decision app", page_icon="📦", layout="wide")

pages = [
    st.Page("steps/overview.py", title="Overview", icon="🧭", default=True),
    st.Page("steps/forecast.py", title="1. Forecast", icon="📈"),
    st.Page("steps/inventory.py", title="2. Inventory policy", icon="📦"),
    st.Page("steps/sourcing.py", title="3. Sourcing", icon="🤝"),
    st.Page("steps/production.py", title="4. Production", icon="🏭"),
    st.Page("steps/scenarios.py", title="What if?", icon="🔀"),
]
st.navigation(pages).run()
