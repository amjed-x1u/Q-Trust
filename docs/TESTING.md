# Test record (release 1.3.0)

Only results listed here were actually executed. Anything not listed was not run.

## Automated tests

| Run | Where | Result |
|---|---|---|
| `pytest -q` | Working folder, Windows 10, Python 3.14 (`.venv`) | 443 passed |
| `pytest -q` | Extracted `QTrust_Student_DZ_platform_1.3.0.zip` in a clean scratch folder, same interpreter | 443 passed |
| `compileall` on project Python files (app, QR modules, pages, tests, tools, training) | Working folder | exit 0 |
| `pip check` | `.venv` | No broken requirements |

Test files: `test_api.py` (existing API), `test_engine.py`, `test_workflow.py`, `test_encoding.py` (UTF-8, mojibake,
BOM, Arabic checks), `test_js_consistency.py` (browser versus Python scoring, needs Node.js), `test_streamlit_app.py`
(every page through AppTest), `test_qr.py` (payload, cryptography, image, integrity, policy, pipeline, attack scenarios),
`test_qr_api.py` (QR endpoints and regression of the existing endpoints), `test_qr_lab_page.py` (an attack simulation run
through the QR Security Lab page).

Regression facts checked by tests: the AI score, threshold and decision for the same transaction are identical before and
after a QR assessment; the reference cases still pass; the existing routes still exist with unchanged behaviour, including the
16 KB limit on `/api/assess`.

## Live checks (executed)

* Flask (waitress, port 5055): `/api/health` returned status ok. `POST /api/qr/scenarios/amount_manipulation` returned
  integrity `CRITICAL`, AI `APPROVE`, combined `HOLD`.
* Streamlit (port 8601): `/_stcore/health` returned 200; `/qr_lab` returned 200.
* Built-in browser: the QR Security Lab loaded, and the amount-manipulation simulation was run from the UI. The page showed
  "Combined recommendation: HOLD", "QR integrity: CRITICAL", "INVALID_SIGNATURE" and "AI risk model (unchanged): APPROVE".
* Model files: SHA-256 of `model/qtrust_student_dz_portable.json`, `model/model_card.json`, `model/operating_points.json`,
  `model/decision_policy.json`, `reports/evaluation_report.json` and `qtrust_portable.py` match the 1.2.3 values.

## QR evaluation

`tools/qr_evaluation.py` (seed 20261214). Results are in `docs/QR_EVALUATION.md` and `reports/qr_evaluation_report.json`.
They concern generated test codes and simulated attacks only.

## Not run, and why

* **Full manual visual check of all ten pages in a browser.** Only the QR Security Lab was checked in the browser. The other
  pages were checked through AppTest (no exceptions, Arabic-text check) in the test suite.
* **Standalone demo browser test with QR features.** Not applicable: the standalone demo has no QR features by design.
* **Hosted or network tests.** Not applicable: the prototype runs locally.
* **Independent security audit of the QR layer or the decoder library.** Not performed.
