"""Q-TRUST design tokens and the dark security theme (Interface A).

One source of truth for colours, radii, spacing and type. ui.common.theme_css() and DECISION_COLORS read
from here, and .streamlit/config.toml mirrors the base colours. Change a value here, not on a page.

Colour meaning: teal is the primary action colour. Red is used only for genuine security alerts (BLOCK,
failed integrity checks). Amber means review, blue means confirm, green means low risk.
"""

TOKENS = {
    "bg": "#0B1220",          # primary background
    "bg2": "#0F172A",         # secondary background
    "sidebar": "#0A1020",     # sidebar background
    "card": "#111C2E",        # card background
    "elevated": "#17243A",    # elevated surface (hover, selected rows)
    "accent": "#14B8A6",      # primary action (teal)
    "accent2": "#22D3EE",     # secondary accent (cyan), charts and highlights
    "text": "#F8FAFC",        # primary text
    "text2": "#94A3B8",       # secondary text (7:1 on card)
    "muted": "#64748B",       # muted text: captions and decoration only, not body text (3.5:1 on card)
    "border": "#263449",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "info": "#38BDF8",
    "on_accent": "#0B1220",   # text on teal buttons (white on teal fails contrast; dark passes)
}

RADIUS = {"control": "10px", "card": "16px", "pill": "999px"}
SPACE = {"xs": "4px", "sm": "8px", "md": "16px", "lg": "24px", "xl": "32px"}
SIDEBAR_WIDTH = "260px"

# Interface fonts. Inter for English and French, a Cairo or IBM Plex Sans Arabic face for Arabic.
# No web font is loaded: the stack falls back to the system font if the face is not installed.
FONT_LATIN = "Inter, 'Segoe UI', system-ui, -apple-system, sans-serif"
FONT_ARABIC = "'Cairo', 'IBM Plex Sans Arabic', 'Segoe UI', Tahoma, sans-serif"

# Decision colours. Each is paired with a word and an icon in the UI, so colour is never the only signal.
DECISION_COLORS = {
    "APPROVE": TOKENS["success"],
    "VERIFY": TOKENS["info"],
    "REVIEW": TOKENS["warning"],
    "BLOCK": TOKENS["danger"],
}


def theme_css():
    """Dark security dashboard: flat surfaces, solid primary button, no decorative gradients or glows."""
    t = TOKENS
    return f"""<style>
    :root {{
        --q-bg: {t['bg']}; --q-bg2: {t['bg2']}; --q-sidebar: {t['sidebar']}; --q-card: {t['card']};
        --q-elevated: {t['elevated']}; --q-accent: {t['accent']}; --q-accent2: {t['accent2']};
        --q-text: {t['text']}; --q-text2: {t['text2']}; --q-muted: {t['muted']}; --q-border: {t['border']};
        --q-success: {t['success']}; --q-warning: {t['warning']}; --q-danger: {t['danger']}; --q-info: {t['info']};
        --q-on-accent: {t['on_accent']};
        --q-font: {FONT_LATIN};
    }}
    .stApp {{ background: {t['bg']}; color: {t['text']}; font-family: var(--q-font); }}
    [data-testid="stHeader"] {{ background: transparent; }}
    [data-testid="stSidebar"] {{
        background: {t['sidebar']} !important; border-right: 1px solid {t['border']};
        width: {SIDEBAR_WIDTH};
    }}
    h1, h2, h3 {{ letter-spacing: -0.01em; font-weight: 650; color: {t['text']}; }}
    p, label, li {{ line-height: 1.55; }}
    [data-testid="stMetric"] {{
        background: {t['card']}; border: 1px solid {t['border']} !important; border-radius: {RADIUS['card']};
        padding: 16px 20px;
    }}
    [data-testid="stMetricValue"] {{ font-weight: 650; font-size: 1.75rem; line-height: 1.2; color: {t['text']}; }}
    [data-testid="stMetricLabel"] p {{ font-size: 0.85rem; color: {t['text2']}; }}
    div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > [data-testid="stVerticalBlock"]) {{
        background: {t['card']}; border: 1px solid {t['border']}; border-radius: {RADIUS['card']};
    }}
    .stButton > button, .stFormSubmitButton > button {{
        border-radius: {RADIUS['control']}; min-height: 40px; font-weight: 600;
        border: 1px solid {t['border']}; background: {t['elevated']}; color: {t['text']};
    }}
    .stButton > button:hover, .stFormSubmitButton > button:hover {{ border-color: {t['accent']}; }}
    .stButton > button:focus-visible, .stFormSubmitButton > button:focus-visible {{
        outline: 2px solid {t['accent2']}; outline-offset: 2px;
    }}
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{
        background: {t['accent']}; border-color: {t['accent']}; color: {t['on_accent']};
    }}
    .stButton > button:disabled, .stFormSubmitButton > button:disabled {{ opacity: 0.45; }}
    /* Narrow panes: columns wrap into rows of two so metric values stay readable */
    @media (max-width: 1280px) {{
        [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ min-width: 46% !important; flex: 1 1 46% !important; }}
    }}
    @media (max-width: 768px) {{
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ min-width: 100% !important; flex: 1 1 100% !important; }}
    }}
    .q-hero .q-kicker {{ color: {t['text2']}; font-size: 0.95rem; }}
    .q-hero .q-name {{ font-size: 2.1rem; font-weight: 650; margin: 0.15rem 0 0.4rem; }}
    .q-hero .q-sub {{ color: {t['text2']}; line-height: 1.5; }}
    .q-pill {{ display: inline-block; padding: 4px 12px; border-radius: {RADIUS['pill']}; font-size: 0.85rem;
              background: {t['elevated']}; border: 1px solid {t['border']}; color: {t['text2']}; }}
    .q-date {{ font-size: 1.6rem; font-weight: 600; }}
    .q-muted {{ color: {t['text2']}; font-size: 0.9rem; }}
    </style>"""
