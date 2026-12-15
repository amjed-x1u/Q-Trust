import sys

import streamlit as st

from qtrust_service import DISCLAIMER_EN
from ui_common import get_service, load_card, init_state, is_v3

st.title("Settings & about")

service = get_service()
card = load_card()

st.subheader("About this prototype")
st.markdown(f"""
**Q-TRUST** is an AI-assisted transaction risk assessment prototype for the Algerian context.
It scores a payment **before** it is executed and recommends verification when the score is high.

- Model: {service.model.name} v{service.model.version} ({"XGBoost, 263 trees, trained on Kaggle" if is_v3(service) else "decision tree, distilled from a gradient-boosting teacher"})
- Policy: v{service.model.policy.meta.get('policy_version')} ({"APPROVE, VERIFY and REVIEW active" if is_v3(service) else "APPROVE and REVIEW active"}; BLOCK disabled)
- Currency: DZD
- Data: **synthetic only** ({"PaySim localized to DZD: amounts scaled to the public Algerian QR average" if is_v3(service) else "PaySim structure, DZD amounts calibrated on public aggregates"})
- Status: **not certified** for real banking deployment and **not validated on real Algerian transactions**
""")
st.info(DISCLAIMER_EN, icon=":material/info:")

st.subheader("Session settings")
c1, c2 = st.columns(2)
with c1:
    st.markdown("Presentation mode is switched in the sidebar: " +
                ("**on**" if st.session_state.get("presentation_mode") else "**off**") + ".")
with c2:
    if st.button("Reset this session's data", type="secondary", icon=":material/restart_alt:",
                 help="Clears assessments, the review queue and the audit history for this browser session only."):
        for key in ("store", "last_case_ref"):
            st.session_state.pop(key, None)
        init_state()
        st.success("Session data cleared.")

st.subheader("Runtime")
st.markdown(f"""
- Python: `{sys.version.split()[0]}`
- Engine: {"`qtrust_xgb.py` + `qtrust_features.py` + `qtrust_service_v3.py` (pure Python, no xgboost needed at runtime)" if is_v3(service) else "`qtrust_portable.py` + `qtrust_service.py` (no scikit-learn needed at runtime)"}
- Model file: {"`model/qtrust_xgb_v3.json` + `model/qtrust_xgb_v3_meta.json`" if is_v3(service) else "`model/qtrust_student_dz_portable.json`"}
- Receiver history: {"`data/receiver_history.sqlite` (salted hashes, amounts and times only)" if is_v3(service) else "not used"}
- Engine switch: environment variable `QTRUST_ENGINE` (`v3` by default, `legacy` for the Student DZ tree)
- Model card: `model/model_card.json` (created {card.get('created_utc', 'n/a')})
""")
st.caption("Run locally for demonstrations only. Do not expose this server to the internet.")
