"""Area 3 QA Tests: Fee lookup, immutability, inactive programmes, coupons & GST."""

from config import Config
from db import get_session
from models import Coupon, Programme
from services.fee_service import calculate_fee_summary


def test_qa_3_1_inactive_programme_rejected(client):
    session = get_session()
    try:
        prog = session.query(Programme).filter(Programme.category == "professional", Programme.is_active.is_(True)).first()
        prog.is_active = False
        session.commit()
    finally:
        session.close()

    resp = client.post(
        "/register/professional",
        data={
            "full_name": "Test Inactive",
            "organisation": "Acme",
            "designation": "Lead",
            "industry_sector": "Telecom & Networking",
            "years_of_experience": "5",
            "domain_expertise": "5G",
            "email": "test@example.invalid",
            "mobile": "9876543210",
            "whatsapp_number": "9876543210",
            "preferred_batch_mode": "Weekend – Live Online",
            "referral_source": "LinkedIn",
            "terms_accepted": "on",
            "refund_policy_accepted": "on",
            "declaration_accepted": "on",
        },
    )
    assert resp.status_code in (400, 404)


def test_qa_3_2_coupon_edge_cases_and_gst_calculations(app_instance, monkeypatch):
    session = get_session()
    try:
        # 100% coupon -> zero fee
        session.add(Coupon(code="FREE100", discount_type="percent", discount_value=100, applicable_category="all", is_active=True))
        # Exhausted max_uses coupon
        session.add(Coupon(code="USEDUP", discount_type="flat", discount_value=1000, applicable_category="all", is_active=True, max_uses=1, used_count=1))
        # Negative discount value should never increase fee
        session.add(Coupon(code="NEG100", discount_type="flat", discount_value=-500, applicable_category="all", is_active=True))
        session.commit()

        s_zero = calculate_fee_summary(session, base_fee=18000, category="college", coupon_code="FREE100")
        assert s_zero["total_payable"] == 0 and s_zero["gst_amount"] == 0

        s_used = calculate_fee_summary(session, base_fee=18000, category="college", coupon_code="USEDUP")
        assert s_used["coupon_error"] is not None and s_used["discount_amount"] == 0

        s_neg = calculate_fee_summary(session, base_fee=18000, category="college", coupon_code="NEG100")
        assert s_neg["discount_amount"] == 0 and s_neg["total_payable"] == 18000

        monkeypatch.setattr(Config, "GST_TREATMENT", "exclusive")
        s_excl = calculate_fee_summary(session, base_fee=10000, category="college")
        assert s_excl["gst_amount"] == 1800 and s_excl["total_payable"] == 11800
    finally:
        session.close()
