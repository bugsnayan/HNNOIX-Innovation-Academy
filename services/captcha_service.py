"""
CAPTCHA / bot-protection verification service.
Supports Cloudflare Turnstile and hCaptcha when CAPTCHA_ENABLED=true.
"""

import requests
from flask import request

from config import Config

VERIFY_URLS = {
    "turnstile": "https://challenges.cloudflare.com/turnstile/v0/siteverify",
    "hcaptcha": "https://api.hcaptcha.com/siteverify",
}


def get_captcha_token_from_request() -> str:
    """Extract CAPTCHA response token from form or JSON payload."""
    if request.is_json:
        data = request.get_json(silent=True) or {}
        return (data.get("captcha_token") or data.get("cf-turnstile-response") or "").strip()
    return (
        request.form.get("cf-turnstile-response")
        or request.form.get("h-captcha-response")
        or request.form.get("captcha_token")
        or ""
    ).strip()


def verify_captcha(token: str) -> tuple[bool, str | None]:
    """
    Verify CAPTCHA token against configured provider.
    When CAPTCHA_ENABLED is false (local dev / test mode), passes with no external call.
    """
    if not Config.CAPTCHA_ENABLED:
        return True, None

    if not Config.CAPTCHA_SECRET_KEY:
        return False, "CAPTCHA is enabled but CAPTCHA_SECRET_KEY is not configured."

    if not token:
        return False, "Please complete the bot verification challenge."

    verify_url = VERIFY_URLS.get(Config.CAPTCHA_PROVIDER)
    if not verify_url:
        return False, f"Unsupported CAPTCHA provider: {Config.CAPTCHA_PROVIDER}"

    try:
        resp = requests.post(
            verify_url,
            data={"secret": Config.CAPTCHA_SECRET_KEY, "response": token},
            timeout=5,
        )
        payload = resp.json()
    except Exception:
        return False, "Unable to verify CAPTCHA challenge. Please try again."

    if not payload.get("success"):
        return False, "Bot verification failed. Please retry the challenge."
    return True, None
