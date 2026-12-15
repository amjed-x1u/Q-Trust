# Project structure

Q-TRUST prototype: AI transaction risk assessment, a QR payment check, and a Flask API.
All data is synthetic. Nothing here is a fraud finding.

```
qtrust_site/
├── streamlit_app.py        Streamlit web app (entry point)
├── app.py                  Flask API (entry point)
├── ui_common.py            Shared Streamlit helpers, theme and RTL CSS
├── qtrust_i18n.py          Translation lookup (en, fr, ar)
├── app_pages/              One file per Streamlit page
├── qr_*.py                 QR layer: payload, crypto, integrity, decision, pipeline, API, image
├── merchant_registry.py    Merchant registry and demo signing keys
├── replay_store.py         Single-use payment references (SQLite)
├── qtrust_*.py             Scoring engines (v3 XGBoost, legacy Student DZ) and workflow
├── receiver_history.py     Receiver history helper
├── model/                  Model files and policy (do not edit by hand)
├── registry/merchants.json Fictional merchant registry
├── i18n/                   en.json, fr.json, ar.json (all user-facing text)
├── tests/                  pytest suite (both engine modes)
├── training/               Training and evaluation scripts
├── tools/                  Release and QR evaluation scripts
├── reports/                Evaluation reports and charts
├── docs/                   Architecture, API, policy, testing and release notes
├── static/                 Static HTML site and model JSON
├── .streamlit/config.toml  Streamlit theme and server settings
├── requirements.txt        Runtime dependencies
├── requirements-training.txt  Extra packages for training only
├── run_streamlit.bat       Windows launcher for the web app
├── run_api.bat             Windows launcher for the API
├── README.md               Setup and run instructions
└── CLAUDE.md               Project rules for AI-assisted work
```

## Not in the repository (see .gitignore)

- `.venv/` local Python environment
- `local_keys/` demo private keys (regenerated locally)
- `data/*.sqlite` local runtime databases
- `reproduction/`, `training/data/`, `*.joblib` large or private training artifacts
