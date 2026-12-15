# Model Card: Q-TRUST Student DZ v1.0.0

## Identity
- **Name:** Student DZ (a student model distilled from a teacher model)
- **Type:** DecisionTreeRegressor, depth 14, 1,070 leaves, min_samples_leaf = 20
- **Teacher:** HistGradientBoostingClassifier (300 iterations)
- **Currency:** Algerian dinar (DZD)
- **Threshold T_review:** 0.0037349829 (chosen on validation; see `model/decision_policy.json`)
- **T_block:** disabled. There is no validated blocking threshold.
- **Threshold policy:** the lowest false-positive count with recall of at least 90% on validation data. The threshold is placed between two distinct model outputs, not on a leaf value.
- **Decision:** score < T_review → APPROVE; score ≥ T_review → REVIEW (verification recommended, not proven fraud). BLOCK is defined in the interface but disabled in the current policy.

## Data
- **Status:** fully synthetic. PaySim structure (11 columns with the same names and order) and DZD amounts calibrated on public Algerian aggregates.
- **File:** `qtrust_dz_synthetic.csv`, one million rows, 1,995 frauds (0.20%), seed = 2026.
- **SHA-256:** `2176f3c3a168ce36e4a023146d6f2ceea7c5041c85407ae070fba7933db5e5fe`
- **From public sources:** the average QR payment is about 827 DZD (69.3 million transactions worth 57.3 billion DZD in 2025, GIE Monétique, reported by Radio Algérie). The minimum for BaridPay is 100 DZD, and the daily QR ceiling is 500,000 DZD (Algérie Poste).
- **Assumptions:** the fraud rate, the four fraud scenarios, the balance distributions, the averages for transfers, withdrawals, deposits and bill payments, and the distribution of transaction types.

## Chronological split
| Part | Steps | Rows | Frauds |
|---|---|---|---|
| train | 1–350 | 467,849 | 960 |
| distill | 351–430 | 111,616 | 216 |
| validation | 431–495 | 83,535 | 154 |
| test | 496–744 | 337,000 | 665 |

## Inputs
`amount`, `type`, `oldbalanceOrg` and `oldbalanceDest` only (available before the transaction).
**Excluded:** newbalanceOrig, newbalanceDest, isFlaggedFraud, nameOrig, nameDest and step.

The 12 internal features, in order: log_amount, log_oldbalanceOrg, log_oldbalanceDest, log_amount_to_orig_balance_safe, signed_log_balance_difference, amount_exceeds_orig_balance, orig_balance_zero, type_CASH_IN, type_CASH_OUT, type_DEBIT, type_PAYMENT, type_TRANSFER.

## Feature importance
- log_oldbalanceDest: 0.542
- type_TRANSFER: 0.194
- type_CASH_IN: 0.167
- log_amount: 0.064
- type_CASH_OUT: 0.014
- type_PAYMENT: 0.006
- log_amount_to_orig_balance_safe: 0.006

## Results on the test window (steps 496–744; 337,000 rows; 665 frauds)
| Model | AP | ROC-AUC | Recall | Precision | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| Student DZ (this model) | 0.765 | 0.989 | 92.0% | 6.2% | 612 | 9,236 | 53 |
| Teacher DZ | 0.769 | 0.989 | 89.9% | 7.7% | 598 | 7,141 | 67 |
| Student C (PaySim; its original threshold) | 0.375 | 0.750 | 52.0% | 10.0% | 346 | 3,122 | 319 |
| Student D-C (PaySim; its original threshold) | 0.009 | 0.738 | 4.2% | 0.3% | 28 | 10,924 | 637 |
| Simple rule: TRANSFER/CASH_OUT without overdraft | 0.003 | 0.678 | 70.7% | 0.4% | 470 | 118,020 | 195 |

## Detection by scenario (test)
- account_takeover: 249 / 249
- mule_cash_out: 65 / 70
- qr_swap: 147 / 195
- social_engineering: 151 / 151

## Alternative operating points (threshold chosen on validation; result on test)
| Validation recall target | Threshold | Recall | Precision | FP | Alert rate |
|---|---|---|---|---|---|
| 0.95 | 0.000805 | 94.4% | 3.5% | 17,479 | 5.37% |
| 0.90 | 0.003735 | 92.0% | 6.2% | 9,236 | 2.92% |
| 0.80 | 0.122115 | 75.8% | 61.8% | 312 | 0.24% |
| 0.70 | 0.484420 | 67.1% | 91.4% | 42 | 0.14% |
| 0.60 | 0.810710 | 55.0% | 96.6% | 13 | 0.11% |

Note: the 90% policy was set before the test results were seen and is the adopted policy. The 80% point gives much higher precision, but this table was computed after the test window was seen. If you adopt it, state that.

## Technical verification
- The portable JSON version matches scikit-learn: maximum difference 0.0, and 0 decision differences on 5,655 rows.
- The new `qtrust_portable.py` (without numpy) matches the original: difference 0.0 on 30,000 rows.
- Browser scoring (JavaScript) matches Python: difference 0 on 3,000 rows.
- 278 automated tests pass (pytest). They cover the engine, the policy, the API, the Streamlit pages, the English-only interface and the browser-versus-Python parity.
- Student C and Student D-C were not modified (their SHA-256 values match the documented copies).

## Limitations
- Synthetic data only. No real Algerian transaction or QR transaction was used.
- The model learns the rules written into the generator. Its performance does not prove that it detects real fraud.
- Precision is 6.2% at the adopted threshold. About 94% of alerts are legitimate transactions, so the outcome is verification, not rejection.
- The QR-swap scenario is the hardest (147 of 195) because the model cannot tell whether the recipient is a merchant or a person.
- The model must be retrained and validated on real, de-identified institutional data before any operational use.

---

# Release 1.0.0 platform update (English summary)

**The model itself is unchanged.** Student DZ v1.0.0 is the same tree as before (verified below). What changed is the
platform around it: a three-level decision policy with BLOCK disabled, explanations from the tree, a Streamlit platform,
an analyst workflow and a reproduction of the evaluation.

## Reproduction
- Dataset regenerated with `training/qtrust_dz_simulator.py --rows 1000000 --fraud-rate 0.002 --seed 2026`.
  SHA-256 `2176f3c3a168ce36e4a023146d6f2ceea7c5041c85407ae070fba7933db5e5fe` matches.
- Retraining reproduces every recorded metric of Student DZ and the teacher (difference 0.0). Tree structure identical;
  six leaf values differ by up to 2.2e-19 (floating-point rounding).
- Test window: TP 612, FP 9,236, TN 327,099, FN 53 (matches). AP 0.76539, ROC-AUC 0.98861.

## Decision policy (`model/decision_policy.json`)
| Level | Rule | Status |
|---|---|---|
| APPROVE | score < T_review (0.0037349829) | active |
| REVIEW | T_review ≤ score (and < T_block when enabled) | active. Verification recommended, not fraud. |
| BLOCK | score ≥ T_block | **disabled**: no validated threshold and no agreed cost model |

T_review was chosen on validation only (lowest FP with validation recall ≥ 0.90). Enabling BLOCK requires a
validated T_block > T_review, a cost model (false approval, false alert, wrongly blocked customer) and an independent holdout.

## Explanations
Each score is decomposed along its decision path. For each split, contribution = value(child) − value(parent).
Contributions add up exactly to the score minus the root value (tested). No language model is used.

## Benchmark (identical chronological splits; thresholds on validation)
See `reports/evaluation_report.json` and the Model Performance page. Summary (test window):

| Model | AP | ROC-AUC | Recall | Precision | FP | FN |
|---|---|---|---|---|---|---|
| Student DZ (deployed) | 0.765 | 0.989 | 92.0% | 6.2% | 9,236 | 53 |
| HistGradientBoosting | 0.770 | 0.990 | 91.6% | 6.5% | 8,729 | 56 |
| Random forest (100) | 0.775 | 0.987 | 91.6% | 5.6% | 10,197 | 56 |
| Decision tree (d14) | 0.753 | 0.958 | 88.3% | 6.2% | 8,960 | 78 |
| Logistic regression | 0.650 | 0.951 | 92.0% | 1.1% | 57,329 | 53 |

The deployed model stays. The differences are small, and the alternatives do not provide a validated operational gain.

## False positives (test)
9,236 false positives. 84% are legitimate QR payments; 70% fall in the 1,000–5,000 DZD band. In the generator, legitimate
QR payments always pay a zero-balance merchant, so only the amount separates them from QR-swap fraud. Full table in
`reports/evaluation_report.json` (`false_positive_analysis_test`).

## Limitations (unchanged in substance)
- Synthetic data only. No real Algerian or QR transaction was used. Not validated on real data. Not certified.
- The fraud rate and scenario weights are assumptions in the generator.
- Test-window operating points in the older table were chosen after seeing the test window; they are not used for any threshold.
- Merchant identity, recipient history, velocity and device data are not available. See `AUDIT_REPORT.md` section 8.
