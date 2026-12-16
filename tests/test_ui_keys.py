"""Every interface string the pages use exists in English, French and Arabic (Phase H).

Literal keys are found by scanning the page files. Keys built at run time (a status code or a scenario letter
added to a prefix) are listed by hand below, so the test still checks them.
"""
import json
import re
from pathlib import Path

import pytest

from qtrust.i18n import ui

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("en", "fr", "ar")
PLACEHOLDER = re.compile(r"\{(\w+)\}")
# A complete literal key: the closing quote is followed by a comma or a parenthesis (not "+", which builds a prefix).
LITERAL = re.compile(r"""\bt\(\s*(['"])([A-Za-z0-9_.]+)\1\s*[,)]""")
PAGE_FILES = sorted(ROOT.glob("app_pages/*.py")) + [ROOT / "ui" / "components.py", ROOT / "ui" / "common.py",
                                                    ROOT / "streamlit_app.py"]
DYNAMIC = (
    [f"share.{k}_{m}" for k in ("mode", "what") for m in ("alone", "shared", "pooled")]
    + [f"share.reason_{r}" for r in ("mule_watch", "confirmed_fraud")]
    + [f"share.p{i}" for i in range(1, 5)]
    + [f"merch.verdict_{v}" for v in ("ok", "renew", "replace_now")]
    + [f"merch.row_{g}" for g in ("readable", "genuine", "yours", "pays_you", "your_name", "registration", "fresh")]
    + [f"merch.{g}.{s}" for g in ("readable", "genuine", "yours", "pays_you", "your_name", "registration")
       for s in ("pass", "fail")]
    + [f"merch.fresh.{s}" for s in ("pass", "warn", "fail")]
    + [f"merch.todo_{v}_{i}" for v in ("ok", "renew", "replace_now") for i in (1, 2, 3)]
    + [f"merch.habit_{i}" for i in range(1, 5)]
    + [f"asm.ev{i}" for i in range(1, 7)]
    + [f"res.word.{d}" for d in ("APPROVE", "VERIFY", "REVIEW", "BLOCK")]
    + [f"auth.err_{c}" for c in ("bad_credentials", "locked", "bad_username", "weak_password",
                                  "long_password", "taken", "bad_role")]
    + [f"wf.{c}" for c in ("OPEN", "ESCALATED", "CONFIRMED_FRAUD", "LEGITIMATE", "AGENT_APPROVED", "AGENT_BLOCKED")]
    + [f"rq.{k}_{m}" for k in ("mode", "mode_help") for m in ("human", "agent")]
    + [f"rq.engine_{e}" for e in ("rules", "claude", "grok")]
    + [f"hc.scenario_{c}" for c in "AB"]
    + [f"hc.desc_{c}" for c in "AB"]
    + [f"cat.{c}" for c in ("bakery", "cafe", "clothes", "electronics", "fuel", "grocery", "p2p", "pharmacy",
                            "restaurant", "telecom", "transport")]
    + [f"ev.{e}" for e in ("ASSESSED", "DISPOSITION", "ESCALATED", "AGENT_DECISION", "AGENT_RECOMMENDATION")]
    + [f"wf.{c}" for c in ("AWAITING_CUSTOMER", "CUSTOMER_CONFIRMED")]
    + [f"wf.{c}" for c in ("AGENT_HELD", "HOLD_EXPIRED")]
    + [f"rq.away_action_{a}" for a in ("approved", "held", "held_over_limit", "asked_customer", "left_for_analyst")]
    + [f"rq.recheck_done_{r}" for r in ("agreed", "overridden")]
    + [f"ev.{e}" for e in ("CUSTOMER_ASKED", "CUSTOMER_CONFIRMED", "CUSTOMER_DENIED", "CUSTOMER_NO_ANSWER")]
    + [f"ev.{e}" for e in ("AGENT_AWAY_DECISION", "AWAY_RECHECK_AGREED", "HOLD_EXPIRED", "PERSONAL_DATA_REVEALED",
                           "HISTORY_PURGED", "CUSTOMER_ERASED", "COMMUNITY_REPORTS_CONFIRMED",
                           "COMMUNITY_REPORTS_DISMISSED")]
    + [f"rq.{k}_{m}" for k in ("review", "review_help") for m in ("analyst", "customer")]
    + [f"rq.{k}_{a}" for k in ("answer", "answered") for a in ("confirmed", "denied", "no_answer")]
    + [f"chk.{g}" for g in ("genuine", "registered", "intended", "fresh", "risk", "skip")]
    + [f"chk.{g}.{s}" for g in ("genuine", "registered", "intended", "fresh", "risk") for s in ("pass", "fail")]
    + ["chk.risk.warn"] + [f"chk.state_{s}" for s in ("pass", "warn", "fail", "skip")]
    + [f"cost.p_{p}_{m}" for p in ("current", "by_cost") for m in ("analyst", "customer")]
    + [f"cost.read{i}" for i in range(1, 5)]
    + [f"scam.p_{p}" for p in ("shop_here", "online_seller", "fine_or_bill", "asked_by_caller",
                               "prize_or_investment", "family_request", "other")]
    + [f"scam.s_{x}" for x in ("on_call", "posing_official", "asked_code", "install_app")]
    + [f"rep.r_{r}" for r in ("asked_code", "posing_official", "swapped_sticker", "wrong_name", "fake_fine", "other")]
    + [f"rep.status_{x}" for x in ("open", "confirmed", "dismissed")] + ["rep.sent", "rep.already"]
    + [f"rep.mark_{x}" for x in ("confirmed", "dismissed")] + [f"lim.saved_{x}" for x in ("applied", "pending")]
    + [f"sec.{c}" for c in ("audit_chain", "audit_key", "history_salt", "consortium_key", "signing_keys", "data_files",
                            "signin", "api_auth", "qr_speed", "xsrf", "error_details")]
    + [f"sec.{c}.{s}" for c, ss in (("audit_chain", "pf"), ("audit_key", "pw"), ("history_salt", "pw"),
                                      ("consortium_key", "pw"), ("signing_keys", "pf"), ("data_files", "pf"),
                                      ("signin", "pw"), ("api_auth", "w"), ("qr_speed", "p"), ("xsrf", "pf"),
                                      ("error_details", "pw"))
       for s in [{"p": "pass", "w": "warn", "f": "fail"}[x] for x in ss]]
    + [f"sec.state_{s}" for s in ("pass", "warn", "fail")]
    + [f"sec.reason_{r}" for r in ("altered", "broken_link", "unchained", "not_json")]
    + [f"stress.{k}_{n}" for k in ("p", "d") for n in ("control_shopping", "ato_drain", "aged_mule", "fake_fine",
                                                       "registered_mule_shop", "slow_drip", "night_card_testing")]
    + [f"stress.c_device_{v}" for v in ("usual", "new")] + [f"stress.c_type_{v}" for v in ("shop", "p2p")]
    + [f"mule.rule_{r}" for r in ("crowd_model", "crowd_only")]
    + [f"mule.kind_{k}" for k in ("mule", "fake_merchant", "person", "merchant")]
    + [f"asst.lean_{k}" for k in ("fraud", "legit", "unclear", "unknown")]
    + [f"asst.chk_{c}" for c in ("qr_signature", "qr_label", "device", "balance", "new_receiver", "young_account",
                                  "crowd", "burst", "unusual_amount", "night", "none")]
    + [f"asst.sc_{s}" for s in ("qr_replaced", "wrong_beneficiary", "social_engineering", "account_takeover",
                                 "fake_merchant", "none")]
    + ["mdl.two_risk", "mdl.two_qr", "mdl.two_url"]
    + [f"mdl.lim{i}" for i in range(1, 6)]
)


def _bundle(lang):
    return json.loads((ROOT / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))["ui"]


def _literal_keys():
    keys = set()
    for path in PAGE_FILES:
        keys.update(m.group(2) for m in LITERAL.finditer(path.read_text(encoding="utf-8")))
    return keys


def test_literal_keys_are_in_every_language():
    used = _literal_keys()
    assert used, "no interface keys found: the scan is broken"
    for lang in LANGS:
        table = _bundle(lang)
        missing = sorted(k for k in used if k not in table)
        assert not missing, f"{lang} is missing: {missing}"


@pytest.mark.parametrize("key", DYNAMIC)
def test_run_time_keys_are_in_every_language(key):
    for lang in LANGS:
        assert key in _bundle(lang), f"{lang} is missing {key}"


def test_placeholders_match_across_languages():
    english = _bundle("en")
    for lang in ("fr", "ar"):
        table = _bundle(lang)
        for key, template in english.items():
            if key in table:
                assert set(PLACEHOLDER.findall(template)) == set(PLACEHOLDER.findall(table[key])), (lang, key)


def test_unknown_key_falls_back_to_the_key_not_an_error():
    assert ui("this.key.does.not.exist", "fr") == "this.key.does.not.exist"
    assert ui("this.key.does.not.exist", "ar") == "this.key.does.not.exist"


@pytest.mark.parametrize("lang", LANGS)
def test_disclaimer_names_the_current_dataset(lang):
    """The footer disclaimer must describe the model in use (QR-Sim DZ), not the retired PaySim engine."""
    from qtrust.i18n import text
    disclaimer = text("disclaimer", lang)
    assert "QR-Sim DZ" in disclaimer and "PaySim" not in disclaimer
