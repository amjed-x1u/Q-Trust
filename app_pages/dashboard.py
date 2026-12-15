import streamlit as st

from qtrust_workflow import summary, queue
from ui_common import get_service, load_evaluation_report, DECISION_COLORS, TYPE_LABELS, pct, is_v3

st.title("Dashboard")
st.caption("Live figures below come only from assessments made in this browser session. "
           "Evaluation figures are from a synthetic test window and are labelled as such.")

try:
    service = get_service()
    model_ok = True
    V3 = is_v3(service)
except Exception:  # noqa: BLE001 - show a safe message, never a fake status
    model_ok = False
    V3 = False

store = st.session_state["store"]
s = summary(store)
presentation = st.session_state.get("presentation_mode", False)

# ------------------------------------------------------------------ hero row
from datetime import datetime, timedelta, timezone  # noqa: E402

ALGIERS = timezone(timedelta(hours=1))
now = datetime.now(ALGIERS)
greeting = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
scores = [c["risk_score"] for c in store["cases"].values()]

h1, h2 = st.columns([2, 1], gap="medium")
with h1.container(border=True):
    st.markdown(
        f"<div class='q-hero'><div class='q-kicker'>{greeting}</div>"
        "<div class='q-name'>Q-TRUST Dashboard</div>"
        f"<div class='q-sub'>{s['total']} assessed in this session, {len(queue(store))} open for review. "
        "Figures are live only for this browser session.</div></div>", unsafe_allow_html=True)
    st.markdown(f"<span class='q-pill'>{now.strftime('%I:%M %p')} · Algeria time</span>", unsafe_allow_html=True)
    if scores:
        st.echarts_chart({
            "grid": {"left": 0, "right": 0, "top": 8, "bottom": 0},
            "xAxis": {"type": "category", "show": False, "data": list(range(1, len(scores) + 1))},
            "yAxis": {"type": "value", "show": False},
            "series": [{"type": "line", "smooth": True, "data": scores, "symbol": "none",
                        "lineStyle": {"color": "#4F7CFF", "width": 3},
                        "areaStyle": {"color": {"type": "linear", "x": 0, "y": 0, "x2": 0, "y2": 1,
                                                "colorStops": [{"offset": 0, "color": "rgba(79,124,255,0.45)"},
                                                               {"offset": 1, "color": "rgba(79,124,255,0)"}]}}}],
        }, height=120, alt="Trend of risk scores for the assessments in this session.")
    else:
        st.caption("The risk-score trend appears after the first assessment in this session.")

with h2.container(border=True):
    st.markdown(f"<div class='q-muted'>{now.strftime('%A')}</div>"
                f"<div class='q-date'>{now.strftime('%B %d, %Y')}</div>", unsafe_allow_html=True)
    approve_pct = round(100 * s["decisions"]["APPROVE"] / s["total"], 1) if s["total"] else 0
    st.echarts_chart({
        "series": [{
            "type": "gauge", "startAngle": 90, "endAngle": -270, "radius": "92%",
            "progress": {"show": True, "width": 14, "roundCap": True,
                         "itemStyle": {"color": "#4F7CFF"}},
            "axisLine": {"lineStyle": {"width": 14, "color": [[1, "rgba(120,150,255,0.14)"]]}},
            "pointer": {"show": False}, "axisTick": {"show": False},
            "splitLine": {"show": False}, "axisLabel": {"show": False},
            "detail": {"valueAnimation": True, "formatter": "{value}%", "fontSize": 26,
                       "color": "#E8EEF9", "offsetCenter": [0, 0]},
            "data": [{"value": approve_pct}],
        }],
    }, height=170, alt="Share of this session's assessments that were APPROVE.")
    st.markdown("<div class='q-muted' style='text-align:center'>Approved this session</div>",
                unsafe_allow_html=True)

# ------------------------------------------------------------------ status row
c1, c2, c3, c4 = st.columns(4)
c1.metric("Model", ("XGBoost v3" if V3 else "Student DZ") if model_ok else "Missing",
          help="Version 3.0.0 · XGBoost trained on Kaggle" if V3 else "Version 1.0.0 · decision tree", border=True)
c2.metric("Status", "Ready" if model_ok else "Error", help="Model loaded and scoring locally.", border=True)
c3.metric("Decision levels", "3 active" if V3 else "2 active",
          help=("APPROVE, VERIFY and REVIEW." if V3 else "APPROVE and REVIEW.")
          + " BLOCK is disabled: no validated blocking threshold.", border=True)
c4.metric("Latency", "n/a" if s["mean_latency_ms"] is None else f"{s['mean_latency_ms']:.2f} ms", help="Mean per assessment in this session.", border=True)

st.subheader("Session activity")
if s["total"] == 0:
    st.info("No transactions have been assessed in this session yet. "
            "Open **Scan & analyze** to score a transaction. Figures will appear here.",
            icon=":material/info:")
k1, k2, kv, k3, k4, k5 = st.columns(6)
k1.metric("Assessed", s["total"], border=True)
k2.metric("Approved", s["decisions"]["APPROVE"], border=True)
kv.metric("Verify", s["decisions"].get("VERIFY", 0), help="Customer confirmation requested (engine v3).", border=True)
k3.metric("Review", s["decisions"]["REVIEW"], border=True)
k4.metric("Blocked", s["decisions"]["BLOCK"], help="BLOCK is disabled by policy, so this stays at zero.", border=True)
k5.metric("Confirmed Fraud", s["confirmed_fraud"], help="Only analyst dispositions count here.", border=True)

if s["total"]:
    cases = list(store["cases"].values())
    left, right = st.columns(2)
    with left:
        st.markdown("**Decision distribution (this session)**")
        st.echarts_chart({
            "tooltip": {"trigger": "axis"},
            "grid": {"left": 40, "right": 16, "top": 16, "bottom": 30},
            "xAxis": {"type": "category", "data": ["APPROVE", "VERIFY", "REVIEW", "BLOCK"]},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [{"type": "bar", "data": [
                {"value": s["decisions"][d], "itemStyle": {"color": DECISION_COLORS[d]}}
                for d in ("APPROVE", "VERIFY", "REVIEW", "BLOCK")]}],
        }, height=280, alt="Bar chart of APPROVE, VERIFY, REVIEW and BLOCK counts in this session.")
    with right:
        st.markdown("**Transaction type distribution (this session)**")
        counts = {t: 0 for t in TYPE_LABELS}
        for c in cases:
            counts[c["transaction"]["type"]] = counts.get(c["transaction"]["type"], 0) + 1
        st.echarts_chart({
            "tooltip": {"trigger": "item"},
            "series": [{"type": "pie", "radius": ["45%", "70%"],
                        "data": [{"name": t, "value": counts[t]} for t in TYPE_LABELS]}],
        }, height=280, alt="Donut chart of assessed transaction types in this session.")

    st.markdown("**Risk Score distribution (this session, log-scale bins)**")
    import math
    bins = list(range(-8, 1))  # 1e-8 .. 1
    hist = [0] * (len(bins) - 1)
    for c in cases:
        x = max(c["risk_score"], 1e-12)
        b = min(max(int(math.floor(math.log10(x))), -8), -1)
        hist[b + 8] += 1
    st.echarts_chart({
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 40, "right": 16, "top": 16, "bottom": 40},
        "xAxis": {"type": "category", "data": [f"1e{b}–1e{b+1}" for b in bins[:-1]], "name": "Risk Score range"},
        "yAxis": {"type": "value", "minInterval": 1},
        "series": [{"type": "bar", "data": hist, "itemStyle": {"color": "#4F7CFF"}}],
    }, height=260, alt="Histogram of risk scores for assessed transactions in this session.")

st.divider()
st.subheader("Synthetic evaluation (not live activity)")
report = load_evaluation_report()
if V3:
    meta = service.model.meta
    rows = {r["decision"]: r for r in meta["test_three_level"]}
    v3 = [c for c in meta["comparison_v2_v3"] if c["model"].startswith("v3")][0]
    e1, e2, e3, e4, e5 = st.columns(5)
    e1.metric("Frauds caught by REVIEW", f"{rows['REVIEW']['share_frauds_%']:.1f} %", border=True,
              help="Test window (steps 400-743), thresholds from validation.")
    e2.metric("REVIEW precision", f"{rows['REVIEW']['precision_%']:.1f} %", border=True,
              help="Share of REVIEW cases that are fraud in the synthetic test window.")
    e3.metric("Frauds sent to VERIFY", f"{rows['VERIFY']['share_frauds_%']:.1f} %", border=True)
    e4.metric("Average precision (test)", f"{v3['test_AP']:.3f}", border=True)
    e5.metric("ROC-AUC (test)", f"{v3['test_ROC_AUC']:.3f}", border=True)
    st.caption(f"Customers asked for any extra step: {rows['VERIFY']['share_tx_%'] + rows['REVIEW']['share_tx_%']:.2f} % "
               f"of transactions. Missed frauds (APPROVE): {rows['APPROVE']['share_frauds_%']:.1f} %. "
               "Source: PaySim synthetic data localized to DZD, not real Algerian transactions.")
elif report is None:
    st.warning("Evaluation report not found (reports/evaluation_report.json). Run training/evaluate_and_benchmark.py.")
else:
    t = report["student_dz"]["test"]
    e1, e2, e3, e4, e5 = st.columns(5)
    e1.metric("Recall (test)", pct(t["recall"]), help="Synthetic test window, steps 496–744, T_review from validation.", border=True)
    e2.metric("Precision (test)", pct(t["precision"]), help="Most REVIEW alerts are legitimate transactions.", border=True)
    e3.metric("Average precision (test)", f"{t['AP_PR_AUC']:.3f}", border=True)
    e4.metric("ROC-AUC (test)", f"{t['ROC_AUC']:.3f}", border=True)
    e5.metric("Alert rate (test)", pct(t["alert_rate"]), border=True)
    st.caption("Source: synthetic PaySim-structure data. These numbers do not describe real Algerian transactions.")

if not presentation and s["total"]:
    st.divider()
    st.caption(f"Open review cases: {len(queue(store))}. False-positive trend needs dated analyst dispositions; "
               "it appears here only once analysts have dispositioned cases in this session.")
