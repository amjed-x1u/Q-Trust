"""Mule network: a second check that looks at receivers across many payers.

Every number on this page is measured on the synthetic QR-Sim DZ data: the rule is chosen on the validation
days and measured once on the test days, against the generator's ground truth.
"""
import altair as alt
import pandas as pd
import streamlit as st

from qtrust import mules
from qtrust.engine import QRSimEngine
from ui.common import DECISION_COLORS, fmt_dzd, init_state, pct, t
from ui.theme import TOKENS

init_state()
st.title(t("mule.title"))
st.caption(t("mule.caption"))
st.caption(t("common.disclaimer"))


@st.cache_resource(show_spinner=False)
def policy():
    return QRSimEngine().policy.describe()


@st.cache_data(show_spinner=False)
def run_study(review_from):
    return mules.study(review_from)


@st.cache_data(show_spinner=False)
def receiver_payments(receiver):
    return mules.incoming(receiver)


p = policy()
with st.spinner(t("mule.loading")):
    result = run_study(p["review_from"])

main = result["rules"].get("crowd_model")
if not main:
    st.warning(t("mule.unavailable"), icon=":material/warning:")
    st.stop()

acc, pay = main["accounts"], main["payments"]
k1, k2, k3, k4 = st.columns(4)
k1.metric(t("mule.kpi_found"), f"{acc['accounts_found']} / {acc['accounts_active']}", border=True,
          help=t("mule.kpi_found_help"))
k2.metric(t("mule.kpi_precision"), pct(acc["precision"]), border=True, help=t("mule.kpi_precision_help"))
k3.metric(t("mule.kpi_after"), pct(main["after_listing_share"]), border=True, help=t("mule.kpi_after_help"))
k4.metric(t("mule.kpi_legit"), pct(pay["legit_share"]), border=True, help=t("mule.kpi_legit_help"))

# ------------------------------------------------------------------ the two rules side by side
st.subheader(t("mule.compare_title"))
st.caption(t("mule.compare_note"))
rows = []
for name, r in result["rules"].items():
    if not r:
        continue
    rule = r["rule"]
    rows.append({
        t("mule.col_rule"): t("mule.rule_" + name),
        t("mule.col_when"): t("mule.when", payers=rule["min_payers"], first=pct(rule["min_first_time"]),
                              score=f"{rule['min_mean_score']:g}"),
        t("mule.col_found"): f"{r['accounts']['accounts_found']} / {r['accounts']['accounts_active']}",
        t("mule.col_precision"): pct(r["accounts"]["precision"]),
        t("mule.col_val_precision"): pct(r["validation_precision"]),
        t("mule.col_legit"): pct(r["payments"]["legit_share"]),
        t("mule.col_extra"): r["payments"]["extra_caught"],
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

st.markdown(f"**{t('mule.findings_title')}**")
st.write("- " + t("mule.f_accounts", found=acc["accounts_found"], active=acc["accounts_active"],
                  precision=pct(acc["precision"])))
st.write("- " + t("mule.f_missed", missed=result["model_missed"], shops=result["model_missed_to_real_shops"]))
if main["validation_precision"] - acc["precision"] > 0.01:
    st.write("- " + t("mule.f_drift", val=pct(main["validation_precision"]), test=pct(acc["precision"])))
crowd = result["rules"].get("crowd_only")
if crowd:
    st.write("- " + t("mule.f_crowd", precision=pct(crowd["accounts"]["precision"]),
                      legit=pct(crowd["payments"]["legit_share"])))
st.write("- " + t("mule.f_action"))

# ------------------------------------------------------------------ today's watch list
st.subheader(t("mule.list_title", day=result["last_day"]))
st.caption(t("mule.list_note"))
wl = result["watch_list"].head(25)
shown = pd.DataFrame({
    t("mule.col_account"): wl.receiver.map(lambda r: f"R-{r}"),
    t("mule.col_payers"): wl.payers,
    t("mule.col_first"): wl.first_time.map(pct),
    t("mule.col_mean"): wl.mean_score.map(lambda s: f"{s:.3f}"),
    t("mule.col_amount"): wl.amount.map(fmt_dzd),
    t("mule.col_truth"): wl.kind.map(lambda k: t("mule.kind_" + k)),
})
st.dataframe(shown, hide_index=True, width="stretch")

choice = st.selectbox(t("mule.pick"), list(wl.receiver), format_func=lambda r: f"R-{r}", key="mule_pick")
if choice is not None:
    pays = receiver_payments(int(choice)).copy()
    pays["decision"] = pd.cut(pays.score, [-1, p["review_from"], p["block_from"], 2],
                              labels=["APPROVE", "REVIEW", "BLOCK"], right=False).astype(str)
    domain = ["APPROVE", "REVIEW", "BLOCK"]
    chart = alt.Chart(pays).mark_circle(size=70, opacity=0.85).encode(
        x=alt.X("day:Q", title=t("mule.chart_day"), scale=alt.Scale(zero=False)),
        y=alt.Y("amount:Q", title=t("mule.chart_amount"), scale=alt.Scale(type="log")),
        color=alt.Color("decision:N", title=t("mule.chart_decision"), legend=alt.Legend(orient="bottom"),
                        scale=alt.Scale(domain=domain, range=[DECISION_COLORS[d] for d in domain])),
        tooltip=[alt.Tooltip("day:Q", title=t("mule.chart_day")),
                 alt.Tooltip("amount:Q", title=t("mule.chart_amount"), format=",.0f"),
                 alt.Tooltip("score:Q", title=t("mule.col_mean"), format=".4f")],
    ).properties(height=260).configure_view(strokeWidth=0).configure_axis(
        labelColor=TOKENS["text2"], titleColor=TOKENS["text2"], gridColor=TOKENS["border"])
    st.altair_chart(chart, width="stretch")
    st.caption(t("mule.chart_note", n=len(pays), first=int(pays.day.min()), last=int(pays.day.max()),
                 payers=int(wl.set_index("receiver").loc[choice, "payers"])))
