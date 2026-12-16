"""System architecture: how a payment moves through the prototype, and where each part lives."""
import streamlit as st

st.title("System architecture")
st.caption("From the QR code to the analyst's decision log. Each box is a file in this project.")

st.markdown("### Flow of one payment")
st.graphviz_chart("""
digraph G {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#111A2E", fontcolor="#E8EEF9", color="#4F7CFF"];
  edge [color="#8EA0C8"];
  qr [label="QR code or payment form"];
  integrity [label="QR integrity\\nqtrust/qr/integrity.py"];
  feat [label="24 features\\nqtrust/features.py"];
  hist [label="Payment history\\nqtrust/history.py (SQLite)"];
  model [label="QR-Sim XGBoost\\nqtrust/xgb.py + model/"];
  policy [label="Two thresholds\\nqtrust/policy.py"];
  combine [label="Combined recommendation\\nqtrust/qr/decision.py"];
  queue [label="Analyst queue\\nqtrust/workflow.py"];
  log [label="Decision log\\ndata/decision_log.jsonl"];
  qr -> integrity -> combine;
  qr -> feat; hist -> feat -> model -> policy -> combine;
  combine -> queue -> log;
}
""")

st.markdown("### Components")
st.markdown(
    "| Part | File | What it does |\n"
    "|---|---|---|\n"
    "| Risk engine | `qtrust/engine.py` | Validates the payment, scores it, returns APPROVE, REVIEW or BLOCK with reasons |\n"
    "| Features | `qtrust/features.py` | Builds the 24 pre-transaction features, the same definitions as training |\n"
    "| History | `qtrust/history.py` | Earlier payments only, salted hashes of identifiers, written after acceptance |\n"
    "| Model | `qtrust/xgb.py`, `model/qrsim_xgb.json` | Pure-Python XGBoost walker, no xgboost library needed at runtime |\n"
    "| Policy | `qtrust/policy.py` | Two thresholds and plain-language reasons |\n"
    "| QR layer | `qtrust/qr/` | Signed QR payloads (Ed25519), merchant registry, replay protection, integrity checks |\n"
    "| Analyst workflow | `qtrust/workflow.py` | Queue, dispositions, audit entries, append-only decision log |\n"
    "| Evaluation | `training/evaluate_qrsim.py` | Reproduces the test metrics, C1 counts and charts in `reports/qrsim/` |\n"
    "| Training data | `training/generate_qrsim_dz.py` | Generates QR-Sim DZ, a synthetic dataset (seed 2026) |\n"
    "| Web API | `app.py` | Flask: `/api/assess`, `/api/commit`, `/api/model-info`, QR endpoints (127.0.0.1 only) |\n"
    "| Web app | `streamlit_app.py`, `app_pages/` | The screens for the bank, the customer and the analyst |\n")

st.markdown("### Decision rules")
st.markdown("- The risk score is compared with two thresholds chosen on the validation window only.\n"
            "- A QR that fails an integrity check can raise the recommendation to VERIFY or BLOCK, never lower it.\n"
            "- The final response is the highest of the QR and risk recommendations.\n"
            "- Nothing is moved, blocked or confirmed as fraud by the system. Only an analyst disposition records an outcome.")
