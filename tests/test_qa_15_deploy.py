"""Area 15 QA Tests: Deployment readiness (PostgreSQL guard, fail-fast env checks, /health)."""

import os
from config import Config


def test_qa_15_1_health_endpoint_exists(client):
    resp = client.get("/health")
    assert resp.status_code == 200


def test_qa_15_2_vercel_must_require_postgres_not_sqlite_tmp(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("HNNOIX_DB_PATH", raising=False)
    url = Config.get_database_url()
    assert not url.startswith("sqlite:"), "Deployed Vercel environment must not fall back to ephemeral /tmp SQLite"


def test_qa_15_3_env_example_documents_all_config_keys():
    with open(".env.example", "r", encoding="utf-8") as f:
        env_text = f.read()
    for key in (
        "SECRET_KEY",
        "DATABASE_URL",
        "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET",
        "RAZORPAY_WEBHOOK_SECRET",
        "CRON_SECRET",
        "BOOTSTRAP_ADMIN_EMAIL",
        "BOOTSTRAP_ADMIN_PASSWORD",
    ):
        assert key in env_text
