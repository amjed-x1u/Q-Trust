# Q-TRUST audit report (Student DZ v1.0.0 baseline)

Scope: the project folder `qtrust_site/` as received, plus the uploaded `QTrust_Student_D_C_Portable (1).zip`.
Every statement below was checked against the files or by re-running code. README claims were not trusted.

## 1. Architecture as found

| Area | File(s) | Finding |
|---|---|---|
| Model | `model/qtrust_student_dz_portable.json` | Exported decision tree (2,139 nodes, 1,070 leaves, depth 14). Scored by pure Python (`qtrust_portable.py`) and by JavaScript (`static/index.html`, `standalone_demo.html`). |
| Model metadata | `model/model_card.json`, `MODEL_CARD.md` | Full results, splits, parameters, importances. |
| Threshold | `model/model_card.json` | 0.0037349829, chosen on validation (lowest FP with recall ≥ 0.90). Only APPROVE / REVIEW existed. |
| Training | `training/train_student_dz.py` | Teacher: HistGradientBoosting. Student: DecisionTreeRegressor on soft targets. Chronological split. |
| Dataset generator | `training/qtrust_dz_simulator.py` | Deterministic (seed 2026). Parameters are partly ASSUMPTIONS, documented in the file. |
| API | `app.py` (Flask) | Routes `/`, `/api/health`, `/api/model-info`, `/api/assess`, `/assess`. Validation duplicated in `app.py`. |
| Browser | `static/index.html`, `standalone_demo.html`, `static/site/*` | JavaScript copy of the scorer, rebuilt into the standalone file by `build_standalone.py`. |
| Tests | `tests/test_api.py`, `tests/reference_cases.json` | 10 tests in the README. |
| Launcher | `run_windows.bat` | Creates `.venv`, starts waitress on 127.0.0.1:5000. |

## 2. Missing, broken or inconsistent items

1. **Training dataset missing.** `qtrust_dz_synthetic.csv` is not in the folder, in any ZIP in `Downloads`, or in any artifact.
   **Resolved:** regenerated with `training/qtrust_dz_simulator.py --rows 1000000 --fraud-rate 0.002 --seed 2026`.
   SHA-256 = `2176f3c3a168ce36e4a023146d6f2ceea7c5041c85407ae070fba7933db5e5fe`, matching `MODEL_CARD.md` and `CHECKSUMS.txt`.
2. **`qtrust_student_c.joblib`, `qtrust_student_d_c.joblib`, `qtrust_student_dz.joblib` are not in the folder.**
   The DZ model does not need them at runtime. Student C cannot be reproduced here, so its comparison row is unverified.
   The uploaded `qtrust_student_d_c_portable.json` reproduces the recorded Student D-C test result (AP 0.009, 28 TP, 10,924 FP, 637 FN).
3. **Duplicate training engine.** `training/qtrust_portable.py` was byte-identical to the root copy. Removed. Training now imports the root engine.
4. **Duplicate validation.** Input rules lived in `app.py` only; the JavaScript version had different messages. Validation now lives in one module, `qtrust_service.py`.
5. **Browser policy mismatch.** The JavaScript decision could only return APPROVE/REVIEW, which matched the old policy but could not follow a future BLOCK policy. The browser now uses the same three-level rule, and a Node test compares it with Python.
6. **Stale README.** It says "10 passed" and lists `qtrust_student_dz.joblib`, which is not shipped. Rewritten.
7. **Unsafe defaults:** none found. `debug=False` in `app.py`. Malformed JSON already returned a 400 but the error handler did not cover 404/405/413/500. These are now JSON errors.
8. **Model card selection caveat.** The operating-point table (`model/operating_points.json`, card section "Alternative operating points") was computed after seeing the test window. The card says so. It is kept as reporting only; it is not used for any threshold.
9. **Unrelated folders in Downloads.** `QTrust-main.zip` and `QTrust_Integrated*.zip` contain a different project (URL and QR-payload security). They are not merged into this project, per the rule that QR URL risk and transaction risk are not combined.

## 3. Reproduction results

| Check | Result |
|---|---|
| Regenerated dataset SHA-256 | Exact match |
| Retrained model vs shipped model card (student_dz and teacher_dz, validation and test, every metric) | Difference 0.0 |
| Tree structure (children, feature, threshold) | Identical |
| Leaf values | 6 of 2,139 differ by ≤ 2.2e-19 (floating-point rounding across numpy builds). Predictions identical. |
| Shipped portable JSON bytes | Different bytes, same tree (formatting). The SHA-256 in `CHECKSUMS.txt` now refers to the file in this folder. |
| Test confusion matrix | TP 612, FP 9,236, TN 327,099, FN 53. Matches the card. |
| Python engine vs recorded test results | Match (`reports/evaluation_report.json`, `reproduction_check.match = true`). |

Environment used for reproduction: Python 3.13.18, scikit-learn 1.6.1, numpy 2.5.5 (the versions recorded in the model card).

## 4. Leakage and split checks

- Model inputs: `amount`, `type`, `oldbalanceOrg`, `oldbalanceDest` only. `newbalance*`, `isFlaggedFraud`, names and `step` are excluded.
- Fraud labels are used only as training targets and in evaluation. The scenario sidecar is used only to report recall by scenario.
- Split: train steps 1–350, distill 351–430, validation 431–495, test 496–744. No random split.
- Threshold: chosen on validation. Test is reported only.

## 5. Changes made in this round

- Shared engine (`qtrust_portable.py`) now returns the three-level decision, a decision path and per-split contributions.
- New policy file `model/decision_policy.json` with `T_block` disabled.
- New service (`qtrust_service.py`), workflow (`qtrust_workflow.py`), Streamlit platform (`streamlit_app.py`, `app_pages/`).
- Flask API uses the same service. Added JSON error handlers and a 16 KB request limit.
- Evaluation, false-positive analysis and benchmark (`training/evaluate_and_benchmark.py`), output in `reports/`.
- Tests: 57, covering engine, policy boundaries, decision-path arithmetic, API, workflow, browser consistency and the Streamlit pages.
- Windows launchers: `run_streamlit.bat` (main), `run_api.bat` (optional).

The model itself was **not** changed. See section 6.

## 6. Model decision

The benchmark (`reports/evaluation_report.json`, identical chronological splits, thresholds on validation for recall ≥ 0.90) gave:

| Model | Test AP | Test ROC-AUC | Recall | Precision | FP | FN |
|---|---|---|---|---|---|---|
| Student DZ (deployed) | 0.765 | 0.989 | 92.0% | 6.2% | 9,236 | 53 |
| HistGradientBoosting | 0.770 | 0.990 | 91.6% | 6.5% | 8,729 | 56 |
| Random forest (100 trees) | 0.775 | 0.987 | 91.6% | 5.6% | 10,197 | 56 |
| Decision tree (depth 14, hard labels) | 0.753 | 0.958 | 88.3% | 6.2% | 8,960 | 78 |
| Logistic regression | 0.650 | 0.951 | 92.0% | 1.1% | 57,329 | 53 |

Decision: **keep Student DZ.** The alternatives differ by less than 0.02 AP. HistGradientBoosting has about 5 % fewer false positives than the deployed model, but at 0.4 points lower recall (56 vs 53 missed frauds, out of 665). With so few test frauds this gap is within noise, and it is not a validated improvement, so the deployed model is not replaced. Random forest and HistGradientBoosting have no single decision path per transaction. The replacement would also need a new validation of the explanation. Logistic regression is clearly weaker.

## 7. False positives (test window, 9,236 total)

- By type: PAYMENT 84 % of all false positives (FP rate 5.1 % within legitimate QR payments); CASH_OUT 9 %; TRANSFER 8 %; DEBIT 0.2 %; CASH_IN 0 %.
- By amount: 1,000–5,000 DZD holds 70 % of false positives.
- Cause (measured): every legitimate QR payment in the generator pays a zero-balance merchant, so the zero-receiver rule cannot separate QR payments from QR-swap fraud. QR-swap fraud has a median of 3,314 DZD vs 500 DZD for legitimate QR payments.
- No threshold change was made. The data needed to separate these cases is listed in section 8.

## 8. Data needed for QR-specific signals (not in the current model)

| Signal | Required data | Source | Privacy | Available now | Retraining needed |
|---|---|---|---|---|---|
| Merchant identity and consistency | Merchant ID, category, historic payee | Acquirer / payment operator | Pseudonymised merchant IDs; contract basis | No | Yes |
| Recipient change (QR swap) | Previous payee for the same merchant or account | Payment switch | Pseudonymised; retention limits | No | Yes |
| Velocity and repeats | Timestamps, counts per account in a window | Transaction logs | Aggregated; no raw content | No (`step` is hourly only, in the simulator) | Yes |
| Device | Device fingerprint, SIM / app binding | App SDK | Sensitive; consent and minimisation | No | Yes |
| Time context | Local timestamp with time zone | Transaction logs | Low | Partly (synthetic `step` only) | Yes |
| QR payload checks | Payload fields, signature | QR decoder / scheme | Low | No, and kept separate from transaction risk | Separate model |

## 9. Limitations that remain

- The data is synthetic. Nothing here validates detection on real Algerian QR or bank transactions.
- The fraud rate and most scenario weights are assumptions in the generator.
- BLOCK is not validated. It stays disabled.
- The Streamlit session store is not permanent storage. The Flask API has no authentication and must stay on localhost.
- Not certified for banking deployment.
