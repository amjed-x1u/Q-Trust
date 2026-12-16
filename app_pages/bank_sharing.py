"""Shared warning list between banks: what each bank sees alone, and what sharing adds.

All numbers are measured on the synthetic QR-Sim DZ data, with payers and accounts spread over three banks.
"""
import pandas as pd
import streamlit as st

from qtrust import consortium, mules
from qtrust.engine import QRSimEngine
from ui.common import init_state, pct, t

init_state()
st.title(t("share.title"))
st.caption(t("share.caption"))
st.caption(t("common.disclaimer"))


@st.cache_resource(show_spinner=False)
def review_from():
    return QRSimEngine().policy.describe()["review_from"]


@st.cache_data(show_spinner=False)
def run_study(rf):
    return consortium.study(rf)


@st.cache_resource(show_spinner=False)
def demo_list(rf):
    return consortium.demo_list(rf)


rf = review_from()
with st.spinner(t("share.loading")):
    result = run_study(rf)

if not result.get("rule"):
    st.warning(t("share.unavailable"), icon=":material/warning:")
    st.stop()

alone, shared, pooled = result["alone"], result["shared"], result["pooled"]
k1, k2, k3 = st.columns(3)
k1.metric(t("share.kpi_cross"), pct(result["cross_bank_share"]), border=True, help=t("share.kpi_cross_help"))
k2.metric(t("share.kpi_held"), pct(pooled["mule_payments_held"]),
          delta=t("share.kpi_vs_alone", pct=pct(alone["mule_payments_held"])), delta_color="off", border=True)
k3.metric(t("share.kpi_legit"), pct(pooled["legit_held"]),
          delta=t("share.kpi_vs_alone", pct=pct(alone["legit_held"])), delta_color="off", border=True)

st.subheader(t("share.compare_title"))
st.caption(t("share.compare_note", banks=result["banks"], first=result["test_days"][0], last=result["test_days"][1]))
rows = []
for mode in consortium.MODES:
    r = result[mode]
    rows.append({
        t("share.col_mode"): t("share.mode_" + mode),
        t("share.col_what"): t("share.what_" + mode),
        t("share.col_held"): pct(r["mule_payments_held"]),
        t("share.col_held_other"): pct(r["mule_payments_held_other_bank"]),
        t("share.col_legit"): pct(r["legit_held"]),
        t("share.col_found"): f"{r['accounts_found']} / {result['accounts_active']}",
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
             column_config={t("share.col_what"): st.column_config.TextColumn(width="large")})

st.markdown(f"**{t('share.findings_title')}**")
st.write("- " + t("share.f_cross", pct=pct(result["cross_bank_share"])))
st.write("- " + t("share.f_alone", held=pct(alone["mule_payments_held"]), other=pct(alone["mule_payments_held_other_bank"])))
st.write("- " + t("share.f_verdicts", held=pct(shared["mule_payments_held"]), legit=pct(shared["legit_held"]),
                  alone_legit=pct(alone["legit_held"])))
st.write("- " + t("share.f_pooled", held=pct(pooled["mule_payments_held"]), legit=pct(pooled["legit_held"])))

# ------------------------------------------------------------------ what members exchange
st.subheader(t("share.privacy_title"))
c1, c2 = st.columns(2)
with c1.container(border=True):
    st.markdown(f"**{t('share.entry_title')}**")
    entries = demo_list(rf).entries()[:5]
    st.dataframe(pd.DataFrame([{t("share.col_token"): e["token"], t("share.col_reason"): t("share.reason_" + e["reason"]),
                                t("share.col_bank"): e["bank"], t("share.col_listed"): e["listed_day"],
                                t("share.col_expires"): e["expires_day"]} for e in entries]),
                 hide_index=True, width="stretch")
    st.caption(t("share.entry_note"))
with c2.container(border=True):
    st.markdown(f"**{t('share.report_title')}**")
    st.caption(t("share.report_note"))
    for line in ("share.p1", "share.p2", "share.p3", "share.p4"):
        st.write("- " + t(line))

# ------------------------------------------------------------------ check an account
st.subheader(t("share.lookup_title"))
example = mules.study(rf)["watch_list"].receiver.iloc[0] if result.get("rule") else None
st.caption(t("share.lookup_note", example=f"R-{example}" if example is not None else "R-0"))
account = st.text_input(t("share.lookup_input"), key="share_account", max_chars=32).strip()
if account:
    hits = demo_list(rf).check(account, day=mules.study(rf)["last_day"])
    st.caption(t("share.lookup_token", token=consortium.token(account)))
    if hits:
        for e in hits:
            st.error(t("share.lookup_hit", bank=e.bank, reason=t("share.reason_" + e.reason), listed=e.listed_day,
                       expires=e.expires_day), icon=":material/report:")
        st.caption(t("share.lookup_action"))
    else:
        st.success(t("share.lookup_miss"), icon=":material/check_circle:")
