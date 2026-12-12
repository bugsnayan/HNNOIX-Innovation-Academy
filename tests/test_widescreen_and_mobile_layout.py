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


def test_registration_intro_and_gallery_equal_heights_no_overflow(live_srv):
    """At 1440px and 1920px, intro feature cards and 3-image gallery cards share equal heights with zero child overflow."""
    categories = ["junior", "college", "faculty", "professional"]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width in (1440, 1920):
            page = browser.new_page(viewport={"width": width, "height": 1080})
            for cat in categories:
                page.goto(f"{live_srv}/register/{cat}", wait_until="domcontentloaded")
                metrics = page.evaluate(
                    """() => {
                      const vw = window.innerWidth;
                      const hdr = document.querySelector('.site-header').getBoundingClientRect();
                      const h1 = document.querySelector('#category-hero-title').getBoundingClientRect();
                      const who = document.querySelector('.who-panel');
                      const gal = document.querySelector('.gallery-section');
                      const whoR = who.getBoundingClientRect();
                      const galR = gal.getBoundingClientRect();

                      const childOverflows = [];
                      for (const box of [who, gal]) {
                        const pr = box.getBoundingClientRect();
                        for (const el of box.querySelectorAll('*')) {
                          const r = el.getBoundingClientRect();
                          if (r.width === 0 && r.height === 0) continue;
                          if (r.right > pr.right + 1.5 || r.left < pr.left - 1.5) {
                            childOverflows.push({
                              parent: box.className,
                              tag: el.tagName,
                              cls: el.className,
                              elRight: Math.round(r.right),
                              parentRight: Math.round(pr.right),
                            });
                          }
                        }
                      }

                      const featHeights = Array.from(document.querySelectorAll('.what-do-card')).map(
                        e => Math.round(e.getBoundingClientRect().height)
                      );
                      const imgHeights = Array.from(document.querySelectorAll('.gallery-figure')).map(
                        e => Math.round(e.getBoundingClientRect().height)
                      );
                      return {
                        overflowX: document.documentElement.scrollWidth > vw,
                        hdrBottom: Math.round(hdr.bottom),
                        h1Top: Math.round(h1.top),
                        stacked: galR.top >= whoR.bottom - 1,
                        childOverflows,
                        featHeights,
                        imgHeights,
                      };
                    }"""
                )
                assert not metrics["overflowX"], f"Horizontal overflow on /register/{cat} at {width}px"
                assert metrics["h1Top"] >= metrics["hdrBottom"], f"Hero H1 hidden behind sticky header on {cat}@{width}: {metrics}"
                assert metrics["stacked"], f"Intro card and gallery should stack cleanly on {cat}@{width}: {metrics}"
                assert not metrics["childOverflows"], f"Elements overflowed parent box on {cat}@{width}: {metrics['childOverflows']}"
                assert len(metrics["featHeights"]) == 3 and max(metrics["featHeights"]) - min(metrics["featHeights"]) <= 1, (
                    f"Feature cards unequal height on {cat}@{width}: {metrics['featHeights']}"
                )
                assert len(metrics["imgHeights"]) == 3 and max(metrics["imgHeights"]) - min(metrics["imgHeights"]) <= 1, (
                    f"Gallery cards unequal height on {cat}@{width}: {metrics['imgHeights']}"
                )
            page.close()
        browser.close()


def test_about_ceo_events_grid_pagination_and_filters(live_srv):
    """At 1440px and 1920px, /about-ceo events grid fills complete rows, aligns heights, centers Show more, and adds remaining/20 cards."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width in (1440, 1920):
            page = browser.new_page(viewport={"width": width, "height": 1080})
            page.goto(f"{live_srv}/about-ceo", wait_until="domcontentloaded")
            page.wait_for_timeout(150)

            init = page.evaluate(
                """() => {
                  const grid = document.getElementById('events-grid');
                  const cards = Array.from(grid.querySelectorAll('.event-card'));
                  const vis = cards.filter(c => !c.hidden);
                  const cols = getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length;
                  const btn = document.getElementById('show-more-events-btn');
                  const br = btn.getBoundingClientRect();
                  const gr = grid.getBoundingClientRect();
                  const heights = [...new Set(vis.map(c => Math.round(c.getBoundingClientRect().height)))];
                  const btnCenter = (br.left + br.right) / 2;
                  const gridCenter = (gr.left + gr.right) / 2;
                  return {
                    total: cards.length,
                    shown: vis.length,
                    cols,
                    heights,
                    btnText: btn.textContent.trim(),
                    centerDiff: Math.abs(btnCenter - gridCenter),
                    overflowX: document.documentElement.scrollWidth > window.innerWidth,
                  };
                }"""
            )
            assert not init["overflowX"]
            assert init["cols"] == 4
            assert init["shown"] == 12 and init["shown"] % init["cols"] == 0
            assert len(init["heights"]) == 1, f"Cards in rows should share uniform height: {init['heights']}"
            assert init["centerDiff"] <= 2, f"Show more button not horizontally centered: {init}"

            # Click button via keyboard Enter -> reveals remaining 16 (min(20, 28 - 12)) and focuses first new card
            btn = page.locator("#show-more-events-btn")
            btn.focus()
            btn.press("Enter")
            page.wait_for_timeout(260)

            after = page.evaluate(
                """() => {
                  const grid = document.getElementById('events-grid');
                  const vis = Array.from(grid.querySelectorAll('.event-card')).filter(c => !c.hidden);
                  const cols = getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length;
                  const heights = [...new Set(vis.map(c => Math.round(c.getBoundingClientRect().height)))];
                  const btnHidden = document.getElementById('show-more-events-btn').hidden;
                  const allShownText = document.getElementById('events-all-shown').textContent.trim();
                  const activeIsNew = document.activeElement && document.activeElement.classList.contains('event-card');
                  return {
                    shown: vis.length,
                    cols,
                    heights,
                    btnHidden,
                    allShownText,
                    activeIsNew,
                    note: document.getElementById('events-count-note').textContent.trim(),
                  };
                }"""
            )
            assert after["shown"] == init["total"] == 28
            assert after["shown"] % after["cols"] == 0
            assert len(after["heights"]) == 1
            assert after["btnHidden"] is True
            assert after["allShownText"] == "All events shown"
            assert after["activeIsNew"] is True
            assert after["note"] == "Showing 28 of 28 events"

            # Filter chip resets count accurately
            page.click('[data-event-filter="Academic sessions"]')
            filtered_count = page.evaluate(
                "Array.from(document.querySelectorAll('#events-grid .event-card')).filter(c => !c.hidden).length"
            )
            assert filtered_count == 11
            page.close()

        # Verify without JavaScript: all 28 events remain visible
        nojs_ctx = browser.new_context(viewport={"width": 1440, "height": 1080}, java_script_enabled=False)
        nojs_page = nojs_ctx.new_page()
        nojs_page.goto(f"{live_srv}/about-ceo", wait_until="domcontentloaded")
        nojs_visible = nojs_page.evaluate(
            "Array.from(document.querySelectorAll('#events-grid .event-card')).filter(c => getComputedStyle(c).display !== 'none').length"
        )
        assert nojs_visible == 28
        nojs_ctx.close()
        browser.close()
