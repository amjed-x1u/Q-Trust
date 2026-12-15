"""Shared fixtures. Tests run from any folder: python -m pytest -q (from the project folder)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

# Tests never write the receiver history to disk.
os.environ.setdefault("QTRUST_HISTORY_PATH", ":memory:")

from qtrust_engine import engine_name  # noqa: E402

ENGINE = engine_name()
# Tests that check numbers of the legacy Student DZ engine through the Flask app run only when the app uses it
# (QTRUST_ENGINE=legacy). The legacy engine itself is still tested directly in every run.
legacy_app_only = pytest.mark.skipif(ENGINE != "legacy", reason="Flask app runs engine v3; legacy numbers checked with QTRUST_ENGINE=legacy")
v3_app_only = pytest.mark.skipif(ENGINE != "v3", reason="checks the Flask app with engine v3")

from qtrust_portable import QTrustPortableModel, DEFAULT_MODEL_PATH, DEFAULT_POLICY_PATH  # noqa: E402
from qtrust_service import QTrustService  # noqa: E402


@pytest.fixture(scope="session")
def model():
    return QTrustPortableModel(DEFAULT_MODEL_PATH, policy_path=DEFAULT_POLICY_PATH)


@pytest.fixture(scope="session")
def service():
    return QTrustService()
