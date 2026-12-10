"""Area 14 QA Tests: 50/200 concurrent load test, 10,000+ row admin scalability, and graceful degradation."""

import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import requests
from werkzeug.serving import make_server

from db import get_session
from models import Registration
from tests.conftest import login_staff


def test_qa_14_1_10000_seeded_registrations_admin_pagination_and_db_level_limit(client):
    """QA-14.1: Seed 10,000 registrations and verify /admin response time (< 1.5s) and DB-level pagination."""
    session = get_session()
    try:
        bulk = [
            Registration(
                registration_id=f"HNX-CS-{i:05d}",
                category="college",
                programme="Certified Inventor Fellowship",
                fee=18000,
                full_name=f"Load Student {i}",
                dob="2004-01-01",
                age=22,
                email=f"load{i}@example.invalid",
                mobile="9876543210",
                form_data='{"state": "Karnataka"}',
                consent_version="v1.0",
                consent_timestamp="2026-12-09 10:00:00",
                payment_status="Paid" if i % 2 == 0 else "Payment Pending",
                enrolment_status="Submitted",
                created_at="2026-12-09 10:00:00",
            )
            for i in range(100, 10100)
        ]
        session.bulk_save_objects(bulk)
        session.commit()
    finally:
        session.close()

    login_staff(client, "coord@hnnoix.test")
    t0 = time.perf_counter()
    r = client.get("/admin?page=1")
    elapsed = time.perf_counter() - t0
    assert r.status_code == 200
    assert elapsed < 1.5, f"/admin took {elapsed:.2f}s for 10,000 rows (loads all rows into Python instead of SQL LIMIT/OFFSET)"


def test_qa_14_2_concurrent_50_and_200_users_load_benchmark(app_instance):
    server = make_server("127.0.0.1", 0, app_instance, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"

    def hit_home(_):
        t0 = time.perf_counter()
        try:
            r = requests.get(f"{base_url}/", timeout=5)
            return (r.status_code, (time.perf_counter() - t0) * 1000)
        except Exception:
            return (599, (time.perf_counter() - t0) * 1000)

    def post_register(idx):
        t0 = time.perf_counter()
        try:
            r = requests.post(
                f"{base_url}/register/professional",
                data={
                    "full_name": f"Load Pro {idx}",
                    "organisation": "Load Corp",
                    "designation": "Engineer",
                    "industry_sector": "Telecom & Networking",
                    "years_of_experience": "5",
                    "domain_expertise": "5G",
                    "email": f"loadpro{idx}@example.invalid",
                    "mobile": "9876543210",
                    "whatsapp_number": "9876543210",
                    "preferred_batch_mode": "Weekend – Live Online",
                    "referral_source": "LinkedIn",
                    "terms_accepted": "on",
                    "refund_policy_accepted": "on",
                    "declaration_accepted": "on",
                },
                allow_redirects=False,
                timeout=10,
            )
            return (r.status_code, (time.perf_counter() - t0) * 1000)
        except Exception:
            return (599, (time.perf_counter() - t0) * 1000)

    try:
        for concurrency in (50, 200):
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                results = list(pool.map(hit_home, range(concurrency)))
            latencies = sorted(lat for _, lat in results)
            errors = [code for code, _ in results if code >= 500]
            p50 = statistics.median(latencies)
            p95 = latencies[int(len(latencies) * 0.95) - 1]
            print(f"\n[LOAD {concurrency} concurrent GET /] p50={p50:.1f}ms p95={p95:.1f}ms errors={len(errors)}/{concurrency}")
            assert len(errors) == 0, f"{len(errors)} server errors at concurrency={concurrency}"

            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                reg_results = list(pool.map(post_register, range(concurrency)))
            reg_lats = sorted(lat for _, lat in reg_results)
            reg_errs = [code for code, _ in reg_results if code >= 500 or code not in (302, 200)]
            r_p50 = statistics.median(reg_lats)
            r_p95 = reg_lats[int(len(reg_lats) * 0.95) - 1]
            print(f"\n[LOAD {concurrency} concurrent POST /register/professional] p50={r_p50:.1f}ms p95={r_p95:.1f}ms errors={len(reg_errs)}/{concurrency}")
            assert len(reg_errs) == 0, f"{len(reg_errs)} errors on POST /register/professional at concurrency={concurrency}: {reg_errs[:5]}"
    finally:
        server.shutdown()


def test_qa_14_3_graceful_handling_of_gateway_timeout(client):
    with patch("services.payment_service.requests.post", side_effect=requests.Timeout("Gateway timeout")):
        r = client.post("/api/payments/create-order", json={"registration_id": "HNX-FR-0001"})
        assert r.status_code == 400
        assert "Could not reach Razorpay" in r.get_json()["error"]
