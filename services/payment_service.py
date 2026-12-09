"""
Server-side Payment Gateway integration (Razorpay Test Mode).
Enforces: 'Paid' status is set ONLY by signed Razorpay webhook or HMAC-verified
server callback, never by a browser button or unverified redirect.
"""

import hashlib
import hmac
import json
import requests

from config import Config
from models import PaymentOrder, Registration, WebhookEvent
from services.audit_service import record_audit
from services.email_service import send_registration_email
from services.status_machine import validate_payment_transition

RAZORPAY_ORDERS_URL = "https://api.razorpay.com/v1/orders"


def create_razorpay_order(session, registration: Registration):
    """
    Create a Razorpay order via server-to-server API and persist PaymentOrder.
    Returns (order_dict, error_message).
    """
    if not Config.RAZORPAY_KEY_ID or not Config.RAZORPAY_KEY_SECRET:
        return (
            None,
            "Payment gateway is not configured yet. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
        )

    amount_paise = int(registration.fee) * 100
    payload = {
        "amount": amount_paise,
        "currency": "INR",
        "receipt": registration.registration_id,
        "notes": {
            "registration_id": registration.registration_id,
            "category": registration.category,
        },
    }

    try:
        resp = requests.post(
            RAZORPAY_ORDERS_URL,
            auth=(Config.RAZORPAY_KEY_ID, Config.RAZORPAY_KEY_SECRET),
            json=payload,
            timeout=10,
        )
        resp_data = resp.json()
        if resp.status_code >= 400 or "id" not in resp_data:
            err_msg = (resp_data.get("error") or {}).get("description") or "Failed to create gateway order."
            return None, err_msg
    except Exception:
        return None, "Could not reach Razorpay order API."

    order = PaymentOrder(
        registration_id=registration.registration_id,
        provider="razorpay",
        gateway_order_id=resp_data["id"],
        amount_paise=amount_paise,
        currency="INR",
        status="created",
        raw_payload=json.dumps(resp_data),
    )
    session.add(order)

    # Move status to Payment Pending if Started
    if registration.payment_status in ("Started", "Payment Failed"):
        registration.payment_status = "Payment Pending"

    record_audit(
        session,
        actor_email="applicant",
        actor_role="Public",
        action="payment_order_created",
        record_type="registration",
        record_id=registration.registration_id,
        new_value={"gateway_order_id": resp_data["id"], "amount_paise": amount_paise},
    )
    session.commit()

    return {
        "key_id": Config.RAZORPAY_KEY_ID,
        "order_id": resp_data["id"],
        "amount_paise": amount_paise,
        "currency": "INR",
        "registration_id": registration.registration_id,
        "name": registration.full_name,
        "email": registration.email,
        "mobile": registration.mobile,
    }, None


def verify_checkout_hmac(order_id: str, payment_id: str, signature: str) -> bool:
    """Verify Razorpay Checkout HMAC-SHA256 signature server-side."""
    if not Config.RAZORPAY_KEY_SECRET or not order_id or not payment_id or not signature:
        return False
    message = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(
        Config.RAZORPAY_KEY_SECRET.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    """Verify X-Razorpay-Signature against RAZORPAY_WEBHOOK_SECRET."""
    if not Config.RAZORPAY_WEBHOOK_SECRET or not signature_header:
        return False
    expected = hmac.new(
        Config.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def mark_order_paid_from_verification(session, *, order_id: str, payment_id: str, source: str):
    """
    Shared server-side settlement handler used ONLY by verified Razorpay webhook
    or HMAC-verified Razorpay checkout verification.
    """
    order = (
        session.query(PaymentOrder)
        .filter(PaymentOrder.gateway_order_id == order_id)
        .first()
    )
    if not order:
        return False, "Payment order not found."

    reg = (
        session.query(Registration)
        .filter(Registration.registration_id == order.registration_id)
        .first()
    )
    if not reg:
        return False, "Registration not found."

    if reg.payment_status == "Paid":
        return True, "Already paid."

    valid, err = validate_payment_transition(reg.payment_status, "Paid")
    if not valid:
        return False, err

    old_status = reg.payment_status
    reg.payment_status = "Paid"
    if not reg.receipt_number:
        reg.receipt_number = f"RCPT-{reg.registration_id}"
    order.status = "paid"
    order.gateway_payment_id = payment_id

    record_audit(
        session,
        actor_email=source,
        actor_role="Gateway",
        action="payment_confirmed",
        record_type="registration",
        record_id=reg.registration_id,
        old_value={"payment_status": old_status},
        new_value={
            "payment_status": "Paid",
            "receipt_number": reg.receipt_number,
            "gateway_order_id": order_id,
            "gateway_payment_id": payment_id,
        },
    )
    send_registration_email(session, reg, template_name="payment_receipt")
    return True, "Paid"


def process_webhook_event(session, *, raw_body: bytes, signature: str, event_id_header: str | None):
    """
    Verify Razorpay webhook signature, enforce idempotency via webhook_events,
    and update payment state safely.
    Returns (http_status, response_dict).
    """
    if not verify_webhook_signature(raw_body, signature):
        return 401, {"error": "Invalid webhook signature."}

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        return 400, {"error": "Invalid JSON payload."}

    event_type = payload.get("event") or "unknown"
    payload_hash = hashlib.sha256(raw_body).hexdigest()
    event_id = (event_id_header or payload.get("id") or payload_hash).strip()

    # Idempotency check: ignore already-processed webhook events
    existing = (
        session.query(WebhookEvent)
        .filter(WebhookEvent.event_id == event_id)
        .first()
    )
    if existing:
        return 200, {"status": "already_processed", "event_id": event_id}

    payment_entity = ((payload.get("payload") or {}).get("payment") or {}).get("entity") or {}
    order_entity = ((payload.get("payload") or {}).get("order") or {}).get("entity") or {}

    order_id = payment_entity.get("order_id") or order_entity.get("id")
    payment_id = payment_entity.get("id")

    if event_type in ("payment.captured", "order.paid") and order_id:
        ok, msg = mark_order_paid_from_verification(
            session,
            order_id=order_id,
            payment_id=payment_id or "",
            source="razorpay-webhook",
        )
        if not ok:
            return 404, {"error": msg}

    elif event_type == "payment.failed" and order_id:
        order = (
            session.query(PaymentOrder)
            .filter(PaymentOrder.gateway_order_id == order_id)
            .first()
        )
        if order:
            reg = (
                session.query(Registration)
                .filter(Registration.registration_id == order.registration_id)
                .first()
            )
            if reg and reg.payment_status != "Paid":
                old_status = reg.payment_status
                reg.payment_status = "Payment Failed"
                order.status = "failed"
                record_audit(
                    session,
                    actor_email="razorpay-webhook",
                    actor_role="Gateway",
                    action="payment_failed",
                    record_type="registration",
                    record_id=reg.registration_id,
                    old_value={"payment_status": old_status},
                    new_value={"payment_status": "Payment Failed", "gateway_order_id": order_id},
                )

    session.add(
        WebhookEvent(
            provider="razorpay",
            event_id=event_id,
            event_type=event_type,
            payload_hash=payload_hash,
            status="processed",
        )
    )
    session.commit()
    return 200, {"status": "processed", "event_id": event_id}
