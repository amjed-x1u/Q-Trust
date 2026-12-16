"""Analyst review queue (C1): candidate cases from the risk engine, analyst dispositions and the decision log.

A REVIEW or BLOCK is a candidate case caught by the system. It becomes a confirmed fraud only when an analyst
records "Confirmed fraud" here. "Legitimate" records a false alarm. Every action is appended to the decision log.
"""
import pandas as pd
import streamlit as st

from qtrust import agent, assistant, privacy
from qtrust.workflow import (AGENT_STATUSES, AWAITING_CUSTOMER, AWAY_APPROVE_MAX_DZD, CONFIRMED_FRAUD, ESCALATED,
                             FINAL_STATUSES, HOLD_HOURS, LEGITIMATE, MAX_REASON_CHARS, OPEN, WAIT_LIMIT_MINUTES,
                             WorkflowError, agent_decided, agree_with_agent, append_decision_log, apply_disposition,
                             ask_customer, away_stats, can_transition, customer_cases, expire_holds, is_unattended,
                             queue, record_agent_decision, record_away_decision, record_customer_answer, recheck_pending,
                             summary)
from ui.common import decision_badge, fmt_dzd, fmt_score, init_state, pct, t, ui_lang


def status_label(code):
    """Translated workflow status. The stored code (OPEN, ESCALATED, ...) is never translated."""
    return t("wf." + code)

init_state()
st.title(t("rq.title"))
st.caption(t("rq.caption"))

store = st.session_state["store"]


def use_note(ref, note):
    """Copy the assistant's draft into the reason box (runs before the page is drawn again)."""
    st.session_state[f"reason_{ref}"] = note[:MAX_REASON_CHARS]


def log_new_events(before):
    """Append to the decision log every audit event written since `before` (an index into store["audit"])."""
    for entry in store["audit"][before:]:
        append_decision_log(entry)


def run_agent(case, mode):
    """Ask the decision agent about one case and record the result (recommendation or applied decision)."""
    out = agent.decide(case)
    record_agent_decision(store, case["ref"], out["decision"], out["rationale"], out["source"], mode)
    append_decision_log(store["audit"][-1])


# ------------------------------------------------------------------ who is in control
with st.container(border=True):
    st.markdown(f"**{t('rq.control_title')}**")
    mode = st.segmented_control(t("rq.control_title"), options=["human", "agent"], default="human",
                                format_func=lambda m: t("rq.mode_" + m), key="agent_mode",
                                label_visibility="collapsed") or "human"
    st.caption(t("rq.mode_help_" + mode))
    st.caption(t("rq.engine_" + agent.engine_name()))

# ------------------------------------------------------------------ is an analyst available?
with st.container(border=True):
    st.markdown(f"**{t('rq.away_title')}**")
    a1, a2 = st.columns(2)
    on_duty = a1.toggle(t("rq.on_duty"), value=True, key="analyst_on_duty", help=t("rq.on_duty_help"))
    away_allowed = a2.toggle(t("rq.away_allowed"), value=True, key="away_allowed", help=t("rq.away_allowed_help"))
    st.caption(t("rq.away_limits", amount=fmt_dzd(AWAY_APPROVE_MAX_DZD), hours=HOLD_HOURS, minutes=WAIT_LIMIT_MINUTES))
    if not on_duty:
        if away_allowed and mode == "human":
            st.warning(t("rq.away_active"), icon=":material/nightlight:")
        elif not away_allowed:
            st.info(t("rq.away_off"), icon=":material/pause_circle:")

# ------------------------------------------------------------------ who handles REVIEW cases first
with st.container(border=True):
    st.markdown(f"**{t('rq.review_title')}**")
    review_mode = st.segmented_control(t("rq.review_title"), options=["analyst", "customer"], default="analyst",
                                       format_func=lambda m: t("rq.review_" + m), key="review_mode",
                                       label_visibility="collapsed") or "analyst"
    st.caption(t("rq.review_help_" + review_mode))
    if review_mode == "customer":
        st.caption(t("rq.review_limit"))

if mode == "agent":
    # Agent in control: every open case without an agent-mode decision is decided now (a human-mode
    # recommendation is re-run in agent mode). REVIEW stays with a human and is not asked again.
    pending = [c for c in queue(store)
               if c["status"] == OPEN and (c.get("agent") or {}).get("mode") != "agent"]
    for c in pending:
        try:
            run_agent(c, "agent")
        except WorkflowError as e:
            st.session_state["queue_error"] = str(e)
    if pending:
        st.toast(t("rq.agent_auto_done", n=len(pending)), icon=":material/smart_toy:")
# Holds that ran out with no analyst decision are cancelled (the money never left the payer's account).
_before = len(store["audit"])
_expired = expire_holds(store)
log_new_events(_before)
if _expired:
    st.toast(t("rq.holds_expired", n=len(_expired)), icon=":material/timer_off:")

if mode == "human" and away_allowed:
    # No analyst available (nobody on duty, or a case waited too long): the agent acts within the away limits.
    unattended = [c for c in queue(store)
                  if c["status"] == OPEN and (c.get("agent") or {}).get("mode") not in ("agent", "away")
                  and is_unattended(c, on_duty)]
    for c in unattended:
        _before = len(store["audit"])
        try:
            out = agent.decide(c)
            record_away_decision(store, c["ref"], out["decision"], out["rationale"], out["source"])
        except WorkflowError as e:
            st.session_state["queue_error"] = str(e)
        log_new_events(_before)
    if unattended:
        st.toast(t("rq.away_done", n=len(unattended)), icon=":material/smart_toy:")

if review_mode == "customer":
    # REVIEW cases go to the customer first ("was this you?"); BLOCK cases always stay with an analyst.
    to_ask = [c for c in queue(store) if c["status"] == OPEN and c["decision"] == "REVIEW" and not c.get("customer")]
    for c in to_ask:
        try:
            ask_customer(store, c["ref"])
            append_decision_log(store["audit"][-1])
        except WorkflowError as e:
            st.session_state["queue_error"] = str(e)
    if to_ask:
        st.toast(t("rq.customer_sent", n=len(to_ask)), icon=":material/smartphone:")
s = summary(store)
k1, k2, k3, k4 = st.columns(4)
k1.metric(t("rq.k_flagged"), s["decisions"]["REVIEW"] + s["decisions"]["BLOCK"], border=True,
          help=t("rq.k_flagged_help"))
k2.metric(t("rq.k_confirmed"), s["confirmed_fraud"], border=True, help=t("rq.k_confirmed_help"))
k3.metric(t("rq.k_false"), s["legitimate"], border=True)
k4.metric(t("rq.k_waiting"), s["open"] + s["escalated"], border=True)
with_customer = s["statuses"].get(AWAITING_CUSTOMER, 0)
if with_customer:
    st.caption(t("rq.with_customer", n=with_customer))
st.caption(t("rq.session_note"))

# ------------------------------------------------------------------ re-check what the agent did alone
stats = away_stats(store)
if stats["total"]:
    with st.container(border=True):
        st.markdown(f"**{t('rq.recheck_title')}**")
        r1, r2, r3 = st.columns(3)
        r1.metric(t("rq.recheck_pending"), stats["pending"], border=True)
        r2.metric(t("rq.recheck_agreed"), stats["agreed"], border=True)
        r3.metric(t("rq.recheck_overridden"), stats["overridden"], border=True)
        done_n = stats["agreed"] + stats["overridden"]
        if done_n:
            st.caption(t("rq.recheck_rate", agreed=stats["agreed"], n=done_n))
        st.caption(t("rq.recheck_help"))

# agent-decided and customer cases stay open to a human override
open_cases = queue(store) + agent_decided(store) + customer_cases(store)
if not open_cases:
    st.info(t("rq.empty"), icon=":material/inbox:")
else:
    open_cases = recheck_pending(store) + [c for c in open_cases if c not in recheck_pending(store)]
    labels = {c["ref"]: (("↻ " if (c.get("away") or {}).get("recheck") == "pending" else "")
                         + f"{c['ref']} · {c['decision']} · {status_label(c['status'])} · score {fmt_score(c['risk_score'])}")
              for c in open_cases}
    ref = st.selectbox(t("rq.open_case"), list(labels), format_func=lambda r: labels[r], key="queue_select")
    case = store["cases"][ref]
    tx = case["transaction"]
    current = case["status"]
    st.markdown(decision_badge(case["decision"]) + f"  ·  {status_label(current)}  ·  {t('rq.case')} **{case['ref']}**")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric(t("rq.payment_type"), t("rq.type_p2p") if tx.get("is_p2p") else t("rq.type_shop"), border=True)
    d2.metric(t("rq.amount"), fmt_dzd(tx["amount"]), border=True)
    if "balance" in case.get("revealed", []):
        d3.metric(t("rq.balance"), fmt_dzd(tx["payer_balance_dzd"]), border=True)
    else:  # data minimisation: a band by default, the exact value only with a reason (logged)
        _low, _high = privacy.balance_band(tx["payer_balance_dzd"])
        d3.metric(t("rq.balance"), t("pv.band", low=fmt_dzd(_low), high=fmt_dzd(_high)) if _high
                  else t("pv.band_top", low=fmt_dzd(_low)), border=True, help=t("pv.band_help"))
    d4.metric(t("rq.device_age"), f"{tx['device_age_days']:.0f}", border=True)
    if "balance" not in case.get("revealed", []):
        with st.popover(t("pv.reveal"), icon=":material/visibility:"):
            with st.form(f"reveal_{ref}", border=False):
                _why = st.text_input(t("pv.reveal_reason"), max_chars=privacy.MAX_REVEAL_REASON,
                                     key=f"reveal_reason_{ref}", help=t("pv.reveal_help"))
                if st.form_submit_button(t("pv.reveal_go"), type="primary"):
                    try:
                        append_decision_log(privacy.record_reveal(store, ref, "balance", _why))
                        st.rerun()
                    except privacy.PrivacyError:
                        st.error(t("pv.reveal_need_reason"), icon=":material/error:")
    st.markdown(f"**{t('rq.why')}**")
    for r in case.get("reasons", []):
        st.write("- " + r)
    if not case.get("reasons"):
        st.caption(t("rq.no_signal"))
    st.caption(case["explanation"])

    # ------------------------------------------------------------------ the agent's view of this case
    with st.container(border=True):
        st.markdown(f"**{t('rq.agent_box_title')}**")
        verdict = case.get("agent")
        if verdict:
            state = t("rq.agent_applied") if verdict["applied"] else t("rq.agent_recommended")
            st.markdown(decision_badge(verdict["decision"]) + f"  ·  {state}")
            for line in verdict["rationale"]:
                st.write("- " + line)
            st.caption(t("rq.agent_source", source=verdict["source"]))
        else:
            st.caption(t("rq.agent_none"))
        away = case.get("away")
        if away:
            st.info(t("rq.away_action_" + away["action"]), icon=":material/nightlight:")
            if away.get("hold_until_utc") and current not in FINAL_STATUSES:
                st.caption(t("rq.hold_until", time=away["hold_until_utc"].replace("T", " ")[:16] + " UTC"))
            if away["recheck"] == "pending":
                st.caption(t("rq.recheck_case_help"))
                if st.button(t("rq.agree"), key=f"agree_{ref}", icon=":material/thumb_up:"):
                    _before = len(store["audit"])
                    try:
                        agree_with_agent(store, ref, st.session_state.get(f"reason_{ref}", ""))
                    except WorkflowError as e:
                        st.session_state["queue_error"] = str(e)
                    log_new_events(_before)
                    st.rerun()
            else:
                st.caption(t("rq.recheck_done_" + away["recheck"]))
        if current == OPEN and st.button(t("rq.ask_agent"), key=f"ask_agent_{ref}", icon=":material/smart_toy:"):
            try:
                run_agent(case, "human")  # human in control here: a recommendation only
            except WorkflowError as e:
                st.session_state["queue_error"] = str(e)
            st.rerun()
        if current in AGENT_STATUSES:
            st.caption(t("rq.agent_override_note"))

    # ------------------------------------------------------------------ the analyst assistant (never decides)
    with st.container(border=True):
        st.markdown(f"**{t('asst.title')}**")
        advice = st.session_state.setdefault("assist", {}).get(ref)
        if advice is None:
            st.caption(t("asst.intro"))
            if st.button(t("asst.ask"), key=f"assist_{ref}", icon=":material/support_agent:"):
                with st.spinner(t("asst.loading")):
                    st.session_state["assist"][ref] = assistant.advise_with_engine(case, ui_lang(),
                                                                                   engine=agent.engine_name())
                st.rerun()
        else:
            sim = advice["similar"]
            if sim:
                st.markdown(t("asst.similar", fraud=sim["fraud"], n=sim["n"], share=pct(sim["share"])))
                if sim["fraud"] and sim["top_scenario"]:
                    st.caption(t("asst.top_scenario", name=t("asst.sc_" + sim["top_scenario"])))
            else:
                st.caption(t("asst.no_features"))
            st.markdown(f"**{t('asst.lean_' + advice['lean'])}**")
            st.markdown(f"**{t('asst.checks_title')}**")
            for check in advice["checks"]:
                st.write("- " + t("asst.chk_" + check))
            st.markdown(f"**{t('asst.note_title')}**")
            st.info(advice["note"], icon=":material/edit_note:")
            st.button(t("asst.use_note"), key=f"use_note_{ref}", icon=":material/content_paste:",
                      on_click=use_note, args=(ref, advice["note"]), disabled=current in FINAL_STATUSES)
            st.caption(t("asst.source", source=advice["source"]))

    # ------------------------------------------------------------------ the customer's confirmation
    answer_state = case.get("customer")
    if answer_state:
        with st.container(border=True):
            st.markdown(f"**{t('rq.customer_box_title')}**")
            if current == AWAITING_CUSTOMER:
                st.info(t("rq.phone_msg", amount=fmt_dzd(tx["amount"])), icon=":material/smartphone:")
                st.caption(t("rq.phone_demo"))
                p1, p2, p3 = st.columns(3)
                for col, answer, icon in ((p1, "confirmed", ":material/thumb_up:"), (p2, "denied", ":material/thumb_down:"),
                                          (p3, "no_answer", ":material/schedule:")):
                    if col.button(t("rq.answer_" + answer), key=f"cust_{answer}_{ref}", icon=icon, width="stretch"):
                        try:
                            record_customer_answer(store, ref, answer)
                            append_decision_log(store["audit"][-1])
                        except WorkflowError as e:
                            st.session_state["queue_error"] = str(e)
                        st.rerun()
            elif answer_state["answer"]:
                shown = {"confirmed": st.success, "denied": st.error, "no_answer": st.warning}[answer_state["answer"]]
                shown(t("rq.answered_" + answer_state["answer"]))
            else:  # an analyst acted before the customer answered
                st.caption(t("rq.answered_none"))

    st.markdown(f"**{t('rq.disposition')}**")
    reason = st.text_area(t("rq.reason"), key=f"reason_{ref}", max_chars=MAX_REASON_CHARS,
                          placeholder=t("rq.reason_help"))
    if st.session_state.get("queue_error"):
        st.error(st.session_state["queue_error"], icon=":material/error:")
    b1, b2, b3 = st.columns(3)
    for col, action, text, kind, icon in (
            (b1, CONFIRMED_FRAUD, t("rq.confirm_fraud"), "primary", ":material/gpp_bad:"),
            (b2, LEGITIMATE, t("rq.legitimate"), "secondary", ":material/verified:"),
            (b3, ESCALATED, t("rq.escalate"), "secondary", ":material/arrow_upward:")):
        allowed = can_transition(current, action)
        if col.button(text, key=f"act_{action}_{ref}", type=kind, width="stretch", icon=icon, disabled=not allowed,
                      help=None if allowed else t("rq.not_available", status=status_label(current))):
            try:
                apply_disposition(store, ref, action, reason)
                append_decision_log(store["audit"][-1])
            except WorkflowError as e:
                st.session_state["queue_error"] = str(e)
            else:
                st.session_state.pop("queue_error", None)
            st.rerun()

st.divider()
st.subheader(t("rq.outcomes"))
done = [c for c in store["cases"].values() if c["status"] in FINAL_STATUSES or c["status"] == ESCALATED]
if not done:
    st.caption(t("rq.no_outcomes"))
else:
    rows = [{t("rq.col_case"): c["ref"], t("rq.col_decision"): c["decision"],
             t("rq.col_outcome"): status_label(c["status"]),
             t("rq.col_changed"): c["status_utc"], t("rq.col_reason"): c["reason"]}
            for c in sorted(done, key=lambda c: c["status_utc"] or "", reverse=True)]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={t("rq.col_reason"): st.column_config.TextColumn(width="large")})
