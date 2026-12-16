"""Shared helpers for the Streamlit app (state, cached engine, reports, labels, theme).

Every page imports from here. Session state keys are created in one place: init_state().
"""
import html
import json
import os

import streamlit as st

from qtrust import config
from qtrust import i18n as qtrust_i18n
from qtrust.workflow import new_store

REPORTS_QRSIM = os.path.join(config.REPORTS_DIR, "qrsim")
EVALUATION_PATH = os.path.join(REPORTS_QRSIM, "evaluation.json")

TYPE_LABELS = {
    "PAYMENT": "QR payment",
    "P2P": "Person-to-person transfer",
}

# Colour is never the only signal: every badge also carries the decision word and an icon.
DECISION_COLORS = {
    "APPROVE": "#2EC4B6",  # teal: low risk
    "VERIFY": "#4F7CFF",   # blue: confirm with the merchant first (QR could not be verified)
    "REVIEW": "#F4B740",   # amber: candidate case for an analyst
    "BLOCK": "#E5484D",    # red: recommend holding the payment until an analyst decides
}

LANG_OPTIONS = {"en": "English", "fr": "Français", "ar": "Arabic"}


@st.cache_resource(show_spinner="Loading the Q-TRUST risk model …")
def get_engine():
    """One risk engine per server process, sharing one payment history."""
    from qtrust.engine import QRSimEngine
    from qtrust.history import HistoryStore
    return QRSimEngine(history=HistoryStore(config.HISTORY_PATH))


@st.cache_resource(show_spinner=False)
def get_qr_registry():
    """Merchant registry shared by the QR pages (one instance per server process)."""
    from qtrust.qr.registry import MerchantRegistry
    return MerchantRegistry()


@st.cache_resource(show_spinner=False)
def get_ref_store():
    """Single-use payment references (SQLite), shared by the QR pages."""
    from qtrust.qr.replay import ReplayStore
    return ReplayStore()


@st.cache_data(show_spinner=False)
def load_evaluation():
    """Metrics written by training/evaluate_qrsim.py. None if the report has not been generated."""
    if not os.path.exists(EVALUATION_PATH):
        return None
    with open(EVALUATION_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def ui_lang():
    """Language chosen in the sidebar for explanations (en / fr / ar)."""
    return st.session_state.get("ui_lang", "en")


def t(key, **values):
    """Interface string in the language chosen in the sidebar."""
    from qtrust.i18n import ui
    return ui(key, ui_lang(), **values)


def show_local_text(text, lang):
    """Show a translated explanation with the right text direction (Arabic is right-to-left)."""
    if not text:
        return
    d = qtrust_i18n.direction(lang)
    st.markdown(f'<div dir="{d}" lang="{lang}" style="text-align:{"right" if d == "rtl" else "left"}">'
                f"{html.escape(text)}</div>", unsafe_allow_html=True)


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


def decision_badge(decision):
    """Coloured label with text and an icon, so the meaning never depends on colour alone."""
    icon = {"APPROVE": ":material/check_circle:", "VERIFY": ":material/how_to_reg:",
            "REVIEW": ":material/visibility:", "BLOCK": ":material/block:"}.get(decision, ":material/help:")
    return f"{icon} **{decision}**"


def fmt_dzd(x):
    return f"{x:,.2f} DZD"


def fmt_score(x):
    return f"{x:.5f}"


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def direction_css(lang):
    """Right-to-left layout for Arabic. English and French add nothing."""
    from qtrust import i18n as qtrust_i18n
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
