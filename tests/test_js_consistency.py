"""The browser page (static/index.html) must score exactly like the Python engine."""
import json
import os
import random
import shutil
import subprocess

import pytest

from conftest import ROOT

HTML = os.path.join(ROOT, "static", "index.html")
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js not installed: browser consistency check skipped")
def test_js_scores_match_python(model):
    src = open(HTML, encoding="utf-8").read()
    start = src.index("function localScore(")
    end = src.index("function localValidate(")
    d_start = src.index("function decideLevel(")
    js_fn = src[start:d_start]
    js_decide = src[d_start:end]
    rng = random.Random(3)
    cases = []
    for _ in range(3000):
        cases.append({"type": rng.choice(model.categories), "amount": round(rng.uniform(1, 2e5), 2),
                      "oldbalanceOrg": round(rng.uniform(0, 3e5), 2),
                      "oldbalanceDest": rng.choice([0.0, round(rng.uniform(0, 3e5), 2)])})
    driver = (
        "const EMBEDDED = JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));\n"
        + js_fn + "\n" + js_decide + "\n"
        + "const cases = JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));\n"
        + "console.log(JSON.stringify(cases.map(tx => { const s = localScore(EMBEDDED, tx); return [s, decideLevel(s, EMBEDDED)]; })));\n"
    )
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_js_driver.js")
    model_json = os.path.join(ROOT, "model", "qtrust_student_dz_portable.json")
    model_small = {"categories": model.categories, "tree": model.tree, "threshold": model.threshold,
                   "t_block": None, "block_enabled": False}
    tmp_model = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_js_model.json")
    tmp_cases = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_js_cases.json")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(driver)
        with open(tmp_model, "w", encoding="utf-8") as f:
            json.dump(model_small, f)
        with open(tmp_cases, "w", encoding="utf-8") as f:
            json.dump(cases, f)
        out = subprocess.run([NODE, tmp, tmp_model, tmp_cases], capture_output=True, text=True, timeout=120, check=True)
        js = json.loads(out.stdout)
    finally:
        for p in (tmp, tmp_model, tmp_cases):
            if os.path.exists(p):
                os.remove(p)
    assert len(js) == len(cases)
    for tx, (s_js, dec_js) in zip(cases, js):
        s_py = model.predict_score(tx)
        assert abs(s_js - s_py) < 1e-12, tx
        assert dec_js == model.policy.decide(s_py), tx
    assert os.path.exists(model_json)
