"""Write tests/fixtures/qrsim_parity.csv: the first N time-ordered payments of QR-Sim DZ, with the raw inputs,
the 24 training features and the xgboost score (best iteration).

The serving code (qtrust/engine.py + qtrust/features.py + qtrust/history.py) is replayed on these rows in tests.
Its features and scores must match the fixture. A prefix is exact: every history feature looks only backwards.

Usage: .venv\\Scripts\\python.exe training\\make_parity_fixture.py --raw path\\to\\qrsim_dz_raw.parquet
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "training"))
from features_qrsim import build  # noqa: E402

OFFSET = 1735686000  # 2025-01-01 00:00 Algiers, as Unix seconds (training t = seconds from that moment)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--rows", type=int, default=1500)
    ap.add_argument("--out", default=os.path.join(ROOT, "tests", "fixtures", "qrsim_parity.csv"))
    args = ap.parse_args()
    meta = json.load(open(os.path.join(ROOT, "model", "qrsim_xgb_meta.json"), encoding="utf-8"))
    raw = pd.read_parquet(args.raw)
    day = raw.t.values // 86400
    tr_raw = raw[day <= 62]
    cat_med = tr_raw[tr_raw.isFraud == 0].groupby("category").amount.median().to_dict()
    df, X, _ = build(raw, cat_med)
    feats = meta["features"]
    booster = xgb.Booster()
    booster.load_model(os.path.join(ROOT, "model", "qrsim_xgb.json"))
    n = args.rows
    dm = xgb.DMatrix(X[feats].values[:n], feature_names=feats)
    score = booster.predict(dm, iteration_range=(0, int(meta["best_iteration"]) + 1))
    head = df.iloc[:n]
    out = pd.DataFrame({
        "t_epoch": head.t.values.astype(np.int64) + OFFSET,
        "amount": head.amount.values, "category": head.category.values,
        "payer_id": head.payer.astype(str).values, "receiver_id": head.receiver.astype(str).values,
        "device_id": head.device.astype(int).astype(str).values,
        # the device signal reports the main phone's age; a new phone reports 0 at first sight
        "device_age_days": np.where(head.device.values == 0, head.device_age0.values + head.t.values / 86400, 0.0),
        "payer_balance_dzd": head.payer_balance_before.values,
        "payer_wilaya": 16, "receiver_wilaya": np.where(head.same_wilaya.values, 16, 17),
        "is_p2p": head.is_p2p.values.astype(int), "receiver_registered_merchant":
        head.receiver_registered_merchant.values.astype(int), "receiver_account_age_days":
        head.receiver_account_age_days.values, "qr_signed": head.qr_signed.values.astype(int),
        "qr_signature_valid": head.qr_valid.values.astype(int), "qr_label_match": head.qr_label_match.values.astype(int),
        "scenario": head.scenario.values, "isFraud": head.isFraud.values.astype(int),
    })
    for f in feats:
        out[f"f_{f}"] = X[f].values[:n]
    out["xgb_score"] = score
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    out.to_csv(args.out, index=False, float_format="%.9g")
    print("wrote", args.out, len(out), "rows; frauds", int(out.isFraud.sum()))


if __name__ == "__main__":
    main()
