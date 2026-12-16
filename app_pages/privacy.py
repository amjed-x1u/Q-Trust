"""Privacy and data: checks, retention, erasure of one customer, and who looked at personal data.

Built for Algeria's Law 18-07 (amended by Law 25-11, 2025): keep data only as long as needed, erase it on
request, and record who saw what. Erasures, purges and reveals go to the decision log with no identifier.
"""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from qtrust import privacy
from qtrust.workflow import append_decision_log
from ui.common import get_engine, init_state, t

init_state()
st.title(t("pv.title"))
st.caption(t("pv.caption"))
store = st.session_state["store"]
history = get_engine().history


def record(entry):
    store["audit"].append(entry)
    append_decision_log(entry)


# ------------------------------------------------------------------ checks
with st.container(border=True):
    st.markdown(f"**{t('pv.checks')}**")
    if privacy.using_demo_salt():
        st.warning(t("pv.salt_demo"), icon=":material/warning:")
    else:
        st.success(t("pv.salt_ok"), icon=":material/lock:")
    counts = history.counts()
    oldest = history.oldest()
    c1, c2, c3 = st.columns(3)
    c1.metric(t("pv.stored_payments"), f"{counts['payments']:,}", border=True)
    c2.metric(t("pv.retention"), t("pv.days", n=privacy.RETENTION_DAYS), border=True, help=t("pv.retention_help"))
    c3.metric(t("pv.oldest"), datetime.fromtimestamp(oldest, timezone.utc).strftime("%Y-%m-%d") if oldest
              else t("pv.none"), border=True)
    st.caption(t("pv.stored_what"))

# ------------------------------------------------------------------ retention
with st.container(border=True):
    st.markdown(f"**{t('pv.purge_title')}**")
    cutoff = privacy.retention_cutoff()
    st.caption(t("pv.purge_help", n=privacy.RETENTION_DAYS,
                 date=datetime.fromtimestamp(cutoff, timezone.utc).strftime("%Y-%m-%d")))
    if st.button(t("pv.purge_go", n=privacy.RETENTION_DAYS), icon=":material/auto_delete:", key="pv_purge"):
        gone = history.purge_before(cutoff)
        record(privacy.data_entry("HISTORY_PURGED", gone["payments"], f"older than {privacy.RETENTION_DAYS} days"))
        st.success(t("pv.purge_done", n=gone["payments"], d=gone["devices"]), icon=":material/check_circle:")

# ------------------------------------------------------------------ erasure
with st.container(border=True):
    st.markdown(f"**{t('pv.erase_title')}**")
    st.caption(t("pv.erase_help"))
    with st.form("pv_erase", border=False):
        who = st.text_input(t("pv.erase_id"), max_chars=64, key="pv_erase_id")
        why = st.text_input(t("pv.erase_reason"), max_chars=privacy.MAX_REVEAL_REASON, key="pv_erase_reason")
        sure = st.checkbox(t("pv.erase_confirm"), key="pv_erase_sure")
        if st.form_submit_button(t("pv.erase_go"), type="primary", icon=":material/person_remove:"):
            if not who.strip() or not why.strip() or not sure:
                st.error(t("pv.erase_missing"), icon=":material/error:")
            else:
                gone = history.forget(who.strip())
                record(privacy.data_entry("CUSTOMER_ERASED", gone["payments"], why.strip()))
                if gone["payments"] or gone["devices"]:
                    st.success(t("pv.erase_done", n=gone["payments"], d=gone["devices"]), icon=":material/check_circle:")
                else:
                    st.info(t("pv.erase_none"), icon=":material/info:")

# ------------------------------------------------------------------ who saw what
with st.container(border=True):
    st.markdown(f"**{t('pv.reveals_title')}**")
    seen = privacy.reveals(store)
    if seen:
        st.dataframe(pd.DataFrame([{t("pv.col_case"): e["ref"], t("pv.col_time"): e["timestamp_utc"][:19] + " UTC",
                                    t("pv.col_field"): e["field"], t("pv.col_reason"): e["reason"]} for e in seen]),
                     hide_index=True, width="stretch")
    else:
        st.caption(t("pv.reveals_none"))
