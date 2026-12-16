"""Dashboard: what needs attention now, what this session flagged, what an analyst confirmed, and how well the
model did on test data.

Counts kept apart (C1): flagged for review or block (a candidate caught by the system) is not the same as
fraud confirmed after human review. Every number comes from this browser session, the decision log, the
security checklist or the evaluation report. Nothing is invented: an empty session shows an empty state,
not sample data.
"""
import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

from qtrust import agent, security
from qtrust.i18n import text
from qtrust.workflow import summary
from ui.common import DECISION_COLORS, fmt_dzd, get_engine, init_state, load_evaluation, pct, t, ui_lang
from ui.theme import TOKENS

init_state()
get_engine()  # the status in the top bar already reports a load failure; this keeps the page on the same engine
ev = load_evaluation()
store = st.session_state["store"]
s = summary(store)
decisions = s["decisions"]
flagged_session = decisions.get("REVIEW", 0) + decisions.get("BLOCK", 0)
qr_checks = st.session_state.get("qr_checks", 0)
cases = list(store["cases"].values())
waiting = s["open"] + s["escalated"]

checks = security.posture({name: st.get_option(name)
                           for name in ("server.enableXsrfProtection", "client.showErrorDetails")})
sec_passed, sec_total = security.score(checks)
sec_failed = sum(c["status"] == "fail" for c in checks)
log_ok = next(c for c in checks if c["id"] == "audit_chain")["status"] == "pass"


def _link(page, label, icon):
    """In-app link that keeps the session (a plain href would reload the page and clear this session's cases).
    Streamlit only links to pages registered in streamlit_app.py; when this file runs on its own, say so."""
    try:
        st.page_link(page, label=label, icon=icon, width="stretch")
    except StreamlitPageNotFoundError:
        st.caption(t("dash.link_unavailable", label=label))


# ---- Welcome
st.markdown(
    f"""<div class="q-hero q-dash-hero">
      <div class="q-kicker">{dt.datetime.now().strftime('%A %d %B %Y')}</div>
      <div class="q-name">{t('dash.title')}</div>
      <div class="q-sub">{t('dash.subtitle')}</div>
      <span class="q-pill">{t('dash.pill_synthetic')}</span> <span class="q-pill">{t('dash.pill_recs')}</span>
    </div>""", unsafe_allow_html=True)

# ---- Needs attention: the three things an admin acts on
st.markdown(f"#### {t('dash.attention')}")
g1, g2, g3 = st.columns(3)
with g1, st.container(border=True, key="dash_glance_queue"):
    st.markdown(f":{'orange' if waiting else 'green'}[:material/{'pending_actions' if waiting else 'task_alt'}:] "
                f"**{t('dash.glance_queue')}**")
    st.markdown(f"### {waiting}")
    st.caption(t("dash.glance_queue_some") if waiting else t("dash.glance_queue_none"))
    _link("app_pages/review_queue.py", t("nav.review"), ":material/arrow_forward:")
with g2, st.container(border=True, key="dash_glance_security"):
    colour, icon = ("red", "gpp_bad") if sec_failed else ("orange", "shield") if sec_passed < sec_total \
        else ("green", "verified_user")
    st.markdown(f":{colour}[:material/{icon}:] **{t('dash.glance_security')}**")
    st.markdown(f"### {sec_passed} / {sec_total}")
    st.caption(t("dash.glance_security_fail", n=sec_failed) if sec_failed
               else t("dash.glance_security_todo", n=sec_total - sec_passed))
    _link("app_pages/security_center.py", t("nav.security_center"), ":material/arrow_forward:")
with g3, st.container(border=True, key="dash_glance_log"):
    st.markdown(f":{'green' if log_ok else 'red'}[:material/{'verified' if log_ok else 'gpp_bad'}:] "
                f"**{t('dash.glance_log')}**")
    st.markdown(f"### {t('dash.glance_log_ok') if log_ok else t('dash.glance_log_bad')}")
    st.caption(t("dash.glance_log_note"))
    _link("app_pages/incident_history.py", t("nav.decision_log"), ":material/arrow_forward:")

# ---- AI decision agent: which engine decides, and its latest verdict in this session
with st.container(border=True, key="dash_agent"):
    h1, h2 = st.columns([3, 2], vertical_alignment="center")
    with h1:
        st.markdown(f":material/smart_toy: **{t('dash.agent_title')}**")
        st.caption(t("rq.engine_" + agent.engine_name()))
    with h2:
        _link("app_pages/review_queue.py", t("rq.ask_agent"), ":material/arrow_forward:")
    verdicts = sorted((c for c in cases if c.get("agent")), key=lambda c: c["agent"]["timestamp_utc"], reverse=True)
    if not verdicts:
        st.caption(t("dash.agent_none"))
    else:
        last = verdicts[0]
        verdict = last["agent"]["decision"]
        colour = {"APPROVE": "green", "REVIEW": "orange", "BLOCK": "red"}.get(verdict, "gray")
        st.markdown(f":{colour}-badge[{verdict}] {t('dash.agent_latest', ref=last['ref'])}")
        for reason in last["agent"]["rationale"][:3]:
            st.markdown(f"- {reason}")
        st.caption(t("rq.agent_source", source=last["agent"]["source"]))

# ---- Quick actions
q1, q2, q3 = st.columns(3)
with q1:
    _link("app_pages/assess_payment.py", t("dash.analyze"), ":material/analytics:")
with q2:
    _link("app_pages/qr_lab.py", t("nav.qr_lab"), ":material/qr_code_2:")
with q3:
    _link("app_pages/analyst_qr.py", t("nav.analyst_qr"), ":material/manage_search:")

# ---- This session: system counts, then analyst counts (kept apart, C1)
st.markdown(f"#### {t('dash.session')}")
k1, k2, k3, k4 = st.columns(4)
k1.metric(t("dash.kpi_total"), s["total"], help=t("dash.kpi_total_help"), border=True)
k2.metric(t("dash.kpi_approved"), decisions.get("APPROVE", 0), help=t("dash.kpi_approved_help"), border=True)
k3.metric(t("dash.kpi_flagged"), flagged_session, help=t("dash.kpi_flagged_help"), border=True)
k4.metric(t("dash.kpi_qr"), qr_checks, help=t("dash.kpi_qr_help"), border=True)
k5, k6, _sp = st.columns([1, 1, 2])
k5.metric(t("dash.confirmed"), s["confirmed_fraud"], help=t("dash.confirmed_help"), border=True)
k6.metric(t("dash.false_alarms"), s["legitimate"], help=t("dash.false_alarms_help"), border=True)

if s["total"] == 0:
    # One calm empty state in place of empty charts and an empty table
    with st.container(border=True, key="dash_empty"):
        st.markdown(f":gray[:material/insights:] **{t('dash.empty_title')}**")
        st.caption(t("dash.empty_body"))
        e1, _e = st.columns([1, 2])
        with e1:
            _link("app_pages/assess_payment.py", t("dash.analyze"), ":material/analytics:")
else:
    # ---- Analytics: decision distribution (left) and activity over time (right)
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown(f"**{t('dash.distribution')}**")
        rows = [{"decision": d, "cases": decisions.get(d, 0)} for d in DECISION_COLORS if decisions.get(d, 0)]
        donut = (alt.Chart(pd.DataFrame(rows)).mark_arc(innerRadius=60, outerRadius=105)
                 .encode(theta="cases:Q",
                         color=alt.Color("decision:N", scale=alt.Scale(
                             domain=list(DECISION_COLORS), range=list(DECISION_COLORS.values())),
                             legend=alt.Legend(title=None, orient="bottom")),
                         tooltip=["decision:N", "cases:Q"])
                 .properties(height=260))
        st.altair_chart(donut, width="stretch")
        st.caption(t("dash.distribution_note"))
    with right, st.container(border=True):
        st.markdown(f"**{t('dash.activity')}**")
        if len(cases) < 2:
            st.caption(t("dash.activity_empty"))
        else:
            times = pd.to_datetime([c["created_utc"] for c in cases], utc=True)
            activity = pd.DataFrame({"time": times}).set_index("time").resample("1min").size().rename("cases")
            activity = activity.reset_index()
            bars = (alt.Chart(activity).mark_bar(color=TOKENS["accent"], cornerRadiusTopLeft=4,
                                                 cornerRadiusTopRight=4)
                    .encode(x=alt.X("time:T", title=t("dash.time_axis")),
                            y=alt.Y("cases:Q", title=t("dash.payments_axis")),
                            tooltip=["time:T", "cases:Q"])
                    .properties(height=260))
            st.altair_chart(bars, width="stretch")

    # ---- Recent activity: real session cases, filterable. Transaction IDs and amounts only; no identifiers.
    st.markdown(f"#### {t('dash.recent')}")
    with st.container(border=True):
        f1, f2 = st.columns([3, 2], vertical_alignment="center")
        search = f1.text_input(t("dash.search"), placeholder="TX-", key="dash_search")
        decision_filter = f2.selectbox(t("dash.filter_decision"), ["All", "APPROVE", "VERIFY", "REVIEW", "BLOCK"],
                                       key="dash_decision", format_func=lambda d: t("dash.all") if d == "All" else d)
        rows = []
        for c in sorted(cases, key=lambda c: c["created_utc"], reverse=True):
            tx = c.get("transaction", {})
            if search and search.strip().upper() not in c["ref"]:
                continue
            if decision_filter != "All" and c["decision"] != decision_filter:
                continue
            rows.append({
                t("dash.col_id"): c["ref"],
                t("dash.col_type"): t("dash.type_p2p") if tx.get("is_p2p") else t("dash.type_payment"),
                t("dash.col_amount"): fmt_dzd(tx["amount"]) if tx.get("amount") is not None else "n/a",
                t("dash.col_score"): float(c["risk_score"]),
                t("dash.col_decision"): c["decision"],
                t("dash.col_status"): t("wf." + c["status"]),
                t("dash.col_time"): c["created_utc"][:16].replace("T", " "),
            })
        PAGE = 10
        pages_total = max(1, -(-len(rows) // PAGE))
        page_no = st.selectbox(t("dash.page"), list(range(1, pages_total + 1)), key="dash_page") \
            if pages_total > 1 else 1
        shown = rows[(page_no - 1) * PAGE: page_no * PAGE]
        if shown:
            col = t("dash.col_decision")
            styled = pd.DataFrame(shown).style.map(
                lambda d: f"color: {DECISION_COLORS.get(d, TOKENS['text'])}; font-weight: 600", subset=[col])
            st.dataframe(styled, hide_index=True, width="stretch", column_config={
                t("dash.col_score"): st.column_config.ProgressColumn(min_value=0.0, max_value=1.0, format="%.4f")})
            st.caption(t("dash.showing", shown=len(shown), total=len(rows)))
        else:
            st.info(t("dash.no_match"), icon=":material/filter_alt_off:")

# ---- Model on the test window: the evaluation report
st.markdown(f"#### {t('dash.model_test')}")
if ev is None:
    st.info(t("dash.no_report"), icon=":material/info:")
else:
    m = ev["metrics"]["test_fraud_rate_as_generated"]
    r = ev["metrics"]["test_fraud_rate_0.5pct_realistic"]
    e1, e2, e3, e4 = st.columns(4)
    e1.metric(t("dash.ap"), f"{m['AP']:.3f}", border=True)
    e2.metric(t("dash.roc"), f"{m['ROC_AUC']:.3f}", border=True)
    e3.metric(t("dash.prec_05"), pct(r["precision"]), help=t("dash.prec_05_help"), border=True)
    flagged_row = [x for x in ev["c1_decisions_test"] if x["decision"].startswith("FLAGGED")][0]
    e4.metric(t("dash.flagged_share"), pct(flagged_row["share_of_payments"]), border=True)
    st.caption(t("dash.synthetic_caveat"))

st.caption(text("disclaimer", ui_lang()))
