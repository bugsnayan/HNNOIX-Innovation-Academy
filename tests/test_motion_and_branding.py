"""Tests for updated logo, background video hero, motion assets, marquees, counters, and exclusions."""

import html as html_lib
import json
from pathlib import Path
import pytest

from db import get_session
from models import Registration


ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"


def test_updated_brand_assets_exist_and_within_40kb():
    """Verify single cropped ® brand logo, favicon, and hero video without removed globe assets."""
    old_header_logo = STATIC_DIR / "images" / "brand" / "hnnoix-logo-header.webp"
    full_webp = STATIC_DIR / "images" / "brand" / "hnnoix-logo.webp"
    full_png = STATIC_DIR / "images" / "brand" / "hnnoix-logo.png"
    favicon = STATIC_DIR / "images" / "brand" / "favicon.png"
    poster = STATIC_DIR / "images" / "brand" / "hero-poster.webp"
    mp4 = STATIC_DIR / "video" / "hnnoix-hero.mp4"
    webm = STATIC_DIR / "video" / "hnnoix-hero.webm"

    assert not old_header_logo.exists(), "Old duplicate header logo must remain deleted"
    for p in (full_webp, full_png, favicon):
        assert p.exists(), f"Missing brand asset: {p}"
        assert p.stat().st_size < 40_000, f"Brand asset exceeds 40 KB: {p.name}"

    assert poster.exists() and poster.stat().st_size < 100_000
    assert mp4.exists() and webm.exists()
    assert (mp4.stat().st_size + webm.stat().st_size) < 4_000_000


def test_home_video_hero_has_muted_loop_poster_and_no_toggle_buttons(client):
    """Home page hero plays decorative muted loop automatically with zero play/pause toggle buttons."""
    html = html_lib.unescape(client.get("/").data.decode("utf-8"))
    assert "css/motion.css" in html
    assert "js/motion.js" in html
    assert 'id="hero-bg-video"' in html
    assert "muted" in html
    assert "loop" in html
    assert "playsinline" in html
    assert 'preload="metadata"' in html
    assert "hero-poster.webp" in html
    assert "hero-video-toggle" not in html
    assert "Play background" not in html
    assert "Pause background" not in html
    assert 'id="scroll-progress-bar"' in html
    assert "reveal-up" in html


def test_about_about_ceo_and_awards_render_flips_and_timeline_without_js(client):
    """Verify stat flip tiles, portrait stage badges, career timeline, no inline logo block, and marquees."""
    about_html = html_lib.unescape(client.get("/about-us").data.decode("utf-8"))
    assert "about-brand-lockup" not in about_html
    assert "India Innovates World Celebrates" in about_html
    assert "300+" in about_html
    assert "HNNOIX at a Glance" in about_html
    assert 'data-step-flow' in about_html

    ceo_html = html_lib.unescape(client.get("/about-ceo").data.decode("utf-8"))
    assert "350+" in ceo_html
    assert "16+" in ceo_html
    assert "17+" in ceo_html
    assert "National &amp; Global" in ceo_html or "National & Global" in ceo_html
    assert "data-stat-flip" in ceo_html
    assert "data-portrait-stage" in ceo_html
    assert "ceo-float-badge--patent" in ceo_html
    assert "ceo-float-badge--globe" in ceo_html
    assert "career-timeline" in ceo_html
    assert "What the CEO Does" in ceo_html
    assert "data-role-rotator" in ceo_html
    assert 'id="ceo-moments-marquee"' in ceo_html
    assert "marquee-ctrl-btn" not in ceo_html
    assert "data-marquee-toggle" not in ceo_html
    assert 'aria-hidden="true"' in ceo_html

    awards_html = html_lib.unescape(client.get("/awards").data.decode("utf-8"))
    assert 'id="recognition-marquee"' in awards_html
    assert 'id="media-strip-marquee"' in awards_html
    assert "marquee-ctrl-btn" not in awards_html
    assert "is-reverse" in awards_html
    assert "latest-ribbon" in awards_html
    assert 'id="portal-lightbox"' in awards_html


def test_registration_payment_confirmation_and_track_exclude_video_and_motion(client):
    """Forms, Review, Payment, Confirmation, Track, Contact, and Policy pages get NO video or scroll animations."""
    # Create one dummy registration for /payment and /confirmation checks
    session = get_session()
    try:
        reg = Registration(
            registration_id="HNX-CS-9901",
            category="college",
            programme="Certified Inventor Fellowship",
            fee=18000,
            base_fee=18000,
            discount_amount=0,
            gst_amount=2746,
            gst_rate=18,
            gst_treatment="inclusive",
            full_name="Test Motion Exclusion",
            dob="2004-05-10",
            age=22,
            email="nomotion@example.com",
            mobile="9876543210",
            form_data=json.dumps({"college": "Test Institute"}),
            consent_version="v1.0",
            consent_timestamp="2026-12-12T00:00:00+00:00",
            payment_status="Paid",
            enrolment_status="Submitted",
            created_at="2026-12-12T00:00:00+00:00",
        )
        session.add(reg)
        session.commit()
    finally:
        session.close()

    excluded_paths = [
        "/register/junior",
        "/register/college",
        "/register/faculty",
        "/register/professional",
        "/payment/HNX-CS-9901",
        "/confirmation/HNX-CS-9901",
        "/track",
        "/contact",
        "/privacy",
        "/terms",
        "/refund-policy",
    ]
    for path in excluded_paths:
        body = client.get(path).data.decode("utf-8")
        assert "hnnoix-hero" not in body, f"Unexpected video reference on {path}"
        assert "hero-bg-video" not in body, f"Unexpected video element on {path}"
        assert "motion.css" not in body, f"Unexpected motion.css on {path}"
        assert "motion.js" not in body, f"Unexpected motion.js on {path}"
        assert "reveal-up" not in body, f"Unexpected reveal animation on {path}"
        assert "scroll-progress-bar" not in body, f"Unexpected scroll progress bar on {path}"


def test_globe_scene_and_script_not_present_on_any_page(client):
    """Verify the removed 3D globe canvas, SVG fallback, partial, and script are absent across all pages."""
    assert not (ROOT / "templates" / "_hero_globe.html").exists()
    assert not (STATIC_DIR / "js" / "hero-globe.js").exists()

    all_paths = [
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
        "/privacy",
        "/terms",
        "/refund-policy",
    ]
    for path in all_paths:
        body = client.get(path).data.decode("utf-8")
        assert "<canvas" not in body, f"Unexpected canvas element on {path}"
        assert "hero-globe" not in body, f"Unexpected hero-globe reference on {path}"
        assert "hero-globe.js" not in body, f"Unexpected hero-globe.js script on {path}"
        assert "data-hero-globe" not in body, f"Unexpected data-hero-globe on {path}"
