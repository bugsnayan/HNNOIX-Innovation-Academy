"""
Database-backed sliding-window rate limiter.
Works across local processes and Vercel serverless instances.
"""

from datetime import datetime, timedelta, timezone
from flask import request

from config import Config
from db import get_session
from models import RateLimitHit


def _client_identifier():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.remote_addr or "unknown")[:64]


def check_rate_limit(scope: str, limit: int, window_seconds: int):
    """
    Record an attempt for (scope, client_ip) and return (allowed: bool, remaining: int).
    Prunes expired hits older than window_seconds.
    """
    if not Config.RATE_LIMIT_ENABLED:
        return True, limit

    bucket_key = f"{scope}:{_client_identifier()}"
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=window_seconds)

    session = get_session()
    try:
        # Remove expired entries for this bucket
        session.query(RateLimitHit).filter(
            RateLimitHit.bucket_key == bucket_key,
            RateLimitHit.created_at < cutoff,
        ).delete(synchronize_session=False)

        recent_count = (
            session.query(RateLimitHit)
            .filter(
                RateLimitHit.bucket_key == bucket_key,
                RateLimitHit.created_at >= cutoff,
            )
            .count()
        )

        if recent_count >= limit:
            session.commit()
            return False, 0

        session.add(RateLimitHit(bucket_key=bucket_key, created_at=now))
        session.commit()
        return True, max(0, limit - (recent_count + 1))
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
