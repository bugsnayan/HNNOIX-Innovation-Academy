"""
Live analytics aggregation service for the Admin Overview dashboard.
All KPIs and chart breakdowns reconcile directly with underlying Registration records.
"""

import json
from collections import Counter
from datetime import datetime, timezone

from models import Registration


def compute_overview_analytics(session, *, categories: dict, date_from: str = "", date_to: str = ""):
    """Compute KPIs and chart series within optional YYYY-MM-DD date range."""
    query = session.query(Registration)
    if date_from:
        query = query.filter(Registration.created_at >= f"{date_from} 00:00:00")
    if date_to:
        query = query.filter(Registration.created_at <= f"{date_to} 23:59:59")

    rows = query.order_by(Registration.created_at.asc()).all()

    total = len(rows)
    paid = sum(1 for r in rows if r.payment_status == "Paid")
    pending = sum(1 for r in rows if r.payment_status == "Payment Pending")
    failed = sum(1 for r in rows if r.payment_status == "Payment Failed")
    confirmed = sum(1 for r in rows if r.enrolment_status == "Confirmed")
    waitlisted = sum(1 for r in rows if r.enrolment_status == "Waitlisted")
    revenue = sum(int(r.fee) for r in rows if r.payment_status == "Paid")
    conversion_rate = round((paid / total) * 100, 1) if total else 0.0

    over_time_counts = Counter()
    category_counts = Counter()
    state_counts = Counter()
    payment_counts = Counter()
    lead_source_counts = Counter()

    for r in rows:
        day_key = (r.created_at or "")[:10] or "Unknown"
        over_time_counts[day_key] += 1
        category_counts[r.category] += 1
        payment_counts[r.payment_status] += 1

        try:
            fd = json.loads(r.form_data or "{}")
        except Exception:
            fd = {}
        state = (fd.get("state") or "Not Specified").strip() or "Not Specified"
        state_counts[state] += 1
        lead = (fd.get("referral_source") or "Direct / Unspecified").strip() or "Direct / Unspecified"
        lead_source_counts[lead] += 1

    def _to_series(counter_items, max_count):
        denom = max_count or 1
        return [
            {
                "label": label,
                "count": count,
                "pct": round((count / denom) * 100, 1),
            }
            for label, count in counter_items
        ]

    over_time_items = sorted(over_time_counts.items())
    max_time = max((c for _, c in over_time_items), default=1)

    cat_items = [(categories.get(k, {}).get("title", k), category_counts.get(k, 0)) for k in categories]
    max_cat = max((c for _, c in cat_items), default=1)

    state_items = state_counts.most_common(8)
    max_state = max((c for _, c in state_items), default=1)

    pay_items = payment_counts.most_common()
    max_pay = max((c for _, c in pay_items), default=1)

    lead_items = lead_source_counts.most_common(8)
    max_lead = max((c for _, c in lead_items), default=1)

    return {
        "as_of": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        "date_from": date_from,
        "date_to": date_to,
        "total_registrations": total,
        "paid": paid,
        "pending_payment": pending,
        "failed_payment": failed,
        "confirmed": confirmed,
        "waitlisted": waitlisted,
        "revenue_collected": revenue,
        "conversion_rate": conversion_rate,
        "by_category": dict(category_counts),
        "charts": {
            "over_time": _to_series(over_time_items, max_time),
            "by_category": _to_series(cat_items, max_cat),
            "by_state": _to_series(state_items, max_state),
            "payment_status": _to_series(pay_items, max_pay),
            "lead_source": _to_series(lead_items, max_lead),
        },
    }
