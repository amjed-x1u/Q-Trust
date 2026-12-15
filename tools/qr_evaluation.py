"""Reproducible QR evaluation: decode, signature verification, tamper detection, invalid-payload rejection,
false rejections on valid generated cases, and latency.

Run from the project folder:   .venv\\Scripts\\python.exe tools\\qr_evaluation.py
Outputs:  reports/qr_evaluation_report.json  (machine-readable)
          docs/QR_EVALUATION.md              (human-readable, regenerated each run)

This evaluates the QR INTEGRITY layer on SYNTHETIC, generated test QR codes only. It is kept separate from
the AI model's metrics (reports/evaluation_report.json) and is NOT a measure of real-world performance
on Algerian payments, real merchants, or real attacks.
"""
import json
import os
import random
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from merchant_registry import DEFAULT_KEY_DIR, DEFAULT_REGISTRY_PATH, MerchantRegistry, provision_demo_keys  # noqa: E402
from qr_image import decode_image, generate_png  # noqa: E402
from qr_integrity import verify_qr  # noqa: E402
from qr_issuer import issue_payload  # noqa: E402
from qr_pipeline import DEMO_PAYER_CONTEXT, assess_qr  # noqa: E402
from qr_scenarios import SCENARIO_IDS, build_scenario  # noqa: E402
from qtrust_service import QTrustService  # noqa: E402
from qtrust_portable import DEFAULT_MODEL_PATH, DEFAULT_POLICY_PATH  # noqa: E402
import json as _json  # noqa: E402

SEED = 20261214
VALID_CASES = 200
TAMPER_PER_SCENARIO = 25
INVALID_CASES = 200
ACTIVE_MERCHANTS = ["MER-DZ-0001", "MER-DZ-0002", "MER-DZ-0005"]

# Expected outcome per attack: the integrity level the design requires.
EXPECTED_LEVEL = {
    "recipient_substitution": "CRITICAL", "amount_manipulation": "CRITICAL",
    "merchant_id_manipulation": "CRITICAL", "invalid_signature": "CRITICAL",
    "unknown_merchant": "CRITICAL", "inactive_merchant": "CRITICAL", "revoked_key": "CRITICAL",
    "expired": "EXPIRED", "malformed": "UNVERIFIED",
}


def pct(n, d):
    return round(100.0 * n / d, 2) if d else None


def p(values, q):
    if not values:
        return None
    s = sorted(values)
    k = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return round(s[k], 3)


def main():
    random.seed(SEED)
    registry = MerchantRegistry(DEFAULT_REGISTRY_PATH)
    provision_demo_keys(registry, DEFAULT_KEY_DIR)
    now = int(time.time())
    service = QTrustService(DEFAULT_MODEL_PATH, policy_path=DEFAULT_POLICY_PATH,
                            card=_json.load(open(os.path.join(ROOT, "model", "model_card.json"), encoding="utf-8")))

    # 1. Valid generated QR codes: issue, render PNG, decode, verify
    gen_ok = dec_ok = ver_ok = 0
    verify_ms, pipeline_ms, png_sizes = [], [], []
    false_rejections = []
    valid_texts = []
    for i in range(VALID_CASES):
        mid = ACTIVE_MERCHANTS[i % len(ACTIVE_MERCHANTS)]
        amount = round(random.uniform(100, 120000), 2)
        try:
            _, text = issue_payload(registry, mid, amount, now=now, ttl_seconds=900, key_dir=DEFAULT_KEY_DIR)
            gen_ok += 1
        except Exception:  # counted as generation failure, not as a verification result
            continue
        valid_texts.append((mid, amount, text))
        png = generate_png(text)
        png_sizes.append(len(png))
        try:
            decoded = decode_image(png)
            dec_ok += decoded == text
        except Exception:
            decoded = None
        t = time.perf_counter()
        res = verify_qr(text, registry, now)
        verify_ms.append((time.perf_counter() - t) * 1000)
        if res["level"] == "VERIFIED":
            ver_ok += 1
        else:
            false_rejections.append({"merchant": mid, "level": res["level"], "failures": res["failures"]})

    # 2. Full pipeline latency on the same valid codes (payer context supplied)
    for mid, amount, text in valid_texts[:VALID_CASES]:
        t = time.perf_counter()
        assess_qr(service, registry, text=text, payer_context=DEMO_PAYER_CONTEXT, now=now)
        pipeline_ms.append((time.perf_counter() - t) * 1000)

    # 3. Controlled attacks: each scenario repeated with fresh payloads
    tamper = {}
    total_t = total_d = 0
    for name in SCENARIO_IDS:
        detected = 0
        levels = {}
        for _ in range(TAMPER_PER_SCENARIO):
            amount = round(random.uniform(100, 120000), 2)
            text, _ = build_scenario(name, registry, now, amount=amount, key_dir=DEFAULT_KEY_DIR)
            res = verify_qr(text, registry, now)
            levels[res["level"]] = levels.get(res["level"], 0) + 1
            if name == "valid":
                continue
            expected = EXPECTED_LEVEL[name]
            if res["level"] == expected:
                detected += 1
        if name != "valid":
            tamper[name] = {"cases": TAMPER_PER_SCENARIO, "detected_as_expected": detected,
                            "detection_rate_pct": pct(detected, TAMPER_PER_SCENARIO),
                            "integrity_levels": levels, "expected_level": EXPECTED_LEVEL[name]}
            total_t += TAMPER_PER_SCENARIO
            total_d += detected

    # 4. Invalid payload rejection: random garbage and corrupted genuine payloads
    rejected = 0
    rnd = random.Random(SEED + 1)
    base_text = valid_texts[0][2]
    for i in range(INVALID_CASES):
        if i % 2 == 0:
            garbage = "QTRUST1:" + "".join(rnd.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
                                            for _ in range(rnd.randint(4, 300)))
        else:
            cut = rnd.randint(9, len(base_text) - 1)
            garbage = base_text[:cut] + rnd.choice("!@#$%^&*") + base_text[cut + 1:]
        res = verify_qr(garbage, registry, now)
        if res["level"] != "VERIFIED":
            rejected += 1

    report = {
        "evaluation": "QR integrity layer (synthetic, generated test QR codes)",
        "seed": SEED,
        "disclaimer": ("Synthetic evaluation of the prototype's own QR format on fictional merchants. Not a measure "
                       "of real-world performance, real Algerian payments, or real attacks. Kept separate from the "
                       "AI model's metrics."),
        "generation": {"requested": VALID_CASES, "generated": gen_ok,
                       "failures": VALID_CASES - gen_ok},
        "decode": {"valid_images": len(valid_texts), "decoded_exact": dec_ok,
                   "decode_success_rate_pct": pct(dec_ok, len(valid_texts)),
                   "png_bytes_median": int(statistics.median(png_sizes)) if png_sizes else None},
        "signature_and_integrity_on_valid": {
            "valid_cases": len(valid_texts), "verified": ver_ok,
            "verification_rate_pct": pct(ver_ok, len(valid_texts)),
            "false_rejection_rate_pct": pct(len(valid_texts) - ver_ok, len(valid_texts)),
            "false_rejections": false_rejections[:10]},
        "tampering_detection": {
            "per_scenario": tamper,
            "overall_detected": total_d, "overall_cases": total_t,
            "overall_detection_rate_pct": pct(total_d, total_t)},
        "invalid_payload_rejection": {"cases": INVALID_CASES, "rejected": rejected,
                                      "rejection_rate_pct": pct(rejected, INVALID_CASES),
                                      "method": "half random text with the QTRUST1 prefix, half single-character "
                                                "corruptions of a genuine payload"},
        "latency_ms": {
            "verify_integrity_median": round(statistics.median(verify_ms), 3) if verify_ms else None,
            "verify_integrity_p95": p(verify_ms, 0.95),
            "unified_pipeline_median": round(statistics.median(pipeline_ms), 3) if pipeline_ms else None,
            "unified_pipeline_p95": p(pipeline_ms, 0.95),
            "note": "Measured on the development machine with the AI model loaded. Includes the AI scoring step "
                    "for the unified pipeline. Machine-dependent; not a benchmark."},
    }
    out_json = os.path.join(ROOT, "reports", "qr_evaluation_report.json")
    with open(out_json, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    write_markdown(report, os.path.join(ROOT, "docs", "QR_EVALUATION.md"))
    print(json.dumps({k: report[k] for k in ("decode", "signature_and_integrity_on_valid")}, indent=2))
    print("tampering overall:", report["tampering_detection"]["overall_detected"], "/",
          report["tampering_detection"]["overall_cases"])
    print("invalid rejected:", report["invalid_payload_rejection"]["rejected"], "/", INVALID_CASES)
    print("latency:", report["latency_ms"])


def write_markdown(r, path):
    lines = [
        "# QR evaluation report",
        "",
        "> " + r["disclaimer"],
        "",
        "Regenerated by `tools/qr_evaluation.py` (seed " + str(r["seed"]) + "). Machine-readable copy: "
        "`reports/qr_evaluation_report.json`. Not part of the AI model's evaluation (`reports/evaluation_report.json`).",
        "",
        "## Results",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Test QR codes generated | {r['generation']['generated']} of {r['generation']['requested']} |",
        f"| Decode success (PNG round trip, exact text) | {r['decode']['decoded_exact']} of {r['decode']['valid_images']} ({r['decode']['decode_success_rate_pct']} %) |",
        f"| Integrity verified on valid codes | {r['signature_and_integrity_on_valid']['verified']} of {r['signature_and_integrity_on_valid']['valid_cases']} ({r['signature_and_integrity_on_valid']['verification_rate_pct']} %) |",
        f"| False rejection rate on valid generated codes | {r['signature_and_integrity_on_valid']['false_rejection_rate_pct']} % |",
        f"| Tampering detected as expected (all attacks) | {r['tampering_detection']['overall_detected']} of {r['tampering_detection']['overall_cases']} ({r['tampering_detection']['overall_detection_rate_pct']} %) |",
        f"| Invalid payload rejection | {r['invalid_payload_rejection']['rejected']} of {r['invalid_payload_rejection']['cases']} ({r['invalid_payload_rejection']['rejection_rate_pct']} %) |",
        f"| Integrity check latency, median / p95 | {r['latency_ms']['verify_integrity_median']} ms / {r['latency_ms']['verify_integrity_p95']} ms |",
        f"| Unified pipeline latency, median / p95 | {r['latency_ms']['unified_pipeline_median']} ms / {r['latency_ms']['unified_pipeline_p95']} ms |",
        "",
        "## Tampering detection by scenario",
        "",
        "| Scenario | Cases | Detected as expected | Expected level | Levels observed |",
        "|---|---|---|---|---|",
    ]
    for name, row in r["tampering_detection"]["per_scenario"].items():
        lines.append(f"| {name} | {row['cases']} | {row['detected_as_expected']} ({row['detection_rate_pct']} %) | "
                     f"{row['expected_level']} | {row['integrity_levels']} |")
    lines += [
        "",
        "## Method and limits",
        "",
        "- Valid codes are generated by the prototype's own issuer with the registered test keys, then rendered to PNG "
        "and decoded again. Results describe this format and these generated images only.",
        "- Tampering is simulated by editing real signed payloads after signing. Real attackers may use other methods.",
        "- The 100 % detection and rejection rates are expected by construction: the attacks and the verifier are "
        "both written in this project, and each attack breaks a rule that the verifier checks. They confirm that the "
        "checks work as designed. They do NOT show robustness against a real attacker.",
        "- False rejections were counted on generated valid codes only. Real-world rates are unknown.",
        "- Latency depends on the machine. It is not a benchmark.",
        "- No real merchant, bank, payment system or customer data was used.",
        "",
    ]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
