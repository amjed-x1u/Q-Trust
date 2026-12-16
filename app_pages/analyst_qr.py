"""Analyst view of the last QR check made in this session: every integrity check, the risk step, and the
payment reference status. The customer never sees this page.
"""
import pandas as pd
import streamlit as st

from qtrust.qr.ui import analyst_checks, merchant_from_registry
from ui.common import decision_badge, fmt_dzd, get_qr_registry, get_ref_store, t, ui_lang

st.title(t("an.title"))
st.caption(t("an.caption"))

case = st.session_state.get("cust_case")
if not case:
    st.info(t("an.none"), icon=":material/inbox:")
else:
    registry = get_qr_registry()
    result = case["result"]
    integrity = result["integrity"]
    name, mid, verified = merchant_from_registry(result, registry)
    action = result["combined"]["action"]
    qr_type = result["input"].get("qr_type", "dynamic")

    st.markdown(decision_badge(action) + f"  ·  {t('decision.' + action)}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t("an.level"), t("level." + integrity["level"]), border=True)
    c2.metric(t("an.qr_type"), t("an.static") if qr_type == "static" else t("an.dynamic"), border=True)
    c3.metric(t("an.stage"), t("an.stage_confirmed") if case["stage"] == "confirmed" else t("an.stage_checked"),
              border=True)
    c4.metric(t("an.used_refs"), get_ref_store().count(), border=True)

    tx = result.get("transaction")
    rows = {
        t("an.expected"): case["expected"],
        t("an.on_qr"): f"{mid} · {name}" if name else (mid or "-"),
        t("an.reference"): case["ref"] if qr_type == "static" else (integrity["payload"] or {}).get("ref", "-"),
        t("an.amount"): fmt_dzd(tx["amount"]) if tx else fmt_dzd(case["amount"]),
    }
    for label, value in rows.items():
        st.write(f"**{label}:** {value}")

    st.markdown(f"**{t('an.checks')}**")
    st.dataframe(pd.DataFrame(analyst_checks(result, ui_lang())), hide_index=True, width="stretch")
    st.caption(t("an.url_check"))

    st.markdown(f"**{t('an.ai')}**")
    risk = result.get("risk")
    if risk:
        th = risk["thresholds"]
        st.write(f"{risk['decision']} · Risk score {risk['risk_score']:.4f} · review from "
                 f"{th['review_from']:.4f} · block from {th['block_from']:.4f}")
        for reason in risk["reasons"]:
            st.write("- " + reason)
    else:
        st.caption(t("an.ai_none"))

    with st.expander(t("an.technical")):
        st.json({"combined": result["combined"], "timing_ms": result["timing_ms"], "input": result["input"]})
