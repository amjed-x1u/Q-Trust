"""Q-TRUST: instant QR payment risk for the bank, the customer and the analyst (Streamlit).

Start:  streamlit run streamlit_app.py     (or double-click run_streamlit.bat on Windows)

Scoring uses qtrust.engine.QRSimEngine, the same engine as the Flask API (app.py).
Pages live in app_pages/. Shared helpers live in ui_common.py. The workflow lives in qtrust/workflow.py.
The model is trained on SYNTHETIC data. APPROVE, REVIEW and BLOCK are recommendations for an analyst.
"""
import sys

import streamlit as st

from ui_common import direction_css, init_state, theme_css, ui_lang

st.set_page_config(page_title="Q-TRUST · QR payment risk", page_icon=":material/shield:",
                   layout="wide", initial_sidebar_state="auto")
init_state()

# Several pages import pandas at module level. On the first start that import takes a few seconds.
if "pandas" not in sys.modules:
    _loading = st.empty()
    _loading.info("Loading the analysis libraries (first start only) …", icon=":material/hourglass_top:")
    import pandas  # noqa: F401  (imported for its side effect: caches the module for all pages)
    _loading.empty()

# Metric values wrap instead of being cut off with an ellipsis.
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
    "Bank": [
        st.Page("app_pages/assess_payment.py", title="Assess a payment", icon=":material/analytics:"),
        st.Page("app_pages/hard_case.py", title="Hard case demo", icon=":material/psychology_alt:"),
        st.Page("app_pages/review_queue.py", title="Analyst review queue", icon=":material/assignment_ind:"),
        st.Page("app_pages/incident_history.py", title="Decision log", icon=":material/history:"),
    ],
    "QR payments": [
        st.Page("app_pages/customer_qr.py", title="Customer: pay with a QR code", icon=":material/qr_code_scanner:"),
        st.Page("app_pages/analyst_qr.py", title="Analyst: QR case details", icon=":material/manage_search:"),
        st.Page("app_pages/qr_lab.py", title="QR Security Lab", icon=":material/qr_code_2:"),
    ],
    "Model": [
        st.Page("app_pages/model_qrsim.py", title="Model and evaluation", icon=":material/model_training:"),
        st.Page("app_pages/system_architecture.py", title="System architecture", icon=":material/account_tree:"),
    ],
    "Info": [
        st.Page("app_pages/settings_about.py", title="About and settings", icon=":material/settings:"),
    ],
}

with st.sidebar:
    st.markdown("### Q-TRUST")
    st.caption("Instant QR payment risk · prototype")
    st.toggle("Presentation mode", key="presentation_mode",
              help="Larger KPIs and fewer technical panels, for projectors.")
    import qtrust.i18n as qtrust_i18n
    st.selectbox("Explanation language", list(qtrust_i18n.LANGUAGES), key="ui_lang",
                 format_func=lambda code: qtrust_i18n.bundle(code)["language"],
                 help="Adds the QR screens in French or Arabic. The decision never changes.")

nav = st.navigation(pages)
nav.run()
