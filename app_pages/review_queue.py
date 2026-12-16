"""Analyst review queue (C1): candidate cases from the risk engine, analyst dispositions and the decision log.

A REVIEW or BLOCK is a candidate case caught by the system. It becomes a confirmed fraud only when an analyst
records "Confirmed fraud" here. "Legitimate" records a false alarm. Every action is appended to the decision log.
"""
import pandas as pd
import streamlit as st

from qtrust.workflow import (CONFIRMED_FRAUD, ESCALATED, FINAL_STATUSES, LEGITIMATE, MAX_REASON_CHARS,
                             WorkflowError, append_decision_log, apply_disposition, can_transition, queue,
                             summary)
from ui_common import decision_badge, fmt_dzd, fmt_score, init_state, t


def status_label(code):
    """Translated workflow status. The stored code (OPEN, ESCALATED, ...) is never translated."""
    return t("wf." + code)

init_state()
st.title(t("rq.title"))
st.caption(t("rq.caption"))

store = st.session_state["store"]
s = summary(store)
k1, k2, k3, k4 = st.columns(4)
k1.metric(t("rq.k_flagged"), s["decisions"]["REVIEW"] + s["decisions"]["BLOCK"], border=True,
          help=t("rq.k_flagged_help"))
k2.metric(t("rq.k_confirmed"), s["confirmed_fraud"], border=True, help=t("rq.k_confirmed_help"))
k3.metric(t("rq.k_false"), s["legitimate"], border=True)
k4.metric(t("rq.k_waiting"), s["open"] + s["escalated"], border=True)
st.caption(t("rq.session_note"))

open_cases = queue(store)
if not open_cases:
    st.info(t("rq.empty"), icon=":material/inbox:")
else:
    labels = {c["ref"]: f"{c['ref']} · {c['decision']} · {status_label(c['status'])} · score {fmt_score(c['risk_score'])}"
              for c in open_cases}
    ref = st.selectbox(t("rq.open_case"), list(labels), format_func=lambda r: labels[r], key="queue_select")
    case = store["cases"][ref]
    tx = case["transaction"]
    current = case["status"]
    st.markdown(decision_badge(case["decision"]) + f"  ·  {status_label(current)}  ·  {t('rq.case')} **{case['ref']}**")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric(t("rq.payment_type"), t("rq.type_p2p") if tx.get("is_p2p") else t("rq.type_shop"), border=True)
    d2.metric(t("rq.amount"), fmt_dzd(tx["amount"]), border=True)
    d3.metric(t("rq.balance"), fmt_dzd(tx["payer_balance_dzd"]), border=True)
    d4.metric(t("rq.device_age"), f"{tx['device_age_days']:.0f}", border=True)
    st.markdown(f"**{t('rq.why')}**")
    for r in case.get("reasons", []):
        st.write("- " + r)
    if not case.get("reasons"):
        st.caption(t("rq.no_signal"))
    st.caption(case["explanation"])

    st.markdown(f"**{t('rq.disposition')}**")
    reason = st.text_area(t("rq.reason"), key=f"reason_{ref}", max_chars=MAX_REASON_CHARS,
                          placeholder=t("rq.reason_help"))
    if st.session_state.get("queue_error"):
        st.error(st.session_state["queue_error"], icon=":material/error:")
    b1, b2, b3 = st.columns(3)
    for col, action, text, kind, icon in (
            (b1, CONFIRMED_FRAUD, t("rq.confirm_fraud"), "primary", ":material/gpp_bad:"),
            (b2, LEGITIMATE, t("rq.legitimate"), "secondary", ":material/verified:"),
            (b3, ESCALATED, t("rq.escalate"), "secondary", ":material/arrow_upward:")):
        allowed = can_transition(current, action)
        if col.button(text, key=f"act_{action}_{ref}", type=kind, width="stretch", icon=icon, disabled=not allowed,
                      help=None if allowed else t("rq.not_available", status=status_label(current))):
            try:
                apply_disposition(store, ref, action, reason)
                append_decision_log(store["audit"][-1])
            except WorkflowError as e:
                st.session_state["queue_error"] = str(e)
            else:
                st.session_state.pop("queue_error", None)
            st.rerun()

st.divider()
st.subheader(t("rq.outcomes"))
done = [c for c in store["cases"].values() if c["status"] in FINAL_STATUSES or c["status"] == ESCALATED]
if not done:
    st.caption(t("rq.no_outcomes"))
else:
    rows = [{t("rq.col_case"): c["ref"], t("rq.col_decision"): c["decision"],
             t("rq.col_outcome"): status_label(c["status"]),
             t("rq.col_changed"): c["status_utc"], t("rq.col_reason"): c["reason"]}
            for c in sorted(done, key=lambda c: c["status_utc"] or "", reverse=True)]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={t("rq.col_reason"): st.column_config.TextColumn(width="large")})
