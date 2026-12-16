"""Analyst view of the last QR check made in this session: every integrity check, the risk step, and the
payment reference status. The customer never sees this page.
"""
import pandas as pd
import streamlit as st

from qtrust.qr.ui import analyst_checks, merchant_from_registry
from qtrust import community
from qtrust.workflow import append_decision_log
from ui.common import decision_badge, fmt_dzd, get_qr_registry, get_ref_store, get_reports, t, ui_lang

st.title(t("an.title"))
st.caption(t("an.caption"))

case = st.session_state.get("cust_case")
if not case:
    st.info(t("an.none"), icon=":material/inbox:")
else:
    registry = get_qr_registry()
    result = case["result"]
    integrity = result["integrity"]
    name, mid, verified = merchant_from_registry(result, registry)
    action = result["combined"]["action"]
    qr_type = result["input"].get("qr_type", "dynamic")

    st.markdown(decision_badge(action) + f"  ·  {t('decision.' + action)}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t("an.level"), t("level." + integrity["level"]), border=True)
    c2.metric(t("an.qr_type"), t("an.static") if qr_type == "static" else t("an.dynamic"), border=True)
    c3.metric(t("an.stage"), t("an.stage_confirmed") if case["stage"] == "confirmed" else t("an.stage_checked"),
              border=True)
    c4.metric(t("an.used_refs"), get_ref_store().count(), border=True)

    tx = result.get("transaction")
    rows = {
        t("an.expected"): case["expected"],
        t("an.on_qr"): f"{mid} · {name}" if name else (mid or "-"),
        t("an.reference"): case["ref"] if qr_type == "static" else (integrity["payload"] or {}).get("ref", "-"),
        t("an.amount"): fmt_dzd(tx["amount"]) if tx else fmt_dzd(case["amount"]),
    }
    for label, value in rows.items():
        st.write(f"**{label}:** {value}")

    st.markdown(f"**{t('an.checks')}**")
    st.dataframe(pd.DataFrame(analyst_checks(result, ui_lang())), hide_index=True, width="stretch")
    st.caption(t("an.url_check"))

    st.markdown(f"**{t('an.ai')}**")
    risk = result.get("risk")
    if risk:
        th = risk["thresholds"]
        st.write(f"{risk['decision']} · Risk score {risk['risk_score']:.4f} · review from "
                 f"{th['review_from']:.4f} · block from {th['block_from']:.4f}")
        for reason in risk["reasons"]:
            st.write("- " + reason)
    else:
        st.caption(t("an.ai_none"))

    with st.expander(t("an.technical")):
        st.json({"combined": result["combined"], "timing_ms": result["timing_ms"], "input": result["input"]})

# ------------------------------------------------------------------ community scam reports
st.divider()
st.subheader(t("rep.queue_title"))
st.caption(t("rep.queue_help", n=community.WARN_AT, days=community.WINDOW_DAYS))
_store = get_reports()
_rows = _store.summary()
if not _rows:
    st.caption(t("rep.queue_none"))
_names = {m["merchant_id"]: m["display_name"] for m in get_qr_registry().list_public()}
for _row in _rows:
    _mid = _row["merchant_id"]
    with st.container(border=True):
        _flag = _row["count"] >= community.WARN_AT and _row["status"] != "dismissed"
        st.markdown((":red[:material/flag:] " if _flag else ":gray[:material/flag:] ")
                    + f"**{_names.get(_mid, _mid)}** · {_mid} · " + t("rep.count", n=_row["count"])
                    + " · " + t("rep.status_" + _row["status"]))
        st.caption(", ".join(f"{t('rep.r_' + r)} ({n})" for r, n in _row["reasons"].items()))
        _c1, _c2 = st.columns(2)
        for _col, _outcome, _icon in ((_c1, "confirmed", ":material/gpp_bad:"), (_c2, "dismissed", ":material/thumb_down:")):
            if _col.button(t("rep.mark_" + _outcome), key=f"rep_{_outcome}_{_mid}", icon=_icon,
                           disabled=_row["status"] == _outcome):
                _n = _store.resolve(_mid, _outcome)
                append_decision_log({"ref": "-", "timestamp_utc": pd.Timestamp.now("UTC").isoformat(),
                                     "event": "COMMUNITY_REPORTS_" + _outcome.upper(), "merchant_id": _mid,
                                     "rows": _n, "model_version": "-", "risk_score": 0.0, "decision": "-",
                                     "explanation": "", "from_status": "", "to_status": "", "reason": ""})
                st.rerun()
