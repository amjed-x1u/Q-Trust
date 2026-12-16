"""Decision log (C1): the append-only record of assessments and analyst dispositions.

Each line holds the time, the case reference, the model decision and score, the status change and the
analyst's note. It holds no amounts, balances or identifiers, so it can be shared with an auditor.
"""
import pandas as pd
import streamlit as st

from qtrust import config
from qtrust.workflow import read_decision_log
from ui_common import init_state, t

init_state()
st.title(t("log.title"))
st.caption(t("log.caption", path=config.DECISION_LOG_PATH))

entries = read_decision_log(limit=1000)
if not entries:
    st.info(t("log.empty"), icon=":material/history:")
else:
    def status_text(code):
        return t("wf." + code) if code else ""

    rows = [{t("log.col_time"): e["timestamp_utc"], t("log.col_case"): e["ref"],
             t("log.col_event"): t("ev." + e["event"]),
             t("log.col_decision"): e["decision"], t("log.col_score"): round(e["risk_score"], 4),
             t("log.col_from"): status_text(e["from_status"]), t("log.col_to"): status_text(e["to_status"]),
             t("log.col_note"): e["reason"]}
            for e in entries]
    df = pd.DataFrame(rows).iloc[::-1]
    events = sorted(df[t("log.col_event")].unique())
    chosen = st.multiselect(t("log.event_filter"), events, default=events)
    st.dataframe(df[df[t("log.col_event")].isin(chosen)], hide_index=True, width="stretch",
                 column_config={t("log.col_note"): st.column_config.TextColumn(width="large")})
    st.caption(t("log.lines", n=len(entries)))
