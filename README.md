# supply-chain-decision-app

[![CI](https://github.com/arshdeepdandiala/supply-chain-decision-app/actions/workflows/ci.yml/badge.svg)](https://github.com/arshdeepdandiala/supply-chain-decision-app/actions/workflows/ci.yml)

A Streamlit decision-support app that runs forecasting, inventory policy, sourcing and production planning as one
weekly planning cycle, built on four connected repos. Work in progress: see the [plan](docs/plan.md).

## Run it

```bash
pip install -e ".[dev]"
streamlit run app/streamlit_app.py
pytest
```
