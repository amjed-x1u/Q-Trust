"""Cost and thresholds: what each decision policy costs the bank in DZD, on synthetic test payments.

Fraud amounts come from the synthetic data. Analyst, friction and confirmation costs are assumptions the user
types in. Thresholds "by cost" are chosen on the validation window and costed on the test window. The app's
own validated thresholds are not changed by this page.
"""
import json

import altair as alt
import pandas as pd
import streamlit as st

from qtrust import config, costs
from ui.common import fmt_dzd, init_state, t
from ui.theme import TOKENS

init_state()
st.title(t("cost.title"))
st.caption(t("cost.caption"))
st.caption(t("common.disclaimer"))


@st.cache_data(show_spinner=False)
def windows():
    return costs.load_windows()


with open(config.META_PATH, encoding="utf-8") as f:
    policy = json.load(f)["policy"]
current = (policy["review_from"], policy["block_from"])

with st.container(border=True):
    st.markdown(f"**{t('cost.inputs')}**")
    st.caption(t("cost.inputs_note"))
    d = costs.DEFAULT_COSTS
    c1, c2, c3 = st.columns(3)
    analyst = c1.number_input(t("cost.analyst"), 0.0, 100000.0, d["analyst_per_case"], 50.0, key="cost_analyst")
    friction = c2.number_input(t("cost.friction"), 0.0, 100000.0, d["friction_per_hold"], 50.0, key="cost_friction")
    confirm = c3.number_input(t("cost.confirm"), 0.0, 10000.0, d["confirm_per_request"], 1.0, key="cost_confirm")
    c4, c5 = st.columns(2)
    caught = c4.slider(t("cost.caught"), 0, 100, int(d["fraud_caught"] * 100), 5, format="%d%%", key="cost_caught")
    yes = c5.slider(t("cost.yes"), 0, 100, int(d["legit_yes"] * 100), 5, format="%d%%", key="cost_yes")

assumptions = {"analyst_per_case": analyst, "friction_per_hold": friction, "confirm_per_request": confirm,
               "fraud_caught": caught / 100, "legit_yes": yes / 100}
with st.spinner(t("cost.loading")):
    data = windows()
rows = costs.compare(data, assumptions, current)

baseline = rows[0]["total"]
best = min(rows, key=lambda r: r["total"])
k1, k2, k3 = st.columns(3)
k1.metric(t("cost.k_now"), fmt_dzd(baseline), border=True, help=t("cost.k_now_help"))
k2.metric(t("cost.k_best"), fmt_dzd(best["total"]), border=True,
          delta=f"-{(1 - best['total'] / baseline) * 100:.0f}%" if baseline and best["total"] < baseline else None,
          delta_color="inverse")
k3.metric(t("cost.k_best_policy"), t(f"cost.p_{best['policy']}_{best['mode']}"), border=True)
st.caption(t("cost.window_note", n=f"{rows[0]['payments_in_test']:,}", f=f"{rows[0]['frauds_in_test']:,}"))

table = pd.DataFrame([{
    t("cost.col_policy"): t(f"cost.p_{r['policy']}_{r['mode']}"),
    t("cost.col_thresholds"): f"{r['review_from']:.4f} / {r['block_from']:.4f}",
    t("cost.col_analyst_cases"): round(r["analyst_cases"]),
    t("cost.col_confirmations"): round(r["confirmations"]),
    t("cost.col_missed"): round(r["missed_frauds"]),
    t("cost.col_loss"): round(r["fraud_loss"]),
    t("cost.col_analyst_cost"): round(r["analyst_cost"]),
    t("cost.col_friction"): round(r["friction_cost"]),
    t("cost.col_confirm_cost"): round(r["confirm_cost"]),
    t("cost.col_total"): round(r["total"]),
} for r in rows])
money = st.column_config.NumberColumn(format="%,d DZD")
st.dataframe(table, hide_index=True, width="stretch", column_config={
    t(k): money for k in ("cost.col_loss", "cost.col_analyst_cost", "cost.col_friction", "cost.col_confirm_cost",
                          "cost.col_total")})

parts = []
for r in rows:
    name = t(f"cost.p_{r['policy']}_{r['mode']}")
    for key, value in (("cost.col_loss", r["fraud_loss"]), ("cost.col_analyst_cost", r["analyst_cost"]),
                       ("cost.col_friction", r["friction_cost"]), ("cost.col_confirm_cost", r["confirm_cost"])):
        parts.append({"policy": name, "part": t(key), "dzd": value})
chart = alt.Chart(pd.DataFrame(parts)).mark_bar().encode(
    y=alt.Y("policy:N", title=None, sort=None, axis=alt.Axis(labelLimit=320, labelOverlap=False)),
    x=alt.X("sum(dzd):Q", title=t("cost.chart_x")),
    color=alt.Color("part:N", title=None, legend=alt.Legend(orient="bottom", columns=2),
                    scale=alt.Scale(domain=[t("cost.col_loss"), t("cost.col_analyst_cost"), t("cost.col_friction"),
                                            t("cost.col_confirm_cost")],
                                    range=[TOKENS["danger"], TOKENS["accent2"], TOKENS["warning"], TOKENS["accent"]])),
    tooltip=[alt.Tooltip("policy:N", title=t("cost.col_policy")), alt.Tooltip("part:N", title=" "),
             alt.Tooltip("sum(dzd):Q", title="DZD", format=",.0f")],
).properties(height=alt.Step(44))
st.altair_chart(chart, width="stretch")

st.markdown(f"**{t('cost.read_title')}**")
for i in range(1, 5):
    st.write("- " + t(f"cost.read{i}"))
