"""Automated Playwright layout tests for widescreen desktop (>=1024px) and mobile (<768px) parity."""

import threading
import pytest
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright


@pytest.fixture()
def live_srv(app_instance):
    server = make_server("127.0.0.1", 0, app_instance, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


def test_1920px_container_spans_viewport_and_header_footer_full_width(live_srv):
    """At 1920px, main container content spans >=90% of viewport, header/footer span 100%, no horizontal overflow."""
    routes = ["/", "/register/junior", "/about-us", "/about-ceo", "/awards", "/contact", "/track", "/privacy"]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        for route in routes:
            page.goto(f"{live_srv}{route}", wait_until="domcontentloaded")
            metrics = page.evaluate(
                """() => {
                  const vw = window.innerWidth;
                  const hdr = document.querySelector('.site-header');
                  const ftr = document.querySelector('.site-footer');
                  const mainC = document.querySelector('main.container');
                  const cs = mainC ? getComputedStyle(mainC) : null;
                  const contentW = mainC && cs
                    ? mainC.getBoundingClientRect().width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
                    : 0;
                  return {
                    vw,
                    overflowX: document.documentElement.scrollWidth > vw,
                    hdrW: hdr ? Math.round(hdr.getBoundingClientRect().width) : 0,
                    ftrW: ftr ? Math.round(ftr.getBoundingClientRect().width) : 0,
                    mainBoxW: mainC ? Math.round(mainC.getBoundingClientRect().width) : 0,
                    contentW: Math.round(contentW),
                  };
                }"""
            )
            assert not metrics["overflowX"], f"Horizontal overflow on {route} at 1920px: {metrics}"
            assert metrics["hdrW"] == 1920, f"Header did not span full width on {route}: {metrics}"
            assert metrics["ftrW"] == 1920, f"Footer did not span full width on {route}: {metrics}"
            assert metrics["mainBoxW"] == 1920, f"Container box did not span viewport on {route}: {metrics}"
            assert metrics["contentW"] >= int(1920 * 0.90), f"Content width <90% of 1920px on {route}: {metrics}"
        browser.close()


def test_390px_mobile_single_column_no_overflow_and_hamburger(live_srv):
    """At 390px, page has zero horizontal scrollbar, 4 category cards stack in 1 column, and hamburger works."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(f"{live_srv}/", wait_until="domcontentloaded")

        layout = page.evaluate(
            """() => {
              const cards = Array.from(document.querySelectorAll('.category-card')).map(c => {
                const r = c.getBoundingClientRect();
                return { left: Math.round(r.left), top: Math.round(r.top), w: Math.round(r.width) };
              });
              const hamburger = document.getElementById('nav-hamburger-btn');
              const trackBtn = document.querySelector('.btn-track-primary');
              return {
                overflowX: document.documentElement.scrollWidth > window.innerWidth,
                cards,
                hamburgerH: hamburger ? Math.round(hamburger.getBoundingClientRect().height) : 0,
                trackBtnH: trackBtn ? Math.round(trackBtn.getBoundingClientRect().height) : 0,
              };
            }"""
        )
        assert not layout["overflowX"], f"Mobile 390px horizontal overflow: {layout}"
        assert len(layout["cards"]) == 4
        lefts = {c["left"] for c in layout["cards"]}
        assert len(lefts) == 1, f"Category cards not stacked in 1 column at 390px: {layout['cards']}"
        tops = [c["top"] for c in layout["cards"]]
        assert tops == sorted(tops) and len(set(tops)) == 4, f"Category cards did not stack vertically: {tops}"
        assert layout["hamburgerH"] >= 44
        assert layout["trackBtnH"] >= 44

        # Open & close mobile hamburger menu
        page.click("#nav-hamburger-btn")
        assert page.locator("#mobile-nav-drawer").is_visible()
        page.click("#nav-hamburger-btn")
        assert not page.locator("#mobile-nav-drawer").is_visible()

        # Verify registration page at 390px has no overflow
        page.goto(f"{live_srv}/register/junior", wait_until="domcontentloaded")
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        browser.close()


def test_responsive_image_srcset_and_sizes_present(client):
    """Large hero banners and category card images include srcset and sizes attributes."""
    home_html = client.get("/").data.decode("utf-8")
    assert "card-sm.webp 400w" in home_html
    assert "sizes=" in home_html

    reg_html = client.get("/register/junior").data.decode("utf-8")
    assert "hero-sm.webp 800w" in reg_html
    assert "hero.webp 1600w" in reg_html
