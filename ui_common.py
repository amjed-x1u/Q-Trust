"""Shared helpers for the Streamlit platform (state, cached engine, report loading, labels).

Every page imports from here. The state keys are created in one place: init_state().
"""
import json
import os

import streamlit as st

from qtrust_engine import build_service
from qtrust_workflow import new_store

BASE = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(BASE, "reports")
CARD_PATH = os.path.join(BASE, "model", "model_card.json")
EXAMPLES_PATH = os.path.join(BASE, "tests", "reference_cases.json")

TYPE_LABELS = {
    "PAYMENT": "QR payment (PAYMENT)",
    "TRANSFER": "Transfer (TRANSFER)",
    "CASH_OUT": "Cash out (CASH_OUT)",
    "CASH_IN": "Cash in (CASH_IN)",
    "DEBIT": "Bill payment (DEBIT)",
}

DECISION_COLORS = {
    "APPROVE": "#2EC4B6",   # cyan-green: low risk
    "VERIFY": "#4F7CFF",    # blue: ask the customer to confirm
    "REVIEW": "#F4B740",    # amber: verification recommended
    "BLOCK": "#E5484D",     # red: policy block (never 'confirmed fraud')
}


@st.cache_resource(show_spinner="Loading the Q-TRUST model …")
def get_service():
    """One engine per server process. Raises if the model file is missing (no silent fallback)."""
    return build_service(card=load_card())


@st.cache_resource(show_spinner=False)
def get_legacy_service():
    """The previous Student DZ engine, kept for comparison pages."""
    from qtrust_service import QTrustService
    return QTrustService(card=load_card())


LANG_OPTIONS = {"en": "English", "fr": "Français", "ar": "Arabic"}


def ui_lang():
    """Language chosen in the sidebar for assessment explanations (en / fr / ar)."""
    return st.session_state.get("ui_lang", "en")


def show_local_text(text, lang):
    """Show a translated explanation with the right text direction (Arabic is right-to-left)."""
    if not text:
        return
    import html
    import qtrust_i18n
    d = qtrust_i18n.direction(lang)
    st.markdown(f'<div dir="{d}" lang="{lang}" style="text-align:{"right" if d == "rtl" else "left"}">'
                f"{html.escape(text)}</div>", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load_golden_v3():
    path = os.path.join(BASE, "model", "golden_cases_v3.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(show_spinner=False)
def load_card():
    with open(CARD_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(show_spinner=False)
def load_evaluation_report():
    path = os.path.join(REPORTS_DIR, "evaluation_report.json")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(show_spinner=False)
def load_examples():
    with open(EXAMPLES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def init_state():
    """Create every session key once. Session data is kept only for this browser session."""
    if "store" not in st.session_state:
        st.session_state["store"] = new_store()
    if "last_case_ref" not in st.session_state:
        st.session_state["last_case_ref"] = None
    if "ui_lang" not in st.session_state:
        st.session_state["ui_lang"] = "en"
    if "presentation_mode" not in st.session_state:
        st.session_state["presentation_mode"] = False
    if "form_amount" not in st.session_state:
        st.session_state["form_amount"] = 850.0
        st.session_state["form_type"] = "PAYMENT"
        st.session_state["form_orig"] = 45000.0
        st.session_state["form_dest"] = 0.0
        st.session_state["form_receiver"] = ""
        st.session_state["form_merchant"] = True
        st.session_state["form_hour"] = 14


def decision_badge(decision):
    """Coloured label with text, so the meaning never depends on colour alone."""
    icon = {"APPROVE": ":material/check_circle:", "VERIFY": ":material/how_to_reg:", "REVIEW": ":material/visibility:",
            "BLOCK": ":material/block:"}.get(decision, ":material/help:")
    return f"{icon} **{decision}**"


def fmt_dzd(x):
    return f"{x:,.2f} DZD"


def fmt_score(x):
    return f"{x:.5f}"


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def is_v3(service):
    return getattr(service, "engine", "legacy") == "v3"


def t(key, **values):
    """Interface string in the language chosen in the sidebar."""
    from qtrust_i18n import ui
    return ui(key, ui_lang(), **values)


@st.cache_resource(show_spinner=False)
def get_qr_registry():
    """Merchant registry shared by the QR pages (one instance per server process)."""
    from merchant_registry import MerchantRegistry, DEFAULT_REGISTRY_PATH
    return MerchantRegistry(DEFAULT_REGISTRY_PATH)


@st.cache_resource(show_spinner=False)
def get_ref_store():
    """Single-use payment references (SQLite), shared by the QR pages."""
    from replay_store import ReplayStore
    return ReplayStore()


def direction_css(lang):
    """Right-to-left layout for Arabic. English and French add nothing."""
    import qtrust_i18n
    if qtrust_i18n.direction(lang) != "rtl":
        return ""
    return """<style>
    [data-testid="stAppViewContainer"], [data-testid="stMain"] { direction: rtl; }
    [data-testid="stAppViewContainer"] p, [data-testid="stAppViewContainer"] label,
    [data-testid="stAppViewContainer"] h1, [data-testid="stAppViewContainer"] h2,
    [data-testid="stAppViewContainer"] h3 { text-align: right; }
    </style>"""


def theme_css():
    """Dark glass dashboard look: navy background with soft glows, rounded translucent cards, gradient buttons."""
    return """<style>
    :root { --q-card: rgba(17, 26, 46, 0.72); --q-line: rgba(120, 150, 255, 0.16);
            --q-blue: #4F7CFF; --q-violet: #8B5CF6; --q-orange: #F59E0B; }
    .stApp {
        background:
            radial-gradient(900px 520px at 100% 0%, rgba(245, 158, 11, 0.16), transparent 60%),
            radial-gradient(1000px 600px at 0% 0%, rgba(79, 124, 255, 0.20), transparent 60%),
            radial-gradient(700px 500px at 60% 100%, rgba(139, 92, 246, 0.12), transparent 60%),
            #070B14;
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stSidebar"] { background: rgba(10, 16, 30, 0.88) !important; border-right: 1px solid var(--q-line); }
    h1, h2, h3 { letter-spacing: -0.02em; font-weight: 600; }
    [data-testid="stMetric"] {
        background: var(--q-card); border: 1px solid var(--q-line) !important; border-radius: 20px;
        padding: 16px 20px; backdrop-filter: blur(12px); box-shadow: 0 12px 40px rgba(0, 0, 0, 0.35);
    }
    [data-testid="stMetricValue"] { font-weight: 600; font-size: 1.75rem; line-height: 1.2; }
    [data-testid="stMetricLabel"] p { font-size: 0.85rem; color: #9FB4E8; }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > [data-testid="stVerticalBlock"]) {
        background: var(--q-card); border-radius: 22px; backdrop-filter: blur(12px);
        box-shadow: 0 12px 40px rgba(0, 0, 0, 0.30);
    }
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
        border-radius: 999px; border: none; color: #fff;
        background: linear-gradient(135deg, var(--q-blue), var(--q-violet));
        box-shadow: 0 8px 24px rgba(79, 124, 255, 0.35);
    }
    .stButton > button, .stFormSubmitButton > button { border-radius: 999px; }
    /* Narrow panes: columns wrap into rows of two so metric values stay readable */
    @media (max-width: 1280px) {
        [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { min-width: 46% !important; flex: 1 1 46% !important; }
    }
    .q-hero .q-kicker { color: #9FB4E8; font-size: 0.95rem; }
    .q-hero .q-name { font-size: 2.1rem; font-weight: 650; margin: 0.15rem 0 0.4rem; }
    .q-hero .q-sub { color: #B9C7E6; line-height: 1.5; }
    .q-pill { display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 0.85rem;
              background: rgba(79, 124, 255, 0.16); border: 1px solid var(--q-line); color: #CFE0FF; }
    .q-date { font-size: 1.6rem; font-weight: 600; }
    .q-muted { color: #8EA0C8; font-size: 0.9rem; }
    </style>"""
