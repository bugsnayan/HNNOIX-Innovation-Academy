"""
Batch / Cohort assignment and waitlist promotion service.
"""

from datetime import datetime, timezone

from models import Batch, Registration
from services.audit_service import record_audit
from services.status_machine import validate_enrolment_transition


def get_batch_occupancy(session, batch_id: int):
    confirmed_count = (
        session.query(Registration)
        .filter(
            Registration.batch_id == batch_id,
            Registration.enrolment_status == "Confirmed",
        )
        .count()
    )
    waitlisted_count = (
        session.query(Registration)
        .filter(
            Registration.batch_id == batch_id,
            Registration.enrolment_status == "Waitlisted",
        )
        .count()
    )
    return confirmed_count, waitlisted_count


def promote_waitlist_for_batch(
    session,
    batch_id: int,
    *,
    actor_id=None,
    actor_email="system",
    actor_role="System",
    target_registration_id: str | None = None,
    force_manual: bool = False,
):
    """
    Promote a waitlisted participant to Confirmed if capacity permits and the participant
    satisfies payment/waiver rules.
    """
    batch = session.get(Batch, batch_id)
    if not batch:
        return False, "Batch not found."

    if not force_manual and not batch.auto_promote_waitlist:
        return False, "Auto-promotion is disabled for this batch."

    confirmed_count, _ = get_batch_occupancy(session, batch_id)
    if confirmed_count >= batch.capacity:
        return False, "Batch is already at full capacity."

    query = session.query(Registration).filter(
        Registration.batch_id == batch_id,
        Registration.enrolment_status == "Waitlisted",
    )
    if target_registration_id:
        query = query.filter(Registration.registration_id == target_registration_id)
    candidates = query.order_by(Registration.id.asc()).all()

    for reg in candidates:
        ok, _ = validate_enrolment_transition(
            reg.enrolment_status,
            "Confirmed",
            payment_status=reg.payment_status,
            has_waiver=(reg.waiver_id is not None),
        )
        if not ok:
            continue

        old_status = reg.enrolment_status
        reg.enrolment_status = "Confirmed"
        reg.updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        record_audit(
            session,
            actor_id=actor_id,
            actor_email=actor_email,
            actor_role=actor_role,
            action="waitlist_promoted",
            record_type="registration",
            record_id=reg.registration_id,
            old_value={"enrolment_status": old_status, "batch_id": batch_id},
            new_value={"enrolment_status": "Confirmed", "batch_id": batch_id},
            reason=f"Promoted from waitlist in batch {batch.code}",
        )
        return True, reg.registration_id

    return False, "No eligible (Paid or waived) waitlisted participant available."
