"""
Fee, coupon discount, and GST calculation service.
Keeps base fee, discount, GST breakdown, and final total deterministic on the server.
"""

from config import Config
from models import Coupon


def validate_and_price_coupon(session, code: str | None, category: str, base_fee: int):
    """Validate coupon code and compute discount amount."""
    cleaned = (code or "").strip().upper()
    if not cleaned:
        return None, 0, None

    coupon = (
        session.query(Coupon)
        .filter(Coupon.code == cleaned, Coupon.is_active.is_(True))
        .first()
    )
    if not coupon:
        return None, 0, "Invalid or inactive coupon code."

    if coupon.applicable_category not in ("all", category):
        return None, 0, f"Coupon '{cleaned}' is not valid for the {category} category."

    if coupon.max_uses is not None and coupon.used_count >= coupon.max_uses:
        return None, 0, f"Coupon '{cleaned}' has reached its usage limit."

    if coupon.discount_type == "percent":
        discount = round(base_fee * (coupon.discount_value / 100.0))
    else:
        discount = int(coupon.discount_value)

    discount = max(0, min(discount, base_fee))
    return coupon, discount, None


def calculate_fee_summary(session, *, base_fee: int, category: str, coupon_code: str | None = None):
    """
    Calculate full fee breakdown using Config.GST_RATE_PERCENT and Config.GST_TREATMENT.
    """
    coupon, discount_amount, coupon_error = validate_and_price_coupon(
        session, coupon_code, category, base_fee
    )
    net_amount = max(0, int(base_fee) - int(discount_amount))
    gst_rate = float(Config.GST_RATE_PERCENT)
    treatment = Config.GST_TREATMENT if Config.GST_TREATMENT in ("inclusive", "exclusive") else "inclusive"

    if gst_rate <= 0:
        gst_amount = 0
        total_payable = net_amount
    elif treatment == "exclusive":
        gst_amount = round(net_amount * gst_rate / 100.0)
        total_payable = net_amount + gst_amount
    else:
        # GST-inclusive pricing: total stays equal to net_amount, GST component extracted for display
        total_payable = net_amount
        gst_amount = round(total_payable - (total_payable / (1.0 + gst_rate / 100.0)))

    return {
        "base_fee": int(base_fee),
        "discount_amount": int(discount_amount),
        "coupon_code": coupon.code if coupon else None,
        "coupon_error": coupon_error,
        "gst_rate": gst_rate,
        "gst_amount": int(gst_amount),
        "gst_treatment": treatment,
        "total_payable": int(total_payable),
    }
