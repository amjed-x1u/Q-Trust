# Unified decision policy (QR integrity + AI risk)

Implemented in `qr_decision.py`. The policy is explicit and deterministic: the same inputs always give the same
response, and the result lists the rule that produced it.

## Responses

| Response | Meaning in this prototype |
|---|---|
| **APPROVE** | QR integrity passed and the AI model did not raise a review. |
| **VERIFY** | Confirm with the merchant through a trusted channel. The QR could not be read as a valid payload, or it has expired. Not a fraud finding. |
| **REVIEW** | An analyst should look at the case. Raised by the AI model's REVIEW decision on a verified QR. Not a fraud finding. |
| **HOLD** | Recommendation not to let the payment proceed until a critical integrity failure is resolved. **Nothing is blocked by this prototype.** |

## Source recommendations

| Source | Level | Recommendation |
|---|---|---|
| QR integrity | CRITICAL (merchant, recipient, key or signature failure) | HOLD |
| QR integrity | UNVERIFIED (not a valid payload) | VERIFY |
| QR integrity | EXPIRED | VERIFY |
| QR integrity | VERIFIED | APPROVE |
| AI model | APPROVE | APPROVE |
| AI model | REVIEW | REVIEW |
| AI model | BLOCK (disabled in the shipped policy; mapped defensively) | REVIEW |

## Precedence

The final response is the **highest-severity** recommendation in the order APPROVE < VERIFY < REVIEW < HOLD.

Consequences, all tested in `test_combined_policy_precedence`:

* A critical QR failure overrides any AI decision, including APPROVE.
* An AI REVIEW is never lowered by a passing QR check. A verified QR with a REVIEW from the model stays REVIEW.
* An expired or unreadable QR gives at least VERIFY, even if the AI would approve.
* If the AI cannot run (no payer balances), the response is based on the QR alone, and the reasons say so.

## Constraints on the AI side

* The model's score, threshold (`T_review` in `model/decision_policy.json`), features and policy are read, not
  written. The QR layer never overrides the threshold.
* The model does not receive merchant, key or history features. QR trust is a separate layer that is combined
  by the rules above.
* The response includes `fraud_finding: false` on every result. A suspicious payment is not a confirmed fraud case;
  confirmed fraud remains an analyst decision in the review workflow.

## Explanation

Each result returns the per-source recommendations, the `rule` text that names the deciding source, the reasons
(including every failed check code), the AI decision with its score and threshold, and next steps.
