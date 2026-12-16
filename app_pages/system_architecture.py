"""System architecture: how a payment moves through the prototype, and where each part lives."""
import streamlit as st

from ui_common import init_state, t

init_state()
st.title(t("arc.title"))
st.caption(t("arc.caption"))

st.markdown(f"### {t('arc.sec_flow')}")
st.graphviz_chart(f"""
digraph G {{
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#111C2E", fontcolor="#F8FAFC", color="#14B8A6"];
  edge [color="#94A3B8"];
  qr [label="{t('arc.n_qr')}"];
  integrity [label="{t('arc.n_integrity')}\\nqtrust/qr/integrity.py"];
  feat [label="{t('arc.n_feat')}\\nqtrust/features.py"];
  hist [label="{t('arc.n_hist')}\\nqtrust/history.py (SQLite)"];
  model [label="{t('arc.n_model')}\\nqtrust/xgb.py + model/"];
  policy [label="{t('arc.n_policy')}\\nqtrust/policy.py"];
  combine [label="{t('arc.n_combine')}\\nqtrust/qr/decision.py"];
  queue [label="{t('arc.n_queue')}\\nqtrust/workflow.py"];
  log [label="{t('arc.n_log')}\\ndata/decision_log.jsonl"];
  qr -> integrity -> combine;
  qr -> feat; hist -> feat -> model -> policy -> combine;
  combine -> queue -> log;
}}
""")

st.markdown(f"### {t('arc.sec_components')}")
st.markdown(
    f"| {t('arc.col_part')} | {t('arc.col_file')} | {t('arc.col_what')} |\n"
    "|---|---|---|\n"
    f"| {t('arc.p_engine')} | `qtrust/engine.py` | {t('arc.w_engine')} |\n"
    f"| {t('arc.p_features')} | `qtrust/features.py` | {t('arc.w_features')} |\n"
    f"| {t('arc.p_history')} | `qtrust/history.py` | {t('arc.w_history')} |\n"
    f"| {t('arc.p_model')} | `qtrust/xgb.py`, `model/qrsim_xgb.json` | {t('arc.w_model')} |\n"
    f"| {t('arc.p_policy')} | `qtrust/policy.py` | {t('arc.w_policy')} |\n"
    f"| {t('arc.p_qr')} | `qtrust/qr/` | {t('arc.w_qr')} |\n"
    f"| {t('arc.p_workflow')} | `qtrust/workflow.py` | {t('arc.w_workflow')} |\n"
    f"| {t('arc.p_eval')} | `training/evaluate_qrsim.py` | {t('arc.w_eval')} |\n"
    f"| {t('arc.p_data')} | `training/generate_qrsim_dz.py` | {t('arc.w_data')} |\n"
    f"| {t('arc.p_api')} | `app.py` | {t('arc.w_api')} |\n"
    f"| {t('arc.p_web')} | `streamlit_app.py`, `app_pages/` | {t('arc.w_web')} |\n")

st.markdown(f"### {t('arc.sec_rules')}")
st.markdown("\n".join("- " + t(key) for key in ("arc.r1", "arc.r2", "arc.r3", "arc.r4")))
