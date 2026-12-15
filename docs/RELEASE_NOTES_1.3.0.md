# Release notes: Q-TRUST Student DZ 1.3.0 (prototype)

Package: `QTrust_Student_DZ_platform_1.3.0.zip`, top folder `qtrust_site/`. Release 1.2.3 is kept unchanged.

## What is new

* **QR integrity layer.** Q-TRUST's own signed QR format (`QTRUST1`), strict schema validation, canonical signing and
  Ed25519 verification with demonstration test keys. See [QR_PAYLOAD_SCHEMA.md](QR_PAYLOAD_SCHEMA.md) and [CRYPTOGRAPHY.md](CRYPTOGRAPHY.md).
* **Local merchant registry** of fictional merchants with active, inactive and revoked states, and per-key status.
  See [MERCHANT_REGISTRY.md](MERCHANT_REGISTRY.md).
* **Real QR decoding** of uploaded PNG and JPEG images (max 2 MB, one code per image), with zxing-cpp.
* **Unified pipeline and combined decision** APPROVE / VERIFY / REVIEW / HOLD. HOLD is a recommendation only.
  See [DECISION_POLICY.md](DECISION_POLICY.md).
* **Attack simulations** that modify genuinely signed test payloads and run them through the real pipeline.
* **Flask endpoints** under `/api/qr/*`. Existing endpoints keep their behaviour. See [API.md](API.md).
* **QR Security Lab** page in Streamlit (ten pages in total).
* **Reproducible QR evaluation** (`tools/qr_evaluation.py`), kept separate from the AI metrics.
* **Documentation**: architecture (with diagram), payload schema, cryptography and key handling, registry, decision policy,
  API, testing record, limitations, evaluation.

## What did not change

* The AI model, its features, thresholds, decision policy and evaluation metrics. Their files match the 1.2.3 SHA-256 values.
* BLOCK remains disabled. No threshold was changed.
* No new AI features. Merchant, key and signature checks are not inputs to the model.

## Changes to existing files

* `app.py`: registers the QR blueprint and provisions demonstration keys at start. The global request cap rose from 16 KB to 3 MB
  for image uploads; `/api/assess` keeps its 16 KB limit explicitly.
* `streamlit_app.py`: adds the QR Security Lab page to navigation.
* `requirements.txt`: adds `qrcode[pil]`, `zxing-cpp` and `cryptography`.
* `.streamlit/config.toml`: upload limit 3 MB.
* `README.md`: updated for 1.3.0.
* `static/site/index.html`: the concept page now says the real signature check is in the QR Lab. Its web demo still
  simulates the check, as stated on the page.

## Known gaps

* QR results are not yet written to the analyst review queue or the audit trail. Only the QR Security Lab shows them.
* The standalone HTML demo has no QR features (deliberately, to avoid duplicating security logic in JavaScript).
* Demonstration private keys are stored unencrypted in `local_keys/` on the machine that runs the app. Not for real use.
* No replay protection, no authentication on the API, no TLS. Local use only.
* Balances used for the AI step are supplied by the user, because a QR does not carry them.

## Upgrade notes

* Install the new requirements: `.venv\Scripts\python -m pip install -r requirements.txt`.
* On first start the app creates `local_keys/` and writes public keys into `registry/merchants.json`.
  Keep `local_keys/` private and do not copy it into a shared package.
