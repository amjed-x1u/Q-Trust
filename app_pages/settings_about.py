"""About this prototype: what it is, what it is not, and the files that make it up."""
import streamlit as st

from qtrust.i18n import text
from ui_common import get_engine, init_state, t, ui_lang

init_state()
engine = get_engine()
st.title(t("ab.title"))
st.markdown(f"""
**Q-TRUST** — {t('ab.intro')}

- **{t('ab.model')}:** {engine.name} v{engine.version}. {t('ab.model_text', n=len(engine.info()['features']))}
- **{t('ab.thresholds')}:** APPROVE {t('asm.below')} {engine.policy.review_from:.4f}; REVIEW {t('asm.to')} {engine.policy.block_from:.4f}; BLOCK {t('asm.from')} {engine.policy.block_from:.4f}. {t('ab.thresholds_text')}
- **{t('ab.data')}:** {t('ab.data_text')}
- **{t('ab.storage')}:** {t('ab.storage_text')}
- **{t('ab.not_finding')}:** {t('ab.not_finding_text')}
""")
st.caption(text("disclaimer", ui_lang()))
st.subheader(t("ab.settings"))
st.write(t("ab.lang_setting"))
st.write(t("ab.presentation_setting"))
