"""Analyst review queue (C1): candidate cases from the risk engine, analyst dispositions and the decision log.

A REVIEW or BLOCK is a candidate case caught by the system. It becomes a confirmed fraud only when an analyst
records "Confirmed fraud" here. "Legitimate" records a false alarm. Every action is appended to the decision log.
"""
import pandas as pd
import streamlit as st

from qtrust.workflow import (CONFIRMED_FRAUD, ESCALATED, FINAL_STATUSES, LEGITIMATE, MAX_REASON_CHARS,
                             WorkflowError, append_decision_log, apply_disposition, can_transition, queue,
                             read_decision_log, status_label, summary)
from ui_common import decision_badge, fmt_dzd, fmt_score, init_state

init_state()
st.title("Analyst review queue")
st.caption("REVIEW and BLOCK cases wait here for a human decision. A flag is a candidate case. Only an analyst's "
           "disposition records a confirmed fraud or a false alarm.")

store = st.session_state["store"]
s = summary(store)
k1, k2, k3, k4 = st.columns(4)
k1.metric("Candidate cases (flagged)", s["decisions"]["REVIEW"] + s["decisions"]["BLOCK"], border=True,
          help="Payments the system sent to REVIEW or BLOCK in this session.")
k2.metric("Confirmed fraud (analyst)", s["confirmed_fraud"], border=True,
          help="Only analyst dispositions count here.")
k3.metric("False alarms (analyst: legitimate)", s["legitimate"], border=True)
k4.metric("Waiting for a decision", s["open"] + s["escalated"], border=True)
st.caption("Session data: these cases live in this browser session. Every action is also written to "
           f"the decision log (`data/decision_log.jsonl`), which holds no amounts or identifiers.")

open_cases = queue(store)
if not open_cases:
    st.info("The queue is empty. Send an assessment from **Assess a payment** to see it here.",
            icon=":material/inbox:")
else:
    labels = {c["ref"]: f"{c['ref']} · {c['decision']} · {status_label(c['status'])} · score {fmt_score(c['risk_score'])}"
              for c in open_cases}
    ref = st.selectbox("Open case", list(labels), format_func=lambda r: labels[r], key="queue_select")
    case = store["cases"][ref]
    tx = case["transaction"]
    current = case["status"]
    st.markdown(decision_badge(case["decision"]) + f"  ·  {status_label(current)}  ·  case **{case['ref']}**")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Payment type", "Person-to-person" if tx.get("is_p2p") else "QR / merchant", border=True)
    d2.metric("Amount", fmt_dzd(tx["amount"]), border=True)
    d3.metric("Payer balance before", fmt_dzd(tx["payer_balance_dzd"]), border=True)
    d4.metric("Device age (days)", f"{tx['device_age_days']:.0f}", border=True)
    st.markdown("**Why it was flagged**")
    for r in case.get("reasons", []):
        st.write("- " + r)
    if not case.get("reasons"):
        st.caption("No signal recorded.")
    st.caption(case["explanation"])

    st.markdown("**Analyst disposition**")
    reason = st.text_area("Reason or notes (optional)", key=f"reason_{ref}", max_chars=MAX_REASON_CHARS,
                          placeholder="Why you reached this outcome. Do not enter account or card numbers.")
    if st.session_state.get("queue_error"):
        st.error(st.session_state["queue_error"], icon=":material/error:")
    b1, b2, b3 = st.columns(3)
    for col, action, text, kind, icon in (
            (b1, CONFIRMED_FRAUD, "Confirmed fraud", "primary", ":material/gpp_bad:"),
            (b2, LEGITIMATE, "Legitimate (false alarm)", "secondary", ":material/verified:"),
            (b3, ESCALATED, "Escalate", "secondary", ":material/arrow_upward:")):
        allowed = can_transition(current, action)
        if col.button(text, key=f"act_{action}_{ref}", type=kind, width="stretch", icon=icon, disabled=not allowed,
                      help=None if allowed else f"Not available: the case is '{status_label(current)}'."):
            try:
                apply_disposition(store, ref, action, reason)
                append_decision_log(store["audit"][-1])
            except WorkflowError as e:
                st.session_state["queue_error"] = str(e)
            else:
                st.session_state.pop("queue_error", None)
            st.rerun()

st.divider()
st.subheader("Outcomes and escalations (this session)")
done = [c for c in store["cases"].values() if c["status"] in FINAL_STATUSES or c["status"] == ESCALATED]
if not done:
    st.caption("No analyst outcomes yet in this session.")
else:
    rows = [{"case": c["ref"], "model decision": c["decision"], "analyst outcome": status_label(c["status"]),
             "changed (UTC)": c["status_utc"], "reason": c["reason"]}
            for c in sorted(done, key=lambda c: c["status_utc"] or "", reverse=True)]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"reason": st.column_config.TextColumn(width="large")})
