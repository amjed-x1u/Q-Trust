"""Round icon buttons: the white-theme style and the shared helper."""
import os
import textwrap

from streamlit.testing.v1 import AppTest

from qtrust import config
from ui import theme


def test_css_has_the_round_red_ring_rule_on_white():
    css = theme.theme_css()
    assert 'div[class*="st-key-q_icon_"] button' in css
    assert "border-radius: 999px" in css
    assert theme.TOKENS["glow"] in css
    assert theme.TOKENS["bg"] == "#FFFFFF"


def test_icon_button_renders_with_its_tooltip_and_no_warnings(tmp_path):
    script = tmp_path / "icon_page.py"
    script.write_text(textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {config.ROOT!r})
        import streamlit as st
        from ui.common import icon_button
        st.session_state.setdefault("pressed", 0)
        if icon_button(":material/add:", key="new", help="Add"):
            st.session_state["pressed"] += 1
        st.write(f"pressed {{st.session_state['pressed']}}")
    """), encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=60).run()
    assert not at.exception
    assert [w.value for w in at.warning] == []
    assert at.button[0].proto.help == "Add"
    at.button[0].click().run()
    assert any("pressed 1" in m.value for m in at.markdown)
