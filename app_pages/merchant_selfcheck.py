"""Merchant self-check: is the QR sticker on my counter really mine, and does it pay me?

The shop scans or photographs the sticker on display. The same checks a payer's app runs answer in shop words.
"""
import streamlit as st

from qtrust import community
from qtrust.merchant_check import RENEW_DAYS, check_sticker
from qtrust.qr.image import decode_image, generate_png
from qtrust.qr.payload import QRError
from qtrust.qr.scenarios import forged_sticker
from qtrust.qr.static import issue_static
from ui.common import get_qr_registry, get_reports, init_state, t

init_state()
registry = get_qr_registry()
active = [m for m in registry.list_public() if m["status"] == "active"]
names = {m["merchant_id"]: m["display_name"] for m in active}

ICONS = {"pass": ("check_circle", "green"), "warn": ("warning", "orange"),
         "fail": ("cancel", "red"), "skip": ("remove_circle_outline", "gray")}
VERDICT = {"ok": (st.success, ":material/verified:"), "renew": (st.warning, ":material/update:"),
           "replace_now": (st.error, ":material/gpp_bad:")}

st.title(t("merch.title"))
st.caption(t("merch.caption") + " " + t("common.disclaimer"))

if not active:
    st.warning(t("merch.no_shops"), icon=":material/warning:")
    st.stop()

mid = st.selectbox(t("merch.shop"), list(names), format_func=lambda m: f"{names[m]} · {m}", key="merch_shop")
st.caption(t("merch.shop_note"))
_reports = get_reports().count(mid)
if _reports >= community.WARN_AT:
    st.error(t("rep.merchant_warn", n=_reports, days=community.WINDOW_DAYS), icon=":material/flag:")
elif _reports:
    st.info(t("rep.merchant_some", n=_reports, days=community.WINDOW_DAYS), icon=":material/flag:")

# ------------------------------------------------------------------ check the sticker on display
step_check = st.container(border=True, key="merch_step_check")
step_check.subheader(t("merch.check_title"))
with step_check.expander(t("merch.demo_title"), icon=":material/science:"):
    st.caption(t("merch.demo_note"))
    d1, d2, d3 = st.columns(3)
    others = [m for m in names if m != mid]
    if d1.button(t("merch.demo_real"), key="merch_demo_real", width="stretch"):
        st.session_state["merch_text"] = issue_static(registry, mid)[1]
        st.rerun()
    if d2.button(t("merch.demo_swapped"), key="merch_demo_swapped", width="stretch"):
        st.session_state["merch_text"] = forged_sticker(registry, mid)
        st.rerun()
    if d3.button(t("merch.demo_other"), key="merch_demo_other", width="stretch", disabled=not others):
        st.session_state["merch_text"] = issue_static(registry, others[0])[1]
        st.rerun()

m1, m2 = step_check.columns(2)
photo = m1.file_uploader(t("merch.photo"), type=["png", "jpg", "jpeg"], key="merch_photo")
text = m2.text_area(t("merch.text"), key="merch_text", height=110, placeholder="QTRUST1-S...")

if step_check.button(t("merch.check"), type="primary", key="merch_check", icon=":material/fact_check:", width="stretch"):
    sticker = (text or "").strip()
    if photo is not None:
        try:
            sticker = decode_image(photo.getvalue())
        except QRError as e:
            st.session_state["merch_report"] = {"error": e.message}
            sticker = None
    if sticker:
        st.session_state["merch_report"] = {"mid": mid, **check_sticker(sticker, registry, mid)}
    elif sticker is not None:
        st.session_state["merch_report"] = {"error": t("merch.empty")}

report = st.session_state.get("merch_report")
if report and report.get("error"):
    st.error(report["error"], icon=":material/error:")
elif report and report.get("mid") == mid:
    box, icon = VERDICT[report["verdict"]]
    box(t("merch.verdict_" + report["verdict"]), icon=icon)
    if report["verdict"] != "ok" and report.get("shown_merchant") and report["shown_merchant"] != mid:
        st.caption(t("merch.shows_other", name=report.get("shown_name") or "", mid=report["shown_merchant"]))
    for row in report["rows"]:
        icon_name, colour = ICONS[row["status"]]
        detail = t(f"merch.{row['id']}.{row['status']}") if row["status"] != "skip" else t("merch.skip")
        if row["id"] == "fresh" and row.get("days_left") is not None and row["status"] != "skip":
            detail = t(f"merch.fresh.{row['status']}", days=max(round(row["days_left"]), 0), renew=RENEW_DAYS)
        st.markdown(f":{colour}[:material/{icon_name}:] **{t('merch.row_' + row['id'])}**")
        st.caption(detail)
    st.markdown(f"**{t('merch.todo_title')}**")
    for i in (1, 2, 3):
        st.write("- " + t(f"merch.todo_{report['verdict']}_{i}"))

# ------------------------------------------------------------------ a fresh sticker
step_fresh = st.container(border=True, key="merch_step_fresh")
step_fresh.subheader(t("merch.fresh_title"))
step_fresh.caption(t("merch.fresh_note"))
if step_fresh.button(t("merch.make_fresh"), key="merch_make", icon=":material/qr_code_2:"):
    try:
        st.session_state["merch_fresh"] = (mid, issue_static(registry, mid)[1])
    except QRError as e:
        st.session_state["merch_fresh"] = (mid, None)
        st.error(e.message, icon=":material/error:")
fresh = st.session_state.get("merch_fresh")
if fresh and fresh[0] == mid and fresh[1]:
    png = generate_png(fresh[1])
    c1, c2 = step_fresh.columns([1, 2])
    c1.image(png, caption=names[mid], width=220)
    with c2:
        st.download_button(t("merch.download"), png, file_name=f"{mid}-sticker.png", mime="image/png",
                           icon=":material/download:", key="merch_download")
        st.caption(t("merch.fresh_tips"))

with st.container(border=True, key="merch_habits"):
    st.markdown(f"**{t('merch.habits_title')}**")
    for i in (1, 2, 3, 4):
        st.write("- " + t(f"merch.habit_{i}"))
