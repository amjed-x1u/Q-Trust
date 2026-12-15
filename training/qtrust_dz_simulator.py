# qtrust_dz_simulator.py
# Synthetic transaction generator: PaySim column structure, amounts in DZD,
# calibrated on PUBLIC ALGERIAN AGGREGATES (not on real Algerian transactions).
#
# Output is SYNTHETIC. It is not Algerian transaction data and must never be
# described as real. Every value marked ASSUMPTION is a guess to be revised.
#
# Usage:
#   python qtrust_dz_simulator.py --rows 200000 --fraud-rate 0.002 --seed 2026 --out qtrust_dz_synthetic.csv

import argparse, csv, json, math, random
from collections import Counter

# ---------------------------------------------------------------------------
# 1. CALIBRATION TABLE (source for every number, or ASSUMPTION)
# ---------------------------------------------------------------------------
CALIB = {
    # Radio Algerie / GIE Monetique, 18 Feb 2026: intra-bank QR payments in 2025
    # = 69.3 million operations for 57.3 billion DA -> mean ~827 DA per QR payment.
    # (computed: 57.3e9 / 69.3e6). Verify the unit "milliards de DA" on the source page.
    "qr_payment_mean_dzd": 57.3e9 / 69.3e6,
    # Algerie Eco, 25 Aug 2025: BaridPay minimum payment = 100 DA.
    "qr_min_dzd": 100.0,
    # Algerie 360 / Observalgerie, 28 Jun 2025: QR daily ceiling = 500,000 DA.
    "qr_daily_max_dzd": 500_000.0,

    # ---- ASSUMPTIONS (no public Algerian source found) ----
    "p2p_transfer_mean_dzd": 8_000.0,       # ASSUMPTION
    "cash_out_mean_dzd": 12_000.0,          # ASSUMPTION
    "cash_in_mean_dzd": 20_000.0,           # ASSUMPTION
    "bill_debit_mean_dzd": 3_500.0,         # ASSUMPTION (utility / public-service bills)
    "account_balance_median_dzd": 45_000.0, # ASSUMPTION
    "type_mix": {                           # ASSUMPTION
        "PAYMENT": 0.45,   # QR merchant payment (BaridPay / interbank QR)
        "TRANSFER": 0.20,  # P2P transfer
        "CASH_OUT": 0.15,  # ATM / post-office withdrawal
        "CASH_IN": 0.12,   # deposit
        "DEBIT": 0.08,     # bill payment
    },
}

STEPS = 744  # same horizon as PaySim: 744 hourly steps = 31 days

COLS = ["step", "type", "amount", "nameOrig", "oldbalanceOrg", "newbalanceOrig",
        "nameDest", "oldbalanceDest", "newbalanceDest", "isFraud", "isFlaggedFraud"]
OUTFLOW = {"PAYMENT", "TRANSFER", "CASH_OUT", "DEBIT"}

# Fraud scenarios (ASSUMPTION: plausible QR/mobile fraud patterns, not measured).
# Deliberately NOT always a full drain, so a model cannot learn only the PaySim artifact.
FRAUD_SCENARIOS = {
    "account_takeover": 0.35,   # stolen credentials: 40%-100% of balance moved to a mule
    "qr_swap": 0.30,            # merchant QR replaced: payment lands in a personal C-account
    "social_engineering": 0.25, # victim persuaded to transfer to a new account
    "mule_cash_out": 0.10,      # mule withdraws received funds
}


def lognormal_with_mean(rng, mean, sigma):
    mu = math.log(mean) - sigma ** 2 / 2
    return rng.lognormvariate(mu, sigma)


def clip(x, lo, hi):
    return max(lo, min(hi, x))


def account_id(rng, prefix):
    return f"{prefix}{rng.randint(10**9, 10**10 - 1)}"


def hour_weight(step):
    h = step % 24
    return 0.15 if h < 7 else (1.0 if 9 <= h <= 21 else 0.5)  # ASSUMPTION: daytime activity


def legit_row(rng, step):
    t = rng.choices(list(CALIB["type_mix"]), list(CALIB["type_mix"].values()))[0]
    bal = clip(lognormal_with_mean(rng, CALIB["account_balance_median_dzd"] * 1.4, 1.0), 0, 5_000_000)
    if t == "PAYMENT":
        amt = clip(lognormal_with_mean(rng, CALIB["qr_payment_mean_dzd"], 1.0),
                   CALIB["qr_min_dzd"], CALIB["qr_daily_max_dzd"])
        dest, old_dest = account_id(rng, "M"), 0.0
    elif t == "TRANSFER":
        amt = lognormal_with_mean(rng, CALIB["p2p_transfer_mean_dzd"], 1.0)
        dest, old_dest = account_id(rng, "C"), clip(lognormal_with_mean(rng, 60_000, 1.0), 0, 5e6)
    elif t == "CASH_OUT":
        amt = lognormal_with_mean(rng, CALIB["cash_out_mean_dzd"], 0.8)
        dest, old_dest = account_id(rng, "C"), clip(lognormal_with_mean(rng, 300_000, 0.6), 0, 5e6)
    elif t == "CASH_IN":
        amt = lognormal_with_mean(rng, CALIB["cash_in_mean_dzd"], 0.9)
        dest, old_dest = account_id(rng, "C"), clip(lognormal_with_mean(rng, 300_000, 0.6), 0, 5e6)
    else:  # DEBIT
        amt = lognormal_with_mean(rng, CALIB["bill_debit_mean_dzd"], 0.7)
        dest, old_dest = account_id(rng, "M"), 0.0

    if t in OUTFLOW:
        amt = min(amt, bal) if rng.random() > 0.01 else amt  # ~1% overdraft attempts (ASSUMPTION)
    amt = round(max(amt, 1.0), 2)
    return t, amt, round(bal, 2), dest, round(old_dest, 2)


def fraud_row(rng, step):
    scen = rng.choices(list(FRAUD_SCENARIOS), list(FRAUD_SCENARIOS.values()))[0]
    bal = clip(lognormal_with_mean(rng, 120_000, 0.9), 2_000, 5_000_000)
    dest = account_id(rng, "C")
    old_dest = 0.0 if rng.random() < 0.7 else round(rng.uniform(0, 3_000), 2)  # new / near-empty mule
    if scen == "account_takeover":
        t, amt = "TRANSFER", bal * rng.uniform(0.4, 1.0)
    elif scen == "qr_swap":
        t = "PAYMENT"
        amt = clip(lognormal_with_mean(rng, CALIB["qr_payment_mean_dzd"] * 6, 0.9),
                   CALIB["qr_min_dzd"], min(bal, CALIB["qr_daily_max_dzd"]))
    elif scen == "social_engineering":
        t, amt = "TRANSFER", min(bal, lognormal_with_mean(rng, 40_000, 0.8))
    else:
        t, amt = "CASH_OUT", bal * rng.uniform(0.7, 1.0)
        old_dest = round(clip(lognormal_with_mean(rng, 300_000, 0.6), 0, 5e6), 2)
    return t, round(min(amt, bal), 2), round(bal, 2), dest, old_dest, scen


def generate(rows, fraud_rate, seed):
    rng = random.Random(seed)
    weights = [hour_weight(s) for s in range(1, STEPS + 1)]
    out, scen_count = [], Counter()
    for _ in range(rows):
        step = rng.choices(range(1, STEPS + 1), weights)[0]
        if rng.random() < fraud_rate:
            t, amt, bal, dest, old_dest, scen = fraud_row(rng, step)
            fraud = 1
            scen_count[scen] += 1
        else:
            t, amt, bal, dest, old_dest = legit_row(rng, step)
            fraud = 0
            scen = "legit"
        if t in OUTFLOW:
            new_org = round(max(bal - amt, 0.0), 2)
        else:
            new_org = round(bal + amt, 2)
        if dest.startswith("M"):
            new_dest = 0.0  # merchant balances hidden, as in PaySim
        elif t == "CASH_IN":
            new_dest = round(max(old_dest - amt, 0.0), 2)
        else:
            new_dest = round(old_dest + amt, 2)
        out.append({"_scenario": scen if fraud else "legit", "step": step, "type": t, "amount": amt, "nameOrig": account_id(rng, "C"),
                    "oldbalanceOrg": bal, "newbalanceOrig": new_org, "nameDest": dest,
                    "oldbalanceDest": old_dest, "newbalanceDest": new_dest,
                    "isFraud": fraud, "isFlaggedFraud": 0})
    out.sort(key=lambda r: r["step"])
    return out, scen_count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=200_000)
    ap.add_argument("--fraud-rate", type=float, default=0.002)  # ASSUMPTION: no public Algerian fraud rate
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default="qtrust_dz_synthetic.csv")
    a = ap.parse_args()

    rows, scen = generate(a.rows, a.fraud_rate, a.seed)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    # Sidecar: scenario label per row, same order. For evaluation only, never a model input.
    with open(a.out.replace(".csv", "_scenarios.csv"), "w", newline="", encoding="utf-8") as f:
        f.write("scenario\n")
        f.writelines(r["_scenario"] + "\n" for r in rows)

    frauds = [r for r in rows if r["isFraud"]]
    drains = sum(1 for r in frauds if abs(r["amount"] - r["oldbalanceOrg"]) < 0.01)
    meta = {
        "dataset": "Q-TRUST DZ synthetic (PaySim structure)",
        "status": "SYNTHETIC - not real, not Algerian transaction data",
        "rows": len(rows), "frauds": len(frauds),
        "fraud_rate_observed": round(len(frauds) / len(rows), 5),
        "type_counts": dict(Counter(r["type"] for r in rows)),
        "fraud_by_type": dict(Counter(r["type"] for r in frauds)),
        "fraud_scenarios": dict(scen),
        "fraud_full_drain_share": round(drains / max(len(frauds), 1), 4),
        "payment_mean_dzd": round(sum(r["amount"] for r in rows if r["type"] == "PAYMENT" and not r["isFraud"])
                                  / max(1, sum(1 for r in rows if r["type"] == "PAYMENT" and not r["isFraud"])), 2),
        "seed": a.seed, "calibration": CALIB, "fraud_scenario_weights": FRAUD_SCENARIOS,
    }
    with open(a.out.replace(".csv", "_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(json.dumps({k: meta[k] for k in meta if k not in ("calibration", "fraud_scenario_weights")}, indent=2))


if __name__ == "__main__":
    main()
