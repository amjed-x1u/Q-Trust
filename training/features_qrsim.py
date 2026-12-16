"""Pre-transaction features for QR-Sim DZ. Every value uses only what is known before the payment.

History features look at EARLIER transactions only (rows sorted by time; ties broken by file order).
"""
import numpy as np
import pandas as pd

DAY = 86400
QR_FEATURES = ["qr_signed", "qr_signature_valid", "qr_label_match"]
FEATURES = [
    "amount_log", "amount_to_category_median", "amount_to_balance", "amount_to_payer_mean",
    "payer_prev_count", "payer_tx_count_1h", "payer_tx_count_24h", "payer_minutes_since_last",
    "device_age_days", "device_new",
    "hour", "is_night", "is_weekend", "is_p2p",
    "receiver_registered_merchant", "receiver_account_age_log", "receiver_new_for_payer",
    "receiver_prev_count", "receiver_tx_count_24h", "receiver_new_payers_24h",
    "same_wilaya",
] + QR_FEATURES


def _windows(group, t, window_s):
    """For rows ordered by (group, t, row): position in group, count in [t - window, t] before the row."""
    n = len(group)
    row = np.arange(n)
    o = np.lexsort((row, t, group))
    g, tt = group[o].astype(np.int64), t[o].astype(np.int64)
    first = np.r_[True, g[1:] != g[:-1]]
    start = np.maximum.accumulate(np.where(first, np.arange(n), 0))
    key = g * (10 ** 9) + tt                      # t < 10^9 seconds
    inv = np.empty(n, np.int64); inv[o] = np.arange(n)
    out = {"order": o, "inv": inv, "first": first, "start": start, "t_sorted": tt}
    for name, w in window_s.items():
        out[name] = np.arange(n) - np.searchsorted(key, key - w, "left")
    return out


def build(df, category_median=None):
    df = df.sort_values(["t", "payer"], kind="mergesort").reset_index(drop=True)
    n = len(df)
    t = df.t.values.astype(np.int64)
    amount = df.amount.values
    X = pd.DataFrame(index=df.index)
    X["amount_log"] = np.log1p(amount)
    if category_median is None:
        category_median = df.groupby("category").amount.median().to_dict()
    X["amount_to_category_median"] = amount / df.category.map(category_median).values
    X["amount_to_balance"] = amount / np.maximum(df.payer_balance_before.values, 1.0)

    # payer history
    w = _windows(df.payer.values, t, {"c1h": 3600, "c24h": DAY})
    o, inv, first, start = w["order"], w["inv"], w["first"], w["start"]
    a = amount[o]
    prev_n = np.arange(n) - start
    cs = np.cumsum(a); prev_sum = cs - a - (cs[start] - a[start])
    X["payer_prev_count"] = prev_n[inv]
    X["amount_to_payer_mean"] = np.where(prev_n > 0, a / np.maximum(prev_sum / np.maximum(prev_n, 1), 1e-9), -1)[inv]
    X["payer_tx_count_1h"] = w["c1h"][inv]
    X["payer_tx_count_24h"] = w["c24h"][inv]
    ts = w["t_sorted"]
    X["payer_minutes_since_last"] = np.where(first, -1, (ts - np.r_[0, ts[:-1]]) / 60)[inv]

    # device: age since the device was first seen for this payer (main phone has its own age at day 0)
    dev_key = df.payer.values.astype(np.int64) * 4 + df.device.values
    wd = _windows(dev_key, t, {})
    first_seen = wd["t_sorted"][wd["start"]][wd["inv"]]
    age_new = (t - first_seen) / DAY
    X["device_age_days"] = np.where(df.device.values == 0, df.device_age0.values + t / DAY, age_new)
    X["device_new"] = X["device_age_days"] < 1

    ts_local = df.timestamp
    X["hour"] = ts_local.dt.hour.values
    X["is_night"] = X["hour"] < 6
    X["is_weekend"] = ts_local.dt.day_of_week.isin([4, 5]).values   # Friday and Saturday in Algeria
    X["is_p2p"] = df.is_p2p.values

    # receiver
    X["receiver_registered_merchant"] = df.receiver_registered_merchant.values
    X["receiver_account_age_log"] = np.log1p(df.receiver_account_age_days.values)
    pair = df.payer.values.astype(np.int64) * 10 ** 6 + df.receiver.values
    wp = _windows(pair, t, {})
    first_pair = wp["first"][wp["inv"]]
    X["receiver_new_for_payer"] = first_pair
    wr = _windows(df.receiver.values, t, {"c24h": DAY})
    X["receiver_prev_count"] = (np.arange(n) - wr["start"])[wr["inv"]]
    X["receiver_tx_count_24h"] = wr["c24h"][wr["inv"]]
    # new payers of this receiver in the last 24 h (first-ever payments from a payer), excluding the current row
    fp_sorted = first_pair[wr["order"]].astype(np.int64)
    cfp = np.cumsum(fp_sorted)
    lo = np.arange(n) - wr["c24h"]                      # first row inside the window
    before_window = np.where(lo > 0, cfp[np.maximum(lo - 1, 0)], 0)
    X["receiver_new_payers_24h"] = (cfp - fp_sorted - before_window)[wr["inv"]]
    X["same_wilaya"] = df.same_wilaya.values
    X["qr_signed"] = df.qr_signed.values
    X["qr_signature_valid"] = df.qr_valid.values
    X["qr_label_match"] = df.qr_label_match.values
    X = X[FEATURES].astype(np.float32)
    return df, X, category_median
