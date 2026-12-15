"""Combined decision policy: QR integrity result + existing AI model decision -> recommended response.

Recommended responses (this prototype only RECOMMENDS; it executes, authorizes and blocks nothing)
    APPROVE  QR integrity passed and the AI model did not raise a review.
    VERIFY   Additional verification is recommended before the payment proceeds (the QR could not be
             verified, or it has expired). This is not a fraud finding.
    REVIEW   An analyst should review the case. Raised by the AI model (REVIEW) on a verified QR.
    HOLD     Recommend that the payment does NOT proceed until a critical integrity failure is resolved.

Precedence (documented in docs/DECISION_POLICY.md)
    1. Each source gives its own recommendation:
         QR level CRITICAL      -> HOLD
         QR level UNVERIFIED    -> VERIFY
         QR level EXPIRED       -> VERIFY
         QR level VERIFIED      -> APPROVE
         AI decision APPROVE    -> APPROVE
         AI decision VERIFY     -> VERIFY   (engine v3: score between T_verify and T_review)
         AI decision REVIEW     -> REVIEW
         AI decision BLOCK      -> REVIEW   (BLOCK is disabled in the shipped policy; mapped defensively)
    2. The final response is the HIGHEST of the available recommendations, in the order
         APPROVE < VERIFY < REVIEW < HOLD.
       Consequently a critical QR failure overrides any AI decision, and a model REVIEW is never
       lowered by a passing QR check.
    3. The AI decision and its threshold are passed through unchanged. The QR layer never edits
       the model threshold, the model score or the policy file.
    4. A suspicious payment is not a confirmed fraud case. No response in this policy is a fraud finding.

Explainability: `combine()` returns every input, the per-source recommendation and the rule that set
the final response, so the same inputs always give the same output.
"""

SEVERITY = {"APPROVE": 1, "VERIFY": 2, "REVIEW": 3, "HOLD": 4}

QR_ACTION = {
    "CRITICAL": "HOLD",
    "UNVERIFIED": "VERIFY",
    "EXPIRED": "VERIFY",
    "INCOMPLETE": "VERIFY",
    "VERIFIED": "APPROVE",
}
AI_ACTION = {"APPROVE": "APPROVE", "VERIFY": "VERIFY", "REVIEW": "REVIEW", "BLOCK": "REVIEW"}

NEXT_STEPS = {
    "APPROVE": [
        "No additional QR-related check is required. The usual payment flow may continue.",
        "The AI model's result is a risk estimate, not a guarantee of safety.",
    ],
    "VERIFY": [
        "Confirm the payment details with the merchant through a channel you already trust.",
        "If the QR could not be read or has expired, ask the merchant for a new QR code.",
        "Do not treat this as a fraud finding.",
    ],
    "REVIEW": [
        "Send the case to the analyst review queue.",
        "The analyst should check the AI decision path and the transaction context.",
        "REVIEW means verification is recommended. It is not a finding of fraud.",
    ],
    "HOLD": [
        "Recommendation: do not let this payment proceed until the critical integrity failure is resolved.",
        "Check the merchant and the QR source through a trusted channel, and report the QR if it is not genuine.",
        "This prototype does not block any payment. The HOLD is a recommendation only.",
    ],
}


def combine(qr_level, qr_failures, ai, qr_message=None):
    """Return the combined assessment.

    qr_level     VERIFIED | EXPIRED | UNVERIFIED | CRITICAL (from qr_integrity.verify_qr)
    qr_failures  list of failed check codes
    ai           result of QTrustService.assess(), or None when the AI could not run
    """
    qr_action = QR_ACTION[qr_level]
    ai_decision = ai["decision"] if ai else None
    ai_action = AI_ACTION.get(ai_decision) if ai_decision else None
    candidates = [("QR integrity", qr_action)]
    if ai_action:
        candidates.append(("AI risk model", ai_action))
    winner_source, action = max(candidates, key=lambda c: SEVERITY[c[1]])
    if action == "HOLD":
        rule = "HOLD: a critical QR integrity check failed. HOLD outranks every other result."
    elif action == "REVIEW" and winner_source == "AI risk model":
        rule = "REVIEW: the QR passed its integrity checks, and the AI model's decision is REVIEW."
    elif action == "VERIFY" and winner_source == "AI risk model":
        rule = "VERIFY: the QR passed its integrity checks, and the AI model asks the customer to confirm (VERIFY)."
    elif action == "VERIFY":
        rule = ("VERIFY: the QR could not be verified as a valid Q-TRUST payload, it has expired, "
                "or the payment details are incomplete.")
    else:
        rule = "APPROVE: all QR integrity checks passed and the AI model did not raise a review."

    reasons = []
    if qr_level == "CRITICAL":
        reasons.append("QR integrity: " + ", ".join(qr_failures) + ".")
    elif qr_level == "UNVERIFIED":
        reasons.append("QR could not be verified: " + (qr_message or ", ".join(qr_failures)) + ".")
    elif qr_level == "EXPIRED":
        reasons.append("QR has expired; its signature and merchant checks are otherwise in order.")
    elif qr_level == "INCOMPLETE":
        reasons.append("QR is authentic, but the payment is incomplete: " + (qr_message or "details missing") + ".")
    if ai:
        reasons.append(
            f"AI risk model: {ai_decision} (Risk Score {ai['risk_score']:.5f} against review threshold "
            f"{ai['threshold']:.5f}).")
    else:
        reasons.append("AI risk model: not run, because no transaction data could be read from the QR.")
    if qr_level == "VERIFIED" and ai_decision == "APPROVE":
        reasons.append("Integrity checks establish authenticity against the trusted demonstration key and "
                       "registry only. They do not show that the transaction is safe.")
    return {
        "action": action,
        "severity": SEVERITY[action],
        "rule": rule,
        "sources": {"qr_integrity": qr_action, "ai_risk_model": ai_action},
        "ai_decision_unchanged": ai_decision,
        "reasons": reasons,
        "next_steps": NEXT_STEPS[action],
        "fraud_finding": False,
    }
