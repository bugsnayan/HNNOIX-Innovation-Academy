"""Tests for category-specific themed experience on /, /register/<slug>, /payment, /confirmation, and /track."""

import html as html_lib
import os
import pytest

from category_themes import get_category_theme, load_category_themes


STATIC_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")


@pytest.mark.parametrize("slug", ["junior", "college", "faculty", "professional"])
def test_category_page_loads_own_theme_image_accent_and_wording(client, slug):
    theme = get_category_theme(slug)
    assert theme is not None

    resp = client.get(f"/register/{slug}")
    assert resp.status_code == 200
    raw_html = resp.data.decode("utf-8")
    page_text = html_lib.unescape(raw_html)

    # Body theme attribute & CSS custom property accent
    assert f'data-theme="{slug}"' in raw_html
    assert f'--color-accent: {theme["accent"]["hex"]}' in raw_html

    # Hero & gallery images + switch link
    assert theme["hero_image"] in raw_html
    for item in theme["gallery"]:
        assert item["src"] in raw_html
        assert item["caption"] in page_text
    assert "Not your category? Switch" in page_text

    # Audience-specific copy and form hints
    assert theme["badge_text"] in page_text
    assert theme["tagline"] in page_text
    assert theme["who_this_is_for"] in page_text
    assert theme["form_hints"]["intro_note"] in page_text
    for pt in theme["what_you_will_do"]:
        assert pt["title"] in page_text


@pytest.mark.parametrize("bad_slug", ["unknown", "school", "postdoc", "vip-track", "123"])
def test_unknown_category_slug_returns_404(client, bad_slug):
    resp = client.get(f"/register/{bad_slug}")
    assert resp.status_code == 404


def test_category_images_exist_within_size_budgets_and_credits_listed():
    themes = load_category_themes()
    credits_path = os.path.join(STATIC_ROOT, "images", "CREDITS.md")
    assert os.path.isfile(credits_path)
    credits_text = open(credits_path, encoding="utf-8").read()

    for slug, theme in themes.items():
        hero_rel = theme["hero_image"].lstrip("/").replace("/", os.sep)
        hero_abs = os.path.join(os.path.dirname(STATIC_ROOT), hero_rel)
        assert os.path.isfile(hero_abs)
        assert os.path.getsize(hero_abs) <= 150 * 1024

        card_rel = theme["card_image"].lstrip("/").replace("/", os.sep)
        card_abs = os.path.join(os.path.dirname(STATIC_ROOT), card_rel)
        assert os.path.isfile(card_abs)

        for photo in theme["gallery"]:
            g_rel = photo["src"].lstrip("/").replace("/", os.sep)
            g_abs = os.path.join(os.path.dirname(STATIC_ROOT), g_rel)
            assert os.path.isfile(g_abs)
            assert os.path.getsize(g_abs) <= 60 * 1024

        assert f"categories/{slug}/" in credits_text


def test_home_and_funnel_pages_carry_category_theme(client):
    home_html = client.get("/").data.decode("utf-8")
    for slug, theme in load_category_themes().items():
        assert theme["card_image"] in home_html
        assert f'--card-accent: {theme["accent"]["hex"]}' in home_html

    # Seeded sample HNX-CS-0001 belongs to 'college'
    pay_html = client.get("/payment/HNX-CS-0001").data.decode("utf-8")
    college_theme = get_category_theme("college")
    assert 'data-theme="college"' in pay_html
    assert college_theme["card_image"] in pay_html

    conf_html = client.get("/confirmation/HNX-CS-0001").data.decode("utf-8")
    assert 'data-theme="college"' in conf_html
    assert college_theme["card_image"] in conf_html

    # Track page carries theme once verified with OTP
    otp = client.post("/api/track/send-otp", json={"registration_id": "HNX-CS-0001"}).get_json()["sandbox_code"]
    assert client.post("/api/track/verify", json={"registration_id": "HNX-CS-0001", "code": otp}).status_code == 200
    track_html = client.get("/track?registration_id=HNX-CS-0001").data.decode("utf-8")
    assert 'data-theme="college"' in track_html
    assert college_theme["card_image"] in track_html
