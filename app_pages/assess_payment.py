"""Assess a payment: the C1 input and output in one screen.

Inputs: amount (DZD), merchant or receiver, payer, payment time, device and location signals, and the QR
signals the integrity layer produces. Output: APPROVE, REVIEW or BLOCK, the risk score against the two
thresholds, the main signals in plain language, and two actions for the analyst workflow:
    * send the case to the analyst queue (a candidate case, not a fraud finding)
    * accept the payment and record it in the history, so later payments are scored against it
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from qtrust.engine import ValidationError
from qtrust.workflow import append_decision_log, record_assessment
from ui_common import decision_badge, fmt_dzd, fmt_score, get_engine, init_state

init_state()
engine = get_engine()
ALGIERS = timezone(timedelta(hours=1))
TYPE_HELP = "Person-to-person transfers are scored as is_p2p = 1."

st.title("Assess a payment")
st.caption("Enter what is known before the payment is made. The model never sees the label or the scenario.")

with st.form("assess_form"):
    c1, c2, c3 = st.columns(3)
    amount = c1.number_input("Amount (DZD)", min_value=1.0, max_value=100000000.0, value=850.0, step=50.0)
    category = c2.selectbox("Shop category", engine.categories, index=engine.categories.index("grocery"))
    is_p2p = c3.checkbox("Person-to-person transfer", value=False, help=TYPE_HELP)

    d1, d2, d3 = st.columns(3)
    payer_id = d1.text_input("Payer identifier", value="DEMO-PAYER-01", max_chars=64,
                             help="Pseudonymous. Stored as a salted hash, never in clear text.")
    receiver_id = d2.text_input("Receiver identifier (merchant or person)", value="MER-DZ-0001", max_chars=64)
    registered = d3.checkbox("Receiver is a registered merchant", value=True)

    e1, e2, e3 = st.columns(3)
    pay_date = e1.date_input("Payment date (Algeria time)", value=datetime.now(ALGIERS).date())
    pay_time = e2.time_input("Payment time (Algeria time)", value=datetime.now(ALGIERS).time().replace(microsecond=0))
    balance = e3.number_input("Payer account balance (DZD)", min_value=0.0, max_value=100000000.0,
                              value=60000.0, step=1000.0)

    f1, f2, f3 = st.columns(3)
    device_id = f1.text_input("Device identifier", value="usual-phone", max_chars=64)
    device_age = f2.number_input("Device age (days, at first sight)", min_value=0.0, max_value=36500.0,
                                 value=400.0, step=1.0, help="0 means a phone the payer has just started using.")
    account_age = f3.number_input("Receiver account age (days)", min_value=0.0, max_value=36500.0,
                                  value=700.0, step=10.0)

    g1, g2, g3 = st.columns(3)
    payer_wilaya = g1.number_input("Payer wilaya (1-58)", min_value=1, max_value=58, value=16)
    receiver_wilaya = g2.number_input("Receiver wilaya (1-58)", min_value=1, max_value=58, value=16)
    st.markdown("**QR signals** (from the QR integrity layer; a plain bank transfer has none)")
    q1, q2, q3 = st.columns(3)
    qr_signed = q1.checkbox("QR code is signed by the merchant", value=False)
    qr_valid = q2.checkbox("Signature verified", value=False)
    label_ok = q3.checkbox("Shop name matches the registry", value=True)
    submitted = st.form_submit_button("Assess payment", type="primary", icon=":material/analytics:")

if submitted:
    local = datetime.combine(pay_date, pay_time, tzinfo=ALGIERS)
    raw = {
        "amount": amount, "category": category, "t": int(local.timestamp()),
        "payer_id": payer_id.strip(), "receiver_id": receiver_id.strip(), "device_id": device_id.strip(),
        "device_age_days": device_age, "payer_balance_dzd": balance,
        "payer_wilaya": int(payer_wilaya), "receiver_wilaya": int(receiver_wilaya),
        "is_p2p": is_p2p, "receiver_registered_merchant": registered,
        "receiver_account_age_days": account_age, "qr_signed": qr_signed,
        "qr_signature_valid": qr_valid, "qr_label_match": label_ok,
    }
    try:
        tx = engine.validate(raw)
        st.session_state["assess_result"] = {"tx": tx, "result": engine.assess(tx)}
    except ValidationError as e:
        st.session_state["assess_result"] = None
        st.error(str(e), icon=":material/error:")

out = st.session_state.get("assess_result")
if out:
    result, tx = out["result"], out["tx"]
    decision = result["decision"]
    th = result["thresholds"]
    with st.container(border=True):
        left, right = st.columns([1, 2])
        with left:
            st.markdown(decision_badge(decision))
            st.metric("Risk score", fmt_score(result["risk_score"]), border=True)
            st.caption(f"APPROVE below {th['review_from']:.4f} · REVIEW {th['review_from']:.4f} to "
                       f"{th['block_from']:.4f} · BLOCK from {th['block_from']:.4f}")
        with right:
            st.subheader("Why")
            st.write(result["explanation"]["text"])
            for r in result["reasons"]:
                st.write("- " + r)
            if not result["reasons"]:
                st.caption("No signal pushed the risk up.")
        st.caption(f"Amount {fmt_dzd(tx['amount'])} · {tx['category']} · "
                   f"model {result['model']['version']} · latency {result['latency_ms']} ms")
        st.caption(result["disclaimer"])

    with st.expander("Signals and their effect on the score"):
        rows = [{"signal": s["text"], "feature": s["feature"], "value": round(s["value"], 4),
                 "pushes risk up by": round(s["contribution"], 4)} for s in result["signals"]]
        st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(columns=["signal"]),
                     hide_index=True, width="stretch")
        st.caption("Contributions are path attributions from the model's trees. They are not a causal "
                   "explanation and they are not a fraud finding.")

    a1, a2, _ = st.columns([1, 1, 2])
    if a1.button("Send to analyst queue", icon=":material/assignment_ind:", disabled=decision == "APPROVE",
                 help="APPROVE cases are not queued. The analyst sees the case with its reasons."):
        case = record_assessment(st.session_state["store"], result)
        append_decision_log(st.session_state["store"]["audit"][-1])
        st.session_state["last_case_ref"] = case["ref"]
        st.success(f"Case {case['ref']} is in the analyst queue. It is a candidate case, not a fraud finding.",
                   icon=":material/check_circle:")
    if a2.button("Accept payment and record it", icon=":material/done_all:",
                 help="Writes the payment to the history so later payments are scored against it. "
                      "Nothing is transferred in this prototype."):
        engine.commit(tx)
        st.success("Recorded in the payment history. " + str(engine.history.counts()), icon=":material/done:")
