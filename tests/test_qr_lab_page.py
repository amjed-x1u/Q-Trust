"""QR Security Lab page: an attack simulation is run through the real page and its result is shown."""
import os

import pytest

from conftest import ROOT

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = os.path.join(ROOT, "streamlit_app.py")


def test_attack_simulation_shows_hold_with_ai_low():
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    at.switch_page("app_pages/qr_lab.py")
    at.run()
    assert [e.value for e in at.exception] == []
    sel = [s for s in at.selectbox if s.label == "Scenario"][0]
    sel.set_value("amount_manipulation")
    [b for b in at.button if b.label == "Run simulation"][0].click()
    at.run()
    assert [e.value for e in at.exception] == []
    texts = " ".join(m.value for m in at.markdown)
    assert "Combined recommendation" in texts and "HOLD" in texts
    # the AI step alone scored this payment low (legacy label "(unchanged)", engine v3 shows both thresholds)
    assert "AI risk model (unchanged): APPROVE" in texts or "AI risk model: APPROVE" in texts
