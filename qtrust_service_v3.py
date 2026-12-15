"""Q-TRUST assessment service, engine v3 (XGBoost trained on Kaggle, PaySim localized to DZD).

Same interface as qtrust_service.QTrustService (validate, assess, assess_raw, .model.policy), so the
Flask API, the QR pipeline and the Streamlit pages can use either engine (see qtrust_engine.py).

What changes compared with the legacy Student DZ engine
    * 22 pre-transaction features, including the receiver's past activity (receiver_history.py).
    * The sender balance is NOT used: in PaySim it carries a simulator artifact (full-balance drain,
      97.8 % of frauds vs 0.00 % of legitimate transfers) that inflates results without real meaning.
    * Three decision levels, both thresholds chosen on the validation window:
          score >= T_review          -> REVIEW  (analyst review)
          T_verify <= score < T_review -> VERIFY (light confirmation from the customer)
          score <  T_verify          -> APPROVE
    * Per-transaction explanation: contributions of each feature to the model margin
      (path attribution, contributions + bias = margin exactly).

The training data is synthetic. No decision here is a fraud finding.
"""
import math
import os
import re
import time
from datetime import datetime, timedelta, timezone

import qtrust_i18n
from qtrust_features import TYPES, build_features, to_vector
from qtrust_service import MAX_AMOUNT_DZD, QR_MAX_DZD, QR_MIN_DZD, ValidationError
from qtrust_xgb import XGBTreeModel
from receiver_history import ReceiverHistory

BASE = os.path.dirname(os.path.abspath(__file__))
V3_MODEL_PATH = os.path.join(BASE, "model", "qtrust_xgb_v3.json")
V3_META_PATH = os.path.join(BASE, "model", "qtrust_xgb_v3_meta.json")
ALGIERS = timezone(timedelta(hours=1))  # Algeria: UTC+1, no daylight saving time
_RECEIVER_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

DISCLAIMER_V3 = qtrust_i18n.text("disclaimer", "en")



class PolicyV3:
    """Three-level policy. Thresholds come from the model metadata (chosen on validation)."""

    def __init__(self, t_verify, t_review, **meta):
        self.t_verify = float(t_verify)
        self.t_review = float(t_review)
        if not 0 < self.t_verify < self.t_review < 1:
            raise ValueError("thresholds must satisfy 0 < T_verify < T_review < 1")
        self.t_block = None
        self.block_enabled = False
        self.meta = {"policy_version": "3.0.0", **meta}

    def decide(self, score):
        if score >= self.t_review:
            return "REVIEW"
        if score >= self.t_verify:
            return "VERIFY"
        return "APPROVE"

    def describe(self):
        return {
            "t_verify": self.t_verify, "t_review": self.t_review, "t_block": None, "block_enabled": False,
            "levels": {
                "APPROVE": f"risk_score < {self.t_verify:.10g}",
                "VERIFY": f"{self.t_verify:.10g} <= risk_score < {self.t_review:.10g}",
                "REVIEW": f"risk_score >= {self.t_review:.10g}",
                "BLOCK": "DISABLED (no validated blocking threshold)",
            },
        }


class ModelV3:
    """Adapter exposing the attributes the platform reads from `service.model`."""

    def __init__(self, model_path=V3_MODEL_PATH, meta_path=V3_META_PATH):
        self.xgb = XGBTreeModel(model_path, meta_path)
        self.meta = self.xgb.meta
        self.name = "Q-TRUST XGBoost v3"
        self.version = "3.0.0"
        self.engine = "v3"
        self.feature_names = list(self.xgb.feature_names)
        self.categories = list(TYPES)
        self.type_median = self.meta["type_median_amount_train"]
        pol = self.meta["policy"]
        self.policy = PolicyV3(pol["T_verify"], pol["T_review"], rule=pol.get("rule"), source=pol.get("source"))

    def features(self, tx):
        return build_features(tx, self.type_median)

    def explain(self, tx):
        """Readable engineered values for display (raw DZD where possible)."""
        h = tx.get("dest_history") or {}
        med = self.type_median[tx["type"]]
        return {
            "receiver_is_merchant": bool(tx.get("dest_is_merchant")),
            "receiver_balance_zero": float(tx["oldbalanceDest"]) == 0,
            "receiver_previous_payments": h.get("prev_count", 0),
            "receiver_payments_last_24h": h.get("count_last_24h", 0),
            "hours_since_receiver_last_payment": h.get("steps_since_last", -1),
            "amount_vs_usual_for_type": round(float(tx["amount"]) / med, 2),
            "local_hour_algeria": tx["hour"],
        }


class QTrustServiceV3:
    engine = "v3"

    def __init__(self, model_path=V3_MODEL_PATH, meta_path=V3_META_PATH, history=None, card=None):
        self.model = ModelV3(model_path, meta_path)
        self.allowed_types = list(TYPES)
        self.history = history if history is not None else ReceiverHistory()
        self.card = card or {}

    # ------------------------------------------------------------------ input validation
    def validate(self, data, now=None):
        """Return a clean transaction dict or raise ValidationError.

        Required: amount, type, oldbalanceDest.
        Optional: receiver_id (for the receiver history), dest_is_merchant (bool), hour (0-23, local Algeria;
        default: current hour), oldbalanceOrg (accepted for compatibility; NOT used by the v3 model).
        """
        if not isinstance(data, dict):
            raise ValidationError("The request body must be a JSON object.")
        missing = [k for k in ("amount", "type", "oldbalanceDest") if k not in data]
        if missing:
            raise ValidationError(f"Missing required fields: {', '.join(missing)}.")
        tx_type = str(data["type"]).strip().upper()
        if tx_type not in self.allowed_types:
            raise ValidationError(f"type must be one of: {', '.join(self.allowed_types)}.")
        numbers = {}
        for name in ("amount", "oldbalanceDest", "oldbalanceOrg"):
            if name not in data or data[name] is None:
                continue
            v = data[name]
            if isinstance(v, bool):
                raise ValidationError(f"{name} must be a number.")
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise ValidationError(f"{name} must be a number.")
            if not math.isfinite(v) or v < 0 or v > MAX_AMOUNT_DZD:
                raise ValidationError(f"Invalid value for {name}.")
            numbers[name] = v
        amount = numbers["amount"]
        if amount <= 0:
            raise ValidationError("amount must be greater than zero.")
        if tx_type == "PAYMENT" and not (QR_MIN_DZD <= amount <= QR_MAX_DZD):
            raise ValidationError(f"QR payment: amount must be between {QR_MIN_DZD:,.0f} and {QR_MAX_DZD:,.0f} DZD.")

        receiver_id = data.get("receiver_id")
        if receiver_id is not None and receiver_id != "":
            receiver_id = str(receiver_id).strip()
            if not _RECEIVER_ID.match(receiver_id):
                raise ValidationError("receiver_id must be 1-64 characters of A-Z, a-z, 0-9, '-' or '_'.")
        else:
            receiver_id = None

        merchant = data.get("dest_is_merchant", False)
        if not isinstance(merchant, bool):
            raise ValidationError("dest_is_merchant must be true or false.")

        hour = data.get("hour")
        if hour is None:
            now_dt = datetime.now(ALGIERS) if now is None else datetime.fromtimestamp(float(now), ALGIERS)
            hour = now_dt.hour
        elif isinstance(hour, bool) or not isinstance(hour, (int, float)) or int(hour) != hour or not 0 <= hour <= 23:
            raise ValidationError("hour must be an integer between 0 and 23.")
        return {"amount": amount, "type": tx_type, "oldbalanceDest": numbers["oldbalanceDest"],
                "oldbalanceOrg": numbers.get("oldbalanceOrg", 0.0), "receiver_id": receiver_id,
                "dest_is_merchant": merchant, "hour": int(hour)}

    # ------------------------------------------------------------------ assessment
    def assess(self, tx, now=None, record=True, lang="en"):
        """Assess a VALIDATED transaction. Reads the receiver's past history, then records this payment.

        `lang` (en / fr / ar) only changes the wording of `text_local` and `description`; never the decision.
        """
        t0 = time.perf_counter()
        lang = qtrust_i18n.normalize(lang)
        m = self.model
        history = self.history.stats(tx.get("receiver_id"), now=now)
        full = dict(tx, dest_history=history)
        feats = m.features(full)
        x = to_vector(feats, m.feature_names)
        margin = m.xgb.margin(x)
        score = 1.0 / (1.0 + math.exp(-margin))
        decision = m.policy.decide(score)
        contrib, bias = m.xgb.contributions(x)
        ranked = sorted(contrib.items(), key=lambda kv: abs(kv[1]), reverse=True)[:6]
        top = [{"feature": f, "contribution": c, "feature_value": feats[f],
                "description": qtrust_i18n.feature_label(f, lang, feats[f])} for f, c in ranked]
        if record and tx.get("receiver_id"):
            self.history.record(tx["receiver_id"], tx["amount"], now=now)
        latency_ms = (time.perf_counter() - t0) * 1000
        public_tx = {k: v for k, v in tx.items() if k != "receiver_id"}
        public_tx["receiver_id_provided"] = bool(tx.get("receiver_id"))
        return {
            "risk_score": score,
            "decision": decision,
            "threshold": m.policy.t_review,
            "thresholds": {"t_verify": m.policy.t_verify, "t_review": m.policy.t_review, "t_block": None,
                           "block_enabled": False, "levels": m.policy.describe()["levels"]},
            "explanation": {
                "engine": "v3",
                "bias": bias,
                "margin": margin,
                "root_value": None,
                "decision_path": [],
                "top_contributors": top,
                "text": qtrust_i18n.explanation(score, decision, m.policy, top, "en"),
                "text_local": qtrust_i18n.explanation(score, decision, m.policy, top, lang) if lang != "en" else None,
                "language": lang,
                "method": "XGBoost path attribution on the log-odds margin: each split credits the change in the "
                          "node's expected value to its feature. Contributions + bias = margin; "
                          "risk_score = sigmoid(margin). Exact SHAP values were computed offline on Kaggle.",
            },
            "features": feats,
            "receiver_history": history,
            "factors": m.explain(full),
            "transaction": public_tx,
            "currency": "DZD",
            "model": {"name": m.name, "version": m.version, "policy_version": m.policy.meta["policy_version"],
                      "engine": "v3"},
            "latency_ms": round(latency_ms, 3),
            "disclaimer_en": DISCLAIMER_V3,
            "disclaimer_local": qtrust_i18n.text("disclaimer", lang) if lang != "en" else None,
        }

    def assess_raw(self, data, now=None, lang="en"):
        return self.assess(self.validate(data, now=now), now=now, lang=lang)

