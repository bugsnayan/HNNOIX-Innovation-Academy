"""
Status lifecycle definitions and transition validation.
Enforces: an enrolment cannot become 'Confirmed' unless payment_status == 'Paid'
or a Finance/Super Admin user recorded a documented waiver/scholarship.
"""

PAYMENT_STATUSES = [
    "Started",
    "Payment Pending",
    "Payment Failed",
    "Paid",
    "Refund Initiated",
    "Partially Refunded",
    "Refunded",
]

ENROLMENT_STATUSES = [
    "Submitted",
    "Under Verification",
    "Confirmed",
    "Waitlisted",
    "Completed",
    "Cancelled",
]

# Allowed enrolment transitions keyed by current status
ALLOWED_ENROLMENT_TRANSITIONS = {
    "Submitted": {"Under Verification", "Confirmed", "Waitlisted", "Cancelled"},
    "Under Verification": {"Confirmed", "Waitlisted", "Cancelled"},
    "Confirmed": {"Completed", "Cancelled", "Waitlisted"},
    "Waitlisted": {"Under Verification", "Confirmed", "Cancelled"},
    "Completed": set(),
    "Cancelled": set(),
}

# Allowed payment transitions keyed by current status
ALLOWED_PAYMENT_TRANSITIONS = {
    "Started": {"Payment Pending", "Payment Failed", "Paid"},
    "Payment Pending": {"Payment Failed", "Paid"},
    "Payment Failed": {"Payment Pending", "Paid"},
    "Paid": {"Refund Initiated", "Partially Refunded", "Refunded"},
    "Refund Initiated": {"Partially Refunded", "Refunded"},
    "Partially Refunded": {"Refunded"},
    "Refunded": set(),
}


def validate_enrolment_transition(
    current_status: str,
    new_status: str,
    *,
    payment_status: str,
    has_waiver: bool = False,
):
    """
    Return (is_valid, error_message).
    Rejects invalid transitions and blocks 'Confirmed' without Paid or Waiver.
    """
    if new_status not in ENROLMENT_STATUSES:
        return False, f"Invalid enrolment status: '{new_status}'."

    if new_status == current_status:
        return True, None

    allowed = ALLOWED_ENROLMENT_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        return (
            False,
            f"Cannot transition enrolment status from '{current_status}' to '{new_status}'.",
        )

    if new_status == "Confirmed" and payment_status != "Paid" and not has_waiver:
        return (
            False,
            "Enrolment cannot be Confirmed unless payment is Paid or a Finance waiver/scholarship is recorded.",
        )

    return True, None


def validate_payment_transition(current_status: str, new_status: str):
    """Return (is_valid, error_message) for payment status transitions."""
    if new_status not in PAYMENT_STATUSES:
        return False, f"Invalid payment status: '{new_status}'."
    if new_status == current_status:
        return True, None
    allowed = ALLOWED_PAYMENT_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        return (
            False,
            f"Cannot transition payment status from '{current_status}' to '{new_status}'.",
        )
    return True, None
