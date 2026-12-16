"""Customer view: pay with a QR code. The confirmation screen shows the merchant name from the registry,
the amount and one decision. Nothing is transferred in this prototype.

Flow: choose the merchant you are paying, paste or upload the QR, enter the amount, check, read the
confirmation screen, confirm. Confirming re-checks the QR and records its payment reference as used.
"""
import html
import secrets
import time

import streamlit as st

from qtrust import agent, community, limits, scam, velocity
from qtrust.qr.registry import DEFAULT_KEY_DIR
from qtrust.qr.payload import QRError
from qtrust.qr.pipeline import DEMO_PAYER_CONTEXT, assess_qr
from qtrust.qr.static import issue_static
from qtrust.qr.scenarios import forged_sticker
from qtrust.qr.ui import customer_summary, safety_checklist
from ui.common import fmt_dzd, get_engine, get_qr_registry, get_ref_store, get_reports, icon_button, t, ui_lang
from ui.theme import TOKENS

registry = get_qr_registry()
service = get_engine()
lang = ui_lang()
active = [m for m in registry.list_public() if m["status"] == "active"]
ids = [m["merchant_id"] for m in active]
names = {m["merchant_id"]: m["display_name"] for m in active}
name_of = lambda mid: names.get(mid, mid)  # noqa: E731


CHECK_ICONS = {"pass": ("check_circle", "green"), "warn": ("warning", "orange"),
               "fail": ("cancel", "red"), "skip": ("remove_circle_outline", "gray")}


WARNING_LANGS = {code: scam.language_name(code) for code in scam.LANGS}


def scam_check(case, summary):
    """Ask why the payer is paying and warn about known scam stories. Returns True while Confirm must wait
    (a "stop" warning the payer has not acknowledged)."""
    st.markdown(f"**{t('scam.title')}**")
    purpose = st.selectbox(t("scam.question"), scam.PURPOSES, format_func=lambda p: t("scam.p_" + p),
                           key=f"scam_purpose_{case['ref']}")
    signs = st.pills(t("scam.signs_q"), scam.SIGNS, selection_mode="multi", format_func=lambda x: t("scam.s_" + x),
                     key=f"scam_signs_{case['ref']}", help=t("scam.signs_help")) or []
    merchant = registry.merchant(summary["merchant_id"]) if summary["merchant_id"] else None
    facts = {"amount": case["amount"], "balance": DEMO_PAYER_CONTEXT["payer_balance_dzd"],
             "payee_verified": summary["verified"],
             "receiver_account_age_days": ((merchant or {}).get("metadata") or {}).get("account_age_days"),
             "community_reports": get_reports().count(summary["merchant_id"]) if summary["merchant_id"] else 0}
    result = scam.assess(purpose, facts, signs)
    if result["level"] == "none":
        return False
    default_lang = lang if lang in WARNING_LANGS else "en"
    wlang = st.segmented_control(t("scam.language"), list(WARNING_LANGS), default=default_lang,
                                 format_func=WARNING_LANGS.get, key=f"scam_lang_{case['ref']}") or default_lang
    # One Claude call per (purpose, language) at most; the rule texts are used offline or on any failure.
    cache = st.session_state.setdefault("scam_texts", {})
    key = (case["ref"], purpose, wlang, tuple(result["patterns"]))
    if key not in cache:
        cache[key] = scam.localized_warning(result, wlang, engine=agent.engine_name())
    text = cache[key]
    stop = result["level"] == "stop"
    colour = TOKENS["danger"] if stop else TOKENS["warning"]
    direction = "rtl" if wlang in ("ar", "dz") else "ltr"
    items = "".join(f"<li>{html.escape(line)}</li>" for line in text["lines"])
    st.markdown(
        f"<div dir='{direction}' style='border:1px solid {colour};border-inline-start:6px solid {colour};"
        f"border-radius:10px;padding:12px 16px;margin:4px 0 8px'>"
        f"<div style='color:{colour};font-weight:700;font-size:1.05rem;margin-bottom:6px'>{html.escape(text['title'])}</div>"
        f"<ul style='margin:0;padding-inline-start:1.2em'>{items}</ul></div>", unsafe_allow_html=True)
    st.caption(t("scam.source", source=text["source"]))
    if result["level"] != "stop":
        return False
    # A new answer asks again: the tick belongs to the warning the payer saw.
    ack = st.checkbox(text["ack"], key=f"scam_ack_{case['ref']}_{purpose}_{'-'.join(sorted(signs))}")
    return not ack


def limit_panel(state, now):
    """The payer's own daily limit: what is left today, and a form to change it (a raise waits)."""
    lim = limits.check(state, 0, now)
    with st.expander(t("lim.title", left=fmt_dzd(lim["left"])), icon=":material/savings:"):
        c1, c2 = st.columns(2)
        c1.metric(t("lim.limit"), fmt_dzd(lim["limit"]), border=True)
        c2.metric(t("lim.spent"), fmt_dzd(lim["spent"]), border=True)
        if state.get("pending"):
            st.info(t("lim.pending", value=fmt_dzd(state["pending"]["value"]),
                      when=time.strftime("%Y-%m-%d %H:%M", time.localtime(state["pending"]["from_ts"]))),
                    icon=":material/schedule:")
        with st.form("lim_form", border=False):
            value = st.number_input(t("lim.new"), min_value=limits.MIN_LIMIT_DZD, max_value=limits.MAX_LIMIT_DZD,
                                    value=float(lim["limit"]), step=1000.0, key="lim_value")
            if st.form_submit_button(t("lim.save"), icon=":material/save:"):
                outcome = limits.set_limit(state, value, now)
                st.toast(t("lim.saved_" + outcome, hours=limits.RAISE_DELAY_HOURS), icon=":material/savings:")
                st.rerun()
        st.caption(t("lim.help", hours=limits.RAISE_DELAY_HOURS))


def report_box(merchant_id):
    """Let the payer report this code as a scam. One report per customer and merchant counts."""
    with st.popover(t("rep.button"), icon=":material/flag:"):
        st.caption(t("rep.help"))
        with st.form(f"rep_form_{merchant_id}", border=False):
            reason = st.selectbox(t("rep.reason"), community.REASONS, format_func=lambda r: t("rep.r_" + r),
                                  key=f"rep_reason_{merchant_id}")
            if st.form_submit_button(t("rep.send"), type="primary", icon=":material/send:"):
                new = get_reports().report(merchant_id, DEMO_PAYER_CONTEXT["payer_id"], reason)
                st.session_state["rep_done"] = (merchant_id, "sent" if new else "already")
        done = st.session_state.get("rep_done")
        if done and done[0] == merchant_id:
            st.success(t("rep." + done[1]), icon=":material/check_circle:")


def new_reference():
    return "PAY" + secrets.token_hex(4).upper()


if "cust_limits" not in st.session_state:
    st.session_state["cust_limits"] = limits.new_state()
limit_state = st.session_state["cust_limits"]

if "cust_ref" not in st.session_state:
    st.session_state["cust_ref"] = new_reference()

st.title(t("cust.title"))
st.caption(t("cust.caption") + " " + t("common.disclaimer"))

# Three numbered steps, each in its own panel, then one Check button: the payer always knows what comes next.
with st.container(border=True, key="cust_step1"):
    st.markdown(f"#### {t('cust.step1')}")
    expected = st.selectbox(t("cust.expected"), ids, format_func=name_of, key="cust_expected")

step2 = st.container(border=True, key="cust_step2")
step2.markdown(f"#### {t('cust.step2')}")
with step2.expander(t("cust.demo_header"), icon=":material/science:"):
    sticker_of = st.selectbox(t("cust.sticker_of"), ids, format_func=name_of, key="cust_sticker_of")
    if icon_button(":material/add:", key="cust_make", help=t("cust.make_sticker")):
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

q1, q2 = step2.columns(2)
qr_text = q1.text_area(t("cust.qr_text"), key="cust_qr_text", height=110, max_chars=1200)
upload = q2.file_uploader(t("cust.upload"), type=["png", "jpg", "jpeg"], key="cust_upload")

with st.container(border=True, key="cust_step3"):
    st.markdown(f"#### {t('cust.step3')}")
    amount = st.number_input(t("cust.amount"), min_value=100.0, max_value=500000.0, value=850.0, step=50.0,
                             key="cust_amount")
    limit_panel(limit_state, time.time())

if st.button(t("cust.check"), type="primary", icon=":material/verified_user:", key="cust_check", width="stretch"):
    payment = {"payer_context": DEMO_PAYER_CONTEXT, "expected_merchant_id": expected, "amount": amount,
               "payment_ref": st.session_state["cust_ref"]}
    source = {"text": qr_text.strip() or None, "image": upload.getvalue() if upload is not None else None}
    result = None
    allowed, wait = velocity.allow(st.session_state.setdefault("cust_check_times", []), time.time())
    if not allowed:  # many checks in a short time: someone may be testing codes or amounts
        st.error(t("sec.too_many", minutes=max(1, round(wait / 60))), icon=":material/speed:")
    try:
        if not allowed:
            pass
        elif source["image"] is not None:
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
    with st.container(border=True, key="cust_pay_card"):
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
        scam_hold = False
        if not confirmed and summary["can_pay"]:
            scam_hold = scam_check(case, summary)
        over_limit = False
        if not confirmed and summary["can_pay"]:
            lim = limits.check(limit_state, case["amount"], time.time())
            if not lim["ok"]:
                over_limit = True
                st.error(t("lim.over", left=fmt_dzd(lim["left"]), limit=fmt_dzd(lim["limit"])), icon=":material/savings:")
                st.caption(t("lim.over_help"))
        if summary["merchant_id"]:
            report_box(summary["merchant_id"])
        if confirmed:
            st.success(t("cust.done"), icon=":material/check_circle:")
        else:
            c1, c2 = st.columns(2)
            if c1.button(t("cust.confirm"), type="primary", disabled=not summary["can_pay"] or scam_hold or over_limit,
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
                    limits.record(limit_state, case["amount"], time.time())
                    st.session_state["cust_ref"] = new_reference()
                st.rerun()
            if c2.button(t("cust.cancel"), key="cust_cancel", icon=":material/restart_alt:"):
                st.session_state.pop("cust_case", None)
                st.rerun()
            if not summary["can_pay"]:
                st.caption(t("cust.confirm_blocked"))
