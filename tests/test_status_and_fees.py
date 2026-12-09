"""Unit tests for enrolment status transitions and confirmation payment/waiver rule."""

from services.status_machine import validate_enrolment_transition, validate_payment_transition


def test_cannot_confirm_without_paid_or_waiver():
    ok, err = validate_enrolment_transition(
        "Submitted", "Confirmed", payment_status="Payment Pending", has_waiver=False
    )
    assert not ok
    assert "Confirmed" in err


def test_can_confirm_when_paid():
    ok, err = validate_enrolment_transition(
        "Submitted", "Confirmed", payment_status="Paid", has_waiver=False
    )
    assert ok and err is None


def test_can_confirm_when_waiver_recorded():
    ok, err = validate_enrolment_transition(
        "Under Verification", "Confirmed", payment_status="Payment Pending", has_waiver=True
    )
    assert ok and err is None


def test_rejects_invalid_enrolment_transition():
    ok, err = validate_enrolment_transition(
        "Completed", "Submitted", payment_status="Paid", has_waiver=False
    )
    assert not ok
    assert "Cannot transition" in err


def test_payment_transition_matrix():
    ok, _ = validate_payment_transition("Payment Pending", "Paid")
    assert ok
    ok, _ = validate_payment_transition("Refunded", "Paid")
    assert not ok
