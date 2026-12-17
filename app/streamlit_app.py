"""Entry point: `streamlit run app/streamlit_app.py`."""

import streamlit as st

st.set_page_config(page_title="Supply chain decision app", page_icon="📦", layout="wide")

pages = [
    st.Page("pages/overview.py", title="Overview", icon="🧭", default=True),
    st.Page("pages/forecast.py", title="1. Forecast", icon="📈"),
    st.Page("pages/inventory.py", title="2. Inventory policy", icon="📦"),
    st.Page("pages/sourcing.py", title="3. Sourcing", icon="🤝"),
    st.Page("pages/production.py", title="4. Production", icon="🏭"),
]
st.navigation(pages).run()
