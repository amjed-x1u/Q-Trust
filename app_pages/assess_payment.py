"""Assess a payment: the C1 input and output in one screen.

Inputs: amount (DZD), transaction type, shop category, payer and receiver identifiers, payment time, the payer's
account balance, device and account signals, and the QR signals the integrity layer produces.
Output: APPROVE, REVIEW or BLOCK, the score against the two thresholds, the main signals in plain language, and
two actions for the analyst workflow:
    * send the case to the analyst queue (a candidate case, not a fraud finding)
    * accept the payment and record it in the history, so later payments are scored against it

The model reads only the payer's balance. It has no receiver-balance input, so the page does not ask for one.
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from qtrust.engine import ValidationError
from qtrust.workflow import append_decision_log, record_assessment
from ui.common import get_engine, init_state, t
from ui.components import render_decision_result

init_state()
engine = get_engine()
ALGIERS = timezone(timedelta(hours=1))
# Labels are translated; the values sent to the engine (is_p2p) are not.
TRANSACTION_TYPES = {t("asm.type_shop"): False, t("asm.type_p2p"): True}

st.title(t("asm.title"))
st.caption(t("asm.caption"))

left, right = st.columns([3, 2], gap="large")
with right:
    with st.container(border=True):
        st.markdown(f"**{t('asm.evaluates')}**")
        st.markdown("\n".join(f"- {t('asm.ev' + str(i))}" for i in range(1, 7)))
        th = engine.policy.describe()
        st.markdown(f"**{t('asm.thresholds')}**")
        st.markdown(f"- APPROVE: {t('asm.below')} {th['review_from']:.4f}\n"
                    f"- REVIEW: {t('asm.from')} {th['review_from']:.4f} {t('asm.to')} {th['block_from']:.4f}\n"
                    f"- BLOCK: {t('asm.from')} {th['block_from']:.4f}")
        st.caption(t("asm.recommendation_note"))

with left:
    with st.form("assess_form"):
        st.markdown(f"**{t('asm.sec_transaction')}**")
        c1, c2, c3 = st.columns(3)
        amount = c1.number_input(t("asm.amount"), min_value=1.0, max_value=100000000.0, value=850.0, step=50.0,
                                 help=t("asm.amount_help"))
        category = c2.selectbox(t("asm.category"), engine.categories, index=engine.categories.index("grocery"),
                            format_func=lambda code: t("cat." + code))
        tx_type = c3.selectbox(t("asm.tx_type"), list(TRANSACTION_TYPES), help=t("asm.tx_type_help"))

        st.markdown(f"**{t('asm.sec_sender')}**")
        d1, d2, d3 = st.columns(3)
        payer_id = d1.text_input(t("asm.payer_id"), value="DEMO-PAYER-01", max_chars=64,
                                 help=t("asm.payer_id_help"))
        balance = d2.number_input(t("asm.balance"), min_value=0.0, max_value=100000000.0,
                                  value=60000.0, step=1000.0, help=t("asm.balance_help"))
        payer_wilaya = d3.number_input(t("asm.payer_wilaya"), min_value=1, max_value=58, value=16)

        st.markdown(f"**{t('asm.sec_receiver')}**")
        e1, e2, e3 = st.columns(3)
        receiver_id = e1.text_input(t("asm.receiver_id"), value="MER-DZ-0001", max_chars=64)
        registered = e2.checkbox(t("asm.registered"), value=True)
        account_age = e3.number_input(t("asm.account_age"), min_value=0.0, max_value=36500.0,
                                      value=700.0, step=10.0)
        receiver_wilaya = st.number_input(t("asm.receiver_wilaya"), min_value=1, max_value=58, value=16)

        st.markdown(f"**{t('asm.sec_device')}**")
        f1, f2, f3 = st.columns(3)
        device_id = f1.text_input(t("asm.device_id"), value="usual-phone", max_chars=64)
        device_age = f2.number_input(t("asm.device_age"), min_value=0.0, max_value=36500.0,
                                     value=400.0, step=1.0, help=t("asm.device_age_help"))
        pay_date = f3.date_input(t("asm.date"), value=datetime.now(ALGIERS).date())
        pay_time = st.time_input(t("asm.time"), value=datetime.now(ALGIERS).time().replace(microsecond=0))

        st.markdown(f"**{t('asm.sec_qr')}**")
        q1, q2, q3 = st.columns(3)
        qr_signed = q1.checkbox(t("asm.qr_signed"), value=False)
        qr_valid = q2.checkbox(t("asm.qr_valid"), value=False)
        label_ok = q3.checkbox(t("asm.label_ok"), value=True)
        submitted = st.form_submit_button(t("asm.submit"), type="primary", icon=":material/analytics:")

if submitted:
    local = datetime.combine(pay_date, pay_time, tzinfo=ALGIERS)
    raw = {
        "amount": amount, "category": category, "t": int(local.timestamp()),
        "payer_id": payer_id.strip(), "receiver_id": receiver_id.strip(), "device_id": device_id.strip(),
        "device_age_days": device_age, "payer_balance_dzd": balance,
        "payer_wilaya": int(payer_wilaya), "receiver_wilaya": int(receiver_wilaya),
        "is_p2p": TRANSACTION_TYPES[tx_type], "receiver_registered_merchant": registered,
        "receiver_account_age_days": account_age, "qr_signed": qr_signed,
        "qr_signature_valid": qr_valid, "qr_label_match": label_ok,
    }
    try:
        tx = engine.validate(raw)
        with st.spinner(t("asm.scoring")):
            st.session_state["assess_result"] = {"tx": tx, "result": engine.assess(tx)}
    except ValidationError as e:
        st.session_state["assess_result"] = None
        st.error(str(e), icon=":material/error:")
    except Exception:  # the model could not score: say so, and do not show a made-up result
        st.session_state["assess_result"] = None
        st.error(t("asm.score_failed"), icon=":material/error:")

out = st.session_state.get("assess_result")
if out:
    result, tx = out["result"], out["tx"]
    decision = result["decision"]
    render_decision_result(result, tx)

    with st.expander(t("asm.signals_expander")):
        rows = [{t("asm.col_signal"): s["text"], t("asm.col_feature"): s["feature"],
                 t("asm.col_value"): round(s["value"], 4),
                 t("asm.col_push"): round(s["contribution"], 4)} for s in result["signals"]]
        st.dataframe(pd.DataFrame(rows) if rows else pd.DataFrame(columns=[t("asm.col_signal")]),
                     hide_index=True, width="stretch")
        st.caption(t("asm.contrib_note"))

    a1, a2, _ = st.columns([1, 1, 2])
    if a1.button(t("asm.send"), icon=":material/assignment_ind:", disabled=decision == "APPROVE",
                 help=t("asm.send_help")):
        case = record_assessment(st.session_state["store"], result)
        append_decision_log(st.session_state["store"]["audit"][-1])
        st.session_state["last_case_ref"] = case["ref"]
        st.success(t("asm.sent", ref=case["ref"]), icon=":material/check_circle:")
    if a2.button(t("asm.accept"), icon=":material/done_all:", help=t("asm.accept_help")):
        engine.commit(tx)
        st.success(t("asm.recorded"), icon=":material/done:")
