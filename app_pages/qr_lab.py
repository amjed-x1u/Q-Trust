"""QR Security Lab: generate test QR codes (dynamic or static sticker), decode and verify them, pay-check them
against an expected merchant with a single-use reference, run the AI assessment, and run attack simulations.
Every result comes from the same pipeline the Flask API uses (qr_pipeline.py).
All merchants are FICTIONAL demonstration merchants.
"""
import base64
import secrets

import pandas as pd
import streamlit as st

from merchant_registry import DEFAULT_KEY_DIR, MerchantRegistry, provision_demo_keys
from qr_decision import SEVERITY
from qr_integrity import CHECK_LABELS
from qr_issuer import issue_payload
from qr_image import generate_png
from qr_payload import QRError
from qr_pipeline import DEMO_PAYER_CONTEXT, assess_qr
from qr_scenarios import SCENARIOS, run_scenario
from qr_static import DEFAULT_STATIC_TTL_SECONDS, issue_static
from qr_image import MAX_IMAGE_BYTES
from replay_store import ReplayStore
from ui_common import get_service, fmt_dzd

BADGE = {"APPROVE": ":green[**APPROVE**]", "VERIFY": ":orange[**VERIFY**]",
         "REVIEW": ":orange[**REVIEW**]", "HOLD": ":red[**HOLD**]"}


@st.cache_resource(show_spinner=False)
def get_registry():
    """One registry for the server process. Keys are provisioned locally on first use."""
    registry = MerchantRegistry()
    provision_demo_keys(registry, DEFAULT_KEY_DIR)
    return registry


@st.cache_resource(show_spinner=False)
def get_ref_store():
    """Single-use payment references for this server (data/qr_refs.sqlite, gitignored)."""
    return ReplayStore()


def show_result(result):
    combined = result["combined"]
    st.markdown(f"### Combined recommendation: {BADGE[combined['action']]}")
    st.caption(combined["rule"])
    st.caption("This is a recommendation only. Nothing is blocked or executed by this prototype. "
               "Not a fraud finding.")

    integrity = result["integrity"]
    st.markdown(f"**QR integrity: {integrity['level']}** · QR type: {result['input'].get('qr_type', 'dynamic')}")
    rows = [{"Check": c["label"], "Result": {"pass": "Pass", "fail": "Fail", "skipped": "Not run"}[c["status"]],
             "Code": c["code"] or "", "Detail": c["message"]} for c in integrity["checks"]]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    if result["transaction"]:
        tx = result["transaction"]
        st.markdown("**Transaction used for the AI step (amount is unauthenticated until the integrity checks pass)**")
        if "dest_is_merchant" in tx:  # engine v3
            st.write(f"Amount {fmt_dzd(tx['amount'])} · Recipient balance {fmt_dzd(tx['oldbalanceDest'])} · "
                     f"Registered merchant signal: {'yes (QR verified)' if tx['dest_is_merchant'] else 'no (QR not verified)'}"
                     f" · Local hour {tx['hour']:02d}:00")
        else:
            st.write(f"Amount {fmt_dzd(tx['amount'])} · Payer balance {fmt_dzd(tx['oldbalanceOrg'])} · "
                     f"Recipient balance {fmt_dzd(tx['oldbalanceDest'])}")
    ai = result["ai"]
    if ai:
        th = ai.get("thresholds") or {}
        if "t_verify" in th:
            st.markdown(f"**AI risk model: {ai['decision']}** · Risk Score {ai['risk_score']:.5f} "
                        f"(verify from {th['t_verify']:.5f}, review from {th['t_review']:.5f})")
        else:
            st.markdown(f"**AI risk model (unchanged): {ai['decision']}** · Risk Score {ai['risk_score']:.5f} "
                        f"against review threshold {ai['threshold']:.5f}")
        st.caption(ai["explanation"])
    st.markdown("**Reasons**")
    for r in combined["reasons"]:
        st.write("- " + r)
    st.markdown("**Recommended next steps**")
    for s in combined["next_steps"]:
        st.write("- " + s)
    with st.expander("Technical details"):
        st.json({"timing_ms": result["timing_ms"], "sources": combined["sources"],
                 "payload": integrity["payload"], "scenario": result["input"]})


st.title("QR Security Lab")
st.caption("Research prototype. All merchants below are fictional. The QR check proves only that a registered "
           "demonstration key signed the payload. It is not an Algerian banking or payment-system check.")

registry = get_registry()
service = get_service()
ref_store = get_ref_store()
active = [m for m in registry.list_public() if m["status"] == "active"]
active_ids = [m["merchant_id"] for m in active]
names = {m["merchant_id"]: m["display_name"] for m in active}

tab_gen, tab_check, tab_attack = st.tabs(["1 · Generate a test QR", "2 · Upload, scan or paste a QR",
                                          "3 · Attack simulations"])

with tab_gen:
    st.caption("Creates a signed Q-TRUST QR for a fictional active merchant. Use it to test the pipeline. "
               "A dynamic QR carries the amount and a single-use reference. A static sticker carries neither: "
               "the payer types the amount and the app sends a payment reference.")
    with st.form("gen_form"):
        merchant = st.selectbox("Merchant (fictional)", active_ids, format_func=lambda mid: names[mid])
        kind = st.radio("QR type", ["Dynamic (amount inside, single-use)", "Static sticker (no amount inside)"],
                        horizontal=True)
        amount = st.number_input("Amount (DZD, dynamic QR only)", min_value=100.0, max_value=500000.0,
                                 value=850.0, step=50.0)
        description = st.text_input("Description (optional, 60 characters max)", max_chars=60)
        ttl = st.number_input("Validity (seconds, dynamic QR only: 60-86400)", min_value=60,
                              max_value=86400, value=900, step=60)
        generate = st.form_submit_button("Generate QR", icon=":material/qr_code_2:")
    st.caption("A static sticker is valid for 90 days by default (its validity is fixed here).")
    if generate:
        try:
            if kind.startswith("Static"):
                payload, text = issue_static(registry, merchant, description=description or None,
                                             ttl_seconds=DEFAULT_STATIC_TTL_SECONDS, key_dir=DEFAULT_KEY_DIR)
            else:
                payload, text = issue_payload(registry, merchant, amount, description=description or None,
                                              ttl_seconds=int(ttl), key_dir=DEFAULT_KEY_DIR)
            st.session_state["last_qr_text"] = text
        except QRError as e:
            st.error(e.message)
    if st.session_state.get("last_qr_text"):
        text = st.session_state["last_qr_text"]
        png = generate_png(text)
        c1, c2 = st.columns([1, 2])
        c1.image(png, width=260, caption="Test QR code (PNG)")
        c2.code(text, language=None)
        c2.caption("Copy the text above into tab 2, or download the image and upload it there.")
        c2.download_button("Download PNG", png, file_name="qtrust_test_qr.png", mime="image/png",
                           icon=":material/download:")

with tab_check:
    st.caption("Upload a PNG or JPEG (max 2 MB), or paste the QR text. Balances are needed for the AI step: "
               "a QR does not carry account balances.")
    b1, b2 = st.columns(2)
    payer = b1.number_input("Payer balance (DZD)", min_value=0.0, max_value=100000000.0,
                            value=DEMO_PAYER_CONTEXT["payer_balance_dzd"], step=1000.0)
    recipient = b2.number_input("Recipient balance (DZD)", min_value=0.0, max_value=100000000.0,
                                value=DEMO_PAYER_CONTEXT["recipient_balance_dzd"], step=1000.0)
    st.markdown("**Payment check (optional)**")
    st.caption("Choose the merchant you are paying. A genuine QR of another merchant is then refused. "
               "A static sticker needs the amount you type and a payment reference; the reference is single-use.")
    p1, p2, p3 = st.columns(3)
    expected = p1.selectbox("Expected merchant (the stall you are paying)", ["(not checked)"] + active_ids,
                            format_func=lambda mid: mid if mid == "(not checked)" else f"{mid} · {names[mid]}")
    typed_amount = p2.number_input("Amount you type (DZD, static sticker)", min_value=100.0,
                                   max_value=500000.0, value=850.0, step=50.0)
    if "pay_ref" not in st.session_state:
        st.session_state["pay_ref"] = "PAY" + secrets.token_hex(4).upper()
    pay_ref = p3.text_input("Payment reference (static sticker)", key="pay_ref", max_chars=40)
    consume = st.checkbox("Consume the reference when the payment verifies (single-use)", value=False)
    upload = st.file_uploader("QR image", type=["png", "jpg", "jpeg"])
    pasted = st.text_area("…or paste the QR text", height=80, max_chars=1200)
    if st.button("Verify and assess", type="primary", icon=":material/verified_user:"):
        context = {"payer_balance_dzd": payer, "recipient_balance_dzd": recipient}
        payment = {"payer_context": context,
                   "expected_merchant_id": None if expected == "(not checked)" else expected,
                   "amount": typed_amount, "payment_ref": pay_ref.strip() or None,
                   "ref_store": ref_store if consume else None, "consume": consume}
        try:
            if upload is not None:
                data = upload.getvalue()
                if len(data) > MAX_IMAGE_BYTES:
                    st.error("The image is larger than 2 MB.")
                    result = None
                else:
                    result = assess_qr(service, registry, image_bytes=data, **payment)
            elif pasted.strip():
                result = assess_qr(service, registry, text=pasted.strip(), **payment)
            else:
                st.warning("Upload an image or paste QR text first.")
                result = None
            st.session_state["qr_result"] = result
        except QRError as e:
            st.error(f"{e.message} ({e.code})")
            st.session_state["qr_result"] = None
    if st.session_state.get("qr_result"):
        show_result(st.session_state["qr_result"])
    with st.expander("Used payment references (demo store)"):
        st.write(f"{ref_store.count()} reference(s) recorded as used on this server.")
        if st.button("Reset used references (demo only)", icon=":material/restart_alt:"):
            ref_store.reset()
            st.success("Used references cleared. Type a new payment reference before the next check.")

with tab_attack:
    st.caption("Each scenario starts from a genuinely signed test payload, changes it the way an attacker might, "
               "and runs the modified QR through the real pipeline. The outcome is produced by the verification code, "
               "not preset.")
    labels = {s[0]: s[1] for s in SCENARIOS}
    descriptions = {s[0]: s[2] for s in SCENARIOS}
    scenario = st.selectbox("Scenario", list(labels), format_func=lambda k: labels[k])
    st.caption(descriptions[scenario])
    if st.button("Run simulation", icon=":material/science:"):
        result = run_scenario(scenario, service, registry,
                              {"payer_balance_dzd": payer, "recipient_balance_dzd": recipient})
        st.session_state["attack_result"] = result
    if st.session_state.get("attack_result"):
        ar = st.session_state["attack_result"]
        st.info("Simulation: " + ar["input"].get("description", ""), icon=":material/info:")
        show_result(ar)
