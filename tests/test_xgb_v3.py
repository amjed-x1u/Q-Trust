"""Engine v3 (XGBoost trained on Kaggle): parity with Kaggle, policy, receiver history, translations, API, QR.

Golden cases (model/golden_cases_v3.json) were produced on Kaggle by XGBoost 3.4.1 itself:
500 test-window transactions with the exact feature values and scores. The portable engine must
reproduce them: same features (float32), same score (< 1e-6), same decision.
"""
import json
import math
import os
import struct

import pytest

from conftest import ROOT, v3_app_only
from qtrust_features import build_features, to_vector
from qtrust_service import ValidationError
from qtrust_service_v3 import QTrustServiceV3, PolicyV3
from qtrust_xgb import XGBTreeModel
import qtrust_i18n
from receiver_history import ReceiverHistory

MODEL = os.path.join(ROOT, "model", "qtrust_xgb_v3.json")
META = os.path.join(ROOT, "model", "qtrust_xgb_v3_meta.json")
GOLDEN = os.path.join(ROOT, "model", "golden_cases_v3.json")


def f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]


@pytest.fixture(scope="module")
def xgbm():
    return XGBTreeModel(MODEL, META)


@pytest.fixture(scope="module")
def golden():
    with open(GOLDEN, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def svc():
    return QTrustServiceV3(history=ReceiverHistory(":memory:"))


# ------------------------------------------------------------------ parity with Kaggle
def test_model_file_and_metadata_agree(xgbm):
    assert xgbm.feature_names == json.load(open(META, encoding="utf-8"))["features"]
    assert len(xgbm.feature_names) == 22
    assert len(xgbm.trees) == xgbm.best_iteration + 1 == 263
    banned = {"log_oldbalanceOrg", "amount_to_orig_balance", "amount_exceeds_balance", "orig_balance_zero",
              "is_full_drain", "day_index", "day_of_week", "is_dz_weekend", "newbalanceOrig", "newbalanceDest"}
    assert not banned & set(xgbm.feature_names)


def test_golden_features_match_kaggle_exactly(xgbm, golden):
    median = xgbm.meta["type_median_amount_train"]
    bad = 0
    for case in golden:
        got = build_features(case["input"], median)
        for name in xgbm.feature_names:
            if f32(got[name]) != f32(case["expected_features"][name]):
                bad += 1
    assert bad == 0


def test_golden_scores_and_decisions_match_kaggle(xgbm, golden):
    worst, wrong = 0.0, 0
    for case in golden:
        s = xgbm.score(to_vector(case["expected_features"], xgbm.feature_names))
        worst = max(worst, abs(s - case["expected_score"]))
        wrong += xgbm.decide(s) != xgbm.decide(case["expected_score"])
    assert worst < 1e-6 and wrong == 0


def test_end_to_end_service_matches_golden(golden):
    svc = QTrustServiceV3(history=ReceiverHistory(":memory:"))
    for case in golden[:100]:
        tx = dict(case["input"])
        score = svc.model.xgb.score(to_vector(svc.model.features(tx), svc.model.feature_names))
        assert abs(score - case["expected_score"]) < 1e-6


def test_contributions_add_up_to_the_margin(xgbm, golden):
    for case in golden[:200]:
        x = to_vector(case["expected_features"], xgbm.feature_names)
        c, bias = xgbm.contributions(x)
        assert abs(bias + sum(c.values()) - xgbm.margin(x)) < 1e-6


def test_golden_set_covers_every_decision(xgbm, golden):
    decisions = {xgbm.decide(c["expected_score"]) for c in golden}
    assert decisions == {"APPROVE", "VERIFY", "REVIEW"}


# ------------------------------------------------------------------ policy
def test_policy_levels_and_bounds():
    p = PolicyV3(0.04, 0.2)
    assert [p.decide(s) for s in (0.0, 0.0399, 0.04, 0.1999, 0.2, 1.0)] == \
        ["APPROVE", "APPROVE", "VERIFY", "VERIFY", "REVIEW", "REVIEW"]
    assert p.block_enabled is False and "DISABLED" in p.describe()["levels"]["BLOCK"]
    with pytest.raises(ValueError):
        PolicyV3(0.3, 0.2)


def test_thresholds_come_from_validation_metadata(svc):
    meta = json.load(open(META, encoding="utf-8"))
    assert svc.model.policy.t_verify == meta["policy"]["T_verify"]
    assert svc.model.policy.t_review == meta["policy"]["T_review"]
    assert "validation" in meta["policy"]["source"]


# ------------------------------------------------------------------ validation
@pytest.mark.parametrize("body", [
    None, [], {"amount": 500, "type": "PAYMENT"},
    {"amount": 500, "type": "XYZ", "oldbalanceDest": 0},
    {"amount": 50, "type": "PAYMENT", "oldbalanceDest": 0},
    {"amount": -5, "type": "TRANSFER", "oldbalanceDest": 0},
    {"amount": True, "type": "TRANSFER", "oldbalanceDest": 0},
    {"amount": "nan", "type": "TRANSFER", "oldbalanceDest": 0},
    {"amount": 500, "type": "TRANSFER", "oldbalanceDest": 0, "hour": 24},
    {"amount": 500, "type": "TRANSFER", "oldbalanceDest": 0, "hour": 2.5},
    {"amount": 500, "type": "TRANSFER", "oldbalanceDest": 0, "dest_is_merchant": "yes"},
    {"amount": 500, "type": "TRANSFER", "oldbalanceDest": 0, "receiver_id": "a b; DROP TABLE"},
])
def test_invalid_inputs_are_rejected(svc, body):
    with pytest.raises(ValidationError):
        svc.validate(body)


def test_sender_balance_is_accepted_but_never_used(svc):
    base = {"amount": 120000, "type": "TRANSFER", "oldbalanceDest": 0, "hour": 3}
    a = svc.assess(svc.validate(dict(base, oldbalanceOrg=0)), record=False)
    b = svc.assess(svc.validate(dict(base, oldbalanceOrg=120000)), record=False)
    assert a["risk_score"] == b["risk_score"]


def test_result_structure(svc):
    r = svc.assess_raw({"amount": 180000, "type": "TRANSFER", "oldbalanceDest": 0, "hour": 2})
    assert r["decision"] == "REVIEW" and 0 <= r["risk_score"] <= 1
    assert r["threshold"] == svc.model.policy.t_review and r["currency"] == "DZD"
    assert r["model"]["engine"] == "v3" and r["model"]["version"] == "3.0.0"
    assert r["explanation"]["top_contributors"] and r["explanation"]["text"].startswith("Risk Score")
    assert r["disclaimer_en"].startswith("Prototype trained on synthetic data")
    assert "fraud" in r["explanation"]["text"]  # "not proof of fraud"


def test_merchant_qr_payment_is_approved(svc):
    r = svc.assess_raw({"amount": 850, "type": "PAYMENT", "oldbalanceDest": 5000, "receiver_id": "MER-DZ-0001",
                        "dest_is_merchant": True, "hour": 14})
    assert r["decision"] == "APPROVE"


# ------------------------------------------------------------------ receiver history
def test_history_counts_only_earlier_payments():
    h = ReceiverHistory(":memory:")
    t0 = 1_700_000_000
    assert h.stats("R1", t0) == {"prev_count": 0, "prev_amount_sum": 0.0, "steps_since_last": -1, "count_last_24h": 0}
    h.record("R1", 1000, t0)
    h.record("R1", 3000, t0 + 2 * 3600)
    h.record("R1", 9999, t0 + 30 * 3600)  # in the future relative to the query below
    s = h.stats("R1", t0 + 25 * 3600 + 60)
    assert s["prev_count"] == 2 and s["prev_amount_sum"] == 4000.0
    assert s["steps_since_last"] == 23 and s["count_last_24h"] == 1
    assert h.stats("R2", t0 + 10**6)["prev_count"] == 0


def test_history_stores_only_hashed_receiver_ids():
    h = ReceiverHistory(":memory:", salt="unit-test")
    h.record("DZ-C123", 500, 1_700_000_000)
    stored = h.stored_identifiers()
    assert len(stored) == 1 and "DZ-C123" not in stored[0] and len(stored[0]) == 64


def test_assessment_reads_history_then_records(svc):
    tx = {"amount": 20000, "type": "TRANSFER", "oldbalanceDest": 0, "receiver_id": "DZ-MULE-1", "hour": 22}
    first = svc.assess_raw(tx, now=1_700_000_000)
    second = svc.assess_raw(tx, now=1_700_000_600)
    assert first["receiver_history"]["prev_count"] == 0
    assert second["receiver_history"]["prev_count"] == 1 and second["receiver_history"]["count_last_24h"] == 1
    assert "receiver_id" not in second["transaction"] and second["transaction"]["receiver_id_provided"] is True


def test_history_file_is_not_shipped():
    assert not os.path.exists(os.path.join(ROOT, "data", "receiver_history.sqlite")) or \
        "receiver_history.sqlite" in open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()


# ------------------------------------------------------------------ translations
@pytest.mark.parametrize("lang", ["en", "fr", "ar"])
def test_every_feature_has_a_translation(lang, xgbm):
    b = qtrust_i18n.bundle(lang)
    assert set(b["features"]) == set(xgbm.feature_names)
    assert set(b["features_off"]) == set(qtrust_i18n.bundle("en")["features_off"])
    for key in ("APPROVE", "VERIFY", "REVIEW", "raised", "lowered", "disclaimer"):
        assert b["text"][key]


def test_language_changes_wording_never_the_decision(svc):
    tx = {"amount": 180000, "type": "TRANSFER", "oldbalanceDest": 0, "hour": 2}
    results = [svc.assess_raw(tx, lang=lang) for lang in ("en", "fr", "ar", "xx")]
    assert len({r["decision"] for r in results}) == 1 and len({r["risk_score"] for r in results}) == 1
    assert results[0]["explanation"]["text_local"] is None
    assert "REVUE" in results[1]["explanation"]["text_local"]
    assert results[3]["explanation"]["language"] == "en"


def test_zero_valued_flags_use_negated_wording():
    assert qtrust_i18n.feature_label("is_transfer_or_cashout", "en", 0.0) == "not a transfer or cash-out"
    assert qtrust_i18n.feature_label("is_transfer_or_cashout", "en", 1.0).startswith("transfer or cash-out")


# ------------------------------------------------------------------ combined QR decision
def test_ai_verify_becomes_combined_verify():
    from qr_decision import combine
    ai = {"decision": "VERIFY", "risk_score": 0.1, "threshold": 0.22}
    out = combine("VERIFIED", [], ai)
    assert out["action"] == "VERIFY" and "AI model" in out["rule"] and out["fraud_finding"] is False
    assert combine("CRITICAL", ["SIGNATURE"], ai)["action"] == "HOLD"


def test_unverified_qr_never_gets_the_merchant_signal():
    from merchant_registry import MerchantRegistry, provision_demo_keys
    from qr_pipeline import _engine_fields
    svc = QTrustServiceV3(history=ReceiverHistory(":memory:"))
    tx = {"amount": 850.0, "type": "PAYMENT", "oldbalanceOrg": 1.0, "oldbalanceDest": 0.0}
    payload = {"mid": "MER-DZ-0001"}
    assert _engine_fields(svc, tx, payload, {"level": "VERIFIED"}, 1_700_000_000)["dest_is_merchant"] is True
    for level in ("UNVERIFIED", "EXPIRED", "CRITICAL"):
        assert _engine_fields(svc, tx, payload, {"level": level}, 1_700_000_000)["dest_is_merchant"] is False


# ------------------------------------------------------------------ Flask API with engine v3
@pytest.fixture
def client():
    import app as app_module
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@v3_app_only
def test_api_health_and_model_info_v3(client):
    h = client.get("/api/health").get_json()
    assert h["status"] == "ok" and h["version"] == "3.0.0" and h["policy_version"] == "3.0.0"
    info = client.get("/api/model-info").get_json()
    assert info["engine"] == "v3" and info["trees_used"] == 263 and len(info["features"]) == 22
    assert info["thresholds"]["t_verify"] < info["thresholds"]["t_review"]
    assert "not real Algerian" in info["data_status"]
    assert {row["decision"] for row in info["test_three_level"]} == {"APPROVE", "VERIFY", "REVIEW"}


@v3_app_only
def test_api_assess_v3_levels(client):
    ok = client.post("/api/assess", json={"amount": 850, "type": "PAYMENT", "oldbalanceDest": 5000,
                                          "dest_is_merchant": True, "hour": 14}).get_json()
    assert ok["decision"] == "APPROVE"
    rv = client.post("/api/assess?lang=fr", json={"amount": 180000, "type": "TRANSFER", "oldbalanceDest": 0,
                                                  "hour": 2}).get_json()
    assert rv["decision"] == "REVIEW" and rv["explanation"]["language"] == "fr"
    legacy_shape = client.post("/api/assess", json={"amount": 850, "type": "PAYMENT", "oldbalanceOrg": 45000,
                                                    "oldbalanceDest": 0})
    assert legacy_shape.status_code == 200  # old clients that still send oldbalanceOrg keep working
