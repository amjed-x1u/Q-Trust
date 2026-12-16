"""Decision log (C1): the append-only record of assessments and analyst dispositions.

Each line holds the time, the case reference, the model decision and score, the status change and the
analyst's note. It holds no amounts, balances or identifiers, so it can be shared with an auditor.
"""
import pandas as pd
import streamlit as st

from qtrust import config
from qtrust.workflow import read_decision_log
from ui_common import init_state

init_state()
st.title("Decision log")
st.caption(f"Append-only file: `{config.DECISION_LOG_PATH}`. Lines are never edited or deleted by the application.")

entries = read_decision_log(limit=1000)
if not entries:
    st.info("No decisions logged yet. Assess a payment or record an analyst disposition to create the first line.",
            icon=":material/history:")
else:
    rows = [{"time (UTC)": e["timestamp_utc"], "case": e["ref"], "event": e["event"],
             "model decision": e["decision"], "risk score": round(e["risk_score"], 4),
             "from": e["from_status"], "to": e["to_status"], "note": e["reason"]} for e in entries]
    df = pd.DataFrame(rows).iloc[::-1]
    events = sorted(df["event"].unique())
    chosen = st.multiselect("Event", events, default=events)
    st.dataframe(df[df["event"].isin(chosen)], hide_index=True, width="stretch",
                 column_config={"note": st.column_config.TextColumn(width="large")})
    st.caption(f"{len(entries)} line(s) shown (most recent first).")
