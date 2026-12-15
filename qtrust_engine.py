"""Engine selection: one place decides which AI engine the API, the QR pipeline and the Streamlit app use.

    QTRUST_ENGINE=v3       (default) XGBoost v3 trained on Kaggle, 22 features, APPROVE / VERIFY / REVIEW
    QTRUST_ENGINE=legacy   Student DZ decision tree (v1.0.0), APPROVE / REVIEW

    QTRUST_HISTORY_PATH    SQLite file for the receiver history (v3 only).
                           Default: data/receiver_history.sqlite. Use ":memory:" for tests.
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_HISTORY_PATH = os.path.join(BASE, "data", "receiver_history.sqlite")


def engine_name():
    name = os.environ.get("QTRUST_ENGINE", "v3").strip().lower()
    if name not in ("v3", "legacy"):
        raise ValueError("QTRUST_ENGINE must be 'v3' or 'legacy'.")
    return name


def build_service(engine=None, card=None, history_path=None):
    engine = engine or engine_name()
    if engine == "legacy":
        from qtrust_service import QTrustService
        return QTrustService(card=card)
    from qtrust_service_v3 import QTrustServiceV3
    from receiver_history import ReceiverHistory
    path = history_path or os.environ.get("QTRUST_HISTORY_PATH") or DEFAULT_HISTORY_PATH
    return QTrustServiceV3(history=ReceiverHistory(path), card=card)
