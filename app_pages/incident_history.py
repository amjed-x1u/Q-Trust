
import pandas as pd
import streamlit as st

from qtrust_workflow import status_label



st.title("Incident history")
st.caption("Audit Trail for this browser session. It keeps the reference, time, model version, score, decision, "
           "explanation, status change and analyst reason. It does not keep amounts, balances or account data.")
st.warning("Session-only storage. This history is cleared when the browser session ends or the server restarts. "
           "It is not an official record.", icon=":material/warning:")

store = st.session_state["store"]
if not store["audit"]:
    st.info("No audit events yet. Assessments and analyst dispositions appear here.", icon=":material/info:")
    st.stop()

rows = [{
    "Reference": e["ref"],
    "Timestamp (UTC)": e["timestamp_utc"],
    "Event": e["event"],
    "Model version": e["model_version"],
    "Risk Score": e["risk_score"],
    "Decision": e["decision"],
    "From status": e["from_status"],
    "To status": e["to_status"],
    "Analyst reason": e["reason"],
    "Explanation": e["explanation"],
} for e in store["audit"]]
df = pd.DataFrame(rows).iloc[::-1].reset_index(drop=True)

decisions = st.multiselect("Filter by decision", ["APPROVE", "VERIFY", "REVIEW", "BLOCK"], default=["APPROVE", "VERIFY", "REVIEW", "BLOCK"])
view = df[df["Decision"].isin(decisions)] if decisions else df.iloc[0:0]

# On screen, status codes use the same labels as the rest of the app. The CSV below keeps the raw codes.
shown = view.copy()
for col in ("From status", "To status"):
    shown[col] = shown[col].map(lambda s: status_label(s) if s else "")
st.dataframe(shown, hide_index=True, width="stretch",
             column_config={"Risk Score": st.column_config.NumberColumn(format="%.6f"),
                            "Explanation": st.column_config.TextColumn(width="large")})

st.download_button("Download audit log (CSV)", data=df.to_csv(index=False).encode("utf-8-sig"),
                   file_name="qtrust_audit_session.csv", mime="text/csv",
                   icon=":material/download:")
