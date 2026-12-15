import pandas as pd
import streamlit as st

from qtrust_workflow import (CONFIRMED_FRAUD, ESCALATED, FINAL_STATUSES, LEGITIMATE, MAX_REASON_CHARS,
                             WorkflowError, apply_disposition, can_transition, queue, status_label)
from ui_common import decision_badge, TYPE_LABELS, fmt_dzd, fmt_score

st.title("Analyst review queue")
st.caption("VERIFY, REVIEW and BLOCK cases wait here for a human decision. A model decision is not a confirmed fraud case: "
           "only an analyst action sets one.")
st.warning("Analyst Dispositions are kept in this browser session only. They are not saved to a database and disappear "
           "when the session ends.", icon=":material/warning:")

store = st.session_state["store"]
open_cases = queue(store)


def status_badge(status):
    # Two different colours: a case awaiting initial review is not the same as an escalated case.
    color = "orange" if status == ESCALATED else "blue"
    return f":{color}-badge[{status_label(status)}]"


if not open_cases:
    st.info("The queue is empty. VERIFY, REVIEW and BLOCK decisions from **Scan & analyze** appear here.",
            icon=":material/inbox:")
else:
    labels = {c["ref"]: f"{c['ref']} · {c['decision']} · {status_label(c['status'])} · score {fmt_score(c['risk_score'])}"
              for c in open_cases}
    ref = st.selectbox("Open case", list(labels), format_func=lambda r: labels[r], key="queue_select")
    case = store["cases"][ref]
    tx = case["transaction"]
    current = case["status"]

    st.markdown(decision_badge(case["decision"]) + "  " + status_badge(current)
                + f"  ·  case **{case['ref']}**  ·  model {case['model_version']}")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Type", TYPE_LABELS[tx["type"]].split(" (")[0], border=True)
    d2.metric("Amount", fmt_dzd(tx["amount"]), border=True)
    d3.metric("Sender balance before", fmt_dzd(tx["oldbalanceOrg"]), border=True)
    d4.metric("Receiver balance before", fmt_dzd(tx["oldbalanceDest"]), border=True)
    st.markdown("**Explanation**")
    st.markdown(case["explanation"])

    st.markdown("**Analyst Disposition**")
    st.caption("Record the outcome of your review. Each accepted action is written to the session audit history. "
               "Final outcomes cannot be changed.")
    reason = st.text_area("Reason or notes (optional)", key=f"reason_{ref}", max_chars=MAX_REASON_CHARS,
                          placeholder="Why you reached this outcome. Do not enter account or card numbers.")

    if st.session_state.get("queue_error"):
        st.error(st.session_state["queue_error"], icon=":material/error:")

    b1, b2, b3 = st.columns(3)
    actions = (
        (b1, CONFIRMED_FRAUD, "Confirmed Fraud", "primary", ":material/gpp_bad:"),
        (b2, LEGITIMATE, "Legitimate", "secondary", ":material/verified:"),
        (b3, ESCALATED, "Escalate", "secondary", ":material/arrow_upward:"),
    )
    for col, action, text, kind, icon in actions:
        allowed = can_transition(current, action)
        clicked = col.button(text, key=f"act_{action}_{ref}", type=kind, width="stretch", icon=icon,
                             disabled=not allowed,
                             help=None if allowed else f"Not available: the case is '{status_label(current)}'.")
        if clicked:
            try:
                apply_disposition(store, ref, action, reason)
            except WorkflowError as e:
                st.session_state["queue_error"] = str(e)
            else:
                st.session_state.pop("queue_error", None)
            st.rerun()

st.divider()
escalated_waiting = sum(1 for c in store["cases"].values() if c["status"] == ESCALATED)
st.subheader("Final outcomes and escalations (this session)")
st.caption(f"Escalated cases still waiting: {escalated_waiting}. Escalated cases can be finalised. "
           "Final outcomes (Confirmed Fraud, Legitimate) are terminal.")
done = [c for c in store["cases"].values() if c["status"] in FINAL_STATUSES]
if not done:
    st.caption("No final analyst outcomes yet in this session.")
else:
    rows = [{
        "Reference": c["ref"],
        "Model decision": c["decision"],
        "Analyst outcome": status_label(c["status"]),
        "Changed (UTC)": c["status_utc"],
        "Reason": c["reason"],
    } for c in sorted(done, key=lambda c: c["status_utc"], reverse=True)]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"Reason": st.column_config.TextColumn(width="large")})
