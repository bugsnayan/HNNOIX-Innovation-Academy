"""Tests for HNNOIX branding, top navigation, institutional pages, Contact Us, and Admin Messages."""

import html as html_lib
import json
from pathlib import Path
import pytest

from config import Config
from db import get_session
from models import AuditLog, ContactMessage, EmailLog
from tests.conftest import login_staff


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/about-us",
        "/about-ceo",
        "/awards",
        "/contact",
        "/register/junior",
        "/register/college",
        "/register/faculty",
        "/register/professional",
        "/track",
        "/terms",
        "/privacy",
        "/refund-policy",
    ],
)
def test_all_public_routes_render_with_7_nav_items_and_logo(client, path):
    """Every public page loads HTTP 200 with HNNOIX logo, 7 top nav links, and no header /track link."""
    resp = client.get(path)
    assert resp.status_code == 200
    body = html_lib.unescape(resp.data.decode("utf-8"))

    assert "hnnoix-logo.webp" in body
    assert "hnnoix-logo-header" not in body
    assert 'property="og:image"' in body
    assert 'alt="HNNOIX – India Innovates World Celebrates"' in body
    assert 'class="brand-mark"' not in body
    assert "About HNNOIX" not in body

    nav_html = body.split('<nav class="nav-links"')[1].split("</nav>")[0]
    for label in ("Home", "About Us", "About CEO", "Awards", "Programmes", "Contact Us", "Staff Portal"):
        assert label in nav_html
    assert "/track" not in nav_html


def test_about_redirects_301_to_about_us(client):
    """Legacy /about route permanently redirects (301) to /about-us."""
    r = client.get("/about", follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["Location"].endswith("/about-us")


def test_brand_logo_and_institutional_images_within_budget():
    """Logo < 30 KB and every image referenced by content configs exists locally under 120 KB."""
    logo_webp = STATIC_DIR / "images" / "brand" / "hnnoix-logo.webp"
    logo_png = STATIC_DIR / "images" / "brand" / "hnnoix-logo.png"
    favicon = STATIC_DIR / "images" / "brand" / "favicon.png"
    assert logo_webp.exists() and logo_webp.stat().st_size < 30_000
    assert logo_png.exists() and logo_png.stat().st_size < 30_000
    assert favicon.exists() and favicon.stat().st_size < 15_000

    about_cfg = json.loads((CONTENT_DIR / "about.json").read_text(encoding="utf-8"))
    ceo_cfg = json.loads((CONTENT_DIR / "about_ceo.json").read_text(encoding="utf-8"))
    awards_cfg = json.loads((CONTENT_DIR / "awards.json").read_text(encoding="utf-8"))

    for badge in about_cfg.get("standards_badges", []):
        p = STATIC_DIR / badge["image"]
        assert p.exists() and p.stat().st_size < 120_000

    for ev in ceo_cfg["events"]:
        assert ev["source_url"].startswith("https://hnnoix.com/"), f"Unverified event source: {ev['id']}"
        assert ev["category"] in ceo_cfg["event_categories"]
        p = STATIC_DIR / ev["image"]
        assert p.exists() and p.stat().st_size < 120_000

    for item in awards_cfg["gallery"] + awards_cfg["media_clippings"]:
        p = STATIC_DIR / item["image"]
        assert p.exists() and p.stat().st_size < 120_000


def test_source_accuracy_typos_fixed_and_unconfirmed_fields_hidden(client):
    """Source typos remain absent and unconfirmed profile/caption placeholders do not leak to public HTML."""
    for url in ("/about-us", "/about-ceo", "/awards", "/contact"):
        html_text = html_lib.unescape(client.get(url).data.decode("utf-8"))
        for typo in ("Netowrk", "Headquaters", "Collboration", "ACORSS", "Licnesing", "Tekecom"):
            assert typo not in html_text

    ceo_html = html_lib.unescape(client.get("/about-ceo").data.decode("utf-8"))
    assert "Hargovind Bansal" in ceo_html
    assert "Education and Qualifications" not in ceo_html
    assert "To be confirmed" not in ceo_html

    awards_html = html_lib.unescape(client.get("/awards").data.decode("utf-8"))
    assert "Caption to be confirmed" not in awards_html


def test_contact_submission_routes_desks_sends_emails_and_validates(client, monkeypatch):
    """Valid /contact submission persists ContactMessage, routes by topic, and logs privacy-safe EmailLog."""
    r1 = client.post(
        "/contact",
        data={
            "full_name": "Ananya Iyer",
            "email": "ananya@institute.edu.in",
            "phone": "+91 9811122233",
            "organisation": "NIT Test Campus",
            "interest": "Academic Alliance",
            "message": "Interested in setting up an academic 6G workshop for postgraduate students.",
            "consent": "on",
        },
    )
    assert r1.status_code == 200
    assert b"Message received" in r1.data
    assert b"connect@hnnoix.com" in r1.data

    r2 = client.post(
        "/contact",
        data={
            "full_name": "Karan Mehta",
            "email": "karan@example.com",
            "interest": "Innovation Academy Admissions",
            "message": "Clarifying whether Class 8 students need guardian mobile OTP on form submission.",
            "consent": "on",
        },
    )
    assert r2.status_code == 200
    assert b"admissions@hnnoix.org" in r2.data

    r3 = client.post(
        "/contact",
        data={
            "full_name": "Neha Kapoor",
            "email": "neha@example.com",
            "interest": "Career & Internship",
            "message": "Looking for wireless research internship openings at the Gurugram office.",
            "consent": "on",
        },
    )
    assert r3.status_code == 200
    assert b"hr@hnnoix.com" in r3.data

    session = get_session()
    try:
        msgs = session.query(ContactMessage).order_by(ContactMessage.id.asc()).all()
        assert len(msgs) == 3
        assert [m.routed_to for m in msgs] == [
            "connect@hnnoix.com",
            "admissions@hnnoix.org",
            "hr@hnnoix.com",
        ]
        assert all(m.status == "New" for m in msgs)

        logs = session.query(EmailLog).filter(EmailLog.template_name.like("contact_%")).all()
        assert len(logs) == 6
        # Never expose raw inquiry message body inside EmailLog preview
        for lg in logs:
            assert "guardian mobile OTP" not in lg.body_preview
            assert "wireless research internship" not in lg.body_preview
    finally:
        session.close()


def test_contact_validation_honeypot_rate_limit_and_email_failure(client, monkeypatch):
    """Reject bad payloads, links-only spam, honeypot fills, rate limit burst, and tolerate SMTP/Resend errors."""
    # Links-only spam
    bad_links = client.post(
        "/contact",
        data={
            "full_name": "Spam User",
            "email": "spam@example.com",
            "interest": "General Enquiry",
            "message": "https://spam-link.example.com/offer/12345",
            "consent": "on",
        },
    )
    assert bad_links.status_code == 400
    assert b"rather than links only" in bad_links.data

    # Missing consent & short message
    bad_fields = client.post(
        "/contact",
        data={
            "full_name": "A",
            "email": "not-an-email",
            "interest": "InvalidCategory",
            "message": "Too short",
        },
    )
    assert bad_fields.status_code == 400

    # Honeypot triggered
    honeypot_resp = client.post(
        "/contact",
        data={
            "website": "https://bot.example.com",
            "full_name": "Bot Sender",
            "email": "bot@example.com",
            "interest": "General Enquiry",
            "message": "Automated bot inquiry submission testing honeypot blocking.",
            "consent": "on",
        },
    )
    assert honeypot_resp.status_code == 400

    # Email provider failure degrades gracefully (still 200 and persisted)
    monkeypatch.setattr(Config, "EMAIL_PROVIDER", "resend")
    monkeypatch.setattr(Config, "RESEND_API_KEY", "re_test_dummy")

    def boom(*args, **kwargs):
        raise RuntimeError("Simulated provider timeout")

    monkeypatch.setattr("services.email_service.requests.post", boom)
    ok_despite_mail = client.post(
        "/contact",
        data={
            "full_name": "Priya Nair",
            "email": "priya@example.com",
            "interest": "Industry Partnership",
            "message": "Exploring proof-of-concept collaboration on energy-saving 6G RAN.",
            "consent": "on",
        },
    )
    assert ok_despite_mail.status_code == 200
    assert b"Message received" in ok_despite_mail.data

    # Trigger 5/hr rate limit with rate limiting enabled
    monkeypatch.setattr(Config, "RATE_LIMIT_ENABLED", True)
    for i in range(5):
        r = client.post(
            "/contact",
            data={
                "full_name": f"Rate Tester {i}",
                "email": f"rt{i}@example.com",
                "interest": "General Enquiry",
                "message": "Testing contact submission rate limit threshold cleanly.",
                "consent": "on",
            },
        )
        assert r.status_code == 200

    r_limited = client.post(
        "/contact",
        data={
            "full_name": "Sixth Sender",
            "email": "sixth@example.com",
            "interest": "General Enquiry",
            "message": "Sixth message within the same hour from identical IP address.",
            "consent": "on",
        },
    )
    assert r_limited.status_code == 429


def test_admin_messages_rbac_and_audit_trail(client):
    """Unauthenticated -> 401; Finance/Viewer -> 403; Coordinator/Academy/Super -> 200 + audited updates."""
    assert client.get("/admin/messages").status_code == 401
    assert client.get("/admin/api/messages").status_code == 401

    # Seed one ContactMessage via public form
    client.post(
        "/contact",
        data={
            "full_name": "Dr. Meera Singh",
            "email": "meera@college.edu",
            "interest": "Academic Alliance",
            "message": "Requesting academic 6G MoU details for our engineering faculty.",
            "consent": "on",
        },
    )
    session = get_session()
    try:
        msg = session.query(ContactMessage).first()
        assert msg is not None
        msg_id = msg.id
        ref_code = msg.reference_code
    finally:
        session.close()

    # Finance User & Viewer denied (403)
    for denied_email in ("finance@hnnoix.test", "viewer@hnnoix.test"):
        client.post("/admin/logout")
        login_staff(client, denied_email)
        assert client.get("/admin/messages").status_code == 403
        assert client.get("/admin/api/messages").status_code == 403
        assert client.post(f"/admin/messages/{msg_id}/status", data={"status": "In progress"}).status_code == 403

    # Coordinator permitted to view and triage with audit log
    client.post("/admin/logout")
    login_staff(client, "coord@hnnoix.test")
    page = client.get("/admin/messages")
    assert page.status_code == 200
    assert ref_code.encode("utf-8") in page.data

    upd = client.post(
        f"/admin/messages/{msg_id}/status",
        data={"status": "In progress", "admin_notes": "Forwarded MOU draft to Dean"},
        follow_redirects=False,
    )
    assert upd.status_code == 302

    session = get_session()
    try:
        updated = session.get(ContactMessage, msg_id)
        assert updated.status == "In progress"
        assert updated.admin_notes == "Forwarded MOU draft to Dean"
        audit = (
            session.query(AuditLog)
            .filter_by(action="contact_message_status_updated", record_id=ref_code)
            .first()
        )
        assert audit is not None
        assert audit.old_value == "New"
        assert audit.new_value == "In progress"
        assert audit.actor_email == "coord@hnnoix.test"
    finally:
        session.close()
