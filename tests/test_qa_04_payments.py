"""Area 4 QA Tests: Payment lifecycle, webhook security, mismatches, races, and credential leaks."""

import hashlib
import hmac
import json
import os
from concurrent.futures import ThreadPoolExecutor

from config import Config
from db import get_session
from models import AuditLog, PaymentOrder, Registration, WebhookEvent
from services.payment_service import mark_order_paid_from_verification


def _sign(body: bytes) -> str:
    return hmac.new(Config.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_qa_4_1_webhook_invalid_signature_rejected_and_logged(client):
    body = json.dumps({"event": "payment.captured"}).encode("utf-8")
    r = client.post(
        "/api/webhooks/razorpay",
        data=body,
        headers={"X-Razorpay-Signature": "tampered", "Content-Type": "application/json"},
    )
    assert r.status_code == 401

    session = get_session()
    try:
        log = session.query(AuditLog).filter(AuditLog.action.like("%webhook%")).first()
        assert log is not None, "Invalid/tampered webhook attempt should be logged in AuditLog"
    finally:
        session.close()


def test_qa_4_2_webhook_rejects_amount_currency_and_unknown_order_mismatch(client):
    session = get_session()
    try:
        session.add(
            PaymentOrder(
                registration_id="HNX-FR-0001",
                provider="razorpay",
                gateway_order_id="order_amt_check",
                amount_paise=2400000,
                currency="INR",
                status="created",
            )
        )
        session.commit()
    finally:
        session.close()

    # Unknown order ID
    b_unknown = json.dumps({
        "id": "evt_unknown_1",
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_1", "order_id": "order_nonexistent", "amount": 2400000, "currency": "INR"}}},
    }).encode("utf-8")
    r_unk = client.post("/api/webhooks/razorpay", data=b_unknown, headers={"X-Razorpay-Signature": _sign(b_unknown), "Content-Type": "application/json"})
    assert r_unk.status_code in (400, 404)

    # Amount mismatch (paid ₹1 instead of ₹24,000)
    b_amt = json.dumps({
        "id": "evt_bad_amt_1",
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_2", "order_id": "order_amt_check", "amount": 100, "currency": "INR"}}},
    }).encode("utf-8")
    r_amt = client.post("/api/webhooks/razorpay", data=b_amt, headers={"X-Razorpay-Signature": _sign(b_amt), "Content-Type": "application/json"})
    assert r_amt.status_code == 400

    # Currency mismatch (USD instead of INR)
    b_curr = json.dumps({
        "id": "evt_bad_curr_1",
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_3", "order_id": "order_amt_check", "amount": 2400000, "currency": "USD"}}},
    }).encode("utf-8")
    r_curr = client.post("/api/webhooks/razorpay", data=b_curr, headers={"X-Razorpay-Signature": _sign(b_curr), "Content-Type": "application/json"})
    assert r_curr.status_code == 400


def test_qa_4_3_five_duplicate_webhooks_and_out_of_order_events(client):
    session = get_session()
    try:
        session.add(
            PaymentOrder(
                registration_id="HNX-FR-0001",
                provider="razorpay",
                gateway_order_id="order_dup_001",
                amount_paise=2400000,
                currency="INR",
                status="created",
            )
        )
        session.commit()
    finally:
        session.close()

    cap_body = json.dumps({
        "id": "evt_5x_dup",
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_dup_1", "order_id": "order_dup_001", "amount": 2400000, "currency": "INR"}}},
    }).encode("utf-8")
    sig = _sign(cap_body)

    for _ in range(5):
        r = client.post("/api/webhooks/razorpay", data=cap_body, headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_5x_dup", "Content-Type": "application/json"})
        assert r.status_code == 200

    # Out-of-order: payment.failed arrives AFTER Paid -> must remain Paid
    fail_body = json.dumps({
        "id": "evt_late_fail",
        "event": "payment.failed",
        "payload": {"payment": {"entity": {"id": "pay_dup_fail", "order_id": "order_dup_001"}}},
    }).encode("utf-8")
    r_fail = client.post("/api/webhooks/razorpay", data=fail_body, headers={"X-Razorpay-Signature": _sign(fail_body), "X-Razorpay-Event-Id": "evt_late_fail", "Content-Type": "application/json"})
    assert r_fail.status_code == 200

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-FR-0001").first()
        assert reg.payment_status == "Paid"
        assert session.query(WebhookEvent).filter(WebhookEvent.event_id == "evt_5x_dup").count() == 1
        assert session.query(AuditLog).filter(AuditLog.action == "payment_confirmed", AuditLog.record_id == "HNX-FR-0001").count() == 1
    finally:
        session.close()


def test_qa_4_4_concurrent_payment_settlement_no_double_audit(app_instance):
    session = get_session()
    try:
        session.add(
            PaymentOrder(
                registration_id="HNX-IP-0001",
                provider="razorpay",
                gateway_order_id="order_race_001",
                amount_paise=3000000,
                currency="INR",
                status="created",
            )
        )
        session.commit()
    finally:
        session.close()

    def settle(idx):
        with app_instance.app_context():
            s = get_session()
            try:
                ok, _ = mark_order_paid_from_verification(s, order_id="order_race_001", payment_id=f"pay_race_{idx}", source="race-test")
                s.commit()
                return ok
            finally:
                s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(settle, [1, 2]))
    assert all(results)

    session = get_session()
    try:
        paid_audits = session.query(AuditLog).filter(AuditLog.action == "payment_confirmed", AuditLog.record_id == "HNX-IP-0001").all()
        assert len(paid_audits) == 1
    finally:
        session.close()


def test_qa_4_5_no_card_cvv_or_upi_pin_columns_in_schema():
    from models import Base
    forbidden = ("card_number", "cvv", "cvc", "upi_pin", "pin")
    for table in Base.metadata.tables.values():
        for col in table.columns:
            assert col.name.lower() not in forbidden
