"""Builds standalone_demo.html: the same page with the model embedded, running fully in the browser
(no server). Useful for a presentation laptop or for sharing a demo link."""
import json, os
BASE = os.path.dirname(os.path.abspath(__file__))
model = json.load(open(os.path.join(BASE, "model", "qtrust_student_dz_portable.json"), encoding="utf-8"))
card = json.load(open(os.path.join(BASE, "model", "model_card.json"), encoding="utf-8"))
r = card["results"]
info = {"threshold": card["threshold"], "tree": card["tree"], "splits": card["data"]["splits"],
        "test": r["student_dz"]["test"], "recall_by_scenario": r["student_dz"]["test_recall_by_scenario"],
        "comparison": {k: r.get(k, {}).get("test") for k in ("student_dz", "teacher_dz", "student_c_paysim",
                       "student_dc_paysim", "baseline_rule_transfer_cashout_no_overdraft")}}
policy = json.load(open(os.path.join(BASE, "model", "decision_policy.json"), encoding="utf-8"))
slim = {k: model[k] for k in ("threshold", "categories", "tree")}
slim.update({"t_block": policy["t_block"], "block_enabled": policy["block_enabled"]})
assert abs(slim["threshold"] - policy["t_review"]) < 1e-15, "policy t_review must equal the model threshold"
html = open(os.path.join(BASE, "static", "index.html"), encoding="utf-8").read()
html = html.replace("const EMBEDDED_MODEL = null;", "const EMBEDDED_MODEL = " + json.dumps(slim, separators=(",", ":")) + ";")
html = html.replace("const EMBEDDED_INFO = null;", "const EMBEDDED_INFO = " + json.dumps(info, separators=(",", ":")) + ";")
open(os.path.join(BASE, "standalone_demo.html"), "w", encoding="utf-8").write(html)
print("written standalone_demo.html", len(html) // 1024, "KB")
