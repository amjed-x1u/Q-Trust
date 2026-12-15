# Release 1.4.0: engine v3

## New

- **Engine v3** (default): XGBoost trained on Kaggle on PaySim localized to DZD, 22 pre-transaction features,
  263 trees, served in pure Python (`qtrust_xgb.py`, `qtrust_features.py`, `qtrust_service_v3.py`).
  See [ENGINE_V3.md](ENGINE_V3.md).
- **Three decision levels**: APPROVE, VERIFY (customer confirmation), REVIEW (analyst). BLOCK stays disabled.
- **Receiver history** in SQLite with hashed identifiers (`receiver_history.py`).
- **Explanations in English, French and Arabic** (`i18n/`, `qtrust_i18n.py`); `?lang=` on `POST /api/assess`;
  language selector in the Streamlit sidebar; Arabic shown right-to-left.
- **Model v3 page** in Streamlit with the Kaggle evidence (split, thresholds, three-level results, SHAP, v2/v3 comparison).
- **QR pipeline**: the verified merchant becomes the receiver; the merchant signal is given only to a QR that passes
  every integrity check. The AI decision VERIFY maps to the combined VERIFY.
- **Engine switch**: `QTRUST_ENGINE=v3` (default) or `legacy`.

## Changed

- `POST /api/assess` with engine v3 requires `amount`, `type`, `oldbalanceDest`; optional `receiver_id`,
  `dest_is_merchant`, `hour`. `oldbalanceOrg` is still accepted and ignored, so old clients keep working.
- `GET /api/model-info` describes engine v3.
- The legacy model pages are titled "(legacy)".
- `.gitignore`: `local_keys/` and `data/receiver_history.sqlite`.

## Tests

- `tests/test_xgb_v3.py`: Kaggle parity on 500 golden cases, policy, validation, history, privacy, translations,
  QR combination, API.
- Streamlit tests run the v3 flow (REVIEW case, Arabic explanation, detail page, Model v3 page).
- Legacy-number API tests run with `QTRUST_ENGINE=legacy`; run the suite in both modes (see README).
- A flaky check in `test_qr_api.py` (random PNG base64 could contain "pem") was fixed.

## Not changed

- The QR format, keys, registry and integrity checks.
- The legacy Student DZ model files.
- The browser pages still embed the legacy model.
