"""
Transactional email templates and dispatch service.
PRIVACY RULE: Never include student/applicant personal data (name, DOB, school,
mobile, address) in email bodies — include only Registration ID, programme,
payment status, and a secure link to /track or /payment.
"""

import requests
from flask import render_template

from config import Config
from models import EmailLog, Registration


def _send_via_provider(*, to_email: str, subject: str, html_body: str) -> str:
    if Config.EMAIL_PROVIDER == "resend" and Config.RESEND_API_KEY:
        try:
            resp = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {Config.RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": Config.EMAIL_FROM,
                    "to": [to_email],
                    "subject": subject,
                    "html": html_body,
                },
                timeout=10,
            )
            return "sent" if resp.status_code < 400 else "failed"
        except Exception:
            return "failed"
    return "sandbox_logged"


def send_registration_email(
    session,
    reg: Registration,
    *,
    template_name: str,
    reminder_hour: int | None = None,
):
    """Render privacy-safe HNNOIX email template, send/log, and persist EmailLog."""
    track_url = f"{Config.BASE_URL}/track?registration_id={reg.registration_id}"
    payment_url = f"{Config.BASE_URL}/payment/{reg.registration_id}"
    logo_url = f"{Config.BASE_URL.rstrip('/')}/static/images/brand/hnnoix-logo.png"

    subject_map = {
        "registration_received": f"HNNOIX Registration Received – {reg.registration_id}",
        "payment_receipt": f"HNNOIX Payment Confirmed – {reg.registration_id}",
        "payment_reminder": f"Action Required: Complete Payment for {reg.registration_id}",
    }
    subject = subject_map.get(template_name, f"HNNOIX Update – {reg.registration_id}")

    html_body = render_template(
        f"emails/{template_name}.html",
        org_name=Config.ORG_NAME,
        logo_url=logo_url,
        support_email=Config.SUPPORT_EMAIL,
        support_phone=Config.SUPPORT_PHONE,
        registration_id=reg.registration_id,
        programme=reg.programme,
        fee=reg.fee,
        payment_status=reg.payment_status,
        receipt_number=reg.receipt_number,
        track_url=track_url,
        payment_url=payment_url,
        reminder_hour=reminder_hour,
    )

    status = _send_via_provider(
        to_email=reg.email, subject=subject, html_body=html_body
    )
    entry = EmailLog(
        registration_id=reg.registration_id,
        recipient_email=reg.email,
        template_name=template_name,
        subject=subject,
        body_preview=html_body[:1500],
        provider=Config.EMAIL_PROVIDER,
        status=status,
        reminder_hour=reminder_hour,
    )
    session.add(entry)
    return entry


def resolve_contact_destination(interest: str) -> str:
    """Map public contact inquiry category to the appropriate HNNOIX desk."""
    normalized = (interest or "").strip()
    if normalized == "Innovation Academy Admissions":
        return Config.CONTACT_TO_ACADEMY
    if normalized == "Career & Internship":
        return Config.CONTACT_TO_HR
    return Config.CONTACT_TO_CONNECT


def send_contact_emails(session, contact_msg):
    """Send internal desk notification and sender auto-reply for a ContactMessage.

    Never fails the HTTP request if email delivery fails, and never logs message text.
    """
    common_ctx = {
        "org_name": Config.ORG_NAME,
        "logo_url": f"{Config.BASE_URL.rstrip('/')}/static/images/brand/hnnoix-logo.png",
        "support_email": Config.SUPPORT_EMAIL,
        "support_phone": Config.SUPPORT_PHONE,
        "reference_code": contact_msg.reference_code,
        "interest": contact_msg.interest,
        "routed_to": contact_msg.routed_to,
        "created_at": contact_msg.created_at,
    }

    notif_subject = f"[{contact_msg.reference_code}] Contact Inquiry: {contact_msg.interest}"
    notif_html = render_template(
        "emails/contact_notification.html",
        contact=contact_msg,
        **common_ctx,
    )
    try:
        notif_status = _send_via_provider(
            to_email=contact_msg.routed_to,
            subject=notif_subject,
            html_body=notif_html,
        )
    except Exception:
        notif_status = "failed"

    session.add(
        EmailLog(
            registration_id=contact_msg.reference_code,
            recipient_email=contact_msg.routed_to,
            template_name="contact_notification",
            subject=notif_subject,
            body_preview=f"Contact inquiry ({contact_msg.reference_code}) [{contact_msg.interest}] routed to {contact_msg.routed_to}.",
            provider=Config.EMAIL_PROVIDER,
            status=notif_status,
        )
    )

    reply_subject = f"We received your message ({contact_msg.reference_code}) – {Config.ORG_NAME}"
    reply_html = render_template("emails/contact_autoreply.html", **common_ctx)
    try:
        reply_status = _send_via_provider(
            to_email=contact_msg.email,
            subject=reply_subject,
            html_body=reply_html,
        )
    except Exception:
        reply_status = "failed"

    session.add(
        EmailLog(
            registration_id=contact_msg.reference_code,
            recipient_email=contact_msg.email,
            template_name="contact_autoreply",
            subject=reply_subject,
            body_preview=f"Auto-acknowledgement for {contact_msg.reference_code} sent to sender.",
            provider=Config.EMAIL_PROVIDER,
            status=reply_status,
        )
    )

    contact_msg.email_delivery_status = notif_status
    return notif_status, reply_status
