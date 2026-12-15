"""Q-TRUST assessment service: validation + scoring + decision policy + explanation.

Both the Flask API (app.py) and the Streamlit platform (streamlit_app.py) call this module,
so they share one prediction engine (qtrust_portable.QTrustPortableModel) and one decision policy.
Nothing in this module is hard-coded demo output: every risk score comes from the model file.
"""
import math
import time

from qtrust_portable import QTrustPortableModel, DEFAULT_MODEL_PATH, DEFAULT_POLICY_PATH

# Public limits (sources in MODEL_CARD.md): BaridPay QR minimum 100 DA, QR daily ceiling 500,000 DA.
QR_MIN_DZD = 100.0
QR_MAX_DZD = 500_000.0
MAX_AMOUNT_DZD = 100_000_000.0  # sanity cap on any monetary field
REQUIRED_FIELDS = ("amount", "type", "oldbalanceOrg", "oldbalanceDest")

# The single authoritative disclaimer, shown in the API, the web page and the Streamlit platform.
DISCLAIMER_EN = ("Prototype trained on synthetic data (PaySim structure, DZD amounts calibrated on public Algerian "
                 "aggregates). Not validated on real transactions. REVIEW means verification recommended, not fraud. "
                 "BLOCK is never a confirmed-fraud finding.")

FEATURE_TEXT = {
    "log_amount": "transaction amount",
    "log_oldbalanceOrg": "sender balance before the transaction",
    "log_oldbalanceDest": "receiver balance before the transaction",
    "log_amount_to_orig_balance_safe": "amount relative to the sender balance",
    "signed_log_balance_difference": "gap between sender and receiver balances",
    "amount_exceeds_orig_balance": "amount larger than the sender balance",
    "orig_balance_zero": "sender balance is zero",
}


class ValidationError(ValueError):
    """Raised with a user-safe message (no internal paths or stack traces)."""


class QTrustService:
    def __init__(self, model_path=DEFAULT_MODEL_PATH, policy_path=DEFAULT_POLICY_PATH, card=None):
        self.model = QTrustPortableModel(model_path, policy_path=policy_path)
        self.allowed_types = list(self.model.categories)
        self.card = card or {}

    # ------------------------------------------------------------------ input validation
    def validate(self, data):
        """Return a clean transaction dict or raise ValidationError."""
        if not isinstance(data, dict):
            raise ValidationError("The request body must be a JSON object.")
        missing = [k for k in REQUIRED_FIELDS if k not in data]
        if missing:
            raise ValidationError(f"Missing required fields: {', '.join(missing)}.")
        tx_type = str(data["type"]).strip().upper()
        if tx_type not in self.allowed_types:
            raise ValidationError(f"type must be one of: {', '.join(self.allowed_types)}.")
        if isinstance(data["amount"], bool) or isinstance(data["oldbalanceOrg"], bool) or isinstance(data["oldbalanceDest"], bool):
            raise ValidationError("amount, oldbalanceOrg and oldbalanceDest must be numbers.")
        try:
            amount = float(data["amount"])
            orig = float(data["oldbalanceOrg"])
            dest = float(data["oldbalanceDest"])
        except (TypeError, ValueError):
            raise ValidationError("amount, oldbalanceOrg and oldbalanceDest must be numbers.")
        for name, v in (("amount", amount), ("oldbalanceOrg", orig), ("oldbalanceDest", dest)):
            if not math.isfinite(v) or v < 0 or v > MAX_AMOUNT_DZD:
                raise ValidationError(f"Invalid value for {name}.")
        if amount <= 0:
            raise ValidationError("amount must be greater than zero.")
        if tx_type == "PAYMENT" and not (QR_MIN_DZD <= amount <= QR_MAX_DZD):
            raise ValidationError(f"QR payment: amount must be between {QR_MIN_DZD:,.0f} and {QR_MAX_DZD:,.0f} DZD.")
        return {"amount": amount, "type": tx_type, "oldbalanceOrg": orig, "oldbalanceDest": dest}

    # ------------------------------------------------------------------ assessment
    def assess(self, tx):
        """Full assessment of a VALIDATED transaction dict."""
        t0 = time.perf_counter()
        m = self.model
        score = m.predict_score(tx)
        decision = m.policy.decide(score)
        path = m.decision_path(tx)
        steps = []
        for s in path["steps"]:
            steps.append({
                **s,
                "description": _step_text(s),
                "raises_risk": s["contribution"] > 0,
            })
        contributors = m.top_contributors(tx, k=5)
        seen_values = {}
        for s in path["steps"]:
            seen_values.setdefault(s["feature"], s["feature_value"])
        for c in contributors:
            c["description"] = _contributor_text(c["feature"], seen_values.get(c["feature"]), tx)
        latency_ms = (time.perf_counter() - t0) * 1000
        return {
            "risk_score": score,
            "decision": decision,
            "threshold": m.policy.t_review,  # kept for the older web page
            "thresholds": {
                "t_review": m.policy.t_review,
                "t_block": m.policy.t_block,
                "block_enabled": m.policy.block_enabled,
                "levels": m.policy.describe()["levels"],
            },
            "explanation": {
                "root_value": path["root_value"],
                "decision_path": steps,
                "top_contributors": contributors,
                "text": explanation_text(score, decision, m.policy, contributors),
                "method": "Decision-tree decision path; each split's contribution = value(child) - value(parent). "
                          "Contributions sum to risk_score - root_value.",
            },
            "factors": m.explain(tx),
            "transaction": tx,
            "currency": "DZD",
            "model": {"name": m.name, "version": m.version, "policy_version": m.policy.meta.get("policy_version")},
            "latency_ms": round(latency_ms, 3),
            "disclaimer_en": DISCLAIMER_EN,
        }

    def assess_raw(self, data):
        return self.assess(self.validate(data))


def _step_text(s):
    f = s["feature"]
    name = FEATURE_TEXT.get(f, f)
    if f.startswith("type_"):
        matches = "matches" if s["feature_value"] > 0.5 else "does not match"
        return f"{f.replace('type_', 'transaction type ')} {matches} (split {s['operator']} {s['threshold']:.2f})"
    return f"{name} = {_display_value(f, s['feature_value'])} ({s['operator']} {s['threshold']:.3f})"


def _contributor_text(feature, value, tx):
    """Plain-language label stating this transaction's own values (raw DZD where possible)."""
    amount, orig, dest = tx["amount"], tx["oldbalanceOrg"], tx["oldbalanceDest"]
    if feature.startswith("type_"):
        category = feature.replace("type_", "")
        is_it = value is not None and value > 0.5
        if is_it:
            return f"transaction type is {category}"
        return f"transaction type is {tx['type']}, not {category}"
    if feature == "log_amount":
        return f"transaction amount of {amount:,.2f} DZD"
    if feature == "log_oldbalanceOrg":
        return f"sender balance of {orig:,.2f} DZD before the transaction"
    if feature == "log_oldbalanceDest":
        return f"receiver balance of {dest:,.2f} DZD before the transaction"
    if feature == "log_amount_to_orig_balance_safe":
        share = f"{100 * amount / orig:.1f}% of the sender balance" if orig > 0 else "sender balance is zero"
        return f"amount is {share}"
    if feature == "signed_log_balance_difference":
        return f"sender minus receiver balance is {orig - dest:,.2f} DZD"
    if feature == "amount_exceeds_orig_balance":
        return "amount is larger than the sender balance" if amount > orig else "amount does not exceed the sender balance"
    if feature == "orig_balance_zero":
        return "sender balance is zero" if orig == 0 else "sender balance is not zero"
    return FEATURE_TEXT.get(feature, feature)


def _display_value(f, v):
    if f in ("amount_exceeds_orig_balance", "orig_balance_zero"):
        return "yes" if v > 0.5 else "no"
    return f"{v:.3f}"


def explanation_text(score, decision, policy, contributors):
    """Plain-language summary built from the model's own contributions (no LLM)."""
    if decision == "APPROVE":
        lead = f"Risk Score {score:.5f} is below the review threshold {policy.t_review:.5f}: APPROVE."
    elif decision == "REVIEW":
        lead = f"Risk Score {score:.5f} reaches the review threshold {policy.t_review:.5f}: REVIEW (verification recommended, not proof of fraud)."
    else:
        lead = f"Risk Score {score:.5f} reaches the block threshold {policy.t_block:.5f}: BLOCK (a policy action, not confirmed fraud)."
    raising = [c for c in contributors if c["contribution"] > 0][:3]
    lowering = [c for c in contributors if c["contribution"] < 0][:2]
    parts = [lead]
    if raising:
        parts.append("Raised the score: " + "; ".join(c["description"] for c in raising) + ".")
    if lowering:
        parts.append("Lowered the score: " + "; ".join(c["description"] for c in lowering) + ".")
    if not raising and not lowering:
        parts.append("No single feature moved the score on the decision path.")
    return " ".join(parts)
