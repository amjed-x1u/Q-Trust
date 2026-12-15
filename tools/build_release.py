"""Build the release ZIP and CHECKSUMS.txt for the Q-TRUST prototype.

Run from the project folder:   .venv\\Scripts\\python tools\\build_release.py

* Writes <parent>/QTrust_Student_DZ_platform_<VERSION>.zip with a top folder "qtrust_site/".
* Never overwrites an existing package: the script stops if the target name already exists.
* Excludes: .venv, .venv_train, __pycache__, .pytest_cache, local_keys (private keys), training/data,
  temporary files (*.tmp, *.pyc, *.pem) and CHECKSUMS.txt itself (it is written with the package).
* In the packaged registry only, public keys are cleared: each recipient's machine creates its own
  demonstration keys on first use. The working-tree registry is not changed.
* Writes CHECKSUMS.txt (SHA-256 of every packaged file) into the working tree and into the ZIP.
"""
import hashlib
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "1.3.0"
PARENT = os.path.dirname(ROOT)
TOP = os.path.basename(ROOT)
ZIP_PATH = os.path.join(PARENT, f"QTrust_Student_DZ_platform_{VERSION}.zip")
REGISTRY_REL = "registry/merchants.json"

EXCLUDE_DIRS = {".venv", ".venv_train", "__pycache__", ".pytest_cache", "local_keys", ".git"}
EXCLUDE_PATHS = {"training/data"}
EXCLUDE_SUFFIXES = (".tmp", ".pyc", ".pem", ".log")
EXCLUDE_FILES = {"CHECKSUMS.txt"}
MODEL_FILES = {
    "model/qtrust_student_dz_portable.json", "model/model_card.json", "model/operating_points.json",
    "model/decision_policy.json", "reports/evaluation_report.json", "qtrust_portable.py",
}


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def collect():
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS and rel(os.path.join(dirpath, d)) not in EXCLUDE_PATHS]
        for name in filenames:
            r = rel(os.path.join(dirpath, name))
            if name in EXCLUDE_FILES or r.endswith(EXCLUDE_SUFFIXES):
                continue
            if any(r.startswith(p + "/") for p in EXCLUDE_PATHS):
                continue
            files.append(r)
    return sorted(files)


def packaged_bytes(r):
    with open(os.path.join(ROOT, r), "rb") as f:
        data = f.read()
    if r == REGISTRY_REL:
        reg = json.loads(data.decode("utf-8"))
        for m in reg["merchants"]:
            for k in m["keys"]:
                k["public_key"] = None
        data = (json.dumps(reg, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return data


def main():
    if os.path.exists(ZIP_PATH):
        sys.exit(f"Refusing to overwrite existing package: {ZIP_PATH}")
    files = collect()
    contents = {r: packaged_bytes(r) for r in files}
    digests = {r: hashlib.sha256(b).hexdigest() for r, b in contents.items()}

    lines = [f"Q-TRUST Student DZ release {VERSION}", "SHA-256 of each file in the package (excluding this file).",
             "Model and policy files are the same bytes as release 1.2.3:", ""]
    for r in files:
        tag = "  [model: unchanged from 1.2.3]" if r in MODEL_FILES else ""
        lines.append(f"{digests[r]}  {r}{tag}")
    checksum_text = "\r\n".join(lines) + "\r\n"
    checksum_path = os.path.join(ROOT, "CHECKSUMS.txt")
    with open(checksum_path, "w", encoding="utf-8", newline="") as f:
        f.write(checksum_text)
    contents_all = dict(contents)
    contents_all["CHECKSUMS.txt"] = checksum_text.encode("utf-8")

    with zipfile.ZipFile(ZIP_PATH, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for r in sorted(contents_all):
            z.writestr(f"{TOP}/{r}", contents_all[r])
    print(f"wrote {ZIP_PATH}")
    print(f"files: {len(contents_all)} (including CHECKSUMS.txt)")


if __name__ == "__main__":
    main()
