"""Model simulation: see what the model decides on synthetic payments it did not train on.

Payments come from the test window (days 81-89) of the QR-Sim DZ generator, scored with the app's model
and thresholds. The data is SYNTHETIC; the page says so. Nothing here is a real transaction.
"""
import altair as alt
import pandas as pd
import streamlit as st

from qtrust.i18n import text
from qtrust.simulation import run
from qtrust.stress import precision_at_rate
from ui.common import DECISION_COLORS, fmt_dzd, init_state, pct, t, ui_lang
from ui.theme import TOKENS

init_state()


@st.cache_data(show_spinner=False)
def simulate(samples, seed):
    return run(samples, seed)


st.title(t("sim.title"))
st.caption(t("sim.caption"))

with st.container(border=True):
    st.markdown(f"**{t('sim.controls')}**")
    c1, c2, c3 = st.columns([2, 1, 1], vertical_alignment="bottom")
    samples = c1.slider(t("sim.samples"), min_value=500, max_value=10000, value=2000, step=500,
                        help=t("sim.samples_help"))
    seed = c2.number_input(t("sim.seed"), min_value=1, max_value=99999, value=2026, step=1,
                           help=t("sim.seed_help"))
    run_now = c3.button(t("sim.run"), type="primary", width="stretch")

if run_now:
    with st.spinner(t("sim.running")):
        st.session_state["sim_result"] = (simulate(int(samples), int(seed)), int(samples), int(seed))

if "sim_result" not in st.session_state:
    st.info(t("sim.not_run"))
    st.caption(text("disclaimer", ui_lang()))
    st.stop()

result, shown_samples, shown_seed = st.session_state["sim_result"]
rows = result["rows"]
counts = result["counts"]
total = len(rows)

st.caption(t("sim.showing", n=shown_samples, seed=shown_seed, review=f"{result['review_from']:.6f}",
             block=f"{result['block_from']:.6f}"))

k1, k2, k3, k4 = st.columns(4)
k1.metric(t("sim.kpi_total"), f"{total:,}", border=True)
k2.metric(t("sim.kpi_approve"), f"{counts['APPROVE']:,}", border=True)
k3.metric(t("sim.kpi_review"), f"{counts['REVIEW']:,}", border=True)
k4.metric(t("sim.kpi_block"), f"{counts['BLOCK']:,}", border=True)

st.subheader(t("sim.decisions_title"))
dist = pd.DataFrame({"decision": list(counts.keys()), "count": list(counts.values())})
chart = (alt.Chart(dist).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
         .encode(x=alt.X("decision:N", sort=["APPROVE", "REVIEW", "BLOCK"], title=None),
                 y=alt.Y("count:Q", title=t("sim.payments_axis")),
                 color=alt.Color("decision:N", scale=alt.Scale(domain=list(DECISION_COLORS.keys()),
                                                              range=list(DECISION_COLORS.values())),
                                 legend=None),
                 tooltip=["decision", "count"])
         .properties(height=240)
         .configure_view(strokeWidth=0)
         .configure_axis(labelColor=TOKENS["text2"], titleColor=TOKENS["text2"], gridColor=TOKENS["border"]))
st.altair_chart(chart, width="stretch")

st.subheader(t("sim.metrics_title"))
st.caption(t("sim.metrics_note"))


def metric_table(m):
    return pd.DataFrame([
        {t("sim.col_measure"): t("sim.m_accuracy"), t("sim.col_value"): pct(m["accuracy"])},
        {t("sim.col_measure"): t("sim.m_precision"), t("sim.col_value"): pct(m["precision"])},
        {t("sim.col_measure"): t("sim.m_recall"), t("sim.col_value"): pct(m["recall"])},
        {t("sim.col_measure"): t("sim.m_f1"), t("sim.col_value"): pct(m["f1"])},
        {t("sim.col_measure"): t("sim.m_confusion"),
         t("sim.col_value"): f"TP {m['TP']} · FP {m['FP']} · FN {m['FN']} · TN {m['TN']}"},
    ])


m1, m2 = st.columns(2)
with m1.container(border=True):
    st.markdown(f"**{t('sim.rule_review')}**")
    st.dataframe(metric_table(result["metrics_review_or_block"]), hide_index=True, width="stretch")
with m2.container(border=True):
    st.markdown(f"**{t('sim.rule_block')}**")
    st.dataframe(metric_table(result["metrics_block_only"]), hide_index=True, width="stretch")

# ------------------------------------------------------------------ the same model at a real-world fraud rate
st.subheader(t("sim.rate_title"))
st.caption(t("sim.rate_note"))
rate = st.select_slider(t("sim.rate_slider"), options=[0.001, 0.002, 0.005, 0.01, 0.02, 0.04, 0.08], value=0.005,
                        format_func=lambda r: f"{r * 100:g}%", key="sim_rate")
rate_rows = []
for rule, m in ((t("sim.rule_review"), result["metrics_review_or_block"]),
                (t("sim.rule_block"), result["metrics_block_only"])):
    fpr = m["FP"] / (m["FP"] + m["TN"]) if (m["FP"] + m["TN"]) else 0.0
    p = precision_at_rate(m["recall"], fpr, rate)
    rate_rows.append({t("sim.col_rule"): rule, t("sim.m_recall"): pct(m["recall"]),
                      t("sim.col_fpr"): pct(fpr), t("sim.col_precision_at"): pct(p),
                      t("sim.col_per100"): t("sim.per100", n=f"{p * 100:.0f}", m=f"{100 - p * 100:.0f}")})
st.dataframe(pd.DataFrame(rate_rows), hide_index=True, width="stretch")

st.subheader(t("sim.sample_title"))
st.caption(t("sim.sample_note"))
shown = rows.head(100).copy()
shown["category"] = shown["category"].map(lambda c: t("cat." + c))
shown["amount_dzd"] = shown["amount_dzd"].map(fmt_dzd)
shown["score"] = shown["score"].map(lambda s: f"{s:.6f}")
shown["synthetic_fraud"] = shown["synthetic_fraud"].map(
    lambda v: t("sim.label_fraud") if v == 1 else t("sim.label_legit"))
shown = shown.rename(columns={
    "payment": t("sim.col_payment"), "amount_dzd": t("sim.col_amount"), "category": t("sim.col_category"),
    "score": t("sim.col_score"), "decision": t("sim.col_decision"), "synthetic_fraud": t("sim.col_label"),
})
st.dataframe(shown, hide_index=True, width="stretch")

st.caption(text("disclaimer", ui_lang()))
