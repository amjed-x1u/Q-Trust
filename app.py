"""Q-TRUST web server: serves the web page and the risk API from one address.

Run (development, local only):   python app.py
Run (recommended on Windows):    waitress-serve --host=127.0.0.1 --port=5000 app:app

The engine is chosen in qtrust_engine.py (QTRUST_ENGINE=v3 by default: XGBoost v3, APPROVE / VERIFY / REVIEW;
QTRUST_ENGINE=legacy: Student DZ). The Streamlit app uses the same engine.
The models are trained on SYNTHETIC data only. VERIFY and REVIEW mean "confirmation recommended",
never "fraud proven". BLOCK is disabled.
"""
import json
import logging
import os

from flask import Flask, jsonify, request, send_from_directory

from qtrust_engine import build_service, engine_name
from qtrust_service_v3 import DISCLAIMER_V3
from qtrust_service import DISCLAIMER_EN, QTrustService, ValidationError
from qtrust_portable import DEFAULT_MODEL_PATH, DEFAULT_POLICY_PATH

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.environ.get("QTRUST_MODEL", DEFAULT_MODEL_PATH)
POLICY_PATH = os.environ.get("QTRUST_POLICY", DEFAULT_POLICY_PATH)
CARD_PATH = os.path.join(BASE, "model", "model_card.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("qtrust")

app = Flask(__name__, static_folder=os.path.join(BASE, "static"), static_url_path="/static")
app.json.ensure_ascii = False  # UTF-8 JSON, readable text
# Global cap 3 MB: needed for QR image uploads. The JSON endpoints keep their own 16 KB limit (see assess).
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024
JSON_LIMIT_BYTES = 16 * 1024  # a transaction payload is tiny

with open(CARD_PATH, "r", encoding="utf-8") as f:
    CARD = json.load(f)
ENGINE = engine_name()
SERVICE = (QTrustService(MODEL_PATH, policy_path=POLICY_PATH, card=CARD) if ENGINE == "legacy"
           else build_service("v3", card=CARD))

# QR integrity layer (fictional demonstration merchants; test keys generated locally on first use)
from merchant_registry import MerchantRegistry, provision_demo_keys  # noqa: E402
from qr_api import bp as qr_bp, init_qr  # noqa: E402

QR_REGISTRY = MerchantRegistry()
provision_demo_keys(QR_REGISTRY)
init_qr(SERVICE, QR_REGISTRY)
app.register_blueprint(qr_bp)


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/health")
def health():
    return jsonify(status="ok", model=SERVICE.model.name, version=SERVICE.model.version,
                   policy_version=SERVICE.model.policy.meta.get("policy_version"))


def _model_info_v3():
    m = SERVICE.model
    meta = m.meta
    return jsonify(
        engine="v3", model=m.name, version=m.version, currency="DZD", algorithm="XGBoost (gradient boosted trees)",
        xgboost_version=meta.get("xgboost_version"), trees_used=meta["best_iteration"] + 1,
        features=m.feature_names, dropped_features=meta.get("dropped_features"),
        threshold=m.policy.t_review, thresholds=m.policy.describe(), threshold_policy=meta["policy"].get("source"),
        data_status=meta.get("data_status"), splits=meta.get("split"), dzd_scaling_factor=meta.get("dzd_scaling_factor"),
        test_three_level=meta.get("test_three_level"), comparison=meta.get("comparison_v2_v3"),
        shap_global_importance=meta.get("shap_global_importance"),
        disclaimer_en=DISCLAIMER_V3,
    )


@app.get("/api/model-info")
def model_info():
    if ENGINE == "v3":
        return _model_info_v3()
    r = CARD.get("results", {})
    pol = SERVICE.model.policy
    return jsonify(
        model=CARD.get("model_name"), version=CARD.get("version"), currency=CARD.get("currency"),
        threshold=pol.t_review, thresholds={"t_review": pol.t_review, "t_block": pol.t_block,
                                            "block_enabled": pol.block_enabled, **pol.describe()["levels"]},
        threshold_policy=CARD.get("threshold_policy"),
        data_status=CARD.get("data", {}).get("status"), splits=CARD.get("data", {}).get("splits"),
        tree=CARD.get("tree"),
        validation=r.get("student_dz", {}).get("validation"),
        test=r.get("student_dz", {}).get("test"),
        comparison={k: r.get(k, {}).get("test") for k in
                    ("student_dz", "teacher_dz", "student_c_paysim", "student_dc_paysim",
                     "baseline_rule_transfer_cashout_no_overdraft")},
        recall_by_scenario=r.get("student_dz", {}).get("test_recall_by_scenario"),
        limitations=CARD.get("limitations"), disclaimer_en=DISCLAIMER_EN,
    )


@app.post("/api/assess")
def assess():
    if request.content_length and request.content_length > JSON_LIMIT_BYTES:
        return jsonify(error="Request is too large."), 413  # same 16 KB limit as before the QR layer
    data = request.get_json(silent=True)  # malformed JSON -> None -> clean 400 below
    try:
        tx = SERVICE.validate(data)
    except ValidationError as e:
        return jsonify(error=str(e)), 400
    if ENGINE == "v3":
        result = SERVICE.assess(tx, lang=request.args.get("lang", "en"))
    else:
        result = SERVICE.assess(tx)
    # Log only the decision and score: no amounts or balances in logs.
    log.info("assess type=%s decision=%s score=%.5f", tx["type"], result["decision"], result["risk_score"])
    return jsonify(result)


# Backward-compatible route used by the earlier guide
app.add_url_rule("/assess", view_func=assess, methods=["POST"])


@app.errorhandler(400)
def bad_request(_):
    return jsonify(error="Invalid request."), 400


@app.errorhandler(404)
def not_found(_):
    return jsonify(error="not found"), 404


@app.errorhandler(405)
def method_not_allowed(_):
    return jsonify(error="method not allowed"), 405


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Request is too large."), 413


@app.errorhandler(500)
def server_error(_):
    return jsonify(error="Internal server error."), 500


if __name__ == "__main__":
    # debug stays off: the Werkzeug debugger must never be exposed.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
