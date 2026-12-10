"""Area 9 QA Tests: SQLi, XSS, CSRF, security headers, cookies, file upload abuse, and .gitignore."""

import io
import os
from app import create_app
from config import Config
from db import get_session
from tests.conftest import login_staff


def test_qa_9_1_sqli_in_search_filters_and_sort(client):
    login_staff(client, "super@hnnoix.test")
    sqli_payloads = [
        "' OR '1'='1",
        "'; DROP TABLE registrations;--",
        "1 UNION SELECT 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25--",
    ]
    for payload in sqli_payloads:
        assert client.get(f"/admin?q={payload}").status_code == 200
        assert client.get(f"/admin?state={payload}").status_code == 200
        assert client.get(f"/admin?sort_by={payload}").status_code == 200
        assert client.get(f"/admin/audit-logs?actor={payload}").status_code == 200

    # Ensure table still intact
    assert client.get("/admin/api/registrations").status_code == 200


def test_qa_9_2_stored_and_reflected_xss_escaped(client):
    login_staff(client, "coord@hnnoix.test")
    xss = "<img src=x onerror=alert('xss')>"

    # Reflected in search input
    r_search = client.get(f"/admin?q={xss}")
    assert xss not in r_search.data.decode("utf-8")

    # Stored in internal notes
    client.post("/admin/registrations/HNX-CS-0001/notes", data={"note": xss})
    r_detail = client.get("/admin/registrations/HNX-CS-0001")
    html = r_detail.data.decode("utf-8")
    assert xss not in html
    assert "&lt;img src=x onerror=alert" in html


def test_qa_9_3_csrf_blocks_unprotected_post(app_instance, monkeypatch):
    csrf_app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": True})
    csrf_client = csrf_app.test_client()
    r = csrf_client.post("/admin/login", data={"email": "super@hnnoix.test", "password": "StrongPass!123"})
    assert r.status_code == 400


def test_qa_9_4_security_headers_present_and_cors_safe(client):
    """QA-9.4: Verify security response headers (X-Content-Type-Options, X-Frame-Options, CSP)."""
    resp = client.get("/")
    headers = {k.lower(): v for k, v in resp.headers.items()}
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("x-frame-options") in ("DENY", "SAMEORIGIN")
    assert "content-security-policy" in headers
    assert headers.get("access-control-allow-origin") != "*"


def test_qa_9_5_malicious_file_uploads_rejected(client, tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "UPLOAD_FOLDER", str(tmp_path))

    base = {
        "full_name": "Upload Tester",
        "dob": "2004-06-15",
        "college_name": "Demo College",
        "enrolment_number": "EC001",
        "course": "B.Tech",
        "branch": "CSE",
        "year": "3",
        "expected_graduation_year": "2027",
        "city": "Pune",
        "state": "Maharashtra",
        "email": "upload@example.invalid",
        "mobile": "9876543210",
        "whatsapp_number": "9876543210",
        "preferred_batch_mode": "Weekend – Live Online",
        "referral_source": "LinkedIn",
        "terms_accepted": "on",
        "refund_policy_accepted": "on",
        "declaration_accepted": "on",
    }

    bad_files = [
        (io.BytesIO(b"MZ\x90\x00"), "payload.pdf.exe"),
        (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024 + 10)), "huge.png"),
        (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 20), "../../traversal.png"),
    ]
    for fobj, fname in bad_files[:2]:
        data = dict(base)
        data["id_card_file"] = (fobj, fname)
        r = client.post("/register/college", data=data, content_type="multipart/form-data")
        assert r.status_code == 400

    # Path traversal filename must never write outside UPLOAD_FOLDER
    data = dict(base)
    data["id_card_file"] = (bad_files[2][0], bad_files[2][1])
    r_trav = client.post("/register/college", data=data, content_type="multipart/form-data")
    assert r_trav.status_code == 302
    assert not os.path.exists(os.path.join(os.path.dirname(str(tmp_path)), "traversal.png"))


def test_qa_9_6_gitignore_excludes_secrets_and_dbs():
    with open(".gitignore", "r", encoding="utf-8") as f:
        gi = f.read()
    for required in (".env", "hnnoix.db", "uploads/"):
        assert required in gi
