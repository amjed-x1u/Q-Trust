"""Streamlit platform: startup, navigation, assessment form, review workflow, UTF-8 labels.

Uses streamlit.testing.v1.AppTest (headless, in-process): no browser is launched.
"""
import os
import re

import pytest

from conftest import ROOT, ENGINE

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = os.path.join(ROOT, "streamlit_app.py")
ARABIC = re.compile("[" + chr(0x0621) + "-" + chr(0x064A) + "]")
PAGES = ["dashboard", "scan_analyze", "risk_assessment", "incident_history", "review_queue",
         "model_v3", "model_intelligence", "model_performance", "system_architecture", "settings_about", "qr_lab"]


def fill_review_transaction(at):
    """A transaction that each engine sends to REVIEW."""
    if ENGINE == "v3":
        # night transfer of 180,000 DZD to an empty account with no payment history
        at.number_input(key="form_amount").set_value(180000.0)
        at.selectbox(key="form_type").set_value("TRANSFER")
        at.number_input(key="form_dest").set_value(0.0)
        at.toggle(key="form_merchant").set_value(False)
        at.slider(key="form_hour").set_value(2)
    else:
        # transfer of 95% of the sender balance to an empty account
        at.number_input(key="form_amount").set_value(95000.0)
        at.selectbox(key="form_type").set_value("TRANSFER")
        at.number_input(key="form_orig").set_value(100000.0)
        at.number_input(key="form_dest").set_value(0.0)


def run_app():
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    return at


def no_exceptions(at):
    assert [e.value for e in at.exception] == []


def button(at, text):
    return [b for b in at.button if b.label == text][0]


def submit_form(at):
    [b for b in at.button if "Assess transaction risk" in b.label][0].click()
    at.run()


def test_app_starts_on_dashboard():
    at = run_app()
    no_exceptions(at)
    assert [t.value for t in at.title] == ["Dashboard"]
    labels = [m.label for m in at.metric]
    assert "Assessed" in labels and "Blocked" in labels


def visible_text(at):
    """Every visible string on the page: titles, text, captions, messages, buttons, labels and tabs."""
    groups = [at.title, at.header, at.subheader, at.markdown, at.caption, at.info, at.warning, at.error,
              at.success, at.button, at.metric, at.text_area, at.selectbox, at.multiselect, at.number_input]
    values = []
    for group in groups:
        for el in group:
            for attr in ("value", "label", "help", "placeholder"):
                v = getattr(el, attr, None)
                if isinstance(v, str):
                    values.append(v)
    return values


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(page):
    at = run_app()
    at.switch_page(f"app_pages/{page}.py")
    at.run()
    no_exceptions(at)
    assert at.title, f"{page} has no title"
    arabic = [v for v in visible_text(at) if ARABIC.search(v)]
    assert arabic == [], f"Arabic text visible on {page}: {arabic[:3]}"


def test_assessment_review_flow_and_dispositions():
    at = run_app()
    at.switch_page("app_pages/scan_analyze.py")
    at.run()
    no_exceptions(at)
    fill_review_transaction(at)
    submit_form(at)
    no_exceptions(at)
    assert any("REVIEW" in m.value for m in at.markdown)
    # invalid QR amount is rejected with a message, no crash
    at.selectbox(key="form_type").set_value("PAYMENT")
    at.number_input(key="form_amount").set_value(50.0)
    submit_form(at)
    no_exceptions(at)
    assert any("QR payment" in e.value for e in at.error)
    # review queue shows the case; analyst confirms fraud; audit grows
    at.switch_page("app_pages/review_queue.py")
    at.run()
    no_exceptions(at)
    button(at, "Confirmed Fraud").click()
    at.run()
    no_exceptions(at)
    at.switch_page("app_pages/incident_history.py")
    at.run()
    no_exceptions(at)
    assert at.dataframe, "audit table should render"


def test_load_example_fills_form():
    at = run_app()
    at.switch_page("app_pages/scan_analyze.py")
    at.run()
    at.selectbox(key="example_pick").set_value(0)  # first synthetic example
    button(at, "Load selected example into the form").click()
    at.run()
    no_exceptions(at)
    if ENGINE == "v3":
        import json
        golden = json.load(open(os.path.join(ROOT, "model", "golden_cases_v3.json"), encoding="utf-8"))
        amounts = {round(c["input"]["amount"], 2) for c in golden}
        assert round(float(at.session_state["form_amount"]), 2) in amounts
        assert 0 <= at.session_state["form_hour"] <= 23
    else:
        assert at.session_state["form_type"] == "PAYMENT"
        assert float(at.session_state["form_amount"]) == 850.0


def _create_review_case(at):
    at.switch_page("app_pages/scan_analyze.py")
    at.run()
    fill_review_transaction(at)
    submit_form(at)
    no_exceptions(at)


def test_review_escalation_and_final_outcome_flow():
    at = run_app()
    _create_review_case(at)
    at.switch_page("app_pages/review_queue.py")
    at.run()
    no_exceptions(at)
    assert any("Awaiting Initial Review" in m.value for m in at.markdown)
    # the reason box is optional and goes into the audit trail
    at.text_area[0].input("Escalated for a second look at the receiver").run()
    button(at, "Escalate").click()
    at.run()
    no_exceptions(at)
    assert any("Escalated (Second Review)" in m.value for m in at.markdown)
    # escalating again is not offered: the button is disabled
    assert button(at, "Escalate").disabled is True
    # a final outcome is accepted, then the case leaves the queue and nothing can change it
    button(at, "Legitimate").click()
    at.run()
    no_exceptions(at)
    assert any("The queue is empty" in i.value for i in at.info)
    at.switch_page("app_pages/incident_history.py")
    at.run()
    no_exceptions(at)
    assert at.dataframe, "audit table should show the escalation and outcome"


def test_review_page_disables_transitions_after_final():
    at = run_app()
    _create_review_case(at)
    at.switch_page("app_pages/review_queue.py")
    at.run()
    button(at, "Confirmed Fraud").click()
    at.run()
    no_exceptions(at)
    # the case is final and has left the queue: the page says so and offers no action buttons
    assert not any(b.label in ("Confirmed Fraud", "Legitimate", "Escalate") for b in at.button)
    assert any("The queue is empty" in i.value for i in at.info)


@pytest.mark.skipif(ENGINE != "v3", reason="engine v3 flow")
def test_v3_verify_level_arabic_explanation_and_detail_page():
    at = run_app()
    at.session_state["ui_lang"] = "ar"
    at.switch_page("app_pages/scan_analyze.py")
    at.run()
    fill_review_transaction(at)
    submit_form(at)
    no_exceptions(at)
    assert any("REVIEW" in m.value for m in at.markdown)
    assert any('dir="rtl"' in m.value and ARABIC.search(m.value) for m in at.markdown)
    at.switch_page("app_pages/risk_assessment.py")
    at.run()
    no_exceptions(at)
    assert any(m.label == "Receiver's earlier payments" for m in at.metric)
    at.switch_page("app_pages/dashboard.py")
    at.run()
    no_exceptions(at)
    assert {"Verify", "Review"} <= {m.label for m in at.metric}


@pytest.mark.skipif(ENGINE != "v3", reason="engine v3 page")
def test_model_v3_page_shows_kaggle_evidence():
    at = run_app()
    at.switch_page("app_pages/model_v3.py")
    at.run()
    no_exceptions(at)
    labels = {m.label for m in at.metric}
    assert {"T_verify", "T_review", "Trees used"} <= labels
    assert any("not real Algerian data" in c.value for c in at.caption)
