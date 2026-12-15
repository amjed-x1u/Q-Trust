"""Q-TRUST v3 feature builder: one transaction -> the 22 model features, in model order.

Reproduces the Kaggle pipeline (cells 7 and 15). Every feature is known BEFORE the payment runs:
nothing uses the post-transaction balances, the sender's balance, account names or any fraud label.

Input (dict)
    type             one of CASH_IN, CASH_OUT, DEBIT, PAYMENT, TRANSFER
    amount           DZD, > 0
    oldbalanceDest   receiver balance before the payment, DZD, >= 0
    dest_is_merchant True when the receiver is a registered merchant
    hour             local hour in Algeria (0-23)
    dest_history     receiver's PAST activity, from receiver_history.ReceiverHistory:
                     prev_count, prev_amount_sum, steps_since_last (hours, -1 if none), count_last_24h
"""
import math
import struct

_F32 = struct.Struct("f")


def _f32(x):
    return _F32.unpack(_F32.pack(float(x)))[0]

TYPES = ("CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER")
BARIDPAY_MIN_DZD = 100.0
BARIDPAY_MAX_DZD = 500_000.0


def build_features(tx, type_median_amount):
    a = float(tx["amount"])
    d = float(tx["oldbalanceDest"])
    t = str(tx["type"])
    hour = int(tx["hour"])
    h = tx.get("dest_history") or {}
    prev_count = int(h.get("prev_count", 0))
    prev_sum = max(float(h.get("prev_amount_sum", 0.0)), 0.0)
    since_last = int(h.get("steps_since_last", -1))
    last_24h = int(h.get("count_last_24h", 0))

    if t not in TYPES:
        raise ValueError(f"unknown transaction type: {t}")
    if not 0 <= hour <= 23:
        raise ValueError("hour must be between 0 and 23")

    prev_mean = prev_sum / prev_count if prev_count > 0 else 0.0
    f = {
        "log_amount": math.log1p(a),
        "log_oldbalanceDest": math.log1p(d),
        "dest_balance_zero": float(d == 0),
        "amount_is_round_1000": float(round(a) % 1000 == 0 and a >= 1000),
        "amount_under_baridpay_min": float(a < BARIDPAY_MIN_DZD),
        "amount_over_baridpay_max": float(a > BARIDPAY_MAX_DZD),
        "dest_is_merchant": float(bool(tx.get("dest_is_merchant", False))),
    }
    for name in TYPES:
        f[f"type_{name}"] = float(t == name)
    f["is_transfer_or_cashout"] = float(t in ("TRANSFER", "CASH_OUT"))
    f["hour"] = float(hour)
    f["is_night"] = float(hour < 6)
    f["dest_prev_count"] = float(prev_count)
    f["dest_prev_amount_sum_log"] = math.log1p(prev_sum)
    f["amount_to_dest_prev_mean"] = a / max(prev_mean, 1e-9) if prev_count > 0 else -1.0
    f["dest_steps_since_last"] = float(since_last)
    f["dest_is_new"] = float(prev_count == 0)
    f["dest_count_last_24h"] = float(last_24h)
    # Training (Kaggle cell 15) rebuilt the amount from the float32 log_amount before dividing.
    # The same rounding is reproduced here so training and serving compute identical values.
    f["amount_to_type_median"] = math.expm1(_f32(math.log1p(a))) / float(type_median_amount[t])
    return f


def to_vector(features, feature_names):
    return [features[n] for n in feature_names]
