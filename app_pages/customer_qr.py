"""Customer view: pay with a QR code. The confirmation screen shows the merchant name from the registry,
the amount and one decision. Nothing is transferred in this prototype.

Flow: choose the merchant you are paying, paste or upload the QR, enter the amount, check, read the
confirmation screen, confirm. Confirming re-checks the QR and records its payment reference as used.
"""
import secrets

import streamlit as st

from qtrust.qr.registry import DEFAULT_KEY_DIR
from qtrust.qr.payload import QRError
from qtrust.qr.pipeline import DEMO_PAYER_CONTEXT, assess_qr
from qtrust.qr.static import issue_static
from qtrust.qr.scenarios import forged_sticker
from qtrust.qr.ui import customer_summary, safety_checklist
from ui.common import fmt_dzd, get_engine, get_qr_registry, get_ref_store, t, ui_lang

registry = get_qr_registry()
service = get_engine()
lang = ui_lang()
active = [m for m in registry.list_public() if m["status"] == "active"]
ids = [m["merchant_id"] for m in active]
names = {m["merchant_id"]: m["display_name"] for m in active}
name_of = lambda mid: names.get(mid, mid)  # noqa: E731


CHECK_ICONS = {"pass": ("check_circle", "green"), "warn": ("warning", "orange"),
               "fail": ("cancel", "red"), "skip": ("remove_circle_outline", "gray")}


def new_reference():
    return "PAY" + secrets.token_hex(4).upper()


if "cust_ref" not in st.session_state:
    st.session_state["cust_ref"] = new_reference()

st.title(t("cust.title"))
st.caption(t("cust.caption"))
st.caption(t("common.disclaimer"))

expected = st.selectbox(t("cust.expected"), ids, format_func=name_of, key="cust_expected")

with st.expander(t("cust.demo_header")):
    sticker_of = st.selectbox(t("cust.sticker_of"), ids, format_func=name_of, key="cust_sticker_of")
    if st.button(t("cust.make_sticker"), key="cust_make", icon=":material/qr_code_2:"):
        try:
            _, text = issue_static(registry, sticker_of, key_dir=DEFAULT_KEY_DIR)
            st.session_state["cust_qr_text"] = text
            st.session_state.pop("cust_case", None)
            st.session_state["cust_ref"] = new_reference()
            st.success(t("cust.sticker_made", merchant=name_of(sticker_of)))
        except QRError as e:
            st.error(e.message)
    # Attack demo: a sticker that shows this shop's name but pays another account (a "quishing" sticker).
    if st.button(t("cust.make_fake"), key="cust_make_fake", icon=":material/gpp_maybe:"):
        st.session_state["cust_qr_text"] = forged_sticker(registry, expected, key_dir=DEFAULT_KEY_DIR)
        st.session_state.pop("cust_case", None)
        st.session_state["cust_ref"] = new_reference()
        st.warning(t("cust.fake_made", merchant=name_of(expected)), icon=":material/gpp_maybe:")

qr_text = st.text_area(t("cust.qr_text"), key="cust_qr_text", height=80, max_chars=1200)
upload = st.file_uploader(t("cust.upload"), type=["png", "jpg", "jpeg"], key="cust_upload")
amount = st.number_input(t("cust.amount"), min_value=100.0, max_value=500000.0, value=850.0, step=50.0,
                         key="cust_amount")

if st.button(t("cust.check"), type="primary", icon=":material/verified_user:", key="cust_check"):
    payment = {"payer_context": DEMO_PAYER_CONTEXT, "expected_merchant_id": expected, "amount": amount,
               "payment_ref": st.session_state["cust_ref"]}
    source = {"text": qr_text.strip() or None, "image": upload.getvalue() if upload is not None else None}
    result = None
    try:
        if source["image"] is not None:
            result = assess_qr(service, registry, image_bytes=source["image"], **payment)
        elif source["text"] is not None:
            result = assess_qr(service, registry, text=source["text"], **payment)
        else:
            st.warning(t("cust.need_input"))
    except QRError as e:
        st.error(e.message)
    if result is not None:
        st.session_state["qr_checks"] = st.session_state.get("qr_checks", 0) + 1
        st.session_state["cust_case"] = {"result": result, "expected": expected, "amount": amount,
                                         "ref": st.session_state["cust_ref"], "stage": "checked",
                                         "source": source}

case = st.session_state.get("cust_case")
if case:
    summary = customer_summary(case["result"], registry, case["expected"], lang, amount=case["amount"])
    confirmed = case["stage"] == "confirmed"
    with st.container(border=True):
        st.subheader(t("cust.confirm_title"))
        st.caption(t("cust.paying_to"))
        st.markdown(f"### {summary['merchant_name']}")
        if summary["merchant_id"]:
            st.caption(summary["merchant_id"])
        st.metric(t("cust.amount_shown"), fmt_dzd(summary["amount"]) if summary["amount"] else "-")
        if summary["wrong_merchant"]:
            st.error(t("cust.wrong_merchant", actual=summary["actual_name"] or summary["merchant_id"],
                       expected=summary["expected_name"]), icon=":material/block:")
        if summary["action"] == "APPROVE":
            st.success(summary["headline"], icon=":material/check_circle:")
        elif summary["action"] == "VERIFY":
            st.info(summary["headline"], icon=":material/how_to_reg:")
        elif summary["action"] == "REVIEW":
            st.warning(summary["headline"], icon=":material/visibility:")
        else:
            st.error(summary["headline"], icon=":material/block:")
        # Check before you pay: each check in plain words, so the payer sees WHY before any money moves.
        st.markdown(f"**{t('chk.title')}**")
        for row in safety_checklist(case["result"], lang):
            icon, colour = CHECK_ICONS[row["status"]]
            st.markdown(f":{colour}[:material/{icon}:] **{row['label']}** · {t('chk.state_' + row['status'])}")
            st.caption(row["detail"])
        if summary["reasons"]:
            st.markdown(f"**{t('cust.why')}**")
            for reason in summary["reasons"]:
                st.write("- " + reason)
        if confirmed:
            st.success(t("cust.done"), icon=":material/check_circle:")
        else:
            c1, c2 = st.columns(2)
            if c1.button(t("cust.confirm"), type="primary", disabled=not summary["can_pay"],
                         key="cust_confirm", icon=":material/payments:"):
                # Re-check now and record the reference as used. A repeat of this payment is refused.
                src = case["source"]
                final = assess_qr(service, registry, text=src["text"], image_bytes=src["image"],
                                  payer_context=DEMO_PAYER_CONTEXT, expected_merchant_id=case["expected"],
                                  amount=case["amount"], payment_ref=case["ref"],
                                  ref_store=get_ref_store(), consume=True)
                case["result"] = final
                if final["combined"]["action"] == "APPROVE":
                    case["stage"] = "confirmed"
                    st.session_state["cust_ref"] = new_reference()
                st.rerun()
            if c2.button(t("cust.cancel"), key="cust_cancel", icon=":material/restart_alt:"):
                st.session_state.pop("cust_case", None)
                st.rerun()
            if not summary["can_pay"]:
                st.caption(t("cust.confirm_blocked"))
