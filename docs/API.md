# API reference

Start the server (Windows, local only): `run_api.bat`, or `waitress-serve --host=127.0.0.1 --port=5000 app:app`.
All responses are JSON, UTF-8. Errors carry `error` (text) and, for QR routes, a stable `code`.

## Existing endpoints (unchanged behaviour)

| Method | Path | Notes |
|---|---|---|
| GET | `/` | Web page |
| GET | `/api/health` | Status and model version |
| GET | `/api/model-info` | Model card data, threshold, limitations |
| POST | `/api/assess` | Transaction risk assessment. Body limit 16 KB (returns 413 above it) |
| POST | `/assess` | Same as `/api/assess` (backward compatibility) |

## QR endpoints

| Method | Path | Body | Result |
|---|---|---|---|
| GET | `/api/qr/merchants` | — | Fictional merchants (public view, no key material) |
| GET | `/api/qr/merchants/<merchant_id>` | — | One merchant; 404 `UNKNOWN_MERCHANT` if not registered |
| POST | `/api/qr/generate` | `{merchant_id, amount, description?, ttl_seconds?}` | `qr_text`, `png_base64`, `payload` (public view). 400/404/409 with `code` |
| POST | `/api/qr/decode` | multipart `file` (PNG/JPEG, max 2 MB) | `qr_text`, `payload_readable`, `payload`. 413 `IMAGE_TOO_LARGE`, 422 `UNSUPPORTED_IMAGE` / `UNREADABLE` / `MULTIPLE_CODES` |
| POST | `/api/qr/verify` | `{qr_text}` | Integrity result: `level`, `checks`, `failures`, `payload` |
| POST | `/api/qr/assess` | JSON `{qr_text, payer_balance_dzd?, recipient_balance_dzd?}` **or** multipart `file` + balance fields | Unified pipeline result: `integrity`, `transaction`, `ai`, `combined`, `timing_ms` |
| GET | `/api/qr/scenarios` | — | Attack scenario catalogue |
| POST | `/api/qr/scenarios/<name>` | optional balances | Runs the simulation through the real pipeline |

Balances default to the documented demonstration context when omitted (`DEMO_PAYER_CONTEXT` in `qr_pipeline.py`).
Balances outside 0–100,000,000 DZD are rejected with 400.

Notes:

* `/api/qr/assess` returns 200 for a rejected QR, because a rejection is the explained result of an assessment.
  Input problems (unreadable image, malformed request) return 4xx.
* Private keys are never returned. Signatures appear only as a 10-character prefix.
* The JSON body limit of 16 KB applies to the JSON endpoints. The global request limit is 3 MB, to allow image upload.
  A chunked request without `Content-Length` is limited only by the global 3 MB cap.

## Example

```powershell
curl.exe -s -X POST http://127.0.0.1:5000/api/qr/scenarios/amount_manipulation -H "Content-Type: application/json" -d "{}"
```

Expected: `integrity.level` is `CRITICAL`, `ai.decision` is `APPROVE`, `combined.action` is `HOLD`.
