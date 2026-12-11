"""Area 13 QA Tests: Playwright E2E journeys, 360px/768px/1280px responsive checks, keyboard nav, Back/refresh, and axe-core."""

import os
import threading
import pyotp
import pytest
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
from axe_playwright_python.sync_playwright import Axe

from db import get_session
from models import Registration, StaffUser

SCREENSHOT_DIR = r"C:\Users\nayan\.gemini\antigravity\brain\c7a2acb1-281a-430a-b1bf-40d111e3bf6f\qa_screenshots"


@pytest.fixture()
def live_server(app_instance):
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    server = make_server("127.0.0.1", 0, app_instance, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


@pytest.mark.parametrize("browser_name", ["chromium", "firefox", "webkit"])
@pytest.mark.parametrize("width,height", [(360, 800), (768, 1024), (1280, 800)])
def test_qa_13_1_responsive_no_overflow_and_no_console_errors(live_server, browser_name, width, height):
    with sync_playwright() as p:
        browser = getattr(p, browser_name).launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        for route in ["/", "/register/junior", "/track", "/admin/login"]:
            page.goto(f"{live_server}{route}", wait_until="domcontentloaded")
            overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            if overflow:
                shot = os.path.join(
                    SCREENSHOT_DIR,
                    f"overflow_{browser_name}_{width}_{route.strip('/').replace('/', '_') or 'home'}.png",
                )
                page.screenshot(path=shot, full_page=True)
            assert not overflow, f"Horizontal overflow on {route} at {width}px ({browser_name})"

            if browser_name == "chromium" and width in (360, 1280) and route in ("/", "/register/junior"):
                shot = os.path.join(
                    SCREENSHOT_DIR,
                    f"review_{width}_{route.strip('/').replace('/', '_') or 'home'}.png",
                )
                page.screenshot(path=shot, full_page=True)

        assert not errors, f"Console/page errors in {browser_name} at {width}px: {errors}"
        browser.close()


def test_qa_13_2_axe_wcag_aa_accessibility_scan_and_keyboard_nav(live_server):
    axe = Axe()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        for route in ["/", "/register/junior", "/track", "/admin/login"]:
            page.goto(f"{live_server}{route}", wait_until="domcontentloaded")
            results = axe.run(page)
            violations = results.response.get("violations", [])
            serious = [v for v in violations if v.get("impact") in ("critical", "serious")]
            if serious:
                shot = os.path.join(SCREENSHOT_DIR, f"a11y_{route.strip('/').replace('/', '_') or 'home'}.png")
                page.screenshot(path=shot, full_page=True)
            assert not serious, f"WCAG 2.1 AA serious/critical violations on {route}: {serious}"

        # Keyboard-only Tab navigation reaches interactive links/controls
        page.goto(f"{live_server}/", wait_until="domcontentloaded")
        page.keyboard.press("Tab")
        active_tag = page.evaluate("document.activeElement.tagName")
        assert active_tag in ("A", "BUTTON", "INPUT")
        browser.close()


def _fill_step2_and_submit(page, mobile="9876543210", is_junior=False):
    page.fill("#whatsapp_number", mobile)
    page.select_option("#preferred_batch_mode", "Weekend – Live Online")
    page.select_option("#referral_source", "LinkedIn")
    page.click('[data-step-panel="2"] .next-step-btn')
    if is_junior:
        page.check("#parent_consent")
    page.check("#terms_accepted")
    page.check("#refund_policy_accepted")
    page.check("#declaration_accepted")
    page.click('button[type="submit"]:has-text("Proceed to Payment")')


def test_qa_13_3_e2e_all_four_categories_back_refresh_and_admin_flow(live_server):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})

        # 1. Junior journey + refresh on payment page does not duplicate
        page.goto(f"{live_server}/register/junior", wait_until="domcontentloaded")
        page.fill("#student_full_name", "E2E Junior")
        page.fill("#dob", "2013-05-14")
        page.select_option("#student_class", "8")
        page.fill("#school_name", "E2E Public School")
        page.fill("#city", "Pune")
        page.fill("#state", "Maharashtra")
        page.fill("#parent_name", "E2E Parent")
        page.select_option("#guardian_relationship", "Mother")
        page.fill("#parent_email", "e2e.parent@example.invalid")
        page.fill("#emergency_contact", "9876543211")
        page.fill("#parent_mobile", "9876543210")

        page.click("#send-parent-otp-btn")
        page.wait_for_selector("#parent-otp-verify-row:not([hidden])")
        otp_text = page.inner_text("#parent-otp-status")
        otp_code = otp_text.split("Sandbox OTP: ")[1].split(")")[0].strip()
        page.fill("#parent_otp_code", otp_code)
        page.click("#verify-parent-otp-btn")
        page.wait_for_function("document.getElementById('parent-otp-status').innerText.includes('verified')")

        page.click('[data-step-panel="1"] .next-step-btn')
        _fill_step2_and_submit(page, is_junior=True)
        page.wait_for_url("**/payment/HNX-JR-*")

        # Refresh payment page & verify no duplicate registration created
        page.reload(wait_until="domcontentloaded")
        session = get_session()
        try:
            jr_count = session.query(Registration).filter(Registration.full_name == "E2E Junior").count()
            assert jr_count == 1
        finally:
            session.close()

        # 2. College journey
        page.goto(f"{live_server}/register/college", wait_until="domcontentloaded")
        page.fill("#full_name", "E2E College")
        page.fill("#dob", "2004-06-15")
        page.fill("#college_name", "E2E Institute")
        page.fill("#enrolment_number", "ENR9988")
        page.fill("#course", "B.Tech")
        page.fill("#branch", "CSE")
        page.select_option("#year", "3")
        page.select_option("#expected_graduation_year", "2027")
        page.fill("#city", "Kochi")
        page.fill("#state", "Kerala")
        page.fill("#email", "e2e.college@example.invalid")
        page.fill("#mobile", "9876543210")
        page.click('[data-step-panel="1"] .next-step-btn')
        _fill_step2_and_submit(page)
        page.wait_for_url("**/payment/HNX-CS-*")

        # 3. Faculty journey
        page.goto(f"{live_server}/register/faculty", wait_until="domcontentloaded")
        page.fill("#full_name", "Dr E2E Faculty")
        page.fill("#institution", "E2E University")
        page.fill("#department", "ECE")
        page.fill("#designation", "Professor")
        page.fill("#qualification", "Ph.D.")
        page.fill("#years_of_experience", "10")
        page.fill("#employee_id", "FAC-101")
        page.fill("#research_areas", "VLSI")
        page.fill("#email", "e2e.faculty@univ.example.edu")
        page.fill("#mobile", "9876543210")
        page.click('[data-step-panel="1"] .next-step-btn')
        _fill_step2_and_submit(page)
        page.wait_for_url("**/payment/HNX-FR-*")

        # 4. Professional journey
        page.goto(f"{live_server}/register/professional", wait_until="domcontentloaded")
        page.fill("#full_name", "E2E Pro")
        page.fill("#organisation", "E2E Systems")
        page.fill("#designation", "Architect")
        page.select_option("#industry_sector", "Telecom & Networking")
        page.fill("#years_of_experience", "9")
        page.fill("#domain_expertise", "5G")
        page.fill("#email", "e2e.pro@example.invalid")
        page.fill("#mobile", "9876543210")
        page.click('[data-step-panel="1"] .next-step-btn')
        _fill_step2_and_submit(page)
        page.wait_for_url("**/payment/HNX-IP-*")

        # 5. Track Registration journey
        page.goto(f"{live_server}/track", wait_until="domcontentloaded")
        page.fill("#track_reg_id", "HNX-CS-0001")
        page.click("#track-send-otp-btn")
        page.wait_for_selector("#track-otp-box:not([hidden])")
        track_msg = page.inner_text("#track-alert")
        t_code = track_msg.split("Sandbox OTP: ")[1].split(")")[0].strip()
        page.fill("#track_otp_code", t_code)
        page.click("#track-verify-otp-btn")
        page.wait_for_url("**/track?registration_id=HNX-CS-0001")
        assert "View / Download Receipt" in page.content()

        # 6. Admin journey (Super Admin login + MFA + view + status change + logout)
        page.goto(f"{live_server}/admin/login", wait_until="domcontentloaded")
        page.fill("#email", "super@hnnoix.test")
        page.fill("#password", "StrongPass!123")
        page.click('button[type="submit"]')
        page.wait_for_url("**/admin/mfa")

        session = get_session()
        try:
            staff = session.query(StaffUser).filter(StaffUser.email == "super@hnnoix.test").first()
            totp_code = pyotp.TOTP(staff.totp_secret).now()
        finally:
            session.close()

        page.fill("#code", totp_code)
        page.click('button[type="submit"]')
        page.wait_for_url("**/admin")
        assert "E2E Junior" in page.content()
        page.screenshot(path=os.path.join(SCREENSHOT_DIR, "admin_desktop_1280.png"), full_page=True)

        page.click('button:has-text("Sign Out")')
        page.wait_for_url("**/admin/login")
        browser.close()


def test_qa_13_4_home_card_bounds_and_track_entry_points(live_server):
    """Ensure every .category-card child stays inside the 24px content box across all widths & large text, and /track entry points work."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for width in (360, 768, 1024, 1280, 1440):
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.goto(f"{live_server}/", wait_until="load")
            res = page.evaluate("""() => {
                const sw = document.documentElement.scrollWidth;
                const cw = document.documentElement.clientWidth;
                const overflows = [];
                document.querySelectorAll('.category-card').forEach((card, idx) => {
                    const cs = getComputedStyle(card);
                    const cr = card.getBoundingClientRect();
                    const cLeft = cr.left + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft);
                    const cRight = cr.right - parseFloat(cs.borderRightWidth) - parseFloat(cs.paddingRight);
                    card.querySelectorAll('*').forEach(el => {
                        const r = el.getBoundingClientRect();
                        if (r.right > cRight + 0.5 || r.left < cLeft - 0.5) {
                            overflows.push({ card: idx, tag: el.tagName, cls: el.className });
                        }
                    });
                });
                return { sw, cw, overflows };
            }""")
            assert res["sw"] <= res["cw"], f"Viewport horizontal overflow at {width}px: {res}"
            assert not res["overflows"], f"Card content overflow at {width}px: {res['overflows']}"
            page.close()

        # Large-text (20px root font size) check at 1280px
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(f"{live_server}/", wait_until="load")

        # Section 3 comparison table checks at 1280px
        table_check = page.evaluate("""() => {
            const tbl = document.querySelector('.comparison-table');
            const text = tbl ? tbl.innerText : '';
            const rows = Array.from(document.querySelectorAll('.comparison-table tbody tr'));
            const eligSingleLine = rows.every(r => {
                const el = r.querySelector('.col-eligibility .nbr');
                const rect = el.getBoundingClientRect();
                const lh = parseFloat(getComputedStyle(el).lineHeight) || 20;
                return rect.height <= lh * 1.4;
            });
            const durSingleLine = rows.every(r => {
                const el = r.querySelector('.col-duration .nbr');
                const rect = el.getBoundingClientRect();
                const lh = parseFloat(getComputedStyle(el).lineHeight) || 20;
                return rect.height <= lh * 1.4;
            });
            const heights = rows.map(r => Math.round(r.getBoundingClientRect().height));
            return {
                hasYears15: text.includes('Years 1–5'),
                eligSingleLine,
                durSingleLine,
                equalRowHeights: Math.max(...heights) - Math.min(...heights) <= 1,
                heights,
            };
        }""")
        assert not table_check["hasYears15"]
        assert table_check["eligSingleLine"], f"Comparison Eligibility wrapped: {table_check}"
        assert table_check["durSingleLine"], f"Comparison Duration wrapped: {table_check}"
        assert table_check["equalRowHeights"], f"Row heights mismatch: {table_check}"

        page.evaluate("() => { document.documentElement.style.fontSize = '20px'; }")
        large_res = page.evaluate("""() => {
            const overflows = [];
            document.querySelectorAll('.category-card').forEach((card, idx) => {
                const cs = getComputedStyle(card);
                const cr = card.getBoundingClientRect();
                const cRight = cr.right - parseFloat(cs.borderRightWidth) - parseFloat(cs.paddingRight);
                card.querySelectorAll('*').forEach(el => {
                    if (el.getBoundingClientRect().right > cRight + 0.5) overflows.push(idx);
                });
            });
            return { sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, overflows };
        }""")
        assert large_res["sw"] <= large_res["cw"]
        assert not large_res["overflows"]

        # Verify /track opens from home panel CTA, footer link, and registration summary link
        page.click("a.btn-track-primary")
        page.wait_for_url("**/track")
        page.goto(f"{live_server}/", wait_until="load")
        page.click("footer a[href='/track']")
        page.wait_for_url("**/track")
        page.goto(f"{live_server}/register/junior", wait_until="load")
        page.click("a.rail-track-btn")
        page.wait_for_url("**/track")

        page.close()
        browser.close()


def test_qa_13_5_category_back_button_layout_contrast_keyboard_and_guard(live_server):
    """Verify reusable pill back button on all 4 category pages: tap size, no overlap, AA contrast, keyboard Enter, and in-page leave guard."""
    axe = Axe()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for slug in ("junior", "college", "faculty", "professional"):
            for width in (360, 768, 1280):
                page = browser.new_page(viewport={"width": width, "height": 900})
                page.goto(f"{live_server}/register/{slug}", wait_until="load")
                metrics = page.evaluate("""() => {
                    const sw = document.documentElement.scrollWidth;
                    const cw = document.documentElement.clientWidth;
                    const btn = document.getElementById('switch-category-link');
                    const circle = btn.querySelector('.ui-back-circle');
                    const hero = document.querySelector('.category-hero');
                    const badge = document.querySelector('.cat-badge-pill');
                    const hdr = document.querySelector('.site-header');
                    const br = btn.getBoundingClientRect();
                    const cr = circle.getBoundingClientRect();
                    const hr = hero.getBoundingClientRect();
                    const bdr = badge.getBoundingClientRect();
                    const hdrr = hdr.getBoundingClientRect();
                    const overlaps = (a, b) => !(a.right <= b.left + 0.5 || a.left >= b.right - 0.5 || a.bottom <= b.top + 0.5 || a.top >= b.bottom - 0.5);
                    return {
                        sw, cw,
                        btnW: Math.round(br.width),
                        btnH: Math.round(br.height),
                        circleW: Math.round(cr.width),
                        circleH: Math.round(cr.height),
                        heroGap: Math.round(hr.top - br.bottom),
                        heroLeftDiff: Math.round(Math.abs(br.left - hr.left)),
                        overlapHero: overlaps(br, hr),
                        overlapBadge: overlaps(br, bdr),
                        overlapHeader: overlaps(br, hdrr),
                        badgeBelowOnMobile: bdr.top >= br.bottom - 0.5,
                    };
                }""")
                assert metrics["sw"] <= metrics["cw"], f"Overflow on {slug} at {width}px: {metrics}"
                min_h = 44 if width <= 640 else 36
                assert metrics["btnW"] >= 44 and metrics["btnH"] >= min_h
                expected_circle = 36 if width <= 640 else 32
                assert metrics["circleW"] == expected_circle and metrics["circleH"] == expected_circle
                assert metrics["heroLeftDiff"] <= 1
                assert not metrics["overlapHero"]
                assert not metrics["overlapBadge"]
                assert not metrics["overlapHeader"]
                if width == 360:
                    assert metrics["badgeBelowOnMobile"]
                page.close()

            # WCAG AA scan on each category page
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"{live_server}/register/{slug}", wait_until="load")
            res = axe.run(page)
            serious = [v for v in res.response.get("violations", []) if v.get("impact") in ("critical", "serious")]
            assert not serious, f"AA violation on /register/{slug}: {serious}"
            page.close()

        # Keyboard Tab + Enter navigates cleanly when form is unmodified
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(f"{live_server}/register/junior", wait_until="load")
        page.focus("#switch-category-link")
        page.keyboard.press("Enter")
        page.wait_for_url(f"{live_server}/")

        # Unsaved form changes show in-page Stay/Leave confirmation without alert/confirm
        page.goto(f"{live_server}/register/junior", wait_until="load")
        page.fill("#student_full_name", "Aarav Verma")
        page.click("#switch-category-link")
        assert page.is_visible("#leave-confirm-dialog")
        assert "You have unsaved details. Leave this page?" in page.inner_text("#leave-confirm-dialog")
        page.click("#leave-stay-btn")
        assert not page.is_visible("#leave-confirm-dialog")
        assert "/register/junior" in page.url

        page.click("#switch-category-link")
        page.click("#leave-confirm-btn")
        page.wait_for_url(f"{live_server}/")

        page.close()
        browser.close()


def test_qa_13_6_policy_and_track_circle_back_button_and_history(live_server):
    """Verify circled navy back button on /privacy, /terms, /refund-policy, and /track: sizes, AA contrast, keyboard Enter, and history vs / fallback."""
    axe = Axe()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for route in ("/privacy", "/terms", "/refund-policy", "/track"):
            for width in (360, 768, 1280):
                page = browser.new_page(viewport={"width": width, "height": 900})
                page.goto(f"{live_server}{route}", wait_until="load")
                metrics = page.evaluate("""() => {
                    const sw = document.documentElement.scrollWidth;
                    const cw = document.documentElement.clientWidth;
                    const btn = document.querySelector('a.ui-back-btn--circle');
                    const vis = btn.querySelector('.ui-back-circle');
                    const nextBlock = document.querySelector('.page-back-row').nextElementSibling;
                    const br = btn.getBoundingClientRect();
                    const vr = vis.getBoundingClientRect();
                    const nr = nextBlock.getBoundingClientRect();
                    const hdr = document.querySelector('.site-header').getBoundingClientRect();
                    return {
                        sw, cw,
                        href: btn.getAttribute('href'),
                        tapW: Math.round(br.width),
                        tapH: Math.round(br.height),
                        circleW: Math.round(vr.width),
                        circleH: Math.round(vr.height),
                        leftDiff: Math.round(Math.abs(vr.left - nr.left)),
                        bottomSpace: Math.round(nr.top - vr.bottom),
                        overlapsHeader: vr.top < hdr.bottom - 0.5,
                        overlapsNext: vr.bottom > nr.top + 0.5,
                    };
                }""")
                assert metrics["sw"] <= metrics["cw"], f"Overflow on {route} at {width}px: {metrics}"
                assert metrics["href"] == "/"
                assert metrics["tapW"] >= 44 and metrics["tapH"] >= 44
                assert metrics["circleW"] == 36 and metrics["circleH"] == 36
                assert metrics["leftDiff"] <= 1
                assert metrics["bottomSpace"] >= 20
                assert not metrics["overlapsHeader"] and not metrics["overlapsNext"]
                page.close()

            # WCAG AA contrast & keyboard Enter on each route (direct load -> fallback /)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"{live_server}{route}", wait_until="load")
            res = axe.run(page)
            serious = [v for v in res.response.get("violations", []) if v.get("impact") in ("critical", "serious")]
            assert not serious, f"AA violation on {route}: {serious}"
            page.focus("a.ui-back-btn--circle")
            page.keyboard.press("Enter")
            page.wait_for_url(f"{live_server}/")
            page.close()

        # In-site referrer uses history.back() to return to caller page cleanly
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(f"{live_server}/register/junior", wait_until="load")
        page.click("footer a[href='/privacy']")
        page.wait_for_url(f"{live_server}/privacy")
        page.click("a.ui-back-btn--circle")
        page.wait_for_url(f"{live_server}/register/junior")
        page.close()

        browser.close()
