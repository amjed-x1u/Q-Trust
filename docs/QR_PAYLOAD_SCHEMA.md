# QR payload schema, version 1 (`QTRUST1`)

This is the prototype's own documented format. It is **not** an official Algerian banking, national or
EMVCo QR standard, and it is not a payment instrument.

## Wire format

```
QR text = "QTRUST1:" + base64url( UTF-8 JSON object, no padding )
```

The text is at most 1,200 characters. Anything else is rejected as `MALFORMED` or `UNSUPPORTED_VERSION`.

## Fields

| Field | Type | Required | Rule |
|---|---|---|---|
| `v` | integer | yes | Must be `1`. Other values: `UNSUPPORTED_VERSION`. |
| `mid` | string | yes | Merchant ID, 3–32 characters of `A-Z 0-9 -`, starting with a letter or digit. |
| `mnm` | string | yes | Merchant display name, 1–80 characters, no control characters. |
| `rcv` | string | yes | Recipient account identifier, 4–32 characters of `A-Z 0-9 -`. Demo identifiers only. |
| `amt` | string | yes | Amount in DZD, exactly two decimals, e.g. `"850.00"`, between 100 and 500,000 (the existing QR limits). |
| `cur` | string | yes | Must be `"DZD"`. |
| `ref` | string | yes | Transaction reference, 6–40 characters of `A-Z a-z 0-9 -`. |
| `iat` | integer | yes | Issue time, Unix seconds (UTC). Must not be more than 300 s in the future. |
| `exp` | integer | yes | Expiry, Unix seconds (UTC). Must be later than `iat`, and at most 86,400 s after it. |
| `kid` | string | yes | Key identifier, 1–32 characters of `a-z 0-9 -`. |
| `dsc` | string | no | Description, at most 60 characters, no control characters. |
| `sig` | string | yes | Ed25519 signature: 86 base64url characters (64 bytes). |

Any field not listed is rejected (`INVALID_FIELD`). A duplicate JSON key is rejected (`MALFORMED`).

## Canonical body (what is signed)

The signed bytes are the JSON object of every field **except `sig`**, serialized with:

* keys sorted,
* separators `,` and `:` (no spaces),
* `ensure_ascii=False`, encoded as UTF-8.

Changing any signed field changes these bytes, so the signature no longer verifies. This is tested
(`test_round_trip_and_canonical_body_is_stable`, the cryptographic and tampering tests).

## Example (illustrative, the `sig` value is shortened)

Body to be signed:

```json
{"amt":"850.00","cur":"DZD","iat":1797000000,"exp":1797000900,"kid":"demo-k1",
 "mid":"MER-DZ-0001","mnm":"Épicerie Démo Alger (fictive)","ref":"QT1A2B3C4D5E",
 "rcv":"DEMO-ACC-0001","v":1}
```

## Failure codes

| Code | Meaning |
|---|---|
| `MALFORMED` | Not a Q-TRUST payload, not base64url, not JSON, duplicate keys, or not an object |
| `UNSUPPORTED_VERSION` | Prefix or `v` is not supported |
| `MISSING_FIELD` | A required field is absent (the field names are listed) |
| `INVALID_FIELD` | Unexpected field, wrong type, out-of-range or malformed value |
| `UNKNOWN_MERCHANT`, `MERCHANT_INACTIVE`, `MERCHANT_REVOKED`, `RECIPIENT_MISMATCH`, `MERCHANT_NAME_MISMATCH`, `UNKNOWN_KEY`, `REVOKED_KEY`, `INVALID_SIGNATURE`, `KEY_NOT_PROVISIONED` | Integrity failures (see [CRYPTOGRAPHY.md](CRYPTOGRAPHY.md)) |
| `EXPIRED` | Signature valid, validity window ended |

## Privacy

The payload carries only what a payment request needs: merchant identity, a demo recipient identifier, the
amount, a reference and times. It must not contain card numbers, national IDs, phone numbers or real account
numbers. The API returns a public view with the signature shortened to a prefix. Logs contain no payloads and
no amounts.
