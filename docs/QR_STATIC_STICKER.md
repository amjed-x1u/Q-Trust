# Static sticker (QTRUST1-S) and payment checks

Status: research prototype. All merchants are fictional. This is the prototype's own format, not a
banking or EMVCo standard.

## Problem

A printed merchant QR can be swapped. Two cases matter for the payer:

1. **Sticker swap:** a genuine, signed QR of another registered merchant is placed on the stall the
   payer intends to pay. The signature is valid, so a QR check alone reports VERIFIED.
2. **Replay:** a genuine QR, or a payment reference, is presented or paid a second time.

## What was added

| Part | Module | Effect |
|------|--------|--------|
| Static sticker format `QTRUST1-S:` | `qr_static.py` | No amount and no reference inside. Signed with `typ: "S"`. Validity up to 365 days. |
| Payee check (`beneficiary`) | `qr_integrity.py` | With `expected_merchant_id`, a QR of any other merchant fails: `BENEFICIARY_MISMATCH` (critical, HOLD). |
| Payment details (`payment_details`) | `qr_integrity.py` | A static sticker needs the payer's amount and a `payment_ref`. Missing details give level INCOMPLETE (VERIFY). |
| Single-use references (`replay`) | `replay_store.py`, `qr_integrity.py` | A `(merchant, reference)` pair used by a fully verified payment is refused next time: `REPLAY` (critical, HOLD). |
| Scenarios | `qr_scenarios.py` | `sticker_swap` and `replayed_qr`, run in the QR Security Lab and through the API. |

## Rules

- A reference is consumed only when `consume` is set and the result is VERIFIED. Failed, expired or
  incomplete checks never consume a reference.
- The same reference may be used for different merchants (the pair is the key).
- The payer's amount is used for the AI step only for a static sticker. For a dynamic QR the amount
  inside the signed payload is used, and any typed amount is ignored.
- Decisions: `BENEFICIARY_MISMATCH` and `REPLAY` are critical, so they give HOLD, the same as a bad signature.
  INCOMPLETE gives VERIFY. Nothing is blocked by the prototype.

## What this does not prove

A VERIFIED sticker proves that a registered demonstration key signed it, that the merchant and
recipient match the registry, and (with `expected_merchant_id`) that it is the merchant the payer
expected. It does not prove the merchant is honest, the shop is genuine, or the transaction is safe.

The reference store is a local SQLite file (`data/qr_refs.sqlite`, gitignored). It is a demonstration
store, not a production ledger.

## API

- `POST /api/qr/generate` with `"static": true` issues a sticker (no `amount`).
- `POST /api/qr/assess` accepts optional `expected_merchant_id`, `amount` (static only), `payment_ref`
  (static only) and `consume_ref` (true records a fully verified reference).
