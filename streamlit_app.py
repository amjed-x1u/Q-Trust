"""Q-TRUST: instant QR payment risk for the bank, the customer and the analyst (Streamlit).

Start:  streamlit run streamlit_app.py     (or double-click run_streamlit.bat on Windows)

Scoring uses qtrust.engine.QRSimEngine, the same engine as the Flask API (app.py).
Pages live in app_pages/. Shared helpers live in ui/common.py. The workflow lives in qtrust/workflow.py.
The model is trained on SYNTHETIC data. APPROVE, REVIEW and BLOCK are recommendations for an analyst.
"""
import streamlit as st

import qtrust.i18n as qtrust_i18n
from ui.common import admin_css, direction_css, get_engine, init_state, initial_view, t, theme_css, ui_lang

st.set_page_config(page_title="Q-TRUST · QR payment risk", page_icon=":material/shield:",
                   layout="wide", initial_sidebar_state="auto")
init_state()

# Metric values wrap instead of being cut off with an ellipsis.
st.markdown(
    """<style>
    [data-testid="stMetricValue"] * { white-space: normal !important; text-overflow: clip !important; overflow-wrap: anywhere; line-height: 1.15; }
    [data-testid="stMetricLabel"] * { white-space: normal !important; text-overflow: clip !important; overflow: visible !important; line-height: 1.25; }
    </style>""",
    unsafe_allow_html=True,
)
st.markdown(theme_css() + direction_css(ui_lang()), unsafe_allow_html=True)

# Two separate interfaces over the same pages. "Customer" is what a payer or a shop uses. "Bank admin" is the
# analyst and management side. This is a layout separation, not a login: no access control is implied.
user_pages = {
    t("nav.main"): [
        st.Page("app_pages/customer_qr.py", title=t("nav.customer_qr"), icon=":material/qr_code_scanner:",
                default=True),
        st.Page("app_pages/merchant_selfcheck.py", title=t("nav.merchant"), icon=":material/storefront:"),
    ],
    t("nav.settings"): [
        st.Page("app_pages/settings_about.py", title=t("nav.about"), icon=":material/settings:"),
    ],
}
admin_pages = {
    t("nav.main"): [
        st.Page("app_pages/dashboard.py", title=t("nav.dashboard"), icon=":material/dashboard:", default=True),
    ],
    t("nav.security"): [
        st.Page("app_pages/assess_payment.py", title=t("nav.assess"), icon=":material/analytics:"),
        st.Page("app_pages/hard_case.py", title=t("nav.hard_case"), icon=":material/psychology_alt:"),
        st.Page("app_pages/qr_lab.py", title=t("nav.qr_lab"), icon=":material/qr_code_2:"),
    ],
    t("nav.management"): [
        st.Page("app_pages/review_queue.py", title=t("nav.review"), icon=":material/assignment_ind:"),
        st.Page("app_pages/analyst_qr.py", title=t("nav.analyst_qr"), icon=":material/manage_search:"),
        st.Page("app_pages/incident_history.py", title=t("nav.decision_log"), icon=":material/history:"),
    ],
    t("nav.intelligence"): [
        st.Page("app_pages/model_qrsim.py", title=t("nav.model"), icon=":material/model_training:"),
        st.Page("app_pages/model_simulation.py", title=t("nav.simulation"), icon=":material/play_circle:"),
        st.Page("app_pages/cost_thresholds.py", title=t("nav.costs"), icon=":material/savings:"),
        st.Page("app_pages/fraud_stress.py", title=t("nav.stress"), icon=":material/science:"),
        st.Page("app_pages/mule_network.py", title=t("nav.mules"), icon=":material/hub:"),
        st.Page("app_pages/bank_sharing.py", title=t("nav.sharing"), icon=":material/share:"),
        st.Page("app_pages/system_architecture.py", title=t("nav.architecture"), icon=":material/account_tree:"),
    ],
    t("nav.settings"): [
        st.Page("app_pages/settings_about.py", title=t("nav.about"), icon=":material/settings:"),
    ],
}

# A new session opened on an admin page's address (bookmark, refresh) starts in the admin view, so the page is found.
_user_paths = {p.url_path for group in user_pages.values() for p in group}
_admin_only = {p.url_path for group in admin_pages.values() for p in group} - _user_paths
if "view_mode" not in st.session_state:
    st.session_state["view_mode"] = initial_view(st.context.url, _admin_only)

with st.sidebar:
    st.markdown("### Q-TRUST")
    st.caption(t("shell.brand_sub"))
    _view = st.segmented_control(
        t("shell.view_label"), ["user", "admin"], key="view_mode",
        format_func=lambda v: t("shell.view_user") if v == "user" else t("shell.view_admin"),
        help=t("shell.view_help"), width="stretch") or "user"
    st.caption(t("shell.view_user_help") if _view == "user" else t("shell.view_admin_help"))
    st.toggle(t("shell.presentation"), key="presentation_mode", help=t("shell.presentation_help"))

nav = st.navigation(user_pages if _view == "user" else admin_pages)
if _view == "admin":
    st.markdown(admin_css(), unsafe_allow_html=True)  # glass panels and red glow, admin view only

# Top bar: breadcrumb, system status from the real engine, and the language selector.
try:
    get_engine()
    _status_ok, _status_text = True, t("shell.operational")
except Exception:  # the status shows the real state; it never claims the model works when it does not load
    _status_ok, _status_text = False, t("shell.unavailable")

_crumb, _status, _lang = st.columns([5, 2, 2], vertical_alignment="center")
with _crumb:
    st.markdown(f"**Q-TRUST** / {nav.title}")
with _status:
    _dot = ":green[●]" if _status_ok else ":red[●]"
    st.markdown(f"{_dot} {t('shell.system')}: {_status_text}")
with _lang:
    st.selectbox(t("shell.language"), list(qtrust_i18n.LANGUAGES), key="ui_lang",
                 format_func=lambda code: qtrust_i18n.bundle(code)["language"],
                 help=t("shell.language_help"), label_visibility="collapsed")

nav.run()
