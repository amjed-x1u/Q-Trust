import streamlit as st

st.title("System architecture")
st.caption("One prediction engine and one decision policy serve both the web API and this platform.")

st.markdown("""
```
            training/ (offline, reproducible)                         runtime (no scikit-learn required)
  qtrust_dz_simulator.py ──► synthetic CSV (seed 2026, SHA-256 checked)
            │
  train_student_dz.py ─────► teacher (gradient boosting) ─► student decision tree
  evaluate_and_benchmark.py ► reports/ (metrics, FP analysis, benchmark, PR curve)
            │                                    │
            ▼                                    ▼
  model/qtrust_student_dz_portable.json   model/decision_policy.json  (T_review, T_block disabled)
            │                                    │
            └──────────────┬─────────────────────┘
                           ▼
                 qtrust_portable.py  ── scoring, decision path, contributions
                           ▼
                 qtrust_service.py   ── input validation, decision, plain-language explanation
                  ▲                  ▲
          app.py (Flask API)    streamlit_app.py (platform)
          /api/assess, /api/...  pages in app_pages/, workflow in qtrust_workflow.py
```
""")

st.subheader("Engine v3 (default since this release)")
st.markdown("""
```
  Kaggle notebook (PaySim 6.36 M rows) ─► DZD localization ─► 22 pre-transaction features ─► XGBoost (GPU)
            │                                                                                    │
            ▼                                                                                    ▼
  model/golden_cases_v3.json (500 cases, exact scores)              model/qtrust_xgb_v3.json + _meta.json
                                     │                                         │
                                     └────────► tests/test_xgb_v3.py ◄─────────┘   (0 mismatches required)
  runtime:  receiver_history.py (SQLite) ─► qtrust_features.py ─► qtrust_xgb.py ─► qtrust_service_v3.py
            qtrust_engine.py chooses the engine for app.py, the QR pipeline and this platform.
```
""")
st.markdown("The diagram below describes the legacy Student DZ engine, still available with `QTRUST_ENGINE=legacy`.")

st.subheader("Components")
st.markdown("""
| Component | Role |
|---|---|
| `qtrust_portable.py` | Scores a transaction by walking the exported tree. Returns the decision path and per-split contributions. |
| `qtrust_service.py` | Validates inputs (type, sign, ranges, QR limits). Applies the policy. Builds explanations. |
| `model/decision_policy.json` | Thresholds, their validation source and the BLOCK status. Loaded at startup. |
| `qtrust_workflow.py` | Analyst queue, dispositions and audit history (session-scoped in the demo). |
| `app.py` | Flask API: `GET /api/health`, `GET /api/model-info`, `POST /api/assess`. Serves the static pages. |
| `streamlit_app.py`, `app_pages/` | Presentation platform: dashboard, assessment, review queue, model evidence. |
| `static/index.html`, `standalone_demo.html` | Browser versions. The standalone page embeds the model and runs in JavaScript. |
| `training/` | Simulator, training, evaluation and benchmark scripts. |
""")

st.subheader("Why Flask and Streamlit both exist")
st.markdown("""
- **Flask** keeps a stable HTTP contract (`/api/assess`) that other systems can call and that the older web page uses.
- **Streamlit** is the presentation and analyst workspace. It calls the same `QTrustService` directly, so no
  second scoring code path is introduced.
- Production use would need authentication, persistent storage and monitoring. None is implemented here.
""")

st.subheader("Known duplication")
st.markdown("""
The browser pages (`static/index.html`, `standalone_demo.html`) contain a JavaScript copy of the scorer. It is checked
against the Python engine by `tests/test_js_consistency.py` (requires Node.js; skipped if absent).
""")

st.subheader("Data flow and privacy")
st.markdown("""
- Only four pre-transaction fields are scored. Outcome fields and identifiers are not used.
- The audit history stores references, scores, decisions, explanations and dispositions. It does not store amounts or balances.
- Nothing is sent to an external service.
""")
