"""Unified QR pipeline:
    QR image or text -> decode -> payload validation -> merchant verification -> cryptographic verification
    -> payee and replay checks -> transaction extraction -> existing Student DZ AI scoring
    -> combined decision -> recommendation.

The AI model is the unchanged QTrustService (same engine as the API and the Streamlit pages).
The QR layer never modifies the model, its threshold, its features or the decision policy.

Transaction extraction
    Dynamic QR ("QTRUST1"):  amount (amt, DZD) from the payload, type = PAYMENT.
    Static sticker ("QTRUST1-S"): amount is the amount the payer typed (amount=...). The sticker has none.
    From the payer side:   payer_balance_dzd and recipient_balance_dzd. These are NOT in the QR,
                           because a QR payload does not carry account balances. The caller supplies
                           them (demo input in this prototype). Without them the AI step is skipped
                           and the response says so.
    The amount comes from an UNAUTHENTICATED payload until the integrity checks pass. The result
    reports the integrity level next to the AI result, so the two are never confused.
"""
import time
from datetime import datetime, timedelta, timezone

from qr_decision import combine
from qr_image import decode_image
from qr_integrity import verify_qr
from qr_issuer import format_amount
from qr_payload import QRError, decode_text, validate_payload
from qr_static import PAYMENT_REF, STATIC_PREFIX, parse_static
from qtrust_service import ValidationError

MAX_BALANCE_DZD = 100_000_000
ALGIERS = timezone(timedelta(hours=1))

# Demonstration payer-side context (fictional). With these balances the model gives APPROVE for a
# 850 DZD and a 17,000 DZD payment (probe run recorded in docs/QR_EVALUATION.md). They are chosen to make
# the QR integrity layer's job visible; they are not representative of real Algerian accounts.
DEMO_PAYER_CONTEXT = {"payer_balance_dzd": 200000.0, "recipient_balance_dzd": 5000.0}


def _now_seconds(now):
    return int(time.time() if now is None else now)


def _iso(ts):
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_transaction(amount, payer_context):
    """Build the AI transaction dict from an amount plus payer-side balances. (None, note) if unavailable."""
    if payer_context is None:
        return None, "Not run: no payer balances were supplied. The QR does not carry account balances."
    try:
        payer = float(payer_context["payer_balance_dzd"])
        recipient = float(payer_context["recipient_balance_dzd"])
    except (KeyError, TypeError, ValueError):
        return None, "Not run: payer and recipient balances must be numbers."
    if not all(0 <= v <= MAX_BALANCE_DZD for v in (payer, recipient)) or payer != payer or recipient != recipient:
        return None, "Not run: balances must be between 0 and 100,000,000 DZD."
    return {"amount": float(amount), "type": "PAYMENT",
            "oldbalanceOrg": payer, "oldbalanceDest": recipient}, None


def _parse_for_transaction(text, now_s):
    """Format-valid payload dict for either QR kind, or None."""
    try:
        if text.startswith(STATIC_PREFIX):
            return parse_static(text, now_s)
        return validate_payload(decode_text(text), now_s)
    except QRError:
        return None


def _engine_fields(service, transaction, payload, integrity, now_s):
    """Extra inputs for engine v3: receiver = the merchant in the QR, merchant flag only when the QR is VERIFIED.

    An unverified QR never earns the 'registered merchant' signal, so a forged QR cannot lower its own risk.
    The legacy engine ignores these fields.
    """
    if getattr(service, "engine", "legacy") != "v3":
        return transaction
    hour = datetime.fromtimestamp(now_s, tz=ALGIERS).hour
    return dict(transaction, receiver_id=payload["mid"], dest_is_merchant=integrity["level"] == "VERIFIED", hour=hour)


def assess_qr(service, registry, *, text=None, image_bytes=None, payer_context=None, now=None,
              scenario=None, amount=None, expected_merchant_id=None, payment_ref=None, ref_store=None,
              consume=False):
    """Run the full pipeline. Exactly one of `text` or `image_bytes` must be given.

    Payment options (all optional):
        amount                payer-typed amount in DZD. Used for a static sticker. Ignored for a dynamic
                              QR, whose amount is inside the signed payload.
        expected_merchant_id  merchant the payer intends to pay; a QR of another merchant is refused.
        payment_ref           payer-generated reference for this payment (static sticker).
        ref_store             replay_store.ReplayStore; a reference already used by the merchant is refused.
        consume               record the reference as used when the payment is fully verified.

    Returns a dict with: input, integrity, transaction, ai, combined, timing_ms, scenario.
    Raises QRError only for input problems (no QR could be read, or a payment option is malformed).
    """
    t0 = time.perf_counter()
    now_s = _now_seconds(now)
    timing = {}

    typed_amount = None
    if amount is not None:
        typed_amount = format_amount(amount)  # raises QRError(INVALID_FIELD) for unusable amounts
    if payment_ref is not None and (not isinstance(payment_ref, str) or not PAYMENT_REF.match(payment_ref)):
        raise QRError("INVALID_FIELD",
                      "The payment reference must be 6-40 characters of A-Z, a-z, 0-9 and '-'.")

    t = time.perf_counter()
    if image_bytes is not None:
        text = decode_image(image_bytes)
        input_kind = "image"
    elif text is not None:
        input_kind = "text"
    else:
        raise QRError("UNREADABLE", "No QR text or image was supplied.")
    timing["decode_ms"] = round((time.perf_counter() - t) * 1000, 3)
    qr_type = "static" if text.startswith(STATIC_PREFIX) else "dynamic"

    t = time.perf_counter()
    integrity = verify_qr(text, registry, now_s, expected_merchant_id=expected_merchant_id,
                          amount=typed_amount if qr_type == "static" else None,
                          payment_ref=payment_ref, ref_store=ref_store, consume=consume)
    timing["integrity_ms"] = round((time.perf_counter() - t) * 1000, 3)

    # Transaction extraction needs a format-valid payload. Re-parse here (cheap, strict).
    ai = None
    transaction = None
    ai_note = None
    payload = _parse_for_transaction(text, now_s)
    if payload is None:
        ai_note = "Not run: the QR is not a valid Q-TRUST payload, so no transaction can be extracted."
    else:
        if qr_type == "static":
            tx_amount = typed_amount
            if tx_amount is None:
                ai_note = "Not run: the payer has not entered an amount (static sticker)."
        else:
            tx_amount = payload["amt"]
        if tx_amount is not None:
            transaction, ai_note = _extract_transaction(tx_amount, payer_context)
        if transaction is not None:
            t = time.perf_counter()
            transaction = _engine_fields(service, transaction, payload, integrity, now_s)
            try:
                tx = service.validate(transaction)
            except ValidationError as e:
                tx = None
                ai_note = f"Not run: the transaction data failed the AI model's validation ({e})."
            if tx is not None:
                ai = service.assess(tx, now=now_s) if getattr(service, "engine", "legacy") == "v3" else service.assess(tx)
                timing["ai_ms"] = round((time.perf_counter() - t) * 1000, 3)
                transaction = tx
            else:
                transaction = None

    failure_message = None
    for check in integrity["checks"]:
        if check["status"] == "fail":
            failure_message = check["message"]
            break
    combined = combine(integrity["level"], integrity["failures"], ai, qr_message=failure_message)
    if ai_note and ai is None:
        combined["reasons"].append(ai_note)

    timing["total_ms"] = round((time.perf_counter() - t0) * 1000, 3)
    return {
        "input": {"kind": input_kind, "qr_type": qr_type, "scenario": scenario},
        "integrity": integrity,
        "transaction": transaction,
        "ai": _public_ai(ai),
        "combined": combined,
        "timing_ms": timing,
        "evaluated_at_utc": _iso(now_s),
        "disclaimer": ("Research prototype. Synthetic training data. The QR integrity check proves only that a "
                       "registered demonstration key signed the payload. It is not a bank or regulator check."),
    }


def _public_ai(ai):
    if ai is None:
        return None
    return {
        "risk_score": ai["risk_score"],
        "decision": ai["decision"],
        "threshold": ai["threshold"],
        "model_version": ai["model"]["version"],
        "explanation": ai["explanation"]["text"],
        "explanation_ar": ai["explanation"].get("text_ar"),
        "thresholds": ai.get("thresholds"),
        "latency_ms": ai["latency_ms"],
    }
