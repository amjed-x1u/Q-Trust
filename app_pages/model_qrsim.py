"""Model and evaluation: the QR-Sim XGBoost model, its test results and its limits.

Every number here comes from reports/qrsim/evaluation.json, written by training/evaluate_qrsim.py.
The data is SYNTHETIC (QR-Sim DZ). The page says so wherever a number is shown.
"""
import os

import pandas as pd
import streamlit as st

from qtrust import config
from ui_common import get_engine, init_state, load_evaluation, pct, t

init_state()
engine = get_engine()
ev = load_evaluation()
REPORTS = os.path.join(config.REPORTS_DIR, "qrsim")

st.title(t("mdl.title"))
st.caption(t("mdl.caption"))

info = engine.info()
c1, c2, c3, c4 = st.columns(4)
c1.metric(t("mdl.metric_model"), "XGBoost", help=info["algorithm"], border=True)
c2.metric(t("mdl.metric_features"), len(info["features"]), help=t("mdl.features_help"), border=True)
c3.metric(t("mdl.metric_trees"), info["trees_used"], border=True)
c4.metric(t("mdl.metric_data"), t("mdl.synthetic_value"), help=info["data_status"], border=True)
st.warning(t("mdl.synthetic_warning"), icon=":material/science:")

if ev is None:
    st.error(t("mdl.no_report"), icon=":material/error:")
    st.stop()

st.subheader(t("mdl.sec_thresholds"))
th = engine.policy.describe()
t1, t2, t3 = st.columns(3)
t1.metric("APPROVE", t("mdl.risk_below", v=f"{th['review_from']:.4f}"), border=True)
t2.metric("REVIEW", t("mdl.risk_between", a=f"{th['review_from']:.4f}", b=f"{th['block_from']:.4f}"), border=True)
t3.metric("BLOCK", t("mdl.risk_from", v=f"{th['block_from']:.4f}"), help=t("mdl.block_help"), border=True)
st.caption(t("mdl.thresholds_check"))

st.subheader(t("mdl.sec_identity"))
meta = engine.meta
gen = meta.get("generator", {})
i1, i2 = st.columns(2)
with i1:
    with st.container(border=True):
        st.markdown(t("mdl.card_model"))
        st.markdown("\n".join([
            "- " + t("mdl.line_name", name=engine.name),
            "- " + t("mdl.line_version", version=engine.version),
            "- " + t("mdl.line_arch", arch=info["algorithm"]),
            "- " + t("mdl.line_inputs", n=len(info["features"])),
            "- " + t("mdl.line_trees", trees=info["trees_used"]),
            "- " + t("mdl.line_runtime"),
        ]))
with i2:
    with st.container(border=True):
        st.markdown(t("mdl.card_data"))
        st.markdown("\n".join([
            "- " + t("mdl.line_data", data=info["data_status"]),
            "- " + t("mdl.line_generator", gen=gen.get("script", "n/a"), seed=gen.get("seed", "n/a")),
            "- " + t("mdl.line_rows", rows=f"{gen.get('rows', 'n/a'):,}", frauds=f"{gen.get('frauds', 'n/a'):,}"),
            "- " + t("mdl.line_split", train=info["split"]["train"], val=info["split"]["validation"],
                     test=info["split"]["test"]),
        ]))
with st.expander(t("mdl.expander_features")):
    st.write(", ".join(f"`{f}`" for f in info["features"]))
st.info(t("mdl.feature_importance", page=t("nav.assess")), icon=":material/info:")

st.subheader(t("mdl.sec_two"))
st.markdown("\n".join("- " + t(key) for key in ("mdl.two_risk", "mdl.two_qr", "mdl.two_url"))
            + "\n\n" + t("mdl.two_close"))

st.subheader(t("mdl.sec_quality"))
rows = []
for label, key in ((t("mdl.win_val"), "validation"),
                   (t("mdl.win_test"), "test_fraud_rate_as_generated"),
                   (t("mdl.win_real"), "test_fraud_rate_0.5pct_realistic")):
    m = ev["metrics"][key]
    rows.append({t("mdl.col_window"): label, t("mdl.col_precision"): round(m["precision"], 3),
                 t("mdl.col_recall"): round(m["recall"], 3), t("mdl.col_f1"): round(m["f1"], 3),
                 t("mdl.col_ap"): round(m["AP"], 3), t("mdl.col_roc"): round(m["ROC_AUC"], 3)})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
st.caption(t("mdl.quality_note"))

st.subheader(t("mdl.sec_c1"))
dec = pd.DataFrame(ev["c1_decisions_test"])
share, prec = t("mdl.col_share"), t("mdl.col_precision")
dec = dec.rename(columns={"decision": t("mdl.col_decision"), "payments": t("mdl.col_payments"),
                          "share_of_payments": share, "fraud": t("mdl.col_frauds"),
                          "legitimate": t("mdl.col_legit"), "precision": prec})
dec[share] = dec[share].map(lambda x: pct(x))
dec[prec] = dec[prec].map(lambda x: pct(x))
st.dataframe(dec[[t("mdl.col_decision"), t("mdl.col_payments"), share, t("mdl.col_frauds"),
                  t("mdl.col_legit"), prec]], hide_index=True, width="stretch")
st.caption(t("mdl.c1_note"))

sim = ev["simulated_dispositions_test"]
with st.container(border=True):
    st.markdown(t("mdl.sim_title"))
    s1, s2, s3, s4 = st.columns(4)
    s1.metric(t("mdl.sim_flagged"), sim["flagged_for_review_or_block"], border=True)
    s2.metric(t("mdl.sim_fraud"), sim["analyst_marks_fraud"],
              help=t("mdl.sim_truly_fraud", n=sim["of_which_truly_fraud"]), border=True)
    s3.metric(t("mdl.sim_legit"), sim["analyst_marks_legitimate"],
              help=t("mdl.sim_truly_legit", n=sim["of_which_truly_legitimate"]), border=True)
    s4.metric(t("mdl.sim_accuracy"), pct(sim["analyst_accuracy_assumed"]), border=True)
    st.caption(sim["note"])

st.subheader(t("mdl.sec_tradeoff"))
trade_path = os.path.join(REPORTS, "tradeoff_thresholds.csv")
trade = pd.read_csv(trade_path) if os.path.exists(trade_path) else None
if trade is not None:
    view = trade.copy()
    view[t("mdl.col_flagged_share")] = view["flagged_share"].map(pct)
    view[prec] = view["precision"].map(pct)
    view[t("mdl.col_recall")] = view["recall"].map(pct)
    view[t("mdl.col_threshold")] = view["threshold"].map(lambda x: f"{x:.4f}")
    view = view.rename(columns={"window": t("mdl.col_window")})
    st.dataframe(view[[t("mdl.col_threshold"), t("mdl.col_window"), t("mdl.col_flagged_share"), prec,
                       t("mdl.col_recall")]], hide_index=True, width="stretch")
st.caption(t("mdl.tradeoff_note"))

st.subheader(t("mdl.sec_charts"))
g1, g2 = st.columns(2)
for col, name, cap in ((g1, "pr_curve_test.png", t("mdl.cap_pr")),
                       (g2, "confusion_matrix_test.png", t("mdl.cap_cm"))):
    path = os.path.join(REPORTS, name)
    if os.path.exists(path):
        col.image(path, caption=cap, width="stretch")

st.subheader(t("mdl.sec_limits"))
st.markdown("\n".join("- " + t(key) for key in ("mdl.lim1", "mdl.lim2", "mdl.lim3", "mdl.lim4", "mdl.lim5")))
