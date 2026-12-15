"""Q-TRUST presentation platform (Streamlit).

Start:  streamlit run streamlit_app.py     (or double-click run_streamlit.bat on Windows)

Scoring uses qtrust_service.QTrustService, the same engine as the Flask API (app.py).
Pages live in app_pages/. Shared helpers live in ui_common.py. Review logic lives in qtrust_workflow.py.
The model is trained on SYNTHETIC data. REVIEW is not fraud, and BLOCK is disabled in the shipped policy.
"""
import sys

import streamlit as st

from ui_common import direction_css, init_state, theme_css, ui_lang

st.set_page_config(page_title="Q-TRUST · AI transaction risk", page_icon=":material/shield:",
                   layout="wide", initial_sidebar_state="auto")
init_state()

# Several pages import pandas at module level. On the first start of the server that import takes
# a few seconds and, run inside a page, leaves the page blank while it loads. Doing it here, once,
# behind a visible message keeps every page's first render complete.
if "pandas" not in sys.modules:
    _loading = st.empty()
    _loading.info("Loading the analysis libraries (first start only) …", icon=":material/hourglass_top:")
    import pandas  # noqa: F401  (imported for its side effect: caches the module for all pages)
    _loading.empty()

# Metric values wrap instead of being cut off with an ellipsis (long amounts, tree size).
st.markdown(
    """<style>
    [data-testid="stMetricValue"] * { white-space: normal !important; text-overflow: clip !important; overflow-wrap: anywhere; line-height: 1.15; }
    </style>""",
    unsafe_allow_html=True,
)
st.markdown(theme_css() + direction_css(ui_lang()), unsafe_allow_html=True)

pages = {
    "Overview": [
        st.Page("app_pages/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
    ],
    "Customer": [
        st.Page("app_pages/customer_qr.py", title="Pay with a QR code", icon=":material/qr_code_scanner:"),
    ],
    "Assessment": [
        st.Page("app_pages/scan_analyze.py", title="Scan & analyze", icon=":material/fact_check:"),
        st.Page("app_pages/risk_assessment.py", title="Transaction risk assessment", icon=":material/analytics:"),
        st.Page("app_pages/incident_history.py", title="Incident history", icon=":material/history:"),
        st.Page("app_pages/qr_lab.py", title="QR Security Lab", icon=":material/qr_code_2:"),
    ],
    "Review": [
        st.Page("app_pages/review_queue.py", title="Analyst review queue", icon=":material/assignment_ind:"),
        st.Page("app_pages/analyst_qr.py", title="QR case review (analyst)", icon=":material/manage_search:"),
    ],
    "Model": [
        st.Page("app_pages/model_v3.py", title="Model v3 (XGBoost)", icon=":material/model_training:"),
        st.Page("app_pages/model_intelligence.py", title="Model intelligence (legacy)", icon=":material/psychology:"),
        st.Page("app_pages/model_performance.py", title="Model performance (legacy)", icon=":material/monitoring:"),
        st.Page("app_pages/system_architecture.py", title="System architecture", icon=":material/account_tree:"),
    ],
    "Info": [
        st.Page("app_pages/settings_about.py", title="Settings & about", icon=":material/settings:"),
    ],
}

with st.sidebar:
    st.markdown("### Q-TRUST")
    st.caption("AI transaction risk assessment · prototype")
    st.toggle("Presentation mode", key="presentation_mode",
              help="Larger KPIs and fewer technical panels, for projectors.")
    import qtrust_i18n
    st.selectbox("Explanation language", list(qtrust_i18n.LANGUAGES), key="ui_lang",
                 format_func=lambda code: qtrust_i18n.bundle(code)["language"],
                 help="Adds the explanation in French or Arabic next to the English one. The decision never changes.")

nav = st.navigation(pages)
nav.run()
