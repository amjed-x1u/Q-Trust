"""Stress test: fraud the model never saw in training, scored by the app's real engine.

The built-in patterns were written for this test, outside the training generator. The form lets a teammate
write a new pattern and run it at once. Every decision comes from QRSimEngine; nothing is chosen in advance.
"""
import altair as alt
import pandas as pd
import streamlit as st

from qtrust import stress
from ui.common import init_state, pct, t
from ui.theme import TOKENS

init_state()
st.title(t("stress.title"))
st.caption(t("stress.caption"))
st.caption(t("common.disclaimer"))


@st.cache_data(show_spinner=False)
def built_in(n, seed):
    return stress.run_all(n=n, seed=seed)


with st.spinner(t("stress.loading")):
    results = built_in(150, 2026)

rows = []
for name, r in results.items():
    rows.append({
        t("stress.col_pattern"): t("stress.p_" + name),
        t("stress.col_what"): t("stress.d_" + name),
        t("stress.col_kind"): t("stress.kind_fraud") if r["fraud"] else t("stress.kind_legit"),
        t("stress.col_payments"): r["payments"],
        t("stress.col_approve"): r["approve"],
        t("stress.col_review"): r["review"],
        t("stress.col_block"): r["block"],
        t("stress.col_flagged"): pct(r["flagged_share"]),
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
             column_config={t("stress.col_what"): st.column_config.TextColumn(width="large")})

chart_data = pd.DataFrame([{"pattern": t("stress.p_" + n), "share": r["flagged_share"] * 100,
                            "kind": t("stress.kind_fraud") if r["fraud"] else t("stress.kind_legit")}
                           for n, r in results.items()])
chart = alt.Chart(chart_data).mark_bar().encode(
    y=alt.Y("pattern:N", title=None, sort=None, axis=alt.Axis(labelLimit=320, labelOverlap=False)),
    x=alt.X("share:Q", title=t("stress.chart_x"), scale=alt.Scale(domain=[0, 100])),
    color=alt.Color("kind:N", title=None, legend=alt.Legend(orient="bottom"),
                    scale=alt.Scale(domain=[t("stress.kind_fraud"), t("stress.kind_legit")],
                                    range=[TOKENS["danger"], TOKENS["accent"]])),
    tooltip=[alt.Tooltip("pattern:N", title=t("stress.col_pattern")),
             alt.Tooltip("share:Q", title=t("stress.col_flagged"), format=".0f")],
).properties(height=alt.Step(36))
st.altair_chart(chart, width="stretch")

# Findings are worked out from the results, so they stay true if the model or a pattern changes.
fraud_results = {n: r for n, r in results.items() if r["fraud"]}
missed = [t("stress.p_" + n) for n, r in fraud_results.items() if r["flagged_share"] < 0.5]
caught = [t("stress.p_" + n) for n, r in fraud_results.items() if r["flagged_share"] >= 0.9]
control = results.get("control_shopping")
st.markdown(f"**{t('stress.findings_title')}**")
if caught:
    st.write("- " + t("stress.caught", names=", ".join(caught)))
if missed:
    st.write("- " + t("stress.missed", names=", ".join(missed)))
if control:
    st.write("- " + t("stress.control", pct=pct(control["flagged_share"])))
st.write("- " + t("stress.honest1"))
st.write("- " + t("stress.honest2"))

# ------------------------------------------------------------------ a teammate's own pattern
st.divider()
st.subheader(t("stress.custom_title"))
st.caption(t("stress.custom_note"))
with st.form("stress_custom"):
    c1, c2, c3 = st.columns(3)
    device = c1.radio(t("stress.c_device"), ["usual", "new"], format_func=lambda v: t("stress.c_device_" + v))
    kind = c2.radio(t("stress.c_type"), ["shop", "p2p"], format_func=lambda v: t("stress.c_type_" + v))
    registered = c3.checkbox(t("stress.c_registered"), value=False)
    signed = c3.checkbox(t("stress.c_signed"), value=True)
    receiver_age = st.slider(t("stress.c_receiver_age"), 0, 3000, (5, 60))
    amount = st.slider(t("stress.c_amount"), 100, 200000, (2000, 15000), step=100)
    hour = st.slider(t("stress.c_hour"), 0, 23, (9, 20))
    d1, d2, d3 = st.columns(3)
    burst = d1.number_input(t("stress.c_burst"), 1, 10, 1)
    gap = d2.number_input(t("stress.c_gap"), 1, 240, 10)
    payers = d3.number_input(t("stress.c_payers"), 20, 300, 100, step=10)
    submitted = st.form_submit_button(t("stress.c_run"), type="primary", icon=":material/science:")

if submitted:
    spec = dict(fraud=True, device=device, p2p=kind == "p2p", registered=registered and kind == "shop",
                receiver_age=receiver_age, amount_dzd=amount, hour=hour, burst=int(burst),
                gap_minutes=(int(gap), int(gap)), qr_signed=signed,
                category="p2p" if kind == "p2p" else "shop")
    with st.spinner(t("stress.loading")):
        st.session_state["stress_custom_result"] = stress.run_pattern(spec, n=int(payers), seed=7)
custom = st.session_state.get("stress_custom_result")
if custom:
    k1, k2, k3 = st.columns(3)
    k1.metric(t("stress.col_payments"), custom["payments"], border=True)
    k2.metric(t("stress.col_flagged"), pct(custom["flagged_share"]), border=True)
    k3.metric(t("stress.col_block"), pct(custom["block_share"]), border=True)
    st.caption(t("stress.custom_result", a=custom["approve"], r=custom["review"], b=custom["block"]))
