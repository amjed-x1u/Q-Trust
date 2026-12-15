import pandas as pd
import streamlit as st

from qtrust_service import DISCLAIMER_EN
from qtrust_service_v3 import DISCLAIMER_V3
from qtrust_workflow import status_label
from ui_common import decision_badge, TYPE_LABELS, fmt_dzd, fmt_score, get_legacy_service

st.title("Transaction risk assessment")
st.caption("Detailed explanation for one assessed transaction. Every value comes from the model's own decision path.")

store = st.session_state["store"]
service = get_legacy_service()  # used only for cases scored by the legacy engine
cases = sorted(store["cases"].values(), key=lambda c: c["created_utc"], reverse=True)

if not cases:
    st.info("No assessment yet. Use **Scan & analyze** first.", icon=":material/info:")
    st.stop()

refs = [c["ref"] for c in cases]
default_index = refs.index(st.session_state["last_case_ref"]) if st.session_state["last_case_ref"] in refs else 0
ref = st.selectbox("Assessed transaction", refs, index=default_index,
                   format_func=lambda r: f"{r} · {store['cases'][r]['decision']} · {store['cases'][r]['created_utc']} UTC",
                   key="assessment_select")
case = store["cases"][ref]
tx = case["transaction"]

if case.get("engine") == "v3":
    from ui_common import show_local_text
    det = case["details"]
    exp = det["explanation"]
    th = det["thresholds"]
    top = st.columns(4, vertical_alignment="top")
    top[0].markdown("**Decision**")
    top[0].markdown(decision_badge(case["decision"]))
    top[0].caption(f"Analyst status: {status_label(case['status'])}")
    top[1].metric("Risk Score", fmt_score(case["risk_score"]), border=True)
    top[2].metric("T_verify / T_review", f"{th['t_verify']:.4f} / {th['t_review']:.4f}", border=True,
                  help="Chosen on the validation window. Test window used once.")
    top[3].metric("Model", "XGBoost v3", help="263 trees, 22 features, trained on Kaggle.", border=True)

    st.subheader("Transaction inputs")
    h = det["receiver_history"]
    i1, i2, i3, i4 = st.columns(4)
    i1.metric("Type", TYPE_LABELS[tx["type"]].split(" (")[0], border=True)
    i2.metric("Amount", fmt_dzd(tx["amount"]), border=True)
    i3.metric("Receiver balance before", fmt_dzd(tx["oldbalanceDest"]), border=True)
    i4.metric("Local hour", f"{tx['hour']:02d}:00", border=True)
    j1, j2, j3, j4 = st.columns(4)
    j1.metric("Registered merchant", "Yes" if tx.get("dest_is_merchant") else "No", border=True)
    j2.metric("Receiver's earlier payments", h["prev_count"], border=True)
    j3.metric("In the last 24 h", h["count_last_24h"], border=True)
    j4.metric("Hours since last", "none" if h["steps_since_last"] < 0 else h["steps_since_last"], border=True)

    st.subheader("Explanation")
    st.markdown(case["explanation"])
    if case.get("explanation_local"):
        show_local_text(case["explanation_local"], case.get("language", "en"))
    margin = exp["bias"] + sum(c["contribution"] for c in exp["top_contributors"])
    contribs = exp["top_contributors"]
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Main contributing features (effect on the log-odds)**")
        st.echarts_chart({
            "tooltip": {"trigger": "axis"},
            "grid": {"left": 230, "right": 20, "top": 10, "bottom": 30},
            "xAxis": {"type": "value"},
            "yAxis": {"type": "category", "inverse": True, "data": [c["description"] for c in contribs]},
            "series": [{"type": "bar", "data": [
                {"value": round(c["contribution"], 4),
                 "itemStyle": {"color": "#E5484D" if c["contribution"] > 0 else "#2EC4B6"}} for c in contribs]}],
        }, height=320, alt="Bar chart of the features that most raised or lowered this transaction's risk.")
    with right:
        st.markdown("**Model inputs (feature values)**")
        st.dataframe(pd.DataFrame([{"Feature": k, "Value": round(v, 4)} for k, v in det["features"].items()]),
                     hide_index=True, width="stretch", height=320)
    st.caption(f"Baseline (bias) {exp['bias']:.4f} on the log-odds scale; the six largest effects are shown. "
               f"All 22 effects plus the bias give the margin {exp['margin']:.4f}, and "
               "Risk Score = 1 / (1 + e^(-margin)). " + exp["method"])
    st.subheader("Readable factors")
    st.json(det["factors"], expanded=False)
    st.caption(DISCLAIMER_V3)
    st.stop()

pol = service.model.policy

top = st.columns([1, 1, 1, 1], vertical_alignment="top")
top[0].markdown("**Decision**")
top[0].markdown(decision_badge(case["decision"]))
top[0].caption(f"Analyst status: {status_label(case['status'])}")
top[1].metric("Risk Score", fmt_score(case["risk_score"]), border=True)
top[2].metric("T_review (validated)", fmt_score(pol.t_review), border=True)
top[3].metric("T_block", "Disabled" if not pol.block_enabled else fmt_score(pol.t_block), border=True,
              help="BLOCK is disabled until a blocking threshold is validated with a cost model.")

st.subheader("Transaction inputs")
i1, i2, i3, i4 = st.columns(4)
i1.metric("Type", TYPE_LABELS[tx["type"]].split(" (")[0], border=True)
i2.metric("Amount", fmt_dzd(tx["amount"]), border=True)
i3.metric("Sender balance before", fmt_dzd(tx["oldbalanceOrg"]), border=True)
i4.metric("Receiver balance before", fmt_dzd(tx["oldbalanceDest"]), border=True)

st.subheader("Explanation")
st.markdown(case["explanation"])

exp = service.assess(tx)["explanation"]  # recomputed from the live model: proves the case is reproducible
if abs(exp["root_value"] + sum(s["contribution"] for s in exp["decision_path"]) - case["risk_score"]) > 1e-9:
    st.error("Explanation does not add up to the stored score. The model file may have changed.")

left, right = st.columns([3, 2])
with left:
    st.markdown("**Decision path (splits the model applied)**")
    rows = [{
        "Step": i + 1,
        "Feature": s["feature"],
        "Actual value": round(s["feature_value"], 4),
        "Rule": f"{s['operator']} {s['threshold']:.4f}",
        "Effect on score": round(s["contribution"], 6),
        "Direction": "raises risk" if s["contribution"] > 0 else "lowers risk",
    } for i, s in enumerate(exp["decision_path"])]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(f"Baseline (root) score {exp['root_value']:.6f}. The effects above add up to the final score. "
               "Feature values are model inputs (log-scaled or 0/1), not raw DZD.")
with right:
    st.markdown("**Main contributing features**")
    contribs = exp["top_contributors"]
    st.echarts_chart({
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 170, "right": 20, "top": 10, "bottom": 30},
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category", "inverse": True, "data": [c["description"] for c in contribs]},
        "series": [{"type": "bar", "data": [
            {"value": round(c["contribution"], 6),
             "itemStyle": {"color": "#E5484D" if c["contribution"] > 0 else "#2EC4B6"}} for c in contribs]}],
    }, height=300, alt="Bar chart of the features that most raised or lowered this transaction's risk score.")

st.subheader("Engineered factors")
st.json(service.model.explain(tx), expanded=False)
st.caption(f"Method: {exp['method']}")
st.caption(DISCLAIMER_EN)
