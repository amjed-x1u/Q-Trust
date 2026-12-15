# Engine v3: XGBoost trained on Kaggle

Engine v3 is the default AI engine from release 1.4.0. The legacy Student DZ tree is still available
(`QTRUST_ENGINE=legacy`) and is still tested.

## 1. Data

| Item | Value |
|---|---|
| Source | PaySim (Kaggle `ealaxi/paysim1`), 6,362,620 transactions, 8,213 frauds (0.129 %) |
| Data quality | 0 missing values, 0 duplicate rows |
| Localization | amounts × 0.063322 so that the mean PAYMENT equals the public Algerian QR mean (826.84 DZD, GIE Monétique 2025); 1 step = 1 hour from 2025-01-01 00:00 Africa/Algiers; BaridPay limits 100-500,000 DZD |
| Status | **Synthetic data localized to the Algerian context. Not real Algerian transactions.** |

The localization changes units and labels only. The structure and the fraud patterns are PaySim's.

## 2. Features (22, all known before the payment)

| Group | Features |
|---|---|
| Amount | `log_amount`, `amount_is_round_1000`, `amount_under_baridpay_min`, `amount_over_baridpay_max`, `amount_to_type_median` |
| Receiver now | `log_oldbalanceDest`, `dest_balance_zero`, `dest_is_merchant` |
| Type | `type_CASH_IN`, `type_CASH_OUT`, `type_DEBIT`, `type_PAYMENT`, `type_TRANSFER`, `is_transfer_or_cashout` |
| Time | `hour`, `is_night` |
| Receiver history | `dest_prev_count`, `dest_prev_amount_sum_log`, `amount_to_dest_prev_mean`, `dest_steps_since_last`, `dest_is_new`, `dest_count_last_24h` |

Removed on purpose:

- **Sender balance** (`log_oldbalanceOrg`, `amount_to_orig_balance`, `amount_exceeds_balance`, `orig_balance_zero`,
  `is_full_drain`). In PaySim, 97.8 % of frauds empty the sender's account and 0.00 % of legitimate transfers do.
  With these features the model reached AP 0.999 after one tree: a simulator artifact, not a skill.
- **Calendar** (`day_index`, `day_of_week`, `is_dz_weekend`). They depend on the arbitrary start date given to
  synthetic data, and `day_index` is outside the training range at serving time.
- **Outcome fields** (`newbalanceOrig`, `newbalanceDest`, `isFlaggedFraud`) and the fraud label are never inputs.
- **Sender history**: 99.85 % of PaySim senders appear once, so no sender history can be learned.

## 3. Training and split

Time-based split on whole steps: train 1-323 (4,463,587 rows, 3,643 frauds), validation 324-399
(1,292,533 rows, 818 frauds), test 400-743 (606,500 rows, 3,752 frauds). Medians and other statistics are computed
on train only. XGBoost 3.4.1 on GPU, `scale_pos_weight=5`, depth 6, `min_child_weight=50`, early stopping on
validation AUC-PR. Best iteration 262, so 263 trees are used.

## 4. Decision policy

| Level | Rule | Meaning |
|---|---|---|
| APPROVE | score < T_verify = 0.0379136 | no extra step |
| VERIFY | T_verify ≤ score < T_review | ask the customer to confirm (who receives the money, the amount) |
| REVIEW | score ≥ T_review = 0.2274949 | analyst review |
| BLOCK | disabled | no validated blocking threshold |

Both thresholds were chosen on validation (recall 80 % and 60 %). Test window results (used once):

| Decision | Share of transactions | Share of frauds | Precision |
|---|---|---|---|
| APPROVE | 98.223 % | 18.0 % | 0.1 % |
| VERIFY | 0.919 % | 19.4 % | 13.0 % |
| REVIEW | 0.858 % | 62.6 % | 45.1 % |

Test AP 0.585, ROC-AUC 0.977. Accuracy is not reported as a quality measure: with 0.06-0.6 % fraud,
"approve everything" already scores above 99 %.

## 5. Serving without xgboost

`qtrust_xgb.py` reads the XGBoost JSON file and walks the trees in pure Python, comparing in float32 as XGBoost does.
`qtrust_features.py` rebuilds the 22 features with the same formulas as the Kaggle notebook, including the float32
rounding used for `amount_to_type_median`. `tests/test_xgb_v3.py` checks the 500 Kaggle golden cases:

- 0 feature mismatches (float32),
- score difference < 1e-6 (measured max 2.1e-7),
- 0 decision mismatches.

Explanations use path attribution on the log-odds margin with hessian-weighted node means. The values match
`xgboost.predict(pred_contribs=True, approx_contribs=True)` (max difference 1.9e-6). Exact SHAP was computed on Kaggle
for the global importance.

## 6. Receiver history

`receiver_history.py` keeps, per receiver, the amount and time of earlier payments in SQLite
(`data/receiver_history.sqlite`, not shipped). Receiver identifiers are stored as salted SHA-256 hashes
(`QTRUST_HISTORY_SALT` sets the salt). Each assessment reads the history strictly before the payment, then records it.

In the QR flow the receiver is the merchant in the QR, and `dest_is_merchant` is set only when the QR passes every
integrity check. A forged or unverified QR never gets the merchant signal.

## 7. Languages

Explanations are available in English, French and Arabic (`i18n/en.json`, `i18n/fr.json`, `i18n/ar.json`).
`POST /api/assess?lang=ar` adds `explanation.text_local`. The language never changes the score or the decision.
Arabic is shown right-to-left.

## 8. Known limits

- PaySim has **no PAYMENT fraud**. The model never flags a merchant QR payment. QR replacement is handled by the signed
  QR layer; the model protects transfers and cash-out.
- In PaySim, fraud receivers are usually new. A receiver that already received many payments looks less risky, which is
  the opposite of a real mule account. Real labelled data would be needed to learn that pattern.
- The browser pages (`static/index.html`, `standalone_demo.html`) still embed the legacy Student DZ model.
