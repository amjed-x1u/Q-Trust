# Limitations

Q-TRUST v1.3.0 is a research and student prototype. It must not be presented as production software, as
regulatory compliance, or as validated fraud prevention.

## Not claimed

* **No integration** with BaridiMob, BaridPay, Algérie Poste or any Algerian bank or payment operator.
* **No compliance** with Algerian banking regulation, certification, or any official QR standard. The QR format
  is this prototype's own (`QTRUST1`).
* **No real-world validation.** The AI model was trained on synthetic PaySim-structured data with DZD amounts
  calibrated on public Algerian aggregates. The QR evaluation uses generated test codes and simulated attacks.
  Neither is a measure of real-world fraud prevention.
* **Fictional merchants only.** Registry entries are not real businesses.

## Security

* **Key management is a demonstration.** Private keys are unencrypted files on the local disk (see
  [CRYPTOGRAPHY.md](CRYPTOGRAPHY.md)). Anyone with that folder can issue accepted QR codes.
* **The signature proves registry membership, not merchant identity.** A real deployment would need a trusted
  registry and a verified onboarding process.
* **Replay protection is partial.** A payment reference is single-use per merchant, and a repeat is refused with
  code REPLAY. This applies only when the caller supplies a payment reference and a reference store: the Customer
  page does this, and the API does it only with `consume_ref=true`. A QR checked without a reference, or a
  reference that is never consumed, can still be scanned again. The store is a local SQLite file, so it does not
  synchronise across servers. Payments are not executed here.
* **Limited tamper analysis.** The integrity checks detect the listed modifications. They do not evaluate
  other attack paths such as a fake merchant with a fake website, a physical sticker swap, or a compromised
  merchant device.
* **Upload handling.** Images are read in memory only, with size, type and pixel limits. The decoder library is a
  third-party dependency and has not been independently audited.
* **Web server.** The Flask API is for local use on `127.0.0.1`. It has no authentication, no rate limiting and no
  TLS. Do not expose it to a network.
* **Session storage.** Analyst cases and the audit trail live in Streamlit session state and are lost when the
  browser session ends.

## Model and data

* The default engine (v3, XGBoost) uses 22 features known before the payment: amount and type, receiver balance,
  whether the receiver is a merchant, time of day, and the receiver's transaction history. It has no device
  features and no sender history. The legacy engine (`QTRUST_ENGINE=legacy`) uses only the transaction type, amount
  and two balances.
* In the QR pipeline the AI step needs payer-side balances that a QR does not carry. These are supplied as demo
  inputs, so the AI result depends on the balances entered.
* The demonstration balances (`DEMO_PAYER_CONTEXT`) were chosen so that the model scores the demonstration payment
  as APPROVE. They illustrate the pipeline and are not representative of real accounts.
* The model's documented limitations (synthetic data, no real-world calibration) still apply. See `MODEL_CARD.md`.

## Engineering

* Analyst review integration with QR results is not complete: QR results are shown in the QR Security Lab but are not
  yet written to the review queue or the audit trail.
* The standalone HTML demo (`standalone_demo.html`) contains the AI scoring only, with no QR verification. This is
  deliberate: security logic is not duplicated in JavaScript. Use the Flask or Streamlit versions for QR checks.
* Windows is the tested platform. Other platforms are not tested.
* Interface and explanation text is available in English, French and Arabic. The Arabic and French text was
  written for this project and has not been reviewed by a professional translator.
