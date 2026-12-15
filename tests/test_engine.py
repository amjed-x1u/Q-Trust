"""Model loading, prediction correctness, three-level decisions and explanations."""
import json
import math
import os

import pytest

from qtrust_portable import DecisionPolicy, QTrustPortableModel, DEFAULT_MODEL_PATH
from conftest import ROOT

REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference_cases.json")


def test_model_loads_with_expected_shape(model):
    assert model.name == "Student DZ" and model.version == "1.0.0"
    assert len(model.tree["feature"]) == 2139           # nodes
    assert sum(1 for c in model.tree["children_left"] if c == -1) == 1070  # leaves
    assert model.categories == ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]
    assert len(model.feature_names) == 12


def test_reference_cases_unchanged(model):
    """Scores recorded at export time must not change: guards the model file and feature order."""
    with open(REF, encoding="utf-8") as f:
        cases = json.load(f)
    assert len(cases) >= 8
    for c in cases:
        assert abs(model.predict_score(c["tx"]) - c["score"]) < 1e-12
        assert model.predict_transaction(c["tx"])["decision"] == c["decision"]


def test_documented_examples(model):
    qr = model.predict_transaction({"type": "PAYMENT", "amount": 850, "oldbalanceOrg": 45000, "oldbalanceDest": 0})
    drain = model.predict_transaction({"type": "TRANSFER", "amount": 95000, "oldbalanceOrg": 100000, "oldbalanceDest": 0})
    assert qr["decision"] == "APPROVE" and qr["risk_score"] < 0.001
    assert drain["decision"] == "REVIEW" and drain["risk_score"] > 0.9


def test_threshold_is_the_validated_value(model):
    card = json.load(open(os.path.join(ROOT, "model", "model_card.json"), encoding="utf-8"))
    assert model.policy.t_review == card["threshold"]
    assert model.threshold == card["threshold"]


# ---------------------------------------------------------------- three-level policy
def test_policy_boundaries_with_block_disabled():
    p = DecisionPolicy(t_review=0.01, t_block=0.5, block_enabled=False)
    assert p.decide(0.0099999) == "APPROVE"
    assert p.decide(0.01) == "REVIEW"          # equal to T_review is REVIEW
    assert p.decide(0.49) == "REVIEW"
    assert p.decide(0.5) == "REVIEW"           # BLOCK never returned while disabled
    assert p.decide(1.0) == "REVIEW"


def test_policy_boundaries_with_block_enabled():
    p = DecisionPolicy(t_review=0.01, t_block=0.5, block_enabled=True)
    assert p.decide(0.009) == "APPROVE"
    assert p.decide(0.01) == "REVIEW"
    assert p.decide(0.4999) == "REVIEW"
    assert p.decide(0.5) == "BLOCK"            # equal to T_block is BLOCK
    assert p.decide(0.99) == "BLOCK"


def test_block_threshold_must_exceed_review():
    with pytest.raises(ValueError):
        DecisionPolicy(t_review=0.5, t_block=0.1, block_enabled=True)


def test_shipped_policy_disables_block():
    p = DecisionPolicy.load(os.path.join(ROOT, "model", "decision_policy.json"))
    assert p.block_enabled is False and p.t_block is None
    assert p.describe()["levels"]["BLOCK"].startswith("DISABLED")


def test_policy_must_match_model_threshold(model):
    bad = DecisionPolicy(t_review=model.threshold * 2)
    with pytest.raises(ValueError):
        QTrustPortableModel(DEFAULT_MODEL_PATH, policy=bad)


def test_block_never_returned_for_shipped_model(model):
    import random
    rng = random.Random(7)
    for _ in range(2000):
        tx = {"type": rng.choice(model.categories), "amount": rng.uniform(1, 1e6),
              "oldbalanceOrg": rng.uniform(0, 1e6), "oldbalanceDest": rng.uniform(0, 1e6)}
        assert model.predict_transaction(tx)["decision"] in ("APPROVE", "REVIEW")


# ---------------------------------------------------------------- explanations
def test_decision_path_sums_to_score(model):
    """Per-split contributions decompose the score exactly: root + sum(contributions) = score."""
    import random
    rng = random.Random(11)
    for _ in range(300):
        tx = {"type": rng.choice(model.categories), "amount": rng.uniform(1, 2e5),
              "oldbalanceOrg": rng.uniform(0, 3e5), "oldbalanceDest": rng.choice([0.0, rng.uniform(0, 3e5)])}
        p = model.decision_path(tx)
        total = p["root_value"] + sum(s["contribution"] for s in p["steps"])
        assert math.isclose(total, model.predict_score(tx), abs_tol=1e-9)
        assert len(p["steps"]) >= 1
        for s in p["steps"]:
            assert s["feature"] in model.feature_names
            assert s["operator"] in ("<=", ">")


def test_path_values_match_rules(model):
    tx = {"type": "TRANSFER", "amount": 95000, "oldbalanceOrg": 100000, "oldbalanceDest": 0}
    for s in model.decision_path(tx)["steps"]:
        x = s["feature_value"]
        if s["operator"] == "<=":
            assert x <= s["threshold"] + 1e-12
        else:
            assert x > s["threshold"] - 1e-12


def test_top_contributors_are_ranked(model):
    tx = {"type": "TRANSFER", "amount": 95000, "oldbalanceOrg": 100000, "oldbalanceDest": 0}
    top = model.top_contributors(tx, k=5)
    mags = [abs(c["contribution"]) for c in top]
    assert mags == sorted(mags, reverse=True)
    assert all(c["feature"] in model.feature_names for c in top)


def test_service_explanation_contains_required_fields(service):
    tx = service.validate({"amount": 95000, "type": "TRANSFER", "oldbalanceOrg": 100000, "oldbalanceDest": 0})
    r = service.assess(tx)
    assert r["decision"] == "REVIEW"
    assert r["threshold"] == pytest.approx(r["thresholds"]["t_review"])
    assert r["thresholds"]["block_enabled"] is False
    assert r["explanation"]["decision_path"] and r["explanation"]["top_contributors"]
    assert "REVIEW" in r["explanation"]["text"] and "not proof of fraud" in r["explanation"]["text"]
    assert r["model"]["version"] == "1.0.0"
    assert r["latency_ms"] >= 0
