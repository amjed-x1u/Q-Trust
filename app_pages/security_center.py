"""Security center: one checklist of what protects Q-Trust, and a tamper check of the decision log."""
import streamlit as st

from qtrust import audit, security
from ui.common import init_state, t

init_state()
st.title(t("sec.title"))
st.caption(t("sec.caption"))

ICONS = {"pass": ("check_circle", "green"), "warn": ("warning", "orange"), "fail": ("cancel", "red")}
OPTIONS = ("server.enableXsrfProtection", "client.showErrorDetails")
checks = security.posture({name: st.get_option(name) for name in OPTIONS})
passed, total = security.score(checks)
failed = sum(c["status"] == "fail" for c in checks)

c1, c2, c3 = st.columns(3)
c1.metric(t("sec.passed"), f"{passed} / {total}", border=True)
c2.metric(t("sec.warnings"), sum(c["status"] == "warn" for c in checks), border=True)
c3.metric(t("sec.failed"), failed, border=True)
if failed:
    st.error(t("sec.has_failures"), icon=":material/gpp_bad:")

with st.container(border=True):
    for c in checks:
        icon, colour = ICONS[c["status"]]
        st.markdown(f":{colour}[:material/{icon}:] **{t('sec.' + c['id'])}** · {t('sec.state_' + c['status'])}")
        st.caption(t(f"sec.{c['id']}.{c['status']}", **c["params"]))

with st.container(border=True):
    st.markdown(f"**{t('sec.verify_title')}**")
    st.caption(t("sec.verify_help"))
    if st.button(t("sec.verify_go"), icon=":material/verified:", key="sec_verify"):
        st.session_state["sec_verify_result"] = audit.verify()
    res = st.session_state.get("sec_verify_result")
    if res:
        if res["ok"]:
            st.success(t("sec.verify_ok", chained=res["chained"], legacy=res["legacy"]), icon=":material/verified:")
        else:
            st.error(t("sec.verify_bad", line=res["first_bad"], reason=t("sec.reason_" + res["reason"])),
                     icon=":material/gpp_bad:")
