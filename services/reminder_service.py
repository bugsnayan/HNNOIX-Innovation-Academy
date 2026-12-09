"""
Idempotent payment reminder dispatcher (configurable 1h, 24h, 72h milestones).
Intended to be invoked periodically by Vercel Cron via POST /api/cron/payment-reminders.
"""

from datetime import datetime, timezone

from config import Config
from models import EmailLog, Registration
from services.email_service import send_registration_email


def dispatch_payment_reminders(session, now_utc: datetime | None = None) -> list[dict]:
    """
    Find Payment Pending / Payment Failed registrations whose age has passed
    configured REMINDER_HOURS and send any unsent milestone reminder once.
    """
    now = now_utc or datetime.now(timezone.utc)
    pending = (
        session.query(Registration)
        .filter(Registration.payment_status.in_(["Payment Pending", "Payment Failed"]))
        .all()
    )

    sent_items = []
    for reg in pending:
        try:
            created_dt = datetime.strptime(reg.created_at, "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            continue

        elapsed_hours = (now - created_dt).total_seconds() / 3600.0
        for milestone in sorted(Config.REMINDER_HOURS):
            if elapsed_hours < milestone:
                continue

            already_sent = (
                session.query(EmailLog)
                .filter(
                    EmailLog.registration_id == reg.registration_id,
                    EmailLog.template_name == "payment_reminder",
                    EmailLog.reminder_hour == milestone,
                )
                .first()
            )
            if already_sent:
                continue

            log_entry = send_registration_email(
                session,
                reg,
                template_name="payment_reminder",
                reminder_hour=milestone,
            )
            sent_items.append(
                {
                    "registration_id": reg.registration_id,
                    "milestone_hour": milestone,
                    "status": log_entry.status,
                }
            )

    session.commit()
    return sent_items
