# Q-TRUST Phase 1: stabilisation report

Scope: baseline audit, text-encoding checks, analyst workflow hardening, regression tests.
Not in scope and not changed: the model (`model/`), thresholds, decision policy, API endpoint contracts and response fields.

Model integrity after the phase (SHA-256 compared with `CHECKSUMS.txt`):
- `model/qtrust_student_dz_portable.json`: `ecf44754…270d24`, unchanged
- `model/model_card.json`: `0658784d…9c12`, unchanged
- `model/operating_points.json`: `8891deee…1f40`, unchanged
- `model/decision_policy.json`: `cbfdb5a0…8304`, unchanged

## 1. Baseline

Before any change: `pytest -q` gave **57 passed** (11.97 s). `compileall` was clean for project files.

### 1.1 Findings

| # | Severity | File / function | Evidence | Correction | Status |
|---|---|---|---|---|---|
| W1 | High | `qtrust_workflow.apply_disposition` | Reproduced: a case set to Confirmed Fraud, then Legitimate, then Legitimate again was accepted. The case ended as Legitimate with 4 audit events. | Explicit transition table; final outcomes are terminal; repeated and conflicting actions rejected with no audit event. | Fixed |
| W2 | High | `qtrust_workflow.apply_disposition` | Reproduced: an unknown reference raised a bare `KeyError`. No reference format check. | Reference format validated; `UnknownCase` raised with a safe message. | Fixed |
| W3 | Medium | `qtrust_workflow` (status values) and `app_pages/review_queue.py` | Status identifiers were mixed: keys `CONFIRMED_FRAUD`, but stored labels `"Confirmed Fraud"`, and the page compared against literal label strings. | One canonical status key per state, with labels kept separate (`STATUS_LABELS`). | Fixed |
| W4 | Medium | `app_pages/review_queue.py` | OPEN and ESCALATED cases looked alike; a case awaiting first review and an escalated case had no distinct indicator. | Distinct badges: blue "Awaiting initial review", orange "Escalated (second review)". | Fixed |
| W5 | Medium | `qtrust_workflow.apply_disposition` and the review page | No way to record an analyst reason or note. | Optional reason (max 500 characters, no control characters, rejects 9+ digit runs that look like account or card numbers). Stored on the case and in the audit event. | Fixed |
| W6 | Medium | `qtrust_workflow.audit_entry` | Disposition events did not record the previous state, so the escalation path could not be reconstructed. | Audit events carry `from_status` and `to_status`; escalations are logged as `ESCALATED`, final outcomes as `DISPOSITION`. | Fixed |
| W7 | Medium | `app_pages/review_queue.py` | Buttons stayed enabled after an action, so a repeated click could re-apply a change. | Buttons disabled when the transition is not allowed. Errors are shown, not raised. | Fixed |
| W8 | Low | `qtrust_workflow.summary` | Field `reviewed_false_positive_rate` implied a measured model false-positive rate, but it is only the share of this session's analyst outcomes marked Legitimate. | Renamed `legitimate_share_of_final`, with a code comment saying what it is not. Not shown on any page. | Fixed |
| E1 | Info | All text files | Scanned every text file in the project and the uploaded D-C ZIP: all are valid UTF-8, with no mojibake signature (no BOM in Python sources, no non-ASCII in the `.bat` launchers). The Arabic validation messages, disclaimers and Flask JSON read correctly. | No replacement was made: nothing was corrupted, so blind replacement would only risk changing valid text. Regression tests added (`tests/test_encoding.py`). | Not reproduced; guarded |
| S1 | Low | `static/index.html` (`render`) | `innerHTML` is used for responses. The only dynamic values are server-computed numbers, fixed strings, and the server's error text, which contains no user input. | Not changed. Recommend an escape helper if a user-controlled field is ever rendered. | Open (informational) |
| V1 | Info | `app.py`, `app_pages/scan_analyze.py` | Flask and Streamlit both call `QTrustService.validate` and `assess`, so their validation and scoring match by construction. Existing tests cover both paths. | None needed. | Verified |
| L1 | Info | `qtrust_workflow.py` | Analyst state is held in `st.session_state` and is lost when the session ends. | Documented in the UI and README; no database added in this phase. | Known limitation |

## 2. Text encoding (Task B)

- No file in the project needed repair. The check covered Python, Markdown, JSON, HTML, text, CSV, batch and example files.
- The check is strict UTF-8 decoding, a mojibake signature scan (lead letters U+00D8, U+00D9, U+00C2, U+00C3 followed by a cp1252 symbol, the cp1252 sequence for dashes, U+FFFD), a BOM check for Python sources, and an ASCII check for `.bat` launchers.
- A negative control proves the detector flags Arabic that was decoded as cp1252.
- Flask JSON returns Arabic unescaped (`ensure_ascii=False`), and the error and model-info responses are checked.

Note: the corruption described in the request was not present in this copy. If it appears on another machine, send the file name and the viewer or editor used. That would indicate a display or file-transfer problem, not a source problem.

## 3. Analyst workflow (Task C)

### 3.1 Statuses and transition policy

| From | Allowed to |
|---|---|
| OPEN (Awaiting initial review) | CONFIRMED_FRAUD, LEGITIMATE, ESCALATED |
| ESCALATED (Escalated, second review) | CONFIRMED_FRAUD, LEGITIMATE |
| CONFIRMED_FRAUD | none (final) |
| LEGITIMATE | none (final) |

- Repeating the current status is rejected.
- Only analyst actions can change a status. The model decision (APPROVE, REVIEW, BLOCK) never sets confirmed fraud.
- A rejected change raises a `WorkflowError` subclass, writes no audit event, and changes no state.

### 3.2 Audit

Each accepted change appends exactly one event: `ASSESSED` at creation, `ESCALATED` for escalation, `DISPOSITION` for a final outcome. Each event carries `from_status`, `to_status` and `reason`. Amounts, balances and account identifiers are not stored; a test checks this.

### 3.3 Interface

- The review page shows each case's status, the reason box, and buttons that are disabled when the transition is not allowed.
- The risk assessment page shows the analyst status beside the model decision.
- The incident history table shows From status, To status and Analyst reason.

## 4. Tests

| Run | Result |
|---|---|
| Baseline (before changes) | 57 passed |
| After workflow and encoding changes | 239 passed |
| `compileall -q` (project files, venvs and training data excluded) | exit 0 |

New tests:
- `tests/test_workflow.py` (45 cases): full transition table (every from/to pair), malformed and unknown references, unknown actions, repeated and conflicting actions, escalation once only, reason validation and boundaries, audit fields and from/to, no amounts or balances in the audit, queue and summary.
- `tests/test_encoding.py` (142 cases): strict UTF-8 for every text file, mojibake scan per file, detector negative control, BOM, ASCII launchers, Arabic in service messages, Flask JSON encoding.
- `tests/test_streamlit_app.py` (+2 flows): escalation then final outcome through the page, including disabled buttons; final outcome removes the case and offers no further action.

## 5. Not verified or not done

- The review page was tested headlessly (Streamlit AppTest), not in a real browser in this phase.
- The model was not retrained, and no threshold or policy was changed. The false-positive analysis from Phase 0 still stands.
- Analyst state is still session-only. Persistence needs a storage design, which was out of scope.
- The earlier package `QTrust_Student_DZ_platform_1.2.0.zip` predates these changes and is kept unchanged. The updated package is `QTrust_Student_DZ_platform_1.2.1.zip` (58 files, about 445 KB, same exclusions: venvs, caches, `training/data`).

## 6. Commands

```powershell
cd "C:\Users\Dell\OneDrive\Desktop\QTrust_Site_StudentDZ_v1.1\qtrust_site"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q -x "(\.venv|\.venv_train|__pycache__)" .
```
