"""Integration tests for Razorpay checkout verification and idempotent signed webhooks."""

import hashlib
import hmac
import json

from config import Config
from db import get_session
from models import AuditLog, PaymentOrder, Registration, WebhookEvent


def _sign_webhook(raw_bytes: bytes) -> str:
    return hmac.new(
        Config.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_bytes,
        hashlib.sha256,
    ).hexdigest()


def test_browser_cannot_post_mock_success_to_payment_page(client):
    resp = client.post("/payment/HNX-FR-0001", data={"action": "success"})
    assert resp.status_code == 405


def test_webhook_rejects_invalid_signature(client):
    body = json.dumps({"event": "payment.captured"}).encode("utf-8")
    resp = client.post(
        "/api/webhooks/razorpay",
        data=body,
        headers={"X-Razorpay-Signature": "bad-signature", "Content-Type": "application/json"},
    )
    assert resp.status_code == 401


def test_webhook_marks_paid_and_is_idempotent(client):
    # Create a PaymentOrder linked to pending registration HNX-FR-0001
    session = get_session()
    try:
        session.add(
            PaymentOrder(
                registration_id="HNX-FR-0001",
                provider="razorpay",
                gateway_order_id="order_test_001",
                amount_paise=2400000,
                currency="INR",
                status="created",
            )
        )
        session.commit()
    finally:
        session.close()

    payload = {
        "id": "evt_unique_1001",
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_test_999",
                    "order_id": "order_test_001",
                }
            }
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    sig = _sign_webhook(raw_body)

    # First delivery
    r1 = client.post(
        "/api/webhooks/razorpay",
        data=raw_body,
        headers={
            "X-Razorpay-Signature": sig,
            "X-Razorpay-Event-Id": "evt_unique_1001",
            "Content-Type": "application/json",
        },
    )
    assert r1.status_code == 200
    assert r1.get_json()["status"] == "processed"

    # Duplicate delivery with same event ID
    r2 = client.post(
        "/api/webhooks/razorpay",
        data=raw_body,
        headers={
            "X-Razorpay-Signature": sig,
            "X-Razorpay-Event-Id": "evt_unique_1001",
            "Content-Type": "application/json",
        },
    )
    assert r2.status_code == 200
    assert r2.get_json()["status"] == "already_processed"

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-FR-0001").first()
        assert reg.payment_status == "Paid"
        events = session.query(WebhookEvent).filter(WebhookEvent.event_id == "evt_unique_1001").all()
        assert len(events) == 1
        paid_audits = (
            session.query(AuditLog)
            .filter(AuditLog.action == "payment_confirmed", AuditLog.record_id == "HNX-FR-0001")
            .all()
        )
        assert len(paid_audits) == 1
    finally:
        session.close()


def test_checkout_verify_rejects_bad_signature_and_accepts_valid_signature(client):
    session = get_session()
    try:
        session.add(
            PaymentOrder(
                registration_id="HNX-IP-0001",
                provider="razorpay",
                gateway_order_id="order_test_002",
                amount_paise=3000000,
                currency="INR",
                status="created",
            )
        )
        session.commit()
    finally:
        session.close()

    # Bad signature rejected
    r_bad = client.post(
        "/api/payments/verify",
        json={
            "registration_id": "HNX-IP-0001",
            "razorpay_order_id": "order_test_002",
            "razorpay_payment_id": "pay_test_002",
            "razorpay_signature": "forged",
        },
    )
    assert r_bad.status_code == 400

    # Valid HMAC signature accepted
    valid_sig = hmac.new(
        Config.RAZORPAY_KEY_SECRET.encode("utf-8"),
        b"order_test_002|pay_test_002",
        hashlib.sha256,
    ).hexdigest()
    r_ok = client.post(
        "/api/payments/verify",
        json={
            "registration_id": "HNX-IP-0001",
            "razorpay_order_id": "order_test_002",
            "razorpay_payment_id": "pay_test_002",
            "razorpay_signature": valid_sig,
        },
    )
    assert r_ok.status_code == 200
    assert r_ok.get_json()["status"] == "Paid"
