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

    # Hero & gallery images + reusable pill back button linking to /
    assert theme["hero_image"] in raw_html
    for item in theme["gallery"]:
        assert item["src"] in raw_html
        assert item["caption"] in page_text
    assert "Not your category? Switch" in page_text
    assert 'id="switch-category-link"' in raw_html
    assert "ui-back-btn--pill" in raw_html
    assert "cat-switch-btn" in raw_html
    assert 'href="/"' in raw_html
    assert 'aria-label="Not your category? Switch – Go back to choose a different registration category"' in page_text
    assert 'title="Go back to choose a different registration category"' in page_text
    assert 'class="ui-back-circle cat-switch-circle"' in raw_html
    assert 'stroke-width="2"' in raw_html
    assert "← Not your category? Switch" not in page_text

    # Audience-specific copy and form hints
    assert theme["badge_text"] in page_text
    assert theme["tagline"] in page_text
    assert theme["who_this_is_for"] in page_text
    assert theme["form_hints"]["intro_note"] in page_text
    for pt in theme["what_you_will_do"]:
        assert pt["title"] in page_text


@pytest.mark.parametrize("route", ["/privacy", "/terms", "/refund-policy", "/track"])
def test_policy_and_track_pages_render_circle_back_button(client, route):
    """Policy and tracking pages render the shared navy circled back button with / fallback."""
    resp = client.get(route)
    assert resp.status_code == 200
    raw = resp.data.decode("utf-8")
    assert "ui-back-btn--circle" in raw
    assert "ui-back-btn--navy" in raw
    assert "js-history-back" in raw
    assert 'href="/"' in raw
    assert 'aria-label="Go back"' in raw
    assert 'title="Back"' in raw
    assert "<svg" in raw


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


def test_home_cards_uniform_info_rows_and_track_ctas(client):
    """Each home category card must expose identical info rows and distinct /track CTAs."""
    from html.parser import HTMLParser

    class CardMetaParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_card = False
            self.card_depth = 0
            self.in_meta_key = False
            self.cards = []
            self.current_keys = []
            self.cur_buf = []

        def handle_starttag(self, tag, attrs):
            attr_dict = dict(attrs)
            cls = attr_dict.get("class", "").split()
            if tag == "a" and "category-card" in cls:
                self.in_card = True
                self.card_depth = 1
                self.current_keys = []
            elif self.in_card:
                self.card_depth += 1
                if "meta-key" in cls:
                    self.in_meta_key = True
                    self.cur_buf = []

        def handle_endtag(self, tag):
            if self.in_meta_key and tag == "span":
                self.in_meta_key = False
                self.current_keys.append("".join(self.cur_buf).strip())
            if self.in_card:
                self.card_depth -= 1
                if tag == "a" and self.card_depth == 0:
                    self.in_card = False
                    self.cards.append(self.current_keys)

        def handle_data(self, data):
            if self.in_meta_key:
                self.cur_buf.append(data)

    home_html = html_lib.unescape(client.get("/").data.decode("utf-8"))
    parser = CardMetaParser()
    parser.feed(home_html)

    assert len(parser.cards) == 4
    for keys in parser.cards:
        assert keys == ["Eligibility", "Duration", "Base Fee"]

    # Concise card copy checks (scoped to the category cards grid)
    cards_section = home_html.split('class="category-grid"')[1].split("</section>")[0]
    assert "Classes 6–12" in cards_section
    assert "Enrolled UG/PG students" in cards_section
    assert "ages 9–20" not in cards_section
    assert "₹9,000 – ₹12,000" in cards_section
    assert "6–8" in cards_section and "9–12" in cards_section

    # Comparison table uses single-source DB fees and single-line concise eligibility
    table_section = home_html.split('comparison-table')[1].split("</table>")[0]
    assert "Years 1–5" not in table_section
    assert "Classes 6–12" in table_section
    assert "UG / PG students" in table_section
    assert "Classes 6–8:" in table_section and "₹9,000" in table_section
    assert "Classes 9–12:" in table_section and "₹12,000" in table_section
    assert "₹18,000" in table_section
    assert "₹24,000" in table_section
    assert "₹30,000" in table_section

    # Header must not duplicate /track; hero & footer keep /track CTAs
    nav_html = home_html.split('<nav class="nav-links"')[1].split("</nav>")[0]
    assert "/track" not in nav_html
    assert 'class="nav-track-btn"' not in home_html
    assert 'class="btn btn-track-primary"' in home_html
    assert home_html.count('href="/track"') >= 2


@pytest.mark.parametrize("slug", ["junior", "college", "faculty", "professional"])
def test_registration_summary_rail_order_and_junior_tiers(client, slug):
    """Registration sidebar shows ordered summary rows, Junior tier preview, and Track CTA."""
    raw = html_lib.unescape(client.get(f"/register/{slug}").data.decode("utf-8"))

    # Strict order inside sticky-summary-rail: Programme -> Duration -> Base Fee -> GST -> Total Payable
    rail_html = raw.split('class="sticky-summary-rail"')[1].split("</aside>")[0]
    idx_prog = rail_html.index("<span>Programme</span>")
    idx_dur = rail_html.index("<span>Duration</span>")
    idx_base = rail_html.index("<span>Base Fee</span>")
    idx_gst = rail_html.index("<span>GST (")
    idx_tot = rail_html.index("<span>Total Payable</span>")
    assert idx_prog < idx_dur < idx_base < idx_gst < idx_tot

    nav_html = raw.split('<nav class="nav-links"')[1].split("</nav>")[0]
    assert "/track" not in nav_html
    assert 'class="btn btn-track-primary rail-track-btn"' in raw
    assert "Select class to view fee" not in raw

    if slug == "junior":
        assert "₹9,000 – ₹12,000" in raw
        assert "Classes 6–8: ₹9,000" in raw
        assert "Classes 9–12: ₹12,000" in raw
