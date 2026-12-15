import pandas as pd
import streamlit as st

from qtrust_service import ValidationError, QR_MIN_DZD, QR_MAX_DZD
from qtrust_workflow import record_assessment
from ui_common import (get_service, load_examples, load_golden_v3, decision_badge, TYPE_LABELS, fmt_dzd,
                       fmt_score, is_v3, ui_lang, show_local_text)

TYPES = list(TYPE_LABELS)
service = get_service()
V3 = is_v3(service)
store = st.session_state["store"]


def load_example(tx):
    """Callback: copy a synthetic example into the form fields."""
    st.session_state["form_type"] = tx["type"]
    st.session_state["form_amount"] = float(tx["amount"])
    st.session_state["form_dest"] = float(tx["oldbalanceDest"])
    if V3:
        st.session_state["form_merchant"] = bool(tx.get("dest_is_merchant", False))
        st.session_state["form_hour"] = int(tx.get("hour", 12))
        st.session_state["form_receiver"] = ""
    else:
        st.session_state["form_orig"] = float(tx["oldbalanceOrg"])


st.title("Scan & analyze")
if V3:
    st.caption("Engine v3 (XGBoost trained on Kaggle). Only information available before the payment is used: "
               "amount, type, receiver balance, whether the receiver is a registered merchant, local hour, and the "
               "receiver's earlier payments. The sender's balance is not used.")
else:
    st.caption("Enter the four pre-transaction fields. The score comes from the trained model, "
               "not from fixed demo values. Only balances before the transaction are used.")

with st.expander("Synthetic example transactions (demonstration only)", expanded=False):
    if V3:
        st.caption("Test-window cases exported from Kaggle with the score XGBoost gave them. Synthetic PaySim data "
                   "localized to DZD, not real customer transactions. Receiver history is not loaded with them.")
        golden = load_golden_v3()
        pol = service.model.policy
        picks = []
        for wanted in ("APPROVE", "VERIFY", "REVIEW"):
            picks += [c for c in golden if c["input"]["dest_history"]["prev_count"] == 0
                      and pol.decide(c["expected_score"]) == wanted][:2]
        labels = [f"{TYPE_LABELS[c['input']['type']].split(' (')[0]} · {fmt_dzd(c['input']['amount'])} · "
                  f"{c['input']['hour']:02d}:00" for c in picks]
        st.dataframe(pd.DataFrame([{
            "Example": labels[i],
            "Receiver balance": fmt_dzd(c["input"]["oldbalanceDest"]),
            "Merchant": "yes" if c["input"]["dest_is_merchant"] else "no",
            "Kaggle score": f"{c['expected_score']:.4f}",
            "Reference decision": pol.decide(c["expected_score"]),
        } for i, c in enumerate(picks)]), hide_index=True, width="stretch")
        examples_tx = [c["input"] for c in picks]
    else:
        st.caption("These come from the model's reference test cases. They are synthetic, not real customer transactions.")
        examples = load_examples()[:6]
        labels = [f"{TYPE_LABELS[e['tx']['type']].split(' (')[0]} · {fmt_dzd(e['tx']['amount'])}" for e in examples]
        st.dataframe(pd.DataFrame([{
            "Example": labels[i],
            "Sender balance": fmt_dzd(e["tx"]["oldbalanceOrg"]),
            "Receiver balance": fmt_dzd(e["tx"]["oldbalanceDest"]),
            "Reference decision": e["decision"],
        } for i, e in enumerate(examples)]), hide_index=True, width="stretch")
        examples_tx = [e["tx"] for e in examples]
    pick = st.selectbox("Example to load", range(len(examples_tx)), format_func=lambda i: labels[i],
                        key="example_pick")
    st.button("Load selected example into the form", key="load_example", icon=":material/input:",
              on_click=load_example, args=(examples_tx[pick],))

with st.form("assess_form", border=True):
    st.subheader("Transaction details")
    a, b = st.columns(2, vertical_alignment="bottom")
    amount = a.number_input("Transaction amount (DZD)", min_value=0.01, max_value=100_000_000.0,
                            step=10.0, format="%.2f", key="form_amount",
                            help=f"QR payments must be between {QR_MIN_DZD:,.0f} and {QR_MAX_DZD:,.0f} DZD.")
    tx_type = b.selectbox("Transaction type", TYPES, format_func=lambda t: TYPE_LABELS[t], key="form_type")
    c, d = st.columns(2, vertical_alignment="bottom")
    if V3:
        dest = c.number_input("Receiver balance before transaction (DZD)", min_value=0.0, max_value=100_000_000.0,
                              step=100.0, format="%.2f", key="form_dest")
        receiver = d.text_input("Receiver ID (optional)", key="form_receiver", max_chars=64,
                                placeholder="e.g. MER-DZ-0001 or DZ-C1234",
                                help="Used only to look up the receiver's earlier payments. Stored as a salted hash.")
        e, f = st.columns(2, vertical_alignment="bottom")
        merchant = e.toggle("Receiver is a registered merchant", key="form_merchant",
                            help="In the QR flow this is set only when the merchant's signed QR is verified.")
        hour = f.slider("Local hour (Algeria)", 0, 23, key="form_hour")
    else:
        orig = c.number_input("Sender balance before transaction (DZD)", min_value=0.0, max_value=100_000_000.0,
                              step=100.0, format="%.2f", key="form_orig")
        dest = d.number_input("Receiver balance before transaction (DZD)", min_value=0.0, max_value=100_000_000.0,
                              step=100.0, format="%.2f", key="form_dest")
    submitted = st.form_submit_button("Assess transaction risk", type="primary", icon=":material/manage_search:")

if submitted:
    if V3:
        body = {"amount": amount, "type": tx_type, "oldbalanceDest": dest, "dest_is_merchant": bool(merchant),
                "hour": int(hour), "receiver_id": receiver.strip() or None}
    else:
        body = {"amount": amount, "type": tx_type, "oldbalanceOrg": orig, "oldbalanceDest": dest}
    try:
        tx = service.validate(body)
    except ValidationError as err:
        st.error(str(err), icon=":material/error:")
    else:
        result = service.assess(tx, lang=ui_lang()) if V3 else service.assess(tx)
        case = record_assessment(store, result)
        st.session_state["last_case_ref"] = case["ref"]

if st.session_state["last_case_ref"] and st.session_state["last_case_ref"] in store["cases"]:
    case = store["cases"][st.session_state["last_case_ref"]]
    result_decision = case["decision"]
    st.subheader("Latest result")
    r1, r2, r3, r4 = st.columns(4, vertical_alignment="top")
    r1.markdown("**Decision**")
    r1.markdown(decision_badge(result_decision))
    r2.metric("Risk Score", fmt_score(case["risk_score"]), border=True)
    t = service.model.policy
    if V3:
        r3.metric("Thresholds (verify / review)", f"{t.t_verify:.4f} / {t.t_review:.4f}", border=True,
                  help="Both chosen on the validation window (recall 80 % and 60 %).")
    else:
        r3.metric("Review threshold (T_review)", fmt_score(t.t_review), border=True,
                  help="Validated on the validation window. Scores at or above it are REVIEW.")
    r4.metric("Inference latency", f"{case['latency_ms']:.2f} ms", border=True)
    if result_decision == "APPROVE":
        st.success("Below the verification threshold. No additional check is requested.", icon=":material/check_circle:")
    elif result_decision == "VERIFY":
        st.info("Ask the customer to confirm the payment (for example a confirmation screen showing who receives "
                "the money). This is not a finding of fraud.", icon=":material/how_to_reg:")
    elif result_decision == "REVIEW":
        st.warning("Analyst review recommended. This is not a finding of fraud.", icon=":material/visibility:")
    else:
        st.error("Policy block. This is not a confirmed fraud finding.", icon=":material/block:")
    st.markdown(case["explanation"])
    if case.get("explanation_local"):
        show_local_text(case["explanation_local"], case.get("language", "en"))
    st.page_link("app_pages/risk_assessment.py", label="Open the full risk assessment and explanation",
                 icon=":material/analytics:")
    st.caption(f"Case reference {case['ref']} (added to the review queue when VERIFY, REVIEW or BLOCK).")
