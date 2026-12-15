# Architecture (v1.3.0)

Q-TRUST is a research and student prototype for AI-assisted transaction risk assessment and QR payment
integrity checks, in an Algerian DZD context. It is not a production payment system and is not connected to
any bank, payment operator or official QR scheme.

## Components

```mermaid
flowchart LR
    subgraph Inputs
      IMG[QR image PNG/JPEG<br/>max 2 MB]
      TXT[QR text]
      FORM[Transaction form<br/>type, amount, balances]
    end
    subgraph QR integrity layer
      DEC[qr_image.decode_image<br/>zxing-cpp]
      PAY[qr_payload<br/>strict schema, canonical body]
      INT[qr_integrity.verify_qr<br/>9 independent checks]
      REG[(registry/merchants.json<br/>fictional merchants, public keys)]
      CRY[qr_crypto<br/>Ed25519 verify]
    end
    subgraph AI layer - unchanged
      SVC[qtrust_service.QTrustService<br/>validate, assess]
      MOD[(model/qtrust_student_dz_portable.json<br/>decision tree, unchanged)]
      POL[(model/decision_policy.json<br/>T_review, unchanged)]
    end
    DEC --> PAY --> INT
    INT --> CRY
    REG --> INT
    PAY --> TXT2[transaction extraction<br/>amount + type PAYMENT<br/>+ payer-side balances]
    FORM --> TXT2
    TXT2 --> SVC
    SVC --> MOD
    SVC --> POL
    INT --> COMB[qr_decision.combine<br/>APPROVE / VERIFY / REVIEW / HOLD]
    SVC --> COMB
    COMB --> UI[Streamlit: QR Security Lab, Scan & analyze, Review queue]
    COMB --> API[Flask: /api/qr/*, /api/assess]
```

| Module | Responsibility |
|---|---|
| `qr_payload.py` | Wire format `QTRUST1:`, strict parsing, schema validation, canonical body for signing |
| `qr_crypto.py` | Ed25519 key generation, signing and verification (`cryptography`) |
| `merchant_registry.py` | Local JSON registry of fictional merchants, status, keys; provisions test keys |
| `qr_issuer.py` | Signs payloads for active merchants (merchant-side demonstration) |
| `qr_image.py` | Generates QR PNGs (`qrcode`); decodes uploads (`zxing-cpp`) with size and type guards |
| `qr_integrity.py` | Runs the nine integrity checks, each with its own pass/fail code |
| `qr_decision.py` | Explicit precedence policy that combines QR integrity with the AI decision |
| `qr_pipeline.py` | The unified pipeline used by the API and the Streamlit lab |
| `qr_scenarios.py` | Attack simulations that modify genuinely signed payloads |
| `qr_api.py` | Flask blueprint `/api/qr/*` |
| `qtrust_service.py`, `qtrust_portable.py` | Existing AI engine (not modified in this release) |
| `app_pages/qr_lab.py` | QR Security Lab page |

## Design rules

1. **The AI model is not changed.** Its features, thresholds, policy and metrics stay as in v1.2.3. The QR layer
   never reads or edits them. A regression test checks that scores and thresholds are identical before and after
   a QR assessment.
2. **Integrity is not an AI feature.** Merchant, recipient, key and signature checks are deterministic code. They
   are not inputs to the tree model, and the model has no merchant or device history.
3. **No payload field is trusted before validation.** The payload is parsed and validated first. Its
   `"signed": true`-style claims do not exist: authenticity comes only from an Ed25519 check against the
   registered public key.
4. **Explicit combination.** The final response is the highest-severity recommendation of the sources
   (see [DECISION_POLICY.md](DECISION_POLICY.md)).
5. **HOLD is a recommendation.** Nothing in this prototype blocks a payment.

## Data flow for one QR

1. Decode the image (or take the pasted text). Limits: 2 MB, PNG or JPEG only, 6 million pixels, one code.
2. Parse the payload (schema version 1, all fields present, no unknown fields, no duplicate keys).
3. Run the integrity checks against the registry (merchant, status, recipient, merchant name, key, key status,
   signature, expiry).
4. Extract the transaction: amount and type `PAYMENT` come from the QR; the payer and recipient balances are
   supplied by the payer side. The QR does not contain account balances. If no balances are given, the AI step is
   skipped and the result says so.
5. Score with the unchanged AI engine.
6. Combine and recommend. Return every check, the AI result, the rule that set the response and the next steps.

## Persistence

* The registry is a JSON file (`registry/merchants.json`). Public keys are recorded after local provisioning.
* Private keys are PEM files in `local_keys/`. This folder is excluded from the release package and must not be
  committed or shared. See [CRYPTOGRAPHY.md](CRYPTOGRAPHY.md).
* Analyst cases remain in Streamlit session state, as before. QR results are not yet written to the review queue
  or the audit trail (see [LIMITATIONS.md](LIMITATIONS.md)).
