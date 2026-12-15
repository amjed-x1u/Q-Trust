# Q-TRUST v1.4.0 (prototype)

Q-TRUST is an AI-assisted risk assessment prototype for payments. It scores a transaction **before** it is executed
and recommends verification when the score is high. The project includes a Streamlit presentation platform,
a Flask API, an analyst review workflow with a session audit trail, and (new in v1.3.0) a **QR integrity layer**
that generates, decodes and cryptographically verifies Q-TRUST QR codes, and combines the result with the AI score.

> **Scope of v1.3.0.** The QR layer uses its own documented format (`QTRUST1`) and fictional demonstration merchants.
> It is **not** integrated with BaridiMob, BaridPay, Algérie Poste or any bank, and it does not claim compliance
> with any Algerian regulation or official QR standard. The AI model is unchanged from v1.2.3.
> Read [docs/LIMITATIONS.md](docs/LIMITATIONS.md) before using the project.

> **New in v1.4.0: engine v3.** The default AI engine is now an XGBoost model trained on Kaggle on PaySim data
> localized to DZD (22 features, 263 trees), with three levels APPROVE / VERIFY / REVIEW, a receiver history and
> explanations in English, French and Arabic. See [docs/ENGINE_V3.md](docs/ENGINE_V3.md) and
> [docs/RELEASE_NOTES_1.4.0.md](docs/RELEASE_NOTES_1.4.0.md). The legacy Student DZ engine stays available with
> `QTRUST_ENGINE=legacy`. The sections below that quote T_review = 0.0037 describe the legacy engine.

> **Important.** The model is trained on **synthetic** data (PaySim structure, with DZD amounts calibrated on public
> Algerian aggregates). It has **not** been validated on real Algerian or QR transactions and is **not certified**
> for banking use. **REVIEW means verification is recommended. It does not mean fraud has been proven.** BLOCK is disabled.

---

## 1. Quick start on Windows

1. Install a recent Python 3 release from python.org and tick **Add python.exe to PATH**.
   The project was tested with Python 3.14.
2. Open the project folder and double-click **`run_streamlit.bat`**.
   - The first run creates `.venv` and installs `requirements.txt`. This takes about a minute and needs internet access.
3. Open **http://127.0.0.1:8501** if the browser does not open by itself.
4. To stop the server, press `Ctrl+C` in the console window.

**Optional API** (same engine, port 5000): double-click **`run_api.bat`**, then open http://127.0.0.1:5000/api/health.
The web page `static/index.html` is served by the API at http://127.0.0.1:5000/.

**Manual setup (PowerShell):**

```powershell
cd C:\path\to\qtrust_site
```

```powershell
py -3 -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
.venv\Scripts\python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

**Standalone browser demo (no server):** open `standalone_demo.html`. The model is embedded in the file.

## 2. The platform

The Streamlit platform has ten pages, shown in the sidebar:

| Page | Purpose |
|---|---|
| Dashboard | Session KPIs (assessed, approved, review, blocked = 0, confirmed fraud), charts and labelled synthetic evaluation figures. Shows a clear empty state. |
| Scan & Analyze | Four pre-transaction inputs with validation. Calls the real model and shows the decision, risk score, threshold, latency and explanation. Includes synthetic examples, labelled as such. |
| Transaction Risk Assessment | Decision path (each split, its rule, the actual value and its effect), the top contributing features and the engineered factors. |
| Incident History | Audit Trail: reference, UTC time, model version, risk score, decision, explanation and analyst disposition. No amounts or balances. CSV download. |
| QR Security Lab | Generate a test QR for a fictional merchant, upload or paste a QR, verify its integrity, run the AI assessment, see the combined recommendation, and run attack simulations. See section 2.2. |
| Analyst Review Queue | REVIEW and BLOCK cases, with analyst dispositions. See section 2.1. |
| Model Intelligence | Architecture, version, features, thresholds, feature importance, dataset provenance, chronological split and limitations. |
| Model Performance | Validation and test metrics (labelled), confusion matrices, PR curve, model comparison, precision-recall trade-off and false-positive analysis. |
| System Architecture | Component diagram and responsibilities. |
| Settings & About | Disclaimer, session reset and runtime information. |

Presentation mode (sidebar toggle) hides some technical panels for projectors.

**Session data is temporary.** Assessments, the review queue and the audit trail exist only in the browser session.
They disappear when the session ends or the server restarts. Nothing is written to a database, so this is not a permanent banking record.

### 2.1 Analyst review workflow

| Status | Meaning |
|---|---|
| Awaiting Initial Review (OPEN) | Assessed by the model as REVIEW or BLOCK. Waiting for a first analyst decision. |
| Escalated (Second Review) | Sent for a second review. Still in the queue, shown with a distinct label. |
| Confirmed Fraud | Final outcome, set only by an analyst. |
| Legitimate | Final outcome, set only by an analyst. |

Allowed moves: OPEN can move to Confirmed Fraud, Legitimate or Escalated. Escalated can move to Confirmed Fraud or Legitimate.
Final outcomes cannot be changed. Repeating the current status is rejected. Each accepted action writes one Audit Trail event
with the from-status, to-status and an optional analyst reason. A model decision is never recorded as confirmed fraud.

### 2.2 QR integrity layer and QR Security Lab (v1.3.0)

The QR layer checks the integrity of a QR code **before** its transaction data is trusted, then combines the
result with the unchanged AI score.

* **Generate:** the lab issues a signed `QTRUST1` QR for an active fictional merchant (Ed25519, test keys created locally).
* **Verify:** nine independent checks report pass or fail with a code: format, merchant registered, merchant active,
  recipient matches the registry, merchant name matches, key belongs to the merchant, key active, signature valid,
  not expired.
* **Assess:** the amount and type come from the QR. The payer and recipient balances are entered separately, because a QR
  does not carry them. The AI model then scores the transaction.
* **Combined recommendation:** APPROVE, VERIFY, REVIEW or HOLD, with the rule that decided it. **HOLD is a recommendation
  only; nothing is blocked.** Details: [docs/DECISION_POLICY.md](docs/DECISION_POLICY.md).
* **Attack simulations:** recipient substitution, amount manipulation, merchant ID manipulation, expired QR, invalid
  signature, unknown merchant, inactive merchant, revoked key, malformed payload. Each starts from a genuinely signed
  test payload, is modified after signing, and goes through the real pipeline.

Format: [docs/QR_PAYLOAD_SCHEMA.md](docs/QR_PAYLOAD_SCHEMA.md) · Cryptography and key handling:
[docs/CRYPTOGRAPHY.md](docs/CRYPTOGRAPHY.md) · Registry: [docs/MERCHANT_REGISTRY.md](docs/MERCHANT_REGISTRY.md) ·
Evaluation: [docs/QR_EVALUATION.md](docs/QR_EVALUATION.md) (kept separate from the AI metrics).

**Test keys.** The first run creates `local_keys/` with demonstration private keys. This folder is never included in a release
package and must not be shared. Anyone holding it can issue QR codes that this prototype accepts.

**Generate a test QR image from PowerShell** (API running on port 5000):

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:5000/api/qr/generate -Method Post -ContentType 'application/json' -Body '{"merchant_id":"MER-DZ-0001","amount":850}'
```

The response contains `qr_text` and `png_base64`. Decode the base64 to a PNG file, or paste `qr_text` into the QR Security Lab.

## 3. Decision policy

| Level | Rule | Status |
|---|---|---|
| APPROVE | risk score < T_review = 0.0037349829 | active |
| REVIEW | T_review ≤ risk score (and < T_block once enabled) | active |
| BLOCK | risk score ≥ T_block | **disabled**: no validated threshold and no agreed cost model |

The thresholds and their status are stored in `model/decision_policy.json`. T_review was chosen on the validation window
as the lowest false-positive threshold that keeps recall at or above 0.90. The test window was not used to choose it.

## 4. API

| Route | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Status, model version and policy version |
| `/api/model-info` | GET | Thresholds, validation and test metrics, comparison and limitations |
| `/api/assess` (alias `/assess`) | POST | Assess one transaction |
| `/api/qr/merchants`, `/api/qr/merchants/<id>` | GET | Fictional demonstration merchants (public view) |
| `/api/qr/generate` | POST | Issue a signed test QR (text and PNG) |
| `/api/qr/decode` | POST | Decode an uploaded PNG or JPEG (max 2 MB) |
| `/api/qr/verify` | POST | Integrity checks for QR text |
| `/api/qr/assess` | POST | Unified pipeline: QR integrity, then AI score, then combined recommendation |
| `/api/qr/scenarios`, `/api/qr/scenarios/<name>` | GET, POST | Attack simulations through the real pipeline |

All QR endpoints, their bodies and error codes are described in [docs/API.md](docs/API.md).

Request body (JSON, UTF-8):

```json
{"amount": 95000, "type": "TRANSFER", "oldbalanceOrg": 100000, "oldbalanceDest": 0}
```

Valid types: `PAYMENT` (QR payment, 100 to 500,000 DZD), `TRANSFER`, `CASH_OUT`, `CASH_IN` and `DEBIT`.
Missing, negative, non-numeric, boolean, zero, oversized or unknown inputs return HTTP 400 with an English error message.
Malformed JSON, oversized bodies and unknown routes return JSON errors. Internal details are not exposed.

**Test from PowerShell** (API running on port 5000):

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:5000/api/assess -Method Post -ContentType 'application/json' -Body '{"amount":95000,"type":"TRANSFER","oldbalanceOrg":100000,"oldbalanceDest":0}'
```

Expected decision: `VERIFY` with the default v3 engine (`REVIEW` with `QTRUST_ENGINE=legacy`).

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:5000/api/assess -Method Post -ContentType 'application/json' -Body '{"amount":850,"type":"PAYMENT","oldbalanceOrg":45000,"oldbalanceDest":0}'
```

Expected decision: `APPROVE`.

## 5. Tests

Run the full test suite from the project folder (engine v3, the default):

```powershell
.venv\Scripts\python -m pytest -q
```

Run it again with the legacy engine, so the legacy numbers in the API tests are checked too:

```powershell
$env:QTRUST_ENGINE="legacy"; .venv\Scripts\python -m pytest -q; Remove-Item Env:QTRUST_ENGINE
```

Check that all Python files compile:

```powershell
.venv\Scripts\python -m compileall -q -x "(\.venv|\.venv_train|__pycache__)" .
```

The suite covers:

- model loading and reference scores, policy boundaries (including BLOCK disabled), and decision-path arithmetic;
- API validation, error handling and English error messages;
- the analyst workflow: transitions, reasons, the Audit Trail and the absence of amounts or balances in it;
- UTF-8 and encoding checks: strict UTF-8 for every text file, no mojibake, no UTF-8 byte-order mark in Python sources,
  and no Arabic text in user-facing files or on any Streamlit page;
- browser-versus-Python scoring parity (requires Node.js; the test is skipped if Node.js is absent);
- every Streamlit page through `AppTest` (headless), including the QR Security Lab and an attack simulation run through it;
- the QR layer (`tests/test_qr.py`, `tests/test_qr_api.py`, `tests/test_qr_lab_page.py`): payload schema and strict
  rejection, canonical signing, Ed25519 verification, image limits, each integrity check, the decision precedence,
  end-to-end integration cases (valid QR with low and high AI risk, manipulation with low AI risk, expiry, malformed input),
  the endpoints, and regression that the AI score and threshold are unchanged.

Reproduce the QR evaluation (synthetic generated codes; separate from the AI metrics):

```powershell
.venv\Scripts\python tools\qr_evaluation.py
```

This writes `reports/qr_evaluation_report.json` and `docs/QR_EVALUATION.md`.

## 6. Reproducing the model and the evaluation

This is needed only to re-run training. Use a separate environment with the pinned versions in `requirements-training.txt`.
Python 3.13 is the version used for the shipped reproduction; other versions may change floating-point rounding.

```powershell
py -3.13 -m venv .venv_train
```

```powershell
.venv_train\Scripts\python -m pip install -r requirements-training.txt
```

```powershell
cd training
```

```powershell
..\.venv_train\Scripts\python qtrust_dz_simulator.py --rows 1000000 --fraud-rate 0.002 --seed 2026 --out data\qtrust_dz_synthetic.csv
```

The SHA-256 of the generated file must be `2176f3c3a168ce36e4a023146d6f2ceea7c5041c85407ae070fba7933db5e5fe`.

```powershell
..\.venv_train\Scripts\python train_student_dz.py --data data\qtrust_dz_synthetic.csv --out ..\reproduction\artifacts --dc-portable ..\reproduction\qtrust_student_d_c_portable.json
```

```powershell
cd ..
```

```powershell
.venv_train\Scripts\python training\evaluate_and_benchmark.py --data training\data\qtrust_dz_synthetic.csv --out reports
```

`training/data/` is git-ignored. Regenerating it needs only the Python standard library.
The shipped model file was checked against this procedure; see `AUDIT_REPORT.md`, section 3.

## 7. Project structure

| Path | Role |
|---|---|
| `streamlit_app.py`, `app_pages/`, `ui_common.py` | Streamlit platform: entry point, the nine pages and shared helpers |
| `app.py` | Flask API and the web page |
| `qtrust_portable.py` | Shared prediction engine: scoring, decision path and contributions |
| `qtrust_service.py` | Validation, three-level decision and explanation text |
| `qtrust_workflow.py` | Analyst review queue, dispositions and Audit Trail |
| `qr_payload.py`, `qr_crypto.py`, `qr_image.py`, `qr_issuer.py` | QR format, Ed25519 signing and verification, QR image generation and decoding |
| `qr_integrity.py`, `qr_decision.py`, `qr_pipeline.py`, `qr_scenarios.py`, `qr_api.py` | QR integrity checks, combined decision policy, unified pipeline, attack simulations, Flask blueprint |
| `merchant_registry.py`, `registry/merchants.json` | Fictional demonstration merchant registry (public keys only) |
| `app_pages/qr_lab.py` | QR Security Lab page |
| `tools/qr_evaluation.py` | Reproducible QR evaluation |
| `docs/` | Architecture, QR schema, cryptography, registry, decision policy, API, limitations, evaluation |
| `local_keys/` (created at first run) | Demonstration private keys. Never shipped or shared |
| `model/qtrust_student_dz_portable.json` | Trained decision tree (exported) |
| `model/decision_policy.json` | Thresholds and BLOCK status |
| `model/model_card.json`, `model/operating_points.json` | Metrics and alternative operating points |
| `reports/` | Evaluation report, false-positive analysis, benchmark, PR curve and confusion matrix |
| `training/` | Simulator, training, evaluation and benchmark scripts |
| `static/index.html`, `standalone_demo.html`, `build_standalone.py` | Browser page, offline demo and its build script |
| `static/site/` | Marketing and concept page (illustrative; not part of the model evaluation) |
| `tests/` | Automated tests and reference cases |
| `run_streamlit.bat`, `run_api.bat`, `run_windows.bat` | Windows launchers |
| `MODEL_CARD.md`, `AUDIT_REPORT.md`, `PHASE1_REPORT.md`, `CHECKSUMS.txt` | Documentation and fingerprints |

To start only the API, without Streamlit, run `run_api.bat`, or:

```powershell
.venv\Scripts\waitress-serve --host=127.0.0.1 --port=5000 app:app
```

## 8. Requirements before any real banking use

- Validate on real, de-identified institutional data, under an agreed data-protection basis.
- Define a cost model and validate BLOCK separately before enabling it.
- Add authentication, access control, persistent and tamper-evident audit storage, and production monitoring. **None of these is implemented in this prototype.**
- Keep the server on localhost or behind an authenticated gateway. Do not expose it publicly.
- Do not treat the Analyst Review Queue as a system of record: its contents live only in the browser session.
- For QR codes: replace the demonstration key handling with an HSM or managed KMS, use a trusted and governed merchant
  registry, add replay protection and transaction-level binding, and have the payment operator define the format.
  See [docs/CRYPTOGRAPHY.md](docs/CRYPTOGRAPHY.md) and [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
