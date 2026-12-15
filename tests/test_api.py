"""Flask API: endpoints, validation, error handling, UTF-8 responses, safe configuration."""
import json
import os

import pytest

import app as app_module
from conftest import ENGINE, ROOT, legacy_app_only


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def post_json(client, body, path="/api/assess"):
    return client.post(path, data=json.dumps(body), content_type="application/json")


@legacy_app_only
def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    j = r.get_json()
    assert j["status"] == "ok" and j["version"] == "1.0.0" and j["policy_version"]


@legacy_app_only
def test_model_info(client):
    j = client.get("/api/model-info").get_json()
    assert j["threshold"] == pytest.approx(0.0037349828745963385)
    assert j["thresholds"]["block_enabled"] is False
    assert j["validation"]["TP"] == 142 and j["validation"]["FP"] == 2362
    assert j["test"]["TP"] == 612 and j["test"]["FP"] == 9236 and j["test"]["FN"] == 53
    assert "SYNTHETIC" in j["data_status"]


@legacy_app_only
def test_assess_valid_payment(client):
    r = post_json(client, {"amount": 850, "type": "PAYMENT", "oldbalanceOrg": 45000, "oldbalanceDest": 0})
    j = r.get_json()
    assert r.status_code == 200
    assert j["decision"] == "APPROVE"
    assert j["threshold"] == app_module.SERVICE.model.policy.t_review
    assert j["currency"] == "DZD" and j["model"]["version"] == "1.0.0"
    assert j["explanation"]["decision_path"]
    assert "disclaimer_en" in j and "disclaimer_ar" not in j


def test_assess_review_case(client):
    # The same transfer is REVIEW under the legacy engine and VERIFY under the default v3 engine (measured run).
    j = post_json(client, {"amount": 95000, "type": "TRANSFER", "oldbalanceOrg": 100000, "oldbalanceDest": 0}).get_json()
    assert j["decision"] == ("REVIEW" if ENGINE == "legacy" else "VERIFY")


def test_legacy_route_works(client):
    r = post_json(client, {"amount": 850, "type": "PAYMENT", "oldbalanceOrg": 45000, "oldbalanceDest": 0}, path="/assess")
    assert r.status_code == 200


@pytest.mark.parametrize("body", [
    {"amount": 500, "type": "XYZ", "oldbalanceOrg": 1200, "oldbalanceDest": 0},        # unknown type
    {"amount": -5, "type": "TRANSFER", "oldbalanceOrg": 1200, "oldbalanceDest": 0},    # negative
    {"amount": 0, "type": "TRANSFER", "oldbalanceOrg": 1200, "oldbalanceDest": 0},     # zero amount
    {"amount": 50, "type": "PAYMENT", "oldbalanceOrg": 1200, "oldbalanceDest": 0},     # below QR minimum
    {"amount": 600000, "type": "PAYMENT", "oldbalanceOrg": 9e5, "oldbalanceDest": 0},  # above QR ceiling
    {"amount": "abc", "type": "TRANSFER", "oldbalanceOrg": 1, "oldbalanceDest": 0},   # not a number
    {"amount": True, "type": "TRANSFER", "oldbalanceOrg": 1, "oldbalanceDest": 0},     # boolean is not a number
    {"amount": 1e12, "type": "TRANSFER", "oldbalanceOrg": 1, "oldbalanceDest": 0},     # above sanity cap
    {"type": "TRANSFER", "oldbalanceOrg": 1, "oldbalanceDest": 0},                     # missing field
    ["not", "an", "object"],                                                           # wrong JSON shape
])
def test_rejects_invalid_inputs(client, body):
    r = post_json(client, body)
    assert r.status_code == 400
    assert "error" in r.get_json()


def test_malformed_json_is_a_clean_400(client):
    r = client.post("/api/assess", data="{not json", content_type="application/json")
    assert r.status_code == 400 and "error" in r.get_json()


def test_empty_body_is_a_clean_400(client):
    r = client.post("/api/assess", data="", content_type="application/json")
    assert r.status_code == 400


def test_english_error_is_utf8_json(client):
    r = post_json(client, {"amount": 50, "type": "PAYMENT", "oldbalanceOrg": 1200, "oldbalanceDest": 0})
    assert r.status_code == 400
    assert r.headers["Content-Type"].startswith("application/json")
    text = r.get_data(as_text=True)
    assert "QR payment" in text and "\\u" not in text  # readable UTF-8, not \u escapes
    assert "100" in text and "500,000" in text


def test_unknown_route_is_json_404(client):
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404 and r.get_json()["error"] == "not found"


def test_get_on_assess_is_405_json(client):
    r = client.get("/api/assess")
    assert r.status_code == 405 and "error" in r.get_json()


def test_oversized_body_rejected(client):
    r = client.post("/api/assess", data="x" * 20000, content_type="application/json")
    assert r.status_code == 413


@legacy_app_only
def test_index_and_static_pages(client):
    r = client.get("/")
    assert r.status_code == 200 and "Q-TRUST".encode() in r.data
    r = client.get("/static/site/index.html")
    assert r.status_code == 200 and b"Try the model" in r.data
    m = client.get("/static/site/model.json")
    assert m.status_code == 200 and m.get_json()["threshold"] == app_module.SERVICE.model.policy.t_review


def test_debug_mode_is_off():
    assert app_module.app.debug is False
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert "debug=True" not in src
