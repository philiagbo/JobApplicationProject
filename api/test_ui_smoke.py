"""Browser smoke test: the real Flask app on a temp DB, driven through installed Chrome or Edge.

Needs a fresh `npm --prefix ui run build` (it serves api/static). Run: .venv/bin/python api/test_ui_smoke.py
"""
import logging
import os
import sys
import tempfile
import threading

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "smoke.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import app  # noqa: E402
import db  # noqa: E402
import sources  # noqa: E402
import watcher  # noqa: E402
from playwright.sync_api import Error, expect, sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")):
    raise SystemExit("UI not built yet: run npm --prefix ui run build first")

CHANNELS = ("chrome", "msedge")  # installed browsers only, never a download
CANNED = []  # what the fake job sources return
STORE = {}  # fake keyring: address -> password


class FakeImap:
    def logout(self):
        pass


def fake_gmail_login(address, password):
    if password == "wrongwrongwrongw":
        raise alerts.GmailAuthError(alerts.APP_PASSWORD_HINT)
    return FakeImap()


# Same parameter lists as the real functions: watcher.py and app.py call them positionally.
sources.fetch_remotive = lambda fields: list(CANNED)
sources.fetch_reed = lambda fields, api_key, location="", min_salary=0: list(CANNED)
alerts.fetch_gmail_alerts = lambda address, since, warn: []
alerts.gmail_login = fake_gmail_login
alerts.store_password = lambda address, password: STORE.__setitem__(address, password)
alerts.forget_password = lambda address: STORE.pop(address, None)
alerts.gmail_password = lambda address: STORE.get(address)
logging.getLogger("werkzeug").setLevel(logging.ERROR)  # no per-request noise
# The background watcher is never started (no polling, `running` stays false).


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    watcher.STATUS.clear()
    STORE.clear()
    del CANNED[:]


def seed_jobs(rows):
    # every url must be unique: INSERT OR IGNORE silently drops a repeat
    conn = db.connect()
    try:
        return db.insert_jobs(conn, rows, db.get_settings(conn))
    finally:
        conn.close()


def new_page(browser, width=1280, scheme="light"):
    ctx = browser.new_context(viewport={"width": width, "height": 800}, color_scheme=scheme)
    return ctx.new_page()


def no_hscroll(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


# Selector rule: card buttons repeat job titles, so pass exact=True or scope to a container.
# Fault rule: failures come from the real Flask app (a flag a wrapper checks), never browser-side interception.

def nav_link(page, name):
    return page.get_by_role("navigation", name="Main").get_by_role("link", name=name, exact=True)


def test_shell_navigation(browser):
    page = new_page(browser)
    page.goto(BASE + "/settings")
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    expect(page).to_have_title("Settings · Job Helper")
    expect(nav_link(page, "Settings")).to_have_attribute("aria-current", "page")

    nav_link(page, "Dashboard").click()
    assert page.url.endswith("/dashboard")
    h1 = page.get_by_role("heading", level=1)
    expect(h1).to_have_text("Dashboard")
    expect(h1).to_be_focused()
    expect(page.get_by_text("This page is not built yet. It will arrive in a later update.", exact=True)).to_be_visible()

    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")

    page.goto(BASE + "/nope")
    expect(page.get_by_role("heading", level=1)).to_have_text("Page not found")
    expect(page.get_by_text("That page does not exist.", exact=True)).to_be_visible()
    page.get_by_role("link", name="Go to Jobs", exact=True).click()
    assert page.evaluate("location.pathname") == "/"
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")


def test_shell_layout_320(browser):
    for scheme in ("light", "dark"):
        page = new_page(browser, 320, scheme)
        page.goto(BASE + "/")
        expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")
        no_hscroll(page)
        for name in ("Jobs", "Apply queue", "Dashboard", "Profile", "Settings"):
            box = nav_link(page, name).bounding_box()
            assert box["height"] >= 44, (name, box)
            assert box["x"] + box["width"] <= 320, (name, box)


def test_badge_and_unread(browser):
    page = new_page(browser)
    page.goto(BASE + "/settings")
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    expect(nav_link(page, "Jobs")).to_have_accessible_name("Jobs")
    expect(page).to_have_title("Settings · Job Helper")

    seed_jobs([
        {"url": "https://example.com/a", "source": "reed", "title": "Data Analyst", "company": "Acme", "description": "x" * 600},
        {"url": "https://example.com/b", "source": "reed", "title": "Nurse", "company": "NHS", "description": "x" * 600},
    ])
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.get_by_role("link", name="Jobs, 2 new jobs", exact=True)).to_be_visible()
    expect(page).to_have_title("(2) Settings · Job Helper")

    page.reload()  # the first load counts as seen
    expect(page.get_by_role("link", name="Jobs, 2 new jobs", exact=True)).to_be_visible()
    expect(page).to_have_title("Settings · Job Helper")


def seed_settings(changes):
    conn = db.connect()
    try:
        db.save_settings(conn, changes)
    finally:
        conn.close()


def saved_settings():
    conn = db.connect()
    try:
        return db.get_settings(conn)
    finally:
        conn.close()


def test_settings_save(browser):
    page = new_page(browser)
    page.goto(BASE + "/settings")
    fields = page.get_by_label("Career fields", exact=True)
    fields.fill("Data Analyst")
    fields.press("Enter")
    expect(page.get_by_role("button", name="Remove Data Analyst", exact=True)).to_have_count(1)
    expect(fields).to_have_value("")
    expect(fields).to_be_focused()
    fields.fill(" data analyst ")
    fields.press("Enter")
    expect(page.get_by_role("button", name="Remove Data Analyst", exact=True)).to_have_count(1)
    assert saved_settings()["career_fields"] == []  # Enter added a tag, it did not submit the form

    page.get_by_role("button", name="Save settings", exact=True).click()
    expect(page.get_by_text("Settings saved. New jobs have been re-scored.", exact=True)).to_be_visible()
    assert saved_settings()["career_fields"] == ["Data Analyst"]

    page.reload()
    expect(page.get_by_role("button", name="Remove Data Analyst", exact=True)).to_have_count(1)
    page.get_by_label("Location", exact=True).fill("Leeds")
    expect(page.get_by_text("Settings saved. New jobs have been re-scored.", exact=True)).to_have_count(0)


def test_settings_validation_and_reed_key(browser):
    seed_settings({"reed_api_key": "abcdefghijkl"})
    page = new_page(browser)
    page.goto(BASE + "/settings")
    expect(page.get_by_label("Reed API key", exact=True)).to_have_value("\u2022\u2022\u2022\u2022ijkl")

    save = page.get_by_role("button", name="Save settings", exact=True)
    salary = page.get_by_label("Minimum salary (£ per year)", exact=True)
    salary_error = page.get_by_text("Enter a whole number, 0 or more.", exact=True)
    salary.fill("-1")
    expect(salary_error).to_be_visible()
    expect(save).to_be_disabled()
    salary.fill("1.5")
    expect(salary_error).to_be_visible()
    salary.fill("0")
    expect(salary_error).to_have_count(0)

    interval = page.get_by_label("Check job sites every (minutes)", exact=True)
    interval.fill("0")
    expect(page.get_by_text("Enter a whole number, 1 or more.", exact=True)).to_be_visible()
    expect(save).to_be_disabled()
    interval.fill("30")
    page.get_by_label("Location", exact=True).fill("London")
    save.click()
    expect(page.get_by_text("Settings saved. New jobs have been re-scored.", exact=True)).to_be_visible()
    got = saved_settings()
    assert got["reed_api_key"] == "abcdefghijkl", got["reed_api_key"]  # the masked echo must not overwrite the key
    assert got["location"] == "London" and got["api_poll_minutes"] == 30, got


def test_settings_layout(browser):
    tag = "Supercalifragilistic" * 3
    seed_settings({"career_fields": [tag]})
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/settings")
            remove = page.get_by_role("button", name="Remove " + tag, exact=True)
            expect(remove).to_be_visible()
            assert remove.bounding_box()["height"] >= 44, remove.bounding_box()
            no_hscroll(page)


if __name__ == "__main__":
    srv = make_server("127.0.0.1", 0, app.app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    BASE = "http://127.0.0.1:%d" % srv.server_port
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    with sync_playwright() as p:
        browser = None
        for channel in CHANNELS:
            try:
                browser = p.chromium.launch(channel=channel, headless=True, timeout=20000)
                break
            except Error:
                continue
        if browser is None:
            raise SystemExit("Install Google Chrome or Microsoft Edge to run the smoke test")
        for t in tests:
            fresh()
            t(browser)
        browser.close()
    srv.shutdown()
    print("ok: %d tests" % len(tests))
