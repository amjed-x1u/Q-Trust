"""Analyst review workflow: transitions, validation, audit events."""
import pytest

DAYTIME = 1797328800  # 15 Dec 2026, 11:00 Algeria time: a fixed daytime moment (the model reacts to the hour)

from qtrust.workflow import (
    ANALYST_ACTIONS, CONFIRMED_FRAUD, ESCALATED, LEGITIMATE, OPEN, STATUS_LABELS, TRANSITIONS,
    InvalidAction, InvalidReason, InvalidTransition, MAX_REASON_CHARS, UnknownCase,
    apply_disposition, can_transition, new_store, queue, record_assessment, status_label, summary,
)


REVIEW_PAYMENT = {"amount": 20000, "category": "grocery", "t": DAYTIME, "payer_id": "WF-PAYER",
                  "receiver_id": "ACC-5", "device_id": "usual-phone", "device_age_days": 400,
                  "payer_balance_dzd": 60000, "is_p2p": True, "receiver_registered_merchant": False,
                  "receiver_account_age_days": 400, "qr_signed": False, "qr_signature_valid": False}
APPROVE_PAYMENT = dict(REVIEW_PAYMENT, amount=850, payer_balance_dzd=45000, is_p2p=False,
                       receiver_id="MER-DZ-0001", receiver_registered_merchant=True, qr_signed=True,
                       qr_signature_valid=True, device_age_days=400, receiver_account_age_days=900)
BLOCK_PAYMENT = dict(REVIEW_PAYMENT, amount=95000, payer_balance_dzd=100000, device_id="new-phone",
                     device_age_days=0, receiver_id="ACC-6", receiver_account_age_days=3)


def assess(service, raw):
    return service.assess(service.validate(raw))


def review_case(service, store=None):
    store = store if store is not None else new_store()
    result = assess(service, REVIEW_PAYMENT)
    assert result["decision"] == "REVIEW"
    return store, record_assessment(store, result)


def force_status(store, ref, status):
    """Test helper: put a case in a given status without writing audit events."""
    store["cases"][ref]["status"] = status


# ---------------------------------------------------------------- model decision vs analyst outcome

def test_model_decision_is_not_confirmed_fraud(service):
    store, case = review_case(service)
    assert case["decision"] == "REVIEW"
    assert case["status"] == OPEN                # no fraud label without an analyst
    assert summary(store)["confirmed_fraud"] == 0


def test_only_analyst_sets_confirmed_fraud(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], CONFIRMED_FRAUD, "Matched a known mule account pattern")
    assert store["cases"][case["ref"]]["status"] == CONFIRMED_FRAUD
    assert summary(store)["confirmed_fraud"] == 1


def test_block_decision_is_not_confirmed_fraud(service):
    store = new_store()
    case = record_assessment(store, assess(service, BLOCK_PAYMENT))
    assert case["decision"] == "BLOCK"           # a real BLOCK from the model, not a simulated one
    assert case["status"] == OPEN
    assert summary(store)["confirmed_fraud"] == 0


# ---------------------------------------------------------------- reference and action validation

@pytest.mark.parametrize("ref", ["TX-NOPE", "", None, 42, "tx-0123456789", "TX-0123456789X", "../../etc"])
def test_malformed_or_unknown_reference_rejected(service, ref):
    store, _ = review_case(service)
    with pytest.raises(UnknownCase):
        apply_disposition(store, ref, LEGITIMATE)
    assert len(store["audit"]) == 1              # only the ASSESSED event


@pytest.mark.parametrize("action", ["PROBABLY_FRAUD", "OPEN", "", None, "confirmed_fraud"])
def test_unknown_action_rejected_without_side_effects(service, action):
    store, case = review_case(service)
    with pytest.raises(InvalidAction):
        apply_disposition(store, case["ref"], action)
    assert store["cases"][case["ref"]]["status"] == OPEN
    assert len(store["audit"]) == 1


# ---------------------------------------------------------------- transition policy

@pytest.mark.parametrize("current", list(STATUS_LABELS))
@pytest.mark.parametrize("action", ANALYST_ACTIONS)
def test_transition_table_is_enforced(service, current, action):
    store, case = review_case(service)
    force_status(store, case["ref"], current)
    events_before = len(store["audit"])
    allowed = action != current and can_transition(current, action)
    if allowed:
        apply_disposition(store, case["ref"], action)
        assert store["cases"][case["ref"]]["status"] == action
        assert len(store["audit"]) == events_before + 1
    else:
        with pytest.raises(InvalidTransition):
            apply_disposition(store, case["ref"], action)
        assert store["cases"][case["ref"]]["status"] == current
        assert len(store["audit"]) == events_before


def test_final_statuses_have_no_exits():
    assert TRANSITIONS[CONFIRMED_FRAUD] == frozenset()
    assert TRANSITIONS[LEGITIMATE] == frozenset()


def test_repeated_disposition_rejected_with_one_audit_event(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], LEGITIMATE)
    with pytest.raises(InvalidTransition):
        apply_disposition(store, case["ref"], LEGITIMATE)
    assert [e["event"] for e in store["audit"]] == ["ASSESSED", "DISPOSITION"]


def test_conflicting_final_disposition_rejected(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], CONFIRMED_FRAUD, "Confirmed by customer contact")
    with pytest.raises(InvalidTransition, match="final"):
        apply_disposition(store, case["ref"], LEGITIMATE)
    assert store["cases"][case["ref"]]["status"] == CONFIRMED_FRAUD
    assert summary(store)["legitimate"] == 0


def test_escalation_is_repeatable_only_once(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], ESCALATED)
    with pytest.raises(InvalidTransition):
        apply_disposition(store, case["ref"], ESCALATED)
    apply_disposition(store, case["ref"], CONFIRMED_FRAUD)
    assert store["cases"][case["ref"]]["status"] == CONFIRMED_FRAUD


def test_escalated_and_open_are_distinct(service):
    assert status_label(OPEN) != status_label(ESCALATED)
    store, case = review_case(service)
    apply_disposition(store, case["ref"], ESCALATED)
    assert store["cases"][case["ref"]]["status"] == ESCALATED
    assert store["cases"][case["ref"]]["status"] != OPEN


# ---------------------------------------------------------------- reason / notes

def test_reason_is_stored_and_audited(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], LEGITIMATE, "  Customer confirmed the transfer  ")
    assert store["cases"][case["ref"]]["reason"] == "Customer confirmed the transfer"
    assert store["audit"][-1]["reason"] == "Customer confirmed the transfer"


def test_arabic_reason_round_trips(service):
    store, case = review_case(service)
    text = "تم التأكد من العميل عبر الهاتف"
    apply_disposition(store, case["ref"], LEGITIMATE, text)
    assert store["audit"][-1]["reason"] == text


@pytest.mark.parametrize("reason,message", [
    ("x" * (MAX_REASON_CHARS + 1), "at most"),
    ("bad\x00byte", "control"),
    ("account 0550123456789", "Do not enter"),
    (12345, "must be text"),
])
def test_invalid_reason_rejected_without_side_effects(service, reason, message):
    store, case = review_case(service)
    with pytest.raises(InvalidReason, match=message):
        apply_disposition(store, case["ref"], LEGITIMATE, reason)
    assert store["cases"][case["ref"]]["status"] == OPEN
    assert len(store["audit"]) == 1


def test_reason_limit_boundary_accepted(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], LEGITIMATE, "y" * MAX_REASON_CHARS)
    assert len(store["cases"][case["ref"]]["reason"]) == MAX_REASON_CHARS


# ---------------------------------------------------------------- audit

def test_audit_has_no_amounts_or_balances(service):
    store = new_store()
    case = record_assessment(store, assess(service, dict(REVIEW_PAYMENT, amount=95000.55, payer_balance_dzd=100000.77)))
    apply_disposition(store, case["ref"], LEGITIMATE, "Verified by phone")
    assert len(store["audit"]) == 2
    for entry in store["audit"]:
        assert set(entry) == {"ref", "timestamp_utc", "event", "model_version", "risk_score", "decision",
                              "explanation", "from_status", "to_status", "reason"}
        text = repr(entry)
        assert "95000" not in text and "100000" not in text and "1234" not in text


def test_audit_records_from_and_to_status(service):
    store, case = review_case(service)
    apply_disposition(store, case["ref"], ESCALATED)
    apply_disposition(store, case["ref"], CONFIRMED_FRAUD)
    events = store["audit"]
    assert [(e["event"], e["from_status"], e["to_status"]) for e in events] == [
        ("ASSESSED", "", OPEN),
        ("ESCALATED", OPEN, ESCALATED),
        ("DISPOSITION", ESCALATED, CONFIRMED_FRAUD),
    ]


def test_audit_fields_and_timestamps(service):
    store = new_store()
    record_assessment(store, assess(service, APPROVE_PAYMENT))
    e = store["audit"][0]
    assert e["event"] == "ASSESSED" and e["model_version"] == "1.0.0"
    assert e["timestamp_utc"].endswith("+00:00")
    assert e["decision"] == "APPROVE"


# ---------------------------------------------------------------- queue and summary

def test_queue_contains_open_and_escalated_only(service):
    store = new_store()
    approve = record_assessment(store, assess(service, APPROVE_PAYMENT))
    review = record_assessment(store, assess(service, REVIEW_PAYMENT))
    refs = [c["ref"] for c in queue(store)]
    assert review["ref"] in refs and approve["ref"] not in refs
    apply_disposition(store, review["ref"], ESCALATED)
    assert review["ref"] in [c["ref"] for c in queue(store)]
    apply_disposition(store, review["ref"], LEGITIMATE)
    assert review["ref"] not in [c["ref"] for c in queue(store)]


def test_summary_counts(service):
    store = new_store()
    record_assessment(store, assess(service, APPROVE_PAYMENT))
    record_assessment(store, assess(service, REVIEW_PAYMENT))
    s = summary(store)
    assert s["total"] == 2 and s["decisions"]["APPROVE"] == 1 and s["decisions"]["REVIEW"] == 1
    assert s["decisions"]["BLOCK"] == 0
    assert s["open"] == 2 and s["escalated"] == 0
    assert s["mean_latency_ms"] is not None


def test_legitimate_share_is_none_without_final_outcomes(service):
    store, _ = review_case(service)
    assert summary(store)["legitimate_share_of_final"] is None
