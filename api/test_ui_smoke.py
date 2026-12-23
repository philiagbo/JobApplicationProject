"""Browser smoke test: the real Flask app on a temp DB, driven through installed Chrome or Edge.

Needs a fresh `npm --prefix ui run build` (it serves api/static). Run: .venv/bin/python api/test_ui_smoke.py
"""
import io
import json
import logging
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import concurrent.futures
from datetime import datetime, timezone

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "smoke.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import app  # noqa: E402
import autofill  # noqa: E402
import browser  # noqa: E402
import db  # noqa: E402
import sources  # noqa: E402
import watcher  # noqa: E402
import docx  # noqa: E402
from playwright.sync_api import Error, expect, sync_playwright  # noqa: E402
from werkzeug.exceptions import ServiceUnavailable  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")):
    raise SystemExit("UI not built yet: run npm --prefix ui run build first")

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CHANNELS = ("chrome", "msedge")  # installed browsers only, never a download
CANNED = []  # what the fake job sources return
STORE = {}  # fake keyring: address -> password
# flag True: the real Flask app answers that read with its own 503 JSON; a number: it answers after that many seconds. "open" is an error text,
# "open_delay", "undo_delay" and "save_delay" are seconds.
FAULTS = {"jobs": False, "settings": False, "queue": False, "questions": False, "setup": False, "stats": False, "open": None, "open_delay": 0, "undo_delay": 0, "save_delay": 0}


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


# Adzuna: no live call is ever made. Obviously fake values of the real lengths (an 8 and a 32 character hex string).
GOOD_ID, GOOD_KEY = "0123abcd", "0123456789abcdef" * 2
ADZUNA = {"mode": "ok", "calls": []}  # mode: ok, rejected (401), offline (no connection) or busy (429)
_real_get_json = sources.get_json
COMPANIES = [("NHS", 312), ("Capgemini", 88), ("Lloyds Banking Group", 61), ("Coventry City Council", 40), ("Hertfordshire Partnership University NHS Foundation Trust", 12)]
KNOWN_COMPANIES = {"Tesco": 40, "Monzo": 7}  # names a person might type that Adzuna has jobs under


def fake_get_json(url, params, headers=None):
    assert "postcodes.io" not in url, url  # no live call, ever
    if not url.startswith(sources.ADZUNA_URL):
        return _real_get_json(url, params, headers)
    ADZUNA["calls"].append(dict(params))
    if ADZUNA["mode"] == "offline":
        raise urllib.error.URLError("no route to host")
    if ADZUNA["mode"] == "busy":
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
    if ADZUNA["mode"] == "rejected" or params.get("app_key") != GOOD_KEY:
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
    if url.endswith("/top_companies"):  # canonical_name is what the company filter takes; display_name comes back empty
        return {"leaderboard": [{"canonical_name": n, "count": c, "display_name": None} for n, c in COMPANIES]}
    if "company" in params:
        return {"count": KNOWN_COMPANIES.get(params["company"], 0), "results": []}
    return {"count": 1204, "results": []}


sources.get_json = fake_get_json


def faulty(flag, fn):
    def wrapper(*args, **kwargs):
        if FAULTS[flag] is True:  # a bool is an int: check it before the wait
            raise ServiceUnavailable()
        if FAULTS[flag]:
            time.sleep(FAULTS[flag])
        return fn(*args, **kwargs)

    return wrapper


db.list_jobs = faulty("jobs", db.list_jobs)
db.get_settings = faulty("settings", db.get_settings)
db.list_queue = faulty("queue", db.list_queue)
db.list_unanswered = faulty("questions", db.list_unanswered)
db.stats = faulty("stats", db.stats)
app.setup_state.setup_state = faulty("setup", app.setup_state.setup_state)
_save_answer = db.save_answer


def slow_save(*args, **kwargs):
    time.sleep(FAULTS["save_delay"])
    return _save_answer(*args, **kwargs)


db.save_answer = slow_save
_set_status = db.set_status


def slow_undo(conn, job_id, action):
    if action == "undo":
        time.sleep(FAULTS["undo_delay"])
    return _set_status(conn, job_id, action)


db.set_status = slow_undo


def fake_submit(fn):
    # No browser thread starts: the task runs at once on the request thread with no Playwright.
    fut = concurrent.futures.Future()
    try:
        fut.set_result(fn(None))
    except BaseException as e:
        fut.set_exception(e)
    return fut


def fake_open_job(pw, job_id):
    time.sleep(FAULTS["open_delay"])
    if FAULTS["open"]:
        raise BrowserUnavailable(FAULTS["open"])
    conn = db.connect()
    try:
        db.claim_job(conn, job_id)  # what the real open does to the row: queued becomes filling
    finally:
        conn.close()


BrowserUnavailable = browser.BrowserUnavailable  # the __main__ block rebinds the name `browser` to the Playwright browser
browser.submit = fake_submit
autofill.open_job = fake_open_job
logging.getLogger("werkzeug").setLevel(logging.ERROR)  # no per-request noise
# The background watcher is never started (no polling, `running` stays false).


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    conn = db.connect()
    try:
        db.set_raw(conn, "setup_skipped", "1")  # so pages that open / are not redirected to /setup
    finally:
        conn.close()
    watcher.STATUS.clear()
    app._suggestions.clear()
    STORE.clear()
    ADZUNA.update(mode="ok", calls=[])
    FAULTS.update(jobs=False, settings=False, queue=False, questions=False, setup=False, stats=False, open=None, open_delay=0, undo_delay=0, save_delay=0)
    del CANNED[:]


def unskip():
    conn = db.connect()
    try:
        db.set_raw(conn, "setup_skipped", None)
    finally:
        conn.close()


def setup_required_done():  # what makes the required steps and Reed done (Adzuna stays open)
    conn = db.connect()
    try:
        db.store_cv(b"%PDF-1.4 smoke", "pdf")
        db.save_profile(conn, {"name": "Sam Smoke", "email": "sam@example.com", "phone": "07123456789"})
        db.save_settings(conn, {"career_fields": ["Data Analyst"], "location": "Leeds", "reed_api_key": "smoke-reed-key-1234"})
        db.set_raw(conn, "gmail_address", "me@gmail.com")
    finally:
        conn.close()
    STORE["me@gmail.com"] = "pw"


def set_adzuna_keys(conn):  # what a connected Adzuna looks like in the database
    db.set_raw(conn, "adzuna_app_id", json.dumps(GOOD_ID))
    db.set_raw(conn, "adzuna_app_key", json.dumps(GOOD_KEY))


def seed_jobs(rows):
    # every url must be unique: INSERT OR IGNORE silently drops a repeat
    conn = db.connect()
    try:
        return db.insert_jobs(conn, rows, db.get_settings(conn))
    finally:
        conn.close()


def new_page(browser, width=1280, scheme="light", view="list", reduced=False):
    ctx = browser.new_context(viewport={"width": width, "height": 800}, color_scheme=scheme, reduced_motion="reduce" if reduced else "no-preference")
    # The init script runs before every page load, so the view is forced on every reload; pass view=None to test the real default and persistence.
    if view is not None:
        ctx.add_init_script("localStorage.setItem('jobhelper.view', %s)" % json.dumps(view))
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
    expect(page.get_by_role("heading", name="This week", exact=True)).to_be_visible()
    expect(page.get_by_text("This page is not built", exact=False)).to_have_count(0)

    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")

    page.goto(BASE + "/nope")
    expect(page.get_by_role("heading", level=1)).to_have_text("Page not found")
    expect(page.get_by_text("That page does not exist.", exact=True)).to_be_visible()
    page.get_by_role("link", name="Go to Jobs", exact=True).click()
    assert page.evaluate("location.pathname") == "/"
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")


def test_setup_redirect(browser):
    unskip()
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page).to_have_url(BASE + "/setup")
    h1 = page.get_by_role("heading", level=1)
    expect(h1).to_have_text("Setup")
    expect(h1).to_be_focused()
    expect(page).to_have_title("Setup · Job Helper")
    rows = page.locator("ol.steps > li")
    titles = ["Your CV and details", "What jobs to look for", "Reed API key", "Connect Adzuna", "Connect Gmail", "Job alert emails",
              "Sign in to Google once", "Cover letter", "Saved answers"]
    statuses = ["Still needed: CV, name, email address", "Career fields and location missing", "Reed key missing", "Adzuna not connected",
                "Gmail not connected", "Connect Gmail first (step 5)", "Not done yet", "Using the standard letter", "No saved answers yet"]
    expect(rows).to_have_count(9)
    for i, (t, st) in enumerate(zip(titles, statuses)):
        expect(rows.nth(i)).to_contain_text("%d. %s" % (i + 1, t))
        expect(rows.nth(i)).to_contain_text(st)
    expect(page.locator(".setup-intro")).to_contain_text("Job Helper needs a few things before it can find jobs and fill in applications for you.")
    expect(page.get_by_role("status").filter(has_text="0 of 9 steps done.")).to_have_text("0 of 9 steps done. 3 required steps left.")
    link = nav_link(page, "Setup, 9 steps to finish")
    expect(link).to_be_visible()
    expect(link.locator(".nav-badge")).to_have_text("9")
    nav_link(page, "Jobs").click()  # no second redirect
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")
    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Setup")
    page.goto(BASE + "/")  # a new page load redirects again
    expect(page).to_have_url(BASE + "/setup")

    setup_required_done()
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")
    assert page.evaluate("location.pathname") == "/"
    expect(nav_link(page, "Setup, 5 steps to finish")).to_be_visible()
    nav_link(page, "Setup, 5 steps to finish").click()
    expect(page.get_by_role("status").filter(has_text="of 9 steps done.")).to_have_text("4 of 9 steps done. All required steps are done.")
    expect(page.locator(".setup-intro")).to_contain_text("The needed steps are done. The rest are optional but help a lot.")
    expect(page.get_by_role("navigation", name="Main").get_by_role("link").first).to_have_text("Setup5")  # Setup leads the nav

    seed_jobs([{"url": "https://example.com/alert", "source": "linkedin", "title": "Data Analyst", "company": "Acme", "description": "x" * 600}])
    conn = db.connect()
    try:  # the 5 optional steps
        set_adzuna_keys(conn)
        db.set_raw(conn, "google_signin_done", "1")
        db.save_settings(conn, {"cover_letter_template": "Dear team"})
        db.save_answer(conn, "Notice period", "One month")
    finally:
        conn.close()
    expect(page.get_by_role("status").filter(has_text="of 9 steps done.")).to_have_text("9 of 9 steps done. All required steps are done.", timeout=10000)
    expect(nav_link(page, "Setup")).to_be_visible()  # kept while on the page
    nav_link(page, "Jobs").click()
    expect(nav_link(page, "Setup")).to_have_count(0)  # a finished Setup leaves the nav


def step_row(page, n):
    return page.locator("ol.steps > li").nth(n - 1)


def test_setup_rows(browser):
    page = new_page(browser)
    page.goto(BASE + "/setup")
    details = page.locator("ol.steps details.step")
    expect(details).to_have_count(9)
    for i in range(9):  # exactly row 1 starts open
        expect(details.nth(i)).to_have_js_property("open", i == 0)
    expect(step_row(page, 1)).to_contain_text("Under Your CV, choose your CV file (PDF or Word) and click Upload.")
    go = page.get_by_role("link", name="Go to Profile: Your CV and details")
    expect(go).to_have_class(re.compile("btn-strong"))
    expect(go).to_have_attribute("data-from", "/setup")

    setup_required_done()
    page.reload()
    for i in range(9):  # the first row that is not done opens
        expect(details.nth(i)).to_have_js_property("open", i == 3)
    expect(step_row(page, 4)).to_contain_text("Adzuna not connected")
    expect(step_row(page, 5)).to_contain_text("Connected as me@gmail.com")
    expect(step_row(page, 6)).to_contain_text("Waiting for the first alert email")
    expect(step_row(page, 6).locator(".step-body")).to_contain_text("send it to me@gmail.com.")
    for name in ("LinkedIn", "Indeed", "CV-Library", "Totaljobs"):
        expect(step_row(page, 6).locator(".board-line").filter(has_text=name + ": ")).to_have_text(name + ": ○ Nothing yet")

    links = page.locator("a[target=_blank]")  # every external link, open or closed
    assert links.count() == 8  # Reed, Adzuna, 2 for Gmail, 4 boards
    assert set(links.evaluate_all("els => els.map(e => e.rel)")) == {"noopener noreferrer"}
    expect(page.locator("a[href='https://www.reed.co.uk/developers/jobseeker']")).to_have_attribute("target", "_blank")

    step_row(page, 1).locator("summary").click()  # the person opens row 1 and closes row 4
    step_row(page, 4).locator("summary").click()
    expect(details.nth(0)).to_have_js_property("open", True)
    expect(details.nth(3)).to_have_js_property("open", False)

    watcher.STATUS["reed"] = {"ok": False, "auth": True}
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(step_row(page, 3)).to_contain_text("Reed rejected the key: check it")
    expect(step_row(page, 3).locator("summary")).to_contain_text("Needs attention:")
    expect(nav_link(page, "Setup, 6 steps to finish")).to_be_visible()
    step_row(page, 3).locator("summary").click()
    expect(step_row(page, 3).locator(".step-body")).to_contain_text("Reed did not accept the saved key.")
    watcher.STATUS.clear()

    seed_jobs([{"url": "https://example.com/li1", "source": "linkedin", "title": "Data Analyst", "company": "Acme", "description": "x" * 600}])
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(step_row(page, 6)).to_contain_text("LinkedIn ✓ · Indeed ○ · CV-Library ○ · Totaljobs ○")
    expect(details.nth(0)).to_have_js_property("open", True)  # polls kept the person's choices
    expect(details.nth(3)).to_have_js_property("open", False)
    step_row(page, 6).locator("summary").click()
    expect(step_row(page, 6).locator(".board-line").first).to_have_text("LinkedIn: ✓ Alerts arriving")

    step_row(page, 5).locator("summary").click()
    page.get_by_role("link", name="Go to Settings: Connect Gmail").click()
    expect(page).to_have_url(BASE + "/settings#gmail")
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")


def in_view(locator):
    return locator.evaluate("e => { const r = e.getBoundingClientRect(); return r.top >= -1 && r.bottom <= window.innerHeight }")


def test_setup_deeplink(browser):
    page = new_page(browser)
    page.goto(BASE + "/setup")
    step_row(page, 5).locator("summary").click()
    page.get_by_role("link", name="Go to Settings: Connect Gmail").click()
    expect(page).to_have_url(BASE + "/settings#gmail")
    heading = page.get_by_role("heading", name="Gmail job alerts", exact=True)
    expect(heading).to_be_focused()
    assert in_view(heading)
    assert page.evaluate("history.state && history.state.from") == "/setup"
    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Setup")

    page.goto(BASE + "/settings#reed-key")
    expect(page.get_by_label("Reed API key", exact=True)).to_be_focused()
    page.goto(BASE + "/settings")
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    assert page.evaluate("document.activeElement.tagName") == "BODY"


def test_back_to_setup(browser):
    page = new_page(browser)
    back = page.get_by_role("link", name="Back to Setup", exact=True)
    page.goto(BASE + "/setup")
    page.get_by_role("link", name="Go to Profile: Your CV and details").click()
    expect(page).to_have_url(BASE + "/profile#your-cv")
    heading = page.get_by_role("heading", name="Your CV", exact=True)
    expect(heading).to_be_focused()
    assert heading.evaluate("e => getComputedStyle(e).outlineStyle") != "none"
    expect(back).to_be_visible()
    assert back.bounding_box()["y"] < page.get_by_role("heading", level=1).bounding_box()["y"]
    page.reload()
    expect(back).to_be_visible()
    back.click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Setup")

    nav_link(page, "Settings").click()  # a nav click is not a Go to link
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    expect(back).to_have_count(0)
    assert page.evaluate("history.state") is None
    nav_link(page, "Profile").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Profile")
    expect(back).to_have_count(0)
    page.goto(BASE + "/settings")
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    expect(back).to_have_count(0)

    conn = db.connect()  # a CV and the name are saved; the email is missing
    try:
        db.store_cv(b"%PDF-1.4 smoke", "pdf")
        db.save_profile(conn, {"name": "Sam Smoke"})
    finally:
        conn.close()
    page.goto(BASE + "/setup")
    page.locator("a[href='/profile#profile-email']").click()
    expect(page.get_by_label("Email", exact=True)).to_be_focused()
    assert in_view(page.get_by_role("heading", name="Your details", exact=True))
    expect(back).to_be_visible()


def test_deeplink_targets(browser):
    page = new_page(browser)

    def load(path):  # a hash-only change would be a same-document jump the browser handles itself
        page.goto("about:blank")
        page.goto(BASE + path)

    load("/settings#google-signin")
    expect(page.get_by_role("heading", name="Google sign-in", exact=True)).to_be_focused()
    load("/settings#career-fields")
    expect(page.get_by_label("Career fields", exact=True)).to_be_focused()
    assert in_view(page.get_by_role("heading", name="What to look for", exact=True))
    load("/settings#location")
    expect(page.get_by_label("Location", exact=True)).to_be_focused()

    seed_settings({"career_fields": ["Data Analyst"]})  # only the location is missing
    page.goto(BASE + "/setup")
    expect(page.locator("a[href='/settings#location']")).to_have_count(1)

    load("/queue#questions")  # nothing asked: the missing target is ignored quietly
    expect(page.get_by_role("heading", level=1)).to_have_text("Apply queue")
    expect(page.get_by_role("heading", name="Your Apply queue is empty")).to_be_visible()
    expect(page.get_by_role("alert")).to_have_count(0)
    assert page.evaluate("document.activeElement.tagName") == "BODY"

    alpha, = named(["Alpha Analyst"])
    queue_jobs(alpha)
    ask("Do you require visa sponsorship?", alpha, ["Yes", "No"])
    load("/queue#questions")
    expect(page.get_by_role("heading", name="Questions to answer (1)", exact=True)).to_be_focused()


SKIPPED = "Setup skipped. Job Helper will open on Jobs from now on. The Setup link is still here when you want it."


def setup_all_done():
    setup_required_done()
    conn = db.connect()
    try:
        set_adzuna_keys(conn)
        db.set_raw(conn, "google_signin_done", "1")
        db.save_answer(conn, "Do you require visa sponsorship?", "No")
    finally:
        conn.close()
    seed_settings({"cover_letter_template": "Dear hiring team"})
    seed_jobs([{"url": "https://example.com/in1", "source": "indeed", "title": "Data Analyst", "company": "Acme", "description": "x" * 600}])


def test_setup_states(browser):
    unskip()
    rows = lambda p: p.locator("ol.steps > li")  # noqa: E731
    poll = "document.dispatchEvent(new Event('visibilitychange'))"
    FAULTS["setup"] = 1.0
    page = new_page(browser)
    page.goto(BASE + "/setup")
    expect(page.get_by_text("Loading your setup steps…")).to_have_attribute("aria-busy", "true")
    expect(rows(page)).to_have_count(9)
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.get_by_text("Loading Job Helper…")).to_be_visible()
    expect(page.get_by_role("heading", level=1)).to_have_count(0)

    FAULTS["setup"] = True
    page.goto(BASE + "/setup")
    expect(page.get_by_role("alert")).to_contain_text("Could not load your setup steps. Is the app still running?")
    FAULTS["setup"] = False
    page.get_by_role("button", name="Try loading again").click()
    expect(rows(page)).to_have_count(9)
    FAULTS["setup"] = True
    page.goto(BASE + "/")  # a failed first load never redirects
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")
    assert page.evaluate("location.pathname") == "/"

    FAULTS["setup"] = False
    page.goto(BASE + "/setup")
    expect(rows(page)).to_have_count(9)
    FAULTS["setup"] = True
    page.evaluate(poll)
    stale = page.get_by_role("status").filter(has_text="Could not refresh.")
    expect(stale).to_have_text("Could not refresh. Showing the last list. Trying again soon.")
    expect(rows(page)).to_have_count(9)
    FAULTS["setup"] = False
    page.evaluate(poll)
    expect(stale).to_have_count(0)

    skip = page.get_by_role("button", name="Skip for now")
    expect(skip).to_be_visible()
    expect(page.get_by_text("Skipping stops this page opening by itself. The Setup link still shows what is left.")).to_be_visible()
    FAULTS["setup"] = 0.5
    skip.click()
    expect(page.get_by_role("button", name="Skipping…")).to_be_disabled()
    expect(page.get_by_role("status").filter(has_text="Setup skipped.")).to_have_text(SKIPPED)
    expect(skip).to_have_count(0)
    FAULTS["setup"] = False
    conn = db.connect()
    try:
        assert db.get_raw(conn, "setup_skipped") == "1"
    finally:
        conn.close()
    other = new_page(browser)
    other.goto(BASE + "/")
    expect(other.get_by_role("heading", level=1)).to_have_text("Jobs")
    page.goto(BASE + "/setup")  # revisit: only the hint, no control
    expect(page.get_by_text("You skipped setup earlier. The steps are still here when you want them.")).to_be_visible()
    expect(skip).to_have_count(0)

    unskip()
    page.goto(BASE + "/setup")
    expect(skip).to_be_visible()
    FAULTS["setup"] = True
    skip.click()
    expect(page.get_by_role("alert")).to_have_text("Service Unavailable")
    expect(skip).to_be_visible()
    expect(skip).to_be_enabled()
    FAULTS["setup"] = False
    unskip()

    setup_required_done()
    page.goto(BASE + "/setup")
    expect(rows(page)).to_have_count(9)
    expect(page.get_by_role("link", name="Go to Jobs", exact=True)).to_have_attribute("href", "/")
    expect(skip).to_have_count(0)

    setup_all_done()
    page.goto(BASE + "/setup")
    expect(page.get_by_role("heading", name="Everything is set up")).to_be_visible()
    expect(page.get_by_text("Job Helper is ready. New jobs will show up on the Jobs page.")).to_be_visible()
    expect(page.locator(".setup-intro")).to_have_count(0)
    expect(rows(page)).to_have_count(9)
    expect(page.locator("details.step[open]")).to_have_count(0)
    page.get_by_role("link", name="Go to Jobs", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")
    assert page.evaluate("location.pathname") == "/"

    real = app.setup_state.browser._executable
    app.setup_state.browser._executable = lambda: None
    try:
        page.goto(BASE + "/setup")
        notice = page.get_by_role("alert").filter(has_text="Job Helper cannot find Edge or Chrome")
        expect(notice).to_contain_text("Job Helper uses Microsoft Edge or Google Chrome to open applications and fill them in. Install one of them, then reload this page.")
        edge = notice.get_by_role("link", name=re.compile("^Download Microsoft Edge"))
        chrome = notice.get_by_role("link", name=re.compile("^Or download Google Chrome"))
        expect(edge).to_have_attribute("href", "https://www.microsoft.com/edge/download")
        expect(chrome).to_have_attribute("href", "https://www.google.com/chrome/")
        for a in (edge, chrome):
            expect(a).to_have_attribute("rel", "noopener noreferrer")
            expect(a).to_have_attribute("target", "_blank")
        assert notice.bounding_box()["y"] < page.get_by_role("heading", name="Everything is set up").bounding_box()["y"]
    finally:
        app.setup_state.browser._executable = real
    page.goto(BASE + "/setup")
    expect(rows(page)).to_have_count(9)
    expect(page.get_by_text("Job Helper cannot find Edge or Chrome")).to_have_count(0)


def test_setup_layout_320(browser):
    address = "a" * 240 + "@gmail.com"
    setup_required_done()
    conn = db.connect()
    try:
        db.set_raw(conn, "gmail_address", address)
    finally:
        conn.close()
    STORE[address] = "pw"
    seed_jobs([{"url": "https://example.com/li2", "source": "linkedin", "title": "Data Analyst", "company": "Acme", "description": "x" * 600}])
    real = app.setup_state.browser._executable
    app.setup_state.browser._executable = lambda: None
    try:
        for width in (320, 1280):
            for scheme in ("light", "dark"):
                page = new_page(browser, width, scheme)
                page.goto(BASE + "/setup")
                expect(page.locator("ol.steps > li")).to_have_count(9)
                for d in page.locator("details.step").all():
                    if not d.evaluate("e => e.open"):
                        d.locator("summary").click()
                expect(page.locator("details.step[open]")).to_have_count(9)
                expect(page.locator("ol.steps > li").nth(4)).to_contain_text("Connected as " + address)
                no_hscroll(page)
                for summary in page.locator("details.step > summary").all():
                    assert summary.bounding_box()["height"] >= 44, summary.bounding_box()
                for body in page.locator(".step-body").all():
                    inner = body.evaluate("e => { const c = getComputedStyle(e); return e.getBoundingClientRect().width - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) }")
                    if body.locator("> a.btn").count() == 0:  # the Adzuna row has its connect panel instead of a Go to button
                        continue
                    box = body.locator("> a.btn").bounding_box()
                    assert box["height"] >= 44, box
                    if width == 320:
                        assert abs(box["width"] - inner) <= 1, (box, inner)
                    else:
                        assert box["width"] < inner, (box, inner)
                for a in page.locator(".notice-bad a").all():
                    assert a.bounding_box()["height"] >= 44, a.bounding_box()
                row6 = page.locator("ol.steps > li").nth(5).bounding_box()
                for line in page.locator("ol.steps > li").nth(5).locator(".board-line").all():
                    b = line.bounding_box()
                    assert b["x"] + b["width"] <= row6["x"] + row6["width"], (b, row6)
                if width == 320:
                    for name in ("Jobs", "Apply queue", "Dashboard", "Profile", "Settings", "Setup"):
                        box = nav_link(page, re.compile("^" + name)).bounding_box()
                        assert box["height"] >= 44 and box["x"] + box["width"] <= 320, (name, box)
    finally:
        app.setup_state.browser._executable = real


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


def cv_docx(*lines):
    d = docx.Document()
    for line in lines:
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def saved_profile():
    conn = db.connect()
    try:
        return db.get_profile(conn)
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


def source_row(page, name):
    return page.locator("li", has_text=name)


def test_check_now(browser):
    seed_settings({"career_fields": ["Data Analyst"]})
    CANNED.extend(
        {"url": "https://example.com/r%d" % i, "source": "remotive", "title": "Analyst %d" % i, "company": "Acme",
         "location": "Remote", "salary": "", "description": "x" * 600}
        for i in (1, 2)
    )
    page = new_page(browser)
    page.goto(BASE + "/settings")
    expect(page.get_by_text("Automatic checking is off. Close Job Helper and open it again.", exact=True)).to_be_visible()
    expect(source_row(page, "Reed")).to_contain_text("Needs an API key (add one above)")
    expect(source_row(page, "Gmail alerts")).to_contain_text("Not connected")

    check = page.get_by_role("button", name="Check now", exact=True)
    check.click()
    expect(page.get_by_text("Check finished. 2 new jobs found (Remotive 2).", exact=True)).to_be_visible()
    expect(source_row(page, "Remotive")).to_contain_text("Working")
    expect(source_row(page, "Remotive")).to_contain_text("Last checked just now")
    expect(page.get_by_role("link", name="Jobs, 2 new jobs", exact=True)).to_be_visible()

    watcher.FETCH_LOCK.acquire()
    try:
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        busy = page.get_by_role("button", name="Checking\u2026", exact=True)
        expect(busy).to_be_visible()
        expect(busy).to_be_disabled()
    finally:
        watcher.FETCH_LOCK.release()
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(check).to_be_enabled()

    page.get_by_label("Location", exact=True).fill("Leeds")
    expect(check).to_be_disabled()
    expect(page.get_by_text("Save your changes first. Check now uses your saved settings.", exact=True)).to_be_visible()


def test_gmail_connect_disconnect(browser):
    page = new_page(browser)
    page.goto(BASE + "/settings")
    page.get_by_label("Gmail address", exact=True).fill("person@gmail.com")
    password = page.get_by_label("Google App Password", exact=True)
    password.fill("wrongwrongwrongw")
    page.get_by_role("button", name="Connect Gmail", exact=True).click()
    expect(page.get_by_text(alerts.APP_PASSWORD_HINT, exact=True)).to_be_visible()
    expect(password).to_have_value("wrongwrongwrongw")

    password.fill("abcd efgh ijkl mnop")
    page.get_by_role("button", name="Connect Gmail", exact=True).click()
    expect(page.get_by_text("\u2713 Connected as person@gmail.com", exact=True)).to_be_visible()
    expect(page.get_by_text("Gmail connected. Job Helper will start reading your job alerts.", exact=True)).to_be_visible()
    assert STORE == {"person@gmail.com": "abcdefghijklmnop"}, STORE
    expect(source_row(page, "Gmail alerts")).not_to_contain_text("Not connected")

    page.get_by_role("button", name="Disconnect Gmail", exact=True).click()
    expect(page.get_by_text("Disconnect person@gmail.com? Job Helper will stop reading your job alerts and forget the saved App Password.", exact=True)).to_be_visible()
    keep = page.get_by_role("button", name="Keep connected", exact=True)
    expect(keep).to_be_focused()
    keep.click()
    expect(page.get_by_role("button", name="Disconnect Gmail", exact=True)).to_be_visible()

    page.get_by_role("button", name="Disconnect Gmail", exact=True).click()
    page.get_by_role("button", name="Yes, disconnect", exact=True).click()
    expect(page.get_by_text("Gmail disconnected.", exact=True)).to_be_visible()
    expect(page.get_by_label("Google App Password", exact=True)).to_have_value("")
    assert STORE == {}, STORE


def paste(locator, text):  # a real paste event; True when the page took it over (preventDefault), False when the browser pastes as usual
    return locator.evaluate(
        """(el, text) => {
            const dt = new DataTransfer(); dt.setData('text', text)
            const e = new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })
            el.dispatchEvent(e)
            return e.defaultPrevented
        }""", text)


def watch_keys(page):  # everything the page says outside its own DOM: console, errors, request URLs
    seen = []
    page.on("console", lambda m: seen.append(m.text))
    page.on("pageerror", lambda e: seen.append(str(e)))
    page.on("request", lambda r: seen.append(r.url))
    return seen


def assert_keys_not_kept(page, seen):
    kept = " ".join(seen) + page.url + page.evaluate("JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)])") + page.content()
    for secret in (GOOD_ID, GOOD_KEY):
        assert secret not in kept, "a key was left in the page, its storage, its URL or its console"


def connect_button(page):
    return page.get_by_role("button", name="Connect Adzuna", exact=True)


def test_adzuna_connect_in_setup(browser):
    setup_required_done()  # Data Analyst in Leeds
    page = new_page(browser)
    seen = watch_keys(page)
    page.goto(BASE + "/setup")
    row = step_row(page, 4)
    expect(row.locator("details")).to_have_js_property("open", True)  # the first row that is not done
    expect(row.locator("summary")).to_contain_text("4. Connect Adzuna")
    expect(row.locator("summary")).to_contain_text("Optional")
    expect(row).to_contain_text("Adzuna searches many job sites at once. It is free for your own job search and takes about five minutes to set up.")
    signup = row.get_by_role("link", name=re.compile("^Adzuna's sign-up page"))
    expect(signup).to_have_attribute("href", "https://developer.adzuna.com/signup")
    expect(signup).to_have_attribute("target", "_blank")
    expect(signup).to_have_attribute("rel", "noopener noreferrer")
    table = row.get_by_role("table")
    expect(table.get_by_role("columnheader")).to_have_text(["Adzuna asks", "Choose"])
    expect(table.get_by_role("rowheader")).to_have_text(["Organisation Name", "Organisation website", "Your application of the Adzuna API", "Primary Market",
                                                         "Primary industry", "Company size", "Company revenue"])
    expect(table.get_by_role("row").filter(has_text="Primary industry")).to_contain_text("The closest to your main field. You can still search for any job")
    expect(row.locator("ol.help").nth(1)).to_have_attribute("start", "3")
    expect(row.locator("ol.help").nth(1)).to_contain_text("Open Dashboard, then API Access Details. Copy the Application ID, and the Application Key listed under Application Keys.")
    expect(row.get_by_text("Companies to watch")).to_have_count(0)  # that is plan 09-03

    id_box, key_box = page.get_by_label("Application ID", exact=True), page.get_by_label("Application Key", exact=True)
    assert paste(id_box, "just some words") is False  # holds neither value: the browser pastes as it always does
    assert paste(key_box, "0123abc") is False
    expect(id_box).to_have_value("")
    assert paste(id_box, "Application Key: " + GOOD_KEY) is True  # a key pasted into the ID box moves to the key box
    expect(id_box).to_have_value("")
    expect(key_box).to_have_value(GOOD_KEY)
    assert paste(key_box, "Application ID: %s\nApplication Key: %s\n" % (GOOD_ID, GOOD_KEY)) is True  # both together, wherever they land
    expect(id_box).to_have_value(GOOD_ID)
    expect(key_box).to_have_value(GOOD_KEY)

    connect_button(page).click()
    status = page.get_by_role("status").filter(has_text="Adzuna connected.")
    expect(status).to_have_text("\u2713 Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now.")
    expect(status).to_be_focused()
    assert page.evaluate("location.pathname") == "/setup"  # nothing left the page and no Save settings was needed
    expect(row.locator("summary")).to_contain_text("Done: ")
    expect(row.locator("summary")).to_contain_text("Adzuna connected")
    expect(page.get_by_role("status").filter(has_text="of 9 steps done.")).to_have_text("5 of 9 steps done. All required steps are done.")
    expect(row.locator("details")).to_have_js_property("open", True)  # stays open so the count can be read
    expect(id_box).to_have_count(0)
    expect(key_box).to_have_count(0)
    expect(page.get_by_role("button", name="Disconnect Adzuna", exact=True)).to_be_visible()
    # the connection check is the first call; the company picker, shown straight after, asks for its suggestions next (09-03)
    assert ADZUNA["calls"][0] == {"results_per_page": 1, "what": "Data Analyst", "where": "Leeds", "distance": 25, "app_id": GOOD_ID, "app_key": GOOD_KEY}, ADZUNA["calls"]
    assert all("results_per_page" not in c for c in ADZUNA["calls"][1:]), ADZUNA["calls"]
    conn = db.connect()
    try:
        assert db.adzuna_keys(conn) == (GOOD_ID, GOOD_KEY)
    finally:
        conn.close()
    assert_keys_not_kept(page, seen)
    page.reload()  # still connected after a reload, and the keys are not shown
    step_row(page, 4).locator("summary").click()  # the first row still to do opens by itself now, not this one
    expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected.")
    assert_keys_not_kept(page, seen)


def test_adzuna_connect_without_career_field(browser):
    page = new_page(browser)
    page.goto(BASE + "/setup")
    step_row(page, 4).locator("summary").click()
    page.get_by_label("Application ID", exact=True).fill(GOOD_ID)
    page.get_by_label("Application Key", exact=True).fill(GOOD_KEY)
    connect_button(page).click()
    expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected. Add a career field to start finding jobs.")
    assert "what" not in ADZUNA["calls"][0] and "where" not in ADZUNA["calls"][0]


def test_adzuna_connect_errors(browser):
    setup_required_done()
    page = new_page(browser)
    seen = watch_keys(page)
    page.goto(BASE + "/settings#adzuna")
    id_box, key_box = page.get_by_label("Application ID", exact=True), page.get_by_label("Application Key", exact=True)
    alert = page.locator(".adzuna-connect").get_by_role("alert")  # Settings has another alert: the watcher is off in tests
    wrong = "f" * 32
    id_box.fill(GOOD_ID)
    key_box.fill(wrong)
    connect_button(page).click()
    expect(alert).to_have_text("Adzuna did not accept those. Check you copied all of both.")
    expect(id_box).to_have_value(GOOD_ID)  # what was typed stays, so the person can fix it
    expect(key_box).to_have_value(wrong)

    def stored():
        conn = db.connect()
        try:
            return db.adzuna_keys(conn)
        finally:
            conn.close()

    assert stored() is None  # a key that failed is never saved

    key_box.fill(GOOD_KEY)
    ADZUNA["mode"] = "offline"
    connect_button(page).click()
    expect(alert).to_contain_text("Adzuna fetch failed")  # a different message from a rejected key
    expect(alert).not_to_contain_text("did not accept")
    ADZUNA["mode"] = "busy"
    connect_button(page).click()
    expect(alert).to_have_text("Adzuna says today's free searches are used up")
    ADZUNA["mode"] = "ok"
    calls = len(ADZUNA["calls"])
    key_box.fill("not a key!")
    connect_button(page).click()
    expect(alert).to_have_text("Paste the Application ID and the Application Key, letters and numbers only")
    assert len(ADZUNA["calls"]) == calls  # a badly formed value never reaches Adzuna
    assert stored() is None

    key_box.fill(GOOD_KEY)
    limit = watcher.ADZUNA_DAY_LIMIT
    watcher.ADZUNA_DAY_LIMIT = 0
    try:
        connect_button(page).click()
        expect(alert).to_have_text("Today's free Adzuna searches are used up. Try again tomorrow.")
        assert len(ADZUNA["calls"]) == calls
    finally:
        watcher.ADZUNA_DAY_LIMIT = limit
    assert stored() is None

    connect_button(page).click()
    expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now.")
    expect(alert).to_have_count(0)
    assert stored() == (GOOD_ID, GOOD_KEY)
    assert_keys_not_kept(page, seen)


def test_adzuna_keyboard_only(browser):
    page = new_page(browser)
    page.goto(BASE + "/setup")
    step_row(page, 4).locator("summary").click()
    page.get_by_role("link", name=re.compile("^Adzuna's sign-up page")).focus()
    page.keyboard.press("Tab")
    expect(page.get_by_label("Application ID", exact=True)).to_be_focused()
    page.keyboard.type(GOOD_ID)
    page.keyboard.press("Tab")
    expect(page.get_by_label("Application Key", exact=True)).to_be_focused()
    page.keyboard.type(GOOD_KEY)
    page.keyboard.press("Tab")
    expect(connect_button(page)).to_be_focused()
    page.keyboard.press("Enter")
    status = page.get_by_role("status").filter(has_text="Adzuna connected.")
    expect(status).to_be_focused()  # focus is not lost when the form goes
    page.keyboard.press("Tab")
    expect(page.get_by_label("Someone else?")).to_be_focused()  # the companies panel (09-03) is next; with no career field it has no suggestions
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Add company", exact=True)).to_be_focused()
    page.keyboard.press("Tab")
    disconnect = page.get_by_role("button", name="Disconnect Adzuna", exact=True)
    expect(disconnect).to_be_focused()
    page.keyboard.press("Enter")
    keep = page.get_by_role("button", name="Keep connected", exact=True)
    expect(keep).to_be_focused()
    page.keyboard.press("Enter")
    expect(disconnect).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_role("button", name="Yes, disconnect", exact=True)).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("status").filter(has_text="Adzuna disconnected.")).to_have_text("Adzuna disconnected.")
    expect(page.get_by_label("Application ID", exact=True)).to_be_focused()
    expect(page.get_by_label("Application ID", exact=True)).to_have_value("")
    expect(step_row(page, 4)).to_contain_text("Adzuna not connected")


def test_adzuna_settings_panel(browser):
    setup_required_done()
    conn = db.connect()
    try:
        set_adzuna_keys(conn)
    finally:
        conn.close()
    page = new_page(browser)
    seen = watch_keys(page)
    page.goto(BASE + "/settings#adzuna")
    heading = page.get_by_role("heading", name="Adzuna", exact=True)
    expect(heading).to_be_focused()
    expect(page.get_by_text("Used when searching Reed and Adzuna, for example London.", exact=False)).to_be_visible()
    expect(page.get_by_text("Jobs closer to it score higher. Distances come from postcodes.io.", exact=False)).to_be_visible()
    expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected.")
    expect(source_row(page, "Adzuna")).to_contain_text("Connected. Checked about twice a day.")
    expect(page.get_by_role("link", name="The steps are in Setup", exact=True)).to_have_attribute("href", "/setup")

    page.get_by_role("button", name="Disconnect Adzuna", exact=True).click()
    keep = page.get_by_role("button", name="Keep connected", exact=True)
    expect(keep).to_be_focused()
    expect(page.get_by_text("Disconnect Adzuna? Job Helper will stop searching it and forget the saved ID and key. Jobs already found stay.", exact=True)).to_be_visible()
    keep.click()
    expect(page.get_by_role("button", name="Disconnect Adzuna", exact=True)).to_be_focused()
    page.get_by_role("button", name="Disconnect Adzuna", exact=True).click()
    page.get_by_role("button", name="Yes, disconnect", exact=True).click()
    expect(page.get_by_role("status").filter(has_text="Adzuna disconnected.")).to_have_text("Adzuna disconnected.")
    expect(page.get_by_label("Application ID", exact=True)).to_be_focused()
    expect(source_row(page, "Adzuna")).to_contain_text("Not connected")
    conn = db.connect()
    try:
        assert db.adzuna_keys(conn) is None
    finally:
        conn.close()

    assert paste(page.get_by_label("Application ID", exact=True), "%s %s" % (GOOD_ID, GOOD_KEY)) is True
    connect_button(page).click()
    expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now.")
    expect(source_row(page, "Adzuna")).to_contain_text("Connected. Checked about twice a day.")
    expect(page.get_by_role("button", name="Save settings", exact=True)).to_be_disabled()  # nothing was saved or needed
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    assert_keys_not_kept(page, seen)
    for scheme in ("light", "dark"):
        page = new_page(browser, 320, scheme)
        page.goto(BASE + "/settings#adzuna")
        expect(page.get_by_role("button", name="Disconnect Adzuna", exact=True)).to_be_visible()
        no_hscroll(page)


def test_adzuna_setup_layout_320(browser):
    setup_required_done()
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/setup")
            row = step_row(page, 4)
            table = row.get_by_role("table")
            expect(table).to_be_visible()
            no_hscroll(page)
            body = row.locator(".step-body").bounding_box()
            for part in (table, page.get_by_label("Application ID", exact=True), connect_button(page)):
                box = part.bounding_box()
                assert box["x"] >= body["x"] and box["x"] + box["width"] <= body["x"] + body["width"] + 1, (part, box, body)
            assert connect_button(page).bounding_box()["height"] >= 44
            page.get_by_label("Application ID", exact=True).fill(GOOD_ID)
            page.get_by_label("Application Key", exact=True).fill(GOOD_KEY)
            connect_button(page).click()
            expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now.")
            no_hscroll(page)
            assert page.get_by_role("button", name="Disconnect Adzuna", exact=True).bounding_box()["height"] >= 44
            conn = db.connect()
            try:  # back to not connected for the next round
                for key in ("adzuna_app_id", "adzuna_app_key"):
                    db.set_raw(conn, key, None)
            finally:
                conn.close()


# --- Adzuna: companies to watch ------------------------------------------------------

def watched_in_db():
    conn = db.connect()
    try:
        return db.get_settings(conn)["watched_companies"]
    finally:
        conn.close()


def wait_watched(want):  # the page shows a change before the save lands: give it a moment
    for _ in range(50):
        if watched_in_db() == want:
            return
        time.sleep(0.1)
    assert watched_in_db() == want


def adzuna_ready(*watched):  # connected, one career field, a Location
    setup_required_done()
    conn = db.connect()
    try:
        set_adzuna_keys(conn)
        if watched:
            db.save_settings(conn, {"watched_companies": list(watched)})
    finally:
        conn.close()


def picker(page):
    return page.get_by_role("group", name="Companies to watch")


def pick_button(page, name):
    return picker(page).get_by_role("button", name=re.compile(r"^Watch %s" % re.escape(name)))


def stop_button(page, name):
    return picker(page).get_by_role("button", name="Stop watching " + name, exact=True)


def picker_status(page):
    return picker(page).get_by_role("status")


def test_company_picker_pick_reload_remove_and_type(browser):
    adzuna_ready()
    page = new_page(browser)
    seen = watch_keys(page)
    page.goto(BASE + "/settings#adzuna")
    box = picker(page)
    expect(box.get_by_text("Want jobs from particular companies? Click any to watch them. Job Helper still searches every company either way.", exact=True)).to_be_visible()
    expect(box.get_by_text("Hiring for your career fields:", exact=True)).to_be_visible()
    buttons = box.get_by_role("list", name="Hiring for your career fields:").get_by_role("button")
    expect(buttons).to_have_count(5)
    expect(buttons.nth(0)).to_have_text("+ Watch NHS · 312")  # the "Watch" is for screen readers; seen text is "+ NHS · 312"
    expect(buttons.nth(0)).to_have_accessible_name("Watch NHS · 312")
    expect(box.get_by_label("Someone else?")).to_be_visible()
    expect(box.get_by_role("button", name="Add company", exact=True)).to_be_enabled()
    expect(box.get_by_text("Watching:", exact=True)).to_have_count(0)  # nothing yet
    # one click saves, and the suggestion is gone
    pick_button(page, "NHS").click()
    expect(picker_status(page)).to_have_text("Now watching NHS.")
    expect(stop_button(page, "NHS")).to_be_visible()
    expect(pick_button(page, "NHS")).to_have_count(0)
    expect(box.get_by_text("Watching:", exact=True)).to_be_visible()
    expect(pick_button(page, "Capgemini")).to_be_focused()  # focus moves to the suggestion that took its place
    wait_watched(["NHS"])
    assert page.get_by_role("button", name="Save settings", exact=True).is_disabled()  # the main form was not touched
    # still there after a reload
    page.reload()
    expect(stop_button(page, "NHS")).to_be_visible()
    expect(pick_button(page, "NHS")).to_have_count(0)
    expect(pick_button(page, "Capgemini")).to_be_visible()
    # a typed name is checked with Adzuna first
    name = box.get_by_label("Someone else?")
    name.fill("  Tesco ")
    box.get_by_role("button", name="Add company", exact=True).click()
    expect(picker_status(page)).to_have_text("Now watching Tesco.")
    expect(stop_button(page, "Tesco")).to_be_visible()
    expect(name).to_have_value("")
    expect(name).to_be_focused()
    wait_watched(["NHS", "Tesco"])
    assert {"company": "Tesco", "results_per_page": 1, "app_id": GOOD_ID, "app_key": GOOD_KEY} in ADZUNA["calls"]
    # a name Adzuna has no jobs under is not added
    before = len(ADZUNA["calls"])
    name.fill("Nosuch Ltd")
    name.press("Enter")
    alert = box.get_by_role("alert")
    expect(alert).to_have_text("Adzuna has no jobs from that name right now. Check the spelling or pick one above.")
    expect(name).to_have_value("Nosuch Ltd")  # what was typed stays, to correct
    expect(name).to_have_attribute("aria-invalid", "true")
    expect(name).to_be_focused()
    assert watched_in_db() == ["NHS", "Tesco"] and len(ADZUNA["calls"]) == before + 1
    name.fill("tesco")  # already watched: no search, said plainly
    name.press("Enter")
    expect(picker_status(page)).to_have_text("tesco is already on your list.")
    assert len(ADZUNA["calls"]) == before + 1
    expect(name).to_have_attribute("maxlength", "80")
    # remove
    stop_button(page, "NHS").click()
    expect(picker_status(page)).to_have_text("Stopped watching NHS.")
    expect(stop_button(page, "NHS")).to_have_count(0)
    expect(pick_button(page, "NHS")).to_be_visible()  # a suggestion again
    expect(stop_button(page, "Tesco")).to_be_focused()
    wait_watched(["Tesco"])
    stop_button(page, "Tesco").click()
    expect(box.get_by_text("Watching:", exact=True)).to_have_count(0)
    expect(name).to_be_focused()  # nothing left to land on in the list
    wait_watched([])
    assert_keys_not_kept(page, seen)


def test_company_picker_limit_of_10(browser):
    adzuna_ready(*["Company %d" % i for i in range(9)])
    page = new_page(browser)
    page.goto(BASE + "/settings#adzuna")
    box = picker(page)
    expect(box.get_by_text("You can watch up to 10 companies.")).to_have_count(0)
    box.get_by_label("Someone else?").fill("Monzo")
    box.get_by_role("button", name="Add company", exact=True).click()
    expect(picker_status(page)).to_have_text("Now watching Monzo. You can watch up to 10 companies.")
    expect(box.get_by_text("You can watch up to 10 companies.", exact=True)).to_be_visible()
    expect(box.get_by_label("Someone else?")).to_be_disabled()
    expect(box.get_by_role("button", name="Add company", exact=True)).to_be_disabled()
    for b in box.get_by_role("list", name="Hiring for your career fields:").get_by_role("button").all():
        expect(b).to_be_disabled()
    expect(picker_status(page)).to_be_focused()  # the input went away under the cursor: focus is not lost
    wait_watched(["Company %d" % i for i in range(9)] + ["Monzo"])
    stop_button(page, "Company 3").click()  # room again
    wait_watched(["Company %d" % i for i in range(9) if i != 3] + ["Monzo"])
    expect(box.get_by_label("Someone else?")).to_be_enabled()
    expect(box.get_by_text("You can watch up to 10 companies.", exact=True)).to_have_count(0)
    expect(pick_button(page, "NHS")).to_be_enabled()
    # the server holds the same limit
    conn = db.connect()
    try:
        db.save_settings(conn, {"watched_companies": ["Company %d" % i for i in range(10)]})
    finally:
        conn.close()
    page.reload()
    expect(box.get_by_label("Someone else?")).to_be_disabled()


def test_company_picker_failed_save_puts_the_list_back(browser):
    adzuna_ready("Tesco")
    page = new_page(browser)
    page.goto(BASE + "/settings#adzuna")
    box = picker(page)
    expect(stop_button(page, "Tesco")).to_be_visible()
    FAULTS["settings"] = True  # the real app answers every settings request with its own 503
    pick_button(page, "NHS").click()
    alert = box.get_by_role("alert")
    expect(alert).to_have_text("Service Unavailable. The list is back as it was.")
    expect(stop_button(page, "NHS")).to_have_count(0)  # the list is as it was
    expect(pick_button(page, "NHS")).to_be_visible()
    expect(stop_button(page, "Tesco")).to_be_visible()
    FAULTS["settings"] = False
    stop_button(page, "Tesco").click()  # and the next change works
    expect(alert).to_have_count(0)
    expect(picker_status(page)).to_have_text("Stopped watching Tesco.")
    wait_watched([])


def test_company_picker_five_quick_picks_save_in_order(browser):
    adzuna_ready()
    page = new_page(browser)
    page.goto(BASE + "/settings#adzuna")
    for name in ("NHS", "Capgemini", "Lloyds Banking Group", "Coventry City Council"):
        pick_button(page, name).click()
    expect(picker(page).get_by_role("list", name="Watching:").get_by_role("listitem")).to_have_count(4)
    for _ in range(30):  # the saves queue up behind each other
        if len(watched_in_db()) == 4:
            break
        time.sleep(0.1)
    assert watched_in_db() == ["NHS", "Capgemini", "Lloyds Banking Group", "Coventry City Council"]
    page.reload()
    expect(picker(page).get_by_role("list", name="Watching:").get_by_role("listitem")).to_have_count(4)


def test_company_picker_without_suggestions(browser):
    adzuna_ready()
    page = new_page(browser)
    ADZUNA["mode"] = "offline"  # Adzuna cannot be reached: the text box still shows and says why there are no names
    page.goto(BASE + "/settings#adzuna")
    box = picker(page)
    expect(box.get_by_text("Adzuna fetch failed", exact=False)).to_be_visible()
    expect(box.get_by_text("You can still type a company below.", exact=False)).to_be_visible()
    expect(box.get_by_label("Someone else?")).to_be_enabled()
    box.get_by_label("Someone else?").fill("Monzo")
    box.get_by_role("button", name="Add company", exact=True).click()
    expect(box.get_by_role("alert")).to_contain_text("Adzuna fetch failed")  # the name could not be checked, so it is not added
    assert watched_in_db() == []
    ADZUNA["mode"] = "ok"
    box.get_by_role("button", name="Add company", exact=True).click()
    expect(picker_status(page)).to_have_text("Now watching Monzo.")
    wait_watched(["Monzo"])
    conn = db.connect()  # no career field: nothing to ask about
    try:
        db.save_settings(conn, {"career_fields": []})
    finally:
        conn.close()
    app._suggestions.clear()
    page.reload()
    expect(picker(page).get_by_text("No suggestions right now. You can type a company name below.", exact=True)).to_be_visible()


def test_company_picker_in_setup(browser):
    setup_required_done()
    page = new_page(browser)
    page.goto(BASE + "/setup")
    expect(picker(page)).to_have_count(0)  # not before Adzuna is connected
    page.get_by_label("Application ID", exact=True).fill(GOOD_ID)
    page.get_by_label("Application Key", exact=True).fill(GOOD_KEY)
    connect_button(page).click()
    expect(page.get_by_role("status").filter(has_text="Adzuna connected.")).to_have_text("\u2713 Adzuna connected. It has 1,204 Data Analyst jobs near Leeds right now.")
    pick_button(page, "Capgemini").click()  # the same panel, straight below the count
    expect(picker_status(page)).to_have_text("Now watching Capgemini.")
    wait_watched(["Capgemini"])
    assert page.evaluate("location.pathname") == "/setup"
    page.reload()
    step_row(page, 4).locator("summary").click()
    expect(stop_button(page, "Capgemini")).to_be_visible()


def test_company_picker_keyboard_only(browser):
    adzuna_ready()
    page = new_page(browser)
    page.goto(BASE + "/settings#adzuna")
    pick_button(page, "NHS").focus()
    page.keyboard.press("Enter")
    expect(picker_status(page)).to_have_text("Now watching NHS.")
    expect(pick_button(page, "Capgemini")).to_be_focused()
    page.keyboard.press("Space")
    expect(picker_status(page)).to_have_text("Now watching Capgemini.")
    expect(pick_button(page, "Lloyds Banking Group")).to_be_focused()
    for _ in range(3):  # the rest of the suggestions, then the text box
        page.keyboard.press("Tab")
    expect(picker(page).get_by_label("Someone else?")).to_be_focused()
    page.keyboard.type("Tesco")
    page.keyboard.press("Enter")
    expect(picker_status(page)).to_have_text("Now watching Tesco.")
    expect(picker(page).get_by_label("Someone else?")).to_be_focused()
    page.keyboard.press("Tab")
    expect(picker(page).get_by_role("button", name="Add company", exact=True)).to_be_focused()
    page.keyboard.press("Tab")
    expect(stop_button(page, "NHS")).to_be_focused()
    page.keyboard.press("Enter")
    expect(picker_status(page)).to_have_text("Stopped watching NHS.")
    expect(stop_button(page, "Capgemini")).to_be_focused()  # the next one in the list
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(stop_button(page, "Tesco")).to_have_count(0)
    expect(stop_button(page, "Capgemini")).to_be_focused()  # the last went: the one before it
    wait_watched(["Capgemini"])
    focused = page.evaluate("document.activeElement.getAttribute('aria-label')")
    assert focused == "Stop watching Capgemini"
    page.keyboard.press("Enter")
    expect(picker(page).get_by_label("Someone else?")).to_be_focused()  # an empty list: back to the text box
    wait_watched([])  # a save still running would land in the next test's database


def test_company_picker_layout_320(browser):
    adzuna_ready("Hertfordshire Partnership University NHS Foundation Trust", "NHS", "Tesco")
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/settings#adzuna")
            expect(picker(page)).to_be_visible()
            expect(pick_button(page, "Capgemini")).to_be_visible()
            no_hscroll(page)
            box = picker(page).bounding_box()
            for part in picker(page).locator("button, input, li").all():
                b = part.bounding_box()
                if b is None:
                    continue
                assert b["x"] >= box["x"] - 1 and b["x"] + b["width"] <= box["x"] + box["width"] + 1, (part, b, box)
                assert b["height"] >= 24, (part, b)  # WCAG 2.5.8
            for part in picker(page).locator("li button").all():
                assert part.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), part.inner_text()  # a long name wraps, never clips
            for part in (pick_button(page, "Capgemini"), stop_button(page, "NHS"), picker(page).get_by_role("button", name="Add company", exact=True)):
                b = part.bounding_box()
                assert b["height"] >= 44 and b["width"] >= 44, (part, b)
            pick_button(page, "Capgemini").click()
            expect(picker_status(page)).to_have_text("Now watching Capgemini.")
            no_hscroll(page)
            stop_button(page, "Capgemini").click()
            expect(picker_status(page)).to_have_text("Stopped watching Capgemini.")
            wait_watched(["Hertfordshire Partnership University NHS Foundation Trust", "NHS", "Tesco"])
            page.context.close()


class FakeSignin:
    """The sign-in browser's process; it runs until the person clicks the button, as Chrome does on a Mac."""
    code = None

    def poll(self):
        return self.code


def test_google_signin_finish(browser):
    proc, job_browser = FakeSignin(), app.browser  # the module: `browser` here is the Playwright one
    old = (job_browser._signin, autofill.start_signin, job_browser.close_signin)

    def start(pw):
        job_browser._signin = proc
        return True

    autofill.start_signin, job_browser.close_signin = start, lambda: setattr(proc, "code", 0)
    try:
        page = new_page(browser, width=320)
        page.goto(BASE + "/settings#google-signin")
        expect(page.get_by_text("Your normal browser stays open.", exact=False)).to_be_visible()
        page.get_by_role("button", name="Sign in to Google", exact=True).click()
        done = page.get_by_role("button", name="I've finished signing in", exact=True)
        expect(done).to_be_enabled()
        assert page.evaluate("document.documentElement.scrollWidth") <= 320
        assert done.bounding_box()["height"] >= 44
        done.click()
        expect(page.get_by_text("Sign-in window closed. Autofill can carry on.", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Sign in to Google", exact=True)).to_be_enabled()
        page.goto(BASE + "/setup")
        expect(page.get_by_role("listitem").filter(has_text="Sign in to Google once").first).to_contain_text("Done")
    finally:
        job_browser._signin, autofill.start_signin, job_browser.close_signin = old


def test_sources_layout(browser):
    watcher.STATUS["remotive"] = {"last_poll": watcher._now(), "ok": False, "last_ok_at": None, "error": "x" * 250, "new": 0}
    addr = "a" * 240 + "@gmail.com"
    conn = db.connect()
    try:
        db.set_raw(conn, "gmail_address", addr)
    finally:
        conn.close()
    STORE[addr] = "pw"
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/settings")
            expect(page.get_by_text("Has not worked yet", exact=True)).to_be_visible()
            expect(page.get_by_text("Problem")).to_be_visible()
            expect(page.get_by_text("\u2713 Connected as " + addr, exact=True)).to_be_visible()
            no_hscroll(page)


def test_profile_page(browser):
    page = new_page(browser)
    page.goto(BASE + "/profile")
    expect(page.get_by_role("heading", name="Profile", exact=True)).to_be_visible()
    expect(page).to_have_title("Profile · Job Helper")
    expect(nav_link(page, "Profile")).to_have_attribute("aria-current", "page")
    expect(page.get_by_text("This page is not built yet. It will arrive in a later update.")).to_have_count(0)
    expect(page.get_by_text("No CV uploaded", exact=True)).to_be_visible()
    cv = page.get_by_label("Upload your CV", exact=True)
    cv.set_input_files({"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"})
    expect(page.get_by_role("alert")).to_have_text("Upload a PDF or DOCX file")
    expect(page.get_by_text("No CV uploaded", exact=True)).to_be_visible()
    cv.set_input_files({"name": "me.docx", "mimeType": DOCX_MIME, "buffer": cv_docx("Jane Doe", "jane@example.com | 07700 900123", "Skills", "Excel, SQL")})
    expect(page.get_by_text("Saved CV: cv.docx", exact=True)).to_be_visible()
    expect(page.get_by_text("CV uploaded. Check your details below.", exact=True)).to_be_visible()
    assert saved_profile()["name"] == "Jane Doe"
    assert saved_profile()["email"] == "jane@example.com"
    name = page.get_by_label("Full name", exact=True)
    expect(name).to_have_value("Jane Doe")
    expect(page.get_by_label("Email", exact=True)).to_have_value("jane@example.com")
    expect(page.get_by_role("button", name="Remove Excel", exact=True)).to_be_visible()
    name.fill("Janet Doe")
    expect(cv).to_be_disabled()
    page.get_by_label("LinkedIn URL", exact=True).fill("linkedin.com/in/janet")  # no scheme: noValidate lets it save
    page.get_by_role("button", name="Save details", exact=True).click()
    expect(page.get_by_text("Profile saved. New jobs have been re-scored.", exact=True)).to_be_visible()
    p = saved_profile()
    assert p["name"] == "Janet Doe" and p["linkedin"] == "linkedin.com/in/janet" and p["skills"] == ["Excel", "SQL"], p
    expect(cv).to_be_enabled()
    with page.expect_response("**/api/profile/cv"):
        cv.set_input_files({"name": "me.docx", "mimeType": DOCX_MIME, "buffer": cv_docx("Jane Doe", "jane@example.com | 07700 900123", "Skills", "Excel, SQL")})
    expect(name).to_have_value("Janet Doe")  # an upload keeps typed details
    page.reload()
    expect(name).to_have_value("Janet Doe")
    expect(page.get_by_text("Saved CV: cv.docx", exact=True)).to_be_visible()
    skills = page.get_by_label("Skills", exact=True)  # Skills sits under "Upload your CV", before "Your details"
    assert cv.bounding_box()["y"] < skills.bounding_box()["y"] < page.get_by_role("heading", name="Your details", exact=True).bounding_box()["y"]
    assert skills.evaluate("e => e.closest('section').querySelector('h2').textContent") == "Your CV"
    skills.fill("Python")
    skills.press("Enter")
    expect(page.get_by_role("button", name="Remove Python", exact=True)).to_be_visible()
    expect(page.get_by_text("Profile saved. New jobs have been re-scored.", exact=True)).to_have_count(0)  # Enter adds a tag, never submits
    expect(cv).to_be_disabled()
    page.get_by_role("button", name="Save details", exact=True).click()
    expect(page.get_by_text("Profile saved. New jobs have been re-scored.", exact=True)).to_be_visible()
    assert saved_profile()["skills"] == ["Excel", "SQL", "Python"], saved_profile()
    page.reload()
    expect(page.get_by_role("button", name="Remove Python", exact=True)).to_be_visible()
    save = page.get_by_role("button", name="Save details", exact=True)
    assert save.evaluate("e => e.closest('section').querySelector('h2').textContent") == "Your details"
    expect(save).to_have_accessible_description("Nothing to save yet. Change your details or skills first.")
    name.fill("Jan Doe")
    expect(save).to_be_enabled()
    expect(page.get_by_text("Nothing to save yet. Change your details or skills first.", exact=True)).to_have_count(0)
    for scheme in ("light", "dark"):
        small = new_page(browser, 320, scheme)
        small.goto(BASE + "/profile")
        expect(small.get_by_role("heading", name="Profile", exact=True)).to_be_visible()
        expect(small.get_by_label("Full name", exact=True)).to_be_visible()
        no_hscroll(small)
        for button in ("Save details", "Add skill"):
            assert small.get_by_role("button", name=button, exact=True).bounding_box()["height"] >= 44, button


def test_cover_letter(browser):
    standard = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cover_letter.txt"), encoding="utf-8").read().strip()
    page = new_page(browser)
    page.goto(BASE + "/profile")
    expect(page.get_by_role("heading", name="Cover letter", exact=True)).to_be_visible()
    box = page.get_by_label("Your cover letter", exact=True)
    assert box.input_value().strip() == standard
    save = page.get_by_role("button", name="Save cover letter", exact=True)
    expect(save).to_be_enabled()  # the standard letter can be saved as it is (D-30)
    expect(page.get_by_role("button", name="Save details", exact=True)).to_have_class(re.compile("btn-accent"))
    save.click()
    expect(page.get_by_text("Cover letter saved.", exact=True)).to_be_visible()
    assert saved_settings()["cover_letter_template"] == standard
    expect(save).to_be_disabled()
    page.goto(BASE + "/setup")
    expect(step_row(page, 8)).to_contain_text("Your cover letter is saved")
    step_row(page, 8).locator("summary").click()
    page.get_by_role("link", name="Go to Profile: Cover letter").click()
    expect(page).to_have_url(BASE + "/profile#cover-letter")
    expect(page.get_by_role("heading", name="Cover letter", exact=True)).to_be_focused()
    box = page.get_by_label("Your cover letter", exact=True)
    box.fill(standard + "\n\nThank you.")
    expect(save).to_be_enabled()
    save.click()
    expect(page.get_by_text("Cover letter saved.", exact=True)).to_be_visible()
    assert saved_settings()["cover_letter_template"] == standard + "\n\nThank you."


def test_saved_answers(browser):
    def answers():
        conn = db.connect()
        try:
            return {a["question"]: a["answer"] for a in db.list_answers(conn)}
        finally:
            conn.close()

    page = new_page(browser)
    page.goto(BASE + "/setup")
    step_row(page, 9).locator("summary").click()
    page.get_by_role("link", name="Go to Profile: Saved answers").click()
    expect(page).to_have_url(BASE + "/profile#saved-answers")
    expect(page.get_by_role("heading", name="Saved answers", exact=True)).to_be_focused()

    notice = page.get_by_label("What is your notice period", exact=True)
    save = page.get_by_role("button", name="Save answer: What is your notice period", exact=True)
    expect(save).to_be_disabled()
    notice.fill("One month")
    save.click()
    expect(page.get_by_text("Answer saved.", exact=True)).to_be_visible()
    assert answers()["what is your notice period"] == "One month"
    expect(save).to_be_disabled()

    page.get_by_label("Question", exact=True).fill("Do you hold a security clearance?")
    page.get_by_label("Your answer", exact=True).fill("No")
    page.get_by_role("button", name="Add answer", exact=True).click()
    expect(page.get_by_text("Saved: Do you hold a security clearance", exact=True)).to_be_visible()
    clearance = page.get_by_role("group", name="Do you hold a security clearance", exact=True)  # a learned yes/no is Yes/No choices
    expect(clearance.get_by_role("radio", name="No", exact=True)).to_be_checked()
    assert answers()["do you hold a security clearance"] == "No"

    delete = page.get_by_role("button", name="Delete: Do you hold a security clearance", exact=True)
    delete.click()
    expect(page.get_by_text('Delete the saved answer for "Do you hold a security clearance"?', exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Keep it", exact=True)).to_be_focused()
    page.keyboard.press("Escape")
    expect(delete).to_be_focused()
    assert "do you hold a security clearance" in answers()
    delete.click()
    page.get_by_role("button", name="Yes, delete it", exact=True).click()
    expect(clearance).to_have_count(0)
    expect(page.get_by_role("heading", name="Saved answers", exact=True)).to_be_focused()
    assert "do you hold a security clearance" not in answers()

    page.goto(BASE + "/setup")
    expect(step_row(page, 9)).to_contain_text("You have saved answers")


def test_saved_answers_address_and_yes_no(browser):
    def answers():
        conn = db.connect()
        try:
            return {a["question"]: a["answer"] for a in db.list_answers(conn)}
        finally:
            conn.close()

    page = new_page(browser)
    page.goto(BASE + "/profile")
    group = page.get_by_role("group", name="Your address", exact=True)
    expect(group).to_be_visible()
    assert page.locator(".saved-answers li.question").first.locator("fieldset legend").text_content() == "Your address"  # first in the list
    for label, auto in (("Address line 1", "address-line1"), ("Address line 2 (optional)", "address-line2"),
                        ("City or town", "address-level2"), ("Postcode", "postal-code")):
        expect(group.get_by_label(label, exact=True)).to_have_attribute("autocomplete", auto)
    expect(page.get_by_label("Address line 2", exact=False).first).to_be_visible()
    expect(page.get_by_role("button", name="Delete: Address line 1", exact=True)).to_have_count(0)
    save = page.get_by_role("button", name="Save answer: Your address", exact=True)
    expect(save).to_be_disabled()
    group.get_by_label("Address line 1", exact=True).fill("1 High Street")
    group.get_by_label("City or town", exact=True).fill("Leeds")
    group.get_by_label("Postcode", exact=True).fill("LS1 4AB")
    save.click()
    expect(page.get_by_text("Address saved.", exact=True)).to_be_visible()
    got = answers()
    assert (got["address line 1"], got["address line 2"], got["city or town"], got["postcode"]) == ("1 High Street", "", "Leeds", "LS1 4AB"), got
    expect(save).to_be_disabled()
    page.reload()
    expect(group.get_by_label("City or town", exact=True)).to_have_value("Leeds")
    expect(group.get_by_label("Address line 2 (optional)", exact=True)).to_have_value("")

    def refuse_bad(route):  # one field fails: its draft stays, the others still save
        if "Bad Town" in (route.request.post_data or ""):
            route.fulfill(status=503, content_type="application/json", body='{"error": "Service Unavailable"}')
        else:
            route.continue_()
    page.route("**/api/answers/*", refuse_bad)
    group.get_by_label("Address line 2 (optional)", exact=True).fill("Flat 3")
    group.get_by_label("City or town", exact=True).fill("Bad Town")
    save.click()
    expect(page.get_by_role("alert").filter(has_text="Could not save City or town.")).to_be_visible()
    expect(group.get_by_label("City or town", exact=True)).to_have_value("Bad Town")
    assert answers()["address line 2"] == "Flat 3" and answers()["city or town"] == "Leeds"
    expect(save).to_be_enabled()
    page.unroute("**/api/answers/*")

    conn = db.connect()
    try:
        db.save_answer(conn, "Are you willing to relocate?", "Maybe in 2027")
    finally:
        conn.close()
    page.reload()
    visa = page.get_by_role("group", name="Do you require visa sponsorship", exact=True)
    expect(visa).to_be_visible()
    expect(visa.get_by_role("radio", name="Ask me on the form", exact=True)).to_be_checked()  # a blank answer asks on the form
    expect(visa.get_by_role("radio", name="Yes", exact=True)).not_to_be_checked()
    assert visa.get_by_role("radio", name="Yes", exact=True).locator("xpath=..").bounding_box()["height"] >= 44
    visa.get_by_role("radio", name="No", exact=True).check()
    page.get_by_role("button", name="Save answer: Do you require visa sponsorship", exact=True).click()
    expect(page.get_by_text("Answer saved.", exact=True)).to_be_visible()
    assert answers()["do you require visa sponsorship"] == "No"
    page.reload()
    expect(visa.get_by_role("radio", name="No", exact=True)).to_be_checked()
    visa.get_by_role("radio", name="Ask me on the form", exact=True).check()
    page.get_by_role("button", name="Save answer: Do you require visa sponsorship", exact=True).click()
    expect(page.get_by_text("Answer saved.", exact=True)).to_be_visible()
    assert answers()["do you require visa sponsorship"] == ""
    relocate = page.get_by_role("group", name="Are you willing to relocate", exact=True)
    expect(relocate.get_by_text("Your saved answer: Maybe in 2027. Choose Yes or No to replace it.", exact=True)).to_be_visible()
    for text in ("Yes", "No", "Ask me on the form"):
        expect(relocate.get_by_role("radio", name=text, exact=True)).not_to_be_checked()
    assert answers()["are you willing to relocate"] == "Maybe in 2027"  # nothing changed silently
    expect(page.get_by_label("Do you have a disability", exact=True)).to_have_value("Prefer not to say")  # still a text box
    expect(page.get_by_label("What is your notice period", exact=True)).to_be_visible()
    for scheme in ("light", "dark"):
        small = new_page(browser, 320, scheme)
        small.goto(BASE + "/profile#saved-answers")
        expect(small.get_by_role("group", name="Your address", exact=True)).to_be_visible()
        no_hscroll(small)
        assert small.get_by_role("button", name="Save answer: Your address", exact=True).bounding_box()["height"] >= 44
        assert small.get_by_role("radio", name="Ask me on the form", exact=True).first.locator("xpath=..").bounding_box()["height"] >= 44


def test_cover_letter_states(browser):
    page = new_page(browser)
    page.goto(BASE + "/profile")
    box = page.get_by_label("Your cover letter", exact=True)
    save = page.get_by_role("button", name="Save cover letter", exact=True)
    expect(box).not_to_have_value("")
    box.fill("Dear team, one edit.")
    FAULTS["settings"] = 1.0  # set after the page loaded: only the save is slow
    save.click()
    expect(page.get_by_role("button", name="Saving…", exact=True)).to_be_disabled()
    expect(page.get_by_role("status").filter(has_text="Cover letter saved.")).to_be_visible()
    FAULTS["settings"] = True
    box.fill("Dear team, a second edit.")
    expect(page.get_by_text("Cover letter saved.")).to_have_count(0)  # editing clears the result
    save.click()
    expect(page.get_by_role("alert")).to_have_text("Service Unavailable")
    expect(box).to_have_value("Dear team, a second edit.")  # typed text is kept
    FAULTS["settings"] = False
    box.fill("")
    expect(page.get_by_text("Leave it empty to use the standard letter.", exact=True)).to_be_visible()
    save.click()
    expect(page.get_by_text("Cover letter saved.", exact=True)).to_be_visible()
    assert saved_settings()["cover_letter_template"] == ""
    conn = db.connect()
    try:
        assert not [s for s in app.setup_state.setup_state(conn)["steps"] if s["id"] == "cover" and s["done"]]
    finally:
        conn.close()
    for scheme in ("light", "dark"):
        for width in (320, 1280):
            small = new_page(browser, width, scheme)
            small.goto(BASE + "/profile")
            box = small.get_by_label("Your cover letter", exact=True)
            box.fill("x" * 5000)
            no_hscroll(small)
            assert box.bounding_box()["height"] >= 240
            assert box.evaluate("e => getComputedStyle(e).resize") == "vertical"
            btn = small.get_by_role("button", name="Save cover letter", exact=True)
            assert btn.bounding_box()["height"] >= 44
            sect = small.locator("section.cover-letter")
            inner = sect.evaluate("e => e.clientWidth - parseFloat(getComputedStyle(e).paddingLeft) - parseFloat(getComputedStyle(e).paddingRight)")
            if width == 320:
                assert abs(btn.bounding_box()["width"] - inner) <= 1, (btn.bounding_box(), inner)
            else:
                assert btn.bounding_box()["width"] < inner


def card(page, title):
    return page.locator("article").filter(has=page.get_by_role("heading", name=title, exact=True))


def test_jobs_cards_and_details(browser):
    seed_settings({"career_fields": ["Data Analyst"]})
    duties = "Responsibilities\n\u2022 Build dashboards\n\u2022 Analyse data\n" + "x" * 600
    seed_jobs([
        {"url": "https://example.com/a", "source": "reed", "title": "Data Analyst", "company": "Acme",
         "location": "London", "salary": "\u00a340,000", "description": duties},
        {"url": "https://example.com/b", "source": "reed", "title": "Office Manager", "company": "Beta Ltd",
         "description": "x" * 600},
        {"url": "https://example.com/c", "source": "linkedin", "title": "Junior Data Analyst", "company": "Gamma",
         "description": "Short alert snippet"},
        {"url": "javascript:alert(1)", "source": "reed", "title": "Warehouse Operative", "company": "Delta",
         "description": "x" * 600},
    ])
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.get_by_text("4 jobs", exact=True)).to_be_visible()
    conn = db.connect()
    try:
        order = [j["title"] for j in db.list_jobs(conn)]
    finally:
        conn.close()
    assert page.locator(".job-title").all_inner_texts() == order, order

    tip = "Scored on a short snippet only. Paste the full description for a full score."
    expect(page.get_by_text("Partial info", exact=True)).to_have_count(1)
    partial = card(page, "Junior Data Analyst")
    expect(partial.get_by_text("Partial info", exact=True)).to_have_attribute("title", tip)
    expect(partial).to_contain_text("via LinkedIn")
    expect(partial).to_contain_text("Only a short snippet \u2014 paste the description for a full score")
    expect(card(page, "Data Analyst").get_by_role("img")).to_have_accessible_name(re.compile(r"^Match score \d+ out of 100$"))

    expect(card(page, "Warehouse Operative").get_by_role("link", name="Open listing")).to_have_count(0)
    link = card(page, "Data Analyst").get_by_role("link", name="Open listing")
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", "noopener noreferrer")

    a = card(page, "Data Analyst")
    a.get_by_role("button", name="More details: Data Analyst", exact=True).click()
    fewer = a.get_by_role("button", name="Fewer details: Data Analyst", exact=True)
    expect(fewer).to_have_attribute("aria-expanded", "true")
    expect(fewer).to_have_text("Fewer details")
    expect(a.get_by_text("What you'd do", exact=True).or_(a.get_by_text("No extra details were found", exact=False))).to_be_visible()


def test_jobs_empty_and_error_states(browser):
    page = new_page(browser)
    first_run = page.get_by_text("Choose what jobs to look for", exact=True)
    none_new = page.get_by_text("No new jobs right now", exact=True)
    load_error = page.get_by_text("Could not load jobs. Is the app still running?", exact=True)

    FAULTS["settings"] = True
    page.goto(BASE + "/")
    expect(load_error).to_be_visible()
    expect(first_run).to_have_count(0)
    expect(none_new).to_have_count(0)
    FAULTS["settings"] = False
    page.get_by_role("button", name="Try again", exact=True).click()
    expect(first_run).to_be_visible()
    expect(none_new).to_have_count(0)
    page.get_by_role("link", name="Go to Settings", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")

    seed_settings({"career_fields": ["Data Analyst"]})
    page.goto(BASE + "/")
    expect(none_new).to_be_visible()

    FAULTS["jobs"] = True
    page.reload()
    expect(load_error).to_be_visible()
    FAULTS["jobs"] = False
    seed_jobs([{"url": "https://example.com/a", "source": "reed", "title": "Data Analyst", "company": "Acme", "description": "x" * 600}])
    page.get_by_role("button", name="Try again", exact=True).click()
    expect(page.get_by_text("1 job", exact=True)).to_be_visible()

    FAULTS["jobs"] = True
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.get_by_text("Could not refresh. Showing the last list. Trying again soon.", exact=True)).to_be_visible()
    expect(card(page, "Data Analyst")).to_be_visible()
    FAULTS["jobs"] = False


def test_jobs_layout(browser):
    seed_jobs([{"url": "https://example.com/long", "source": "reed", "title": "A" * 120, "company": "B" * 80, "description": "x" * 600}])
    conn = db.connect()
    try:
        job_id = conn.execute("SELECT id FROM jobs").fetchone()[0]
        pros = ["P" * 200] + ["Pro %d" % i for i in range(1, 20)]
        cons = ["Con %d" % i for i in range(20)]
        with conn:
            conn.execute("UPDATE jobs SET pros = ?, cons = ? WHERE id = ?", (json.dumps(pros), json.dumps(cons), job_id))
    finally:
        conn.close()
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/")
            expect(page.locator(".job-title")).to_have_text("A" * 120)
            expect(page.locator(".reasons-row > div:first-child li")).to_have_count(3)
            no_hscroll(page)
            page.get_by_role("button", name="More details: " + "A" * 120, exact=True).click()
            expect(page.locator(".reasons-row > div:first-child li")).to_have_count(20)
            no_hscroll(page)


def test_jobs_pagination(browser):
    seed_jobs([
        {"url": "https://example.com/p%d" % i, "source": "reed", "title": "Job %d" % i, "company": "Acme", "description": "x" * 600}
        for i in range(52)
    ])
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.locator("article")).to_have_count(50)
    more = page.get_by_role("button", name="Show 50 more jobs", exact=True)
    more.click()
    expect(page.locator("article")).to_have_count(52)
    expect(more).to_have_count(0)


def test_jobs_filters(browser):
    long_chip = "Supercalifragilistic" * 3
    seed_settings({"career_fields": ["Data Analyst", "Nurse", long_chip]})
    seed_jobs([
        {"url": "https://example.com/f1", "source": "reed", "title": "Senior Data Analyst", "company": "Acme", "description": "x" * 600},
        {"url": "https://example.com/f2", "source": "reed", "title": "Night Nurse", "company": "Care Co", "description": "x" * 600},
        {"url": "https://example.com/f3", "source": "reed", "title": "Chef", "company": "Food Ltd", "description": "x" * 600},
    ])
    page = new_page(browser)
    page.goto(BASE + "/")
    group = page.get_by_role("group", name="Career fields")
    chip = lambda name: group.get_by_role("button", name=name, exact=True)
    search = page.get_by_label("Search jobs", exact=True)
    expect(page.locator(".chip-label")).to_have_text(["Career fields"])  # the group's name is shown, not only read out
    expect(page.locator("article")).to_have_count(3)
    expect(chip("All jobs")).to_have_attribute("aria-pressed", "true")

    chip("Data Analyst").click()
    expect(chip("Data Analyst")).to_have_attribute("aria-pressed", "true")
    expect(chip("All jobs")).to_have_attribute("aria-pressed", "false")
    expect(page.locator("article")).to_have_count(1)
    expect(card(page, "Senior Data Analyst")).to_be_visible()
    expect(page.get_by_text("Showing 1 of 3 jobs", exact=True)).to_be_visible()

    chip("Nurse").click()
    expect(page.locator("article")).to_have_count(2)

    search.fill("care")
    expect(page.locator("article")).to_have_count(1)
    expect(card(page, "Night Nurse")).to_be_visible()

    search.fill("zzz")
    expect(page.get_by_text("No jobs match these filters", exact=True)).to_be_visible()
    page.get_by_role("button", name="Clear filters", exact=True).click()
    expect(page.locator("article")).to_have_count(3)
    expect(page.get_by_text("3 jobs", exact=True)).to_be_visible()
    expect(chip("All jobs")).to_have_attribute("aria-pressed", "true")
    expect(search).to_have_value("")

    page = new_page(browser, 320)
    page.goto(BASE + "/")
    box = page.get_by_role("group", name="Career fields").get_by_role("button", name=long_chip, exact=True).bounding_box()
    assert box["height"] >= 44 and box["x"] + box["width"] <= 320, box
    no_hscroll(page)


def test_paste_description(browser):
    seed_jobs([
        {"url": "https://example.com/s1", "source": "linkedin", "title": "Junior Data Analyst", "company": "Gamma", "description": "Short alert snippet"},
        {"url": "https://example.com/s2", "source": "reed", "title": "Office Manager", "company": "Beta Ltd", "description": "x" * 600},
    ])
    conn = db.connect()
    try:
        job_id = conn.execute("SELECT id FROM jobs WHERE title = 'Junior Data Analyst'").fetchone()[0]
    finally:
        conn.close()
    page = new_page(browser)
    page.goto(BASE + "/")
    partial = card(page, "Junior Data Analyst")
    partial.get_by_role("button", name="More details: Junior Data Analyst", exact=True).click()
    partial.get_by_role("button", name="Paste description", exact=True).click()
    text = partial.get_by_label("Job description", exact=True)
    save = partial.get_by_role("button", name="Save description", exact=True)
    expect(save).to_be_disabled()
    text.fill("   ")
    expect(save).to_be_disabled()

    text.fill("y" * 20001)
    save.click()
    expect(partial.get_by_text("That description is too long. Keep it under 20000 characters.", exact=True)).to_be_visible()
    assert len(text.input_value()) == 20001

    text.fill("Fully remote role. " + "z" * 681)
    save.click()
    expect(page.get_by_text("Description saved. This job has been re-scored.", exact=True)).to_be_visible()
    expect(partial.get_by_text("Partial info", exact=True)).to_have_count(0)
    expect(partial).to_be_visible()
    conn = db.connect()
    try:
        got = db.get_job(conn, job_id)
    finally:
        conn.close()
    assert got["details_status"] == "pasted" and got["status"] == "new", got


def listed():
    conn = db.connect()
    try:
        return db.list_jobs(conn)
    finally:
        conn.close()


def status_of(job_id):
    conn = db.connect()
    try:
        return db.get_job(conn, job_id)["status"]
    finally:
        conn.close()


def change_status(job_id, action):  # a real server-side change behind the page's back
    conn = db.connect()
    try:
        db.set_status(conn, job_id, action)
    finally:
        conn.close()


def seed_named(titles):
    seed_jobs([
        {"url": "https://example.com/n%d" % i, "source": "reed", "title": t, "company": "Acme", "description": "x" * 600}
        for i, t in enumerate(titles)
    ])
    return listed()


def poll_now(page):
    with page.expect_response(lambda r: "/api/jobs?status=new" in r.url):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(150)  # let React render the poll


def dismiss_name(job):
    return "Dismiss job: %s at %s" % (job["title"], job["company"])


def tab_until(page, js):
    for _ in range(60):
        page.keyboard.press("Tab")
        if page.evaluate(js):
            return
    raise AssertionError("Tab never reached: " + js)


def tab_to_label(page, label):
    tab_until(page, "document.activeElement.getAttribute('aria-label') === %s" % json.dumps(label))


def pill(page):
    return page.get_by_role("button", name=re.compile(r"^\d+ new jobs?$"))


def test_dismiss_undo_mouse(browser):
    jobs = seed_named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    titles = [j["title"] for j in jobs]
    first = jobs[0]
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.locator("article")).to_have_count(3)

    page.get_by_role("button", name=dismiss_name(first), exact=True).click()
    expect(card(page, first["title"])).to_have_count(0)
    expect(page.get_by_text('Dismissed "%s".' % first["title"], exact=True)).to_be_visible()
    assert status_of(first["id"]) == "dismissed"

    page.get_by_role("button", name="Undo", exact=True).click()
    expect(page.locator(".job-title")).to_have_text(titles)
    expect(page.locator("#more-%d" % first["id"])).to_be_focused()
    assert status_of(first["id"]) == "new"

    poll_now(page)
    expect(pill(page)).to_have_count(0)
    expect(page).to_have_title("Jobs \u00b7 Job Helper")


def test_queue_and_failed_action(browser):
    first, second = seed_named(["Alpha Analyst", "Beta Nurse"])
    page = new_page(browser)
    page.goto(BASE + "/")
    page.get_by_role("button", name="Apply: %s at Acme" % first["title"], exact=True).click()
    expect(page.get_by_text('Added "%s" to your Apply queue.' % first["title"], exact=True)).to_be_visible()
    assert status_of(first["id"]) == "queued"
    assert page.evaluate("location.pathname") == "/"

    change_status(second["id"], "dismiss")  # the real API now answers 409 (D-07)
    page.get_by_role("button", name=dismiss_name(second), exact=True).click()
    alert = card(page, second["title"]).get_by_role("alert")
    expect(alert).to_have_text("Cannot dismiss a job that is dismissed")
    expect(page.get_by_text('Dismissed "%s".' % second["title"], exact=True)).to_have_count(0)


def test_keyboard_dismiss_undo(browser):
    first, second, third = seed_named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.locator("article")).to_have_count(3)

    tab_to_label(page, dismiss_name(first))
    page.keyboard.press("Enter")
    expect(page.locator("#more-%d" % second["id"])).to_be_focused()

    tab_until(page, "document.activeElement.textContent === 'Undo'")
    page.keyboard.press("Enter")
    expect(page.locator("#more-%d" % first["id"])).to_be_focused()
    expect(page.locator("article")).to_have_count(3)

    tab_to_label(page, dismiss_name(third))
    page.keyboard.press("Enter")
    expect(page.locator("#more-%d" % second["id"])).to_be_focused()

    fresh()
    (only,) = seed_named(["Delta Driver"])
    page.goto(BASE + "/")  # new DB: the client-side seen and removed sets must reset
    expect(page.get_by_text("1 job", exact=True)).to_be_visible()
    tab_to_label(page, dismiss_name(only))
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", level=1)).to_be_focused()
    assert page.evaluate("document.activeElement.tagName") == "H1"


def test_swipe_buttons_undo(browser):
    jobs = seed_named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    first, second = jobs[0], jobs[1]
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    expect(page.locator("article")).to_have_count(1)
    expect(page.locator(".job-title")).to_have_text(first["title"])
    hint = page.locator(".deck-hint")
    expect(hint).to_be_visible()

    page.get_by_role("button", name=dismiss_name(first), exact=True).click()
    expect(page.get_by_text('Dismissed "%s".' % first["title"], exact=True)).to_be_visible()
    expect(hint).to_have_count(0)  # shown until the first card moves
    assert status_of(first["id"]) == "dismissed"
    expect(page.locator(".job-title")).to_have_text(second["title"])

    page.get_by_role("button", name="Undo", exact=True).click()  # no wait: Undo inside the 200 ms hide window must cancel the hide
    expect(page.locator(".job-title")).to_have_text(first["title"])
    expect(page.locator("#more-%d" % first["id"])).to_be_focused()
    assert status_of(first["id"]) == "new"

    page.get_by_role("button", name="Apply: %s at Acme" % first["title"], exact=True).click()
    expect(page.get_by_text('Added "%s" to your Apply queue.' % first["title"], exact=True)).to_be_visible()
    assert status_of(first["id"]) == "queued"
    assert page.evaluate("location.pathname") == "/"
    expect(page.locator(".job-title")).to_have_text(second["title"])


def set_score(job_id, score):
    conn = db.connect()
    try:
        with conn:
            conn.execute("UPDATE jobs SET score = ? WHERE id = ?", (score, job_id))
    finally:
        conn.close()


def test_swipe_toggle_persists(browser):
    seed_named(["Alpha Analyst", "Beta Nurse"])
    page = new_page(browser, view=None)
    page.goto(BASE + "/")
    group = page.get_by_role("group", name="View", exact=True)
    swipe = group.get_by_role("button", name="Swipe", exact=True)
    listv = group.get_by_role("button", name="List", exact=True)
    stored = lambda: page.evaluate("localStorage.getItem('jobhelper.view')")
    expect(swipe).to_have_attribute("aria-pressed", "true")
    expect(page.locator("article")).to_have_count(1)
    assert stored() is None

    listv.click()
    expect(listv).to_have_attribute("aria-pressed", "true")
    expect(page.locator("article")).to_have_count(2)
    expect(listv).to_be_focused()
    assert stored() == "list"

    page.reload()
    expect(listv).to_have_attribute("aria-pressed", "true")
    expect(page.locator("article")).to_have_count(2)

    nav_link(page, "Settings").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    page.go_back()
    expect(listv).to_have_attribute("aria-pressed", "true")

    page.evaluate("localStorage.setItem('jobhelper.view', 'grid')")
    page.reload()
    expect(swipe).to_have_attribute("aria-pressed", "true")
    expect(page.locator("article")).to_have_count(1)

    swipe.click()
    assert stored() == "swipe"


def test_swipe_order_and_filters(browser):
    seed_settings({"career_fields": ["Analyst"]})
    seed_jobs([
        {"url": "https://example.com/o%d" % i, "source": "reed", "title": t, "company": "Acme", "description": "x" * 600}
        for i, t in enumerate(["Senior Analyst", "Night Nurse", "Data Analyst"])
    ])
    for j, score in zip(sorted(listed(), key=lambda j: j["url"]), [90, 80, 70]):
        set_score(j["id"], score)
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    top = page.locator(".job-title")
    expect(top).to_have_text("Senior Analyst")

    page.get_by_role("group", name="Career fields").get_by_role("button", name="Analyst", exact=True).click()
    expect(page.get_by_text("Showing 2 of 3 jobs", exact=True)).to_be_visible()
    expect(top).to_have_text("Senior Analyst")

    page.get_by_role("button", name="Dismiss job: Senior Analyst at Acme", exact=True).click()
    expect(top).to_have_text("Data Analyst")  # Night Nurse is filtered out

    group = page.get_by_role("group", name="View", exact=True)
    group.get_by_role("button", name="List", exact=True).click()
    expect(page.locator("article")).to_have_count(1)
    expect(top).to_have_text("Data Analyst")
    expect(page.get_by_role("group", name="Career fields").get_by_role("button", name="Analyst", exact=True)).to_have_attribute("aria-pressed", "true")
    group.get_by_role("button", name="Swipe", exact=True).click()

    page.get_by_label("Search jobs", exact=True).fill("nurse")
    expect(page.get_by_text("No jobs match these filters", exact=True)).to_be_visible()
    page.get_by_role("button", name="Clear filters", exact=True).click()
    expect(top).to_have_text("Night Nurse")


def test_swipe_pin_after_paste(browser):
    seed_jobs([
        {"url": "https://example.com/s1", "source": "linkedin", "title": "Junior Data Analyst", "company": "Gamma", "description": "Short alert snippet"},
        {"url": "https://example.com/s2", "source": "reed", "title": "Office Manager", "company": "Beta Ltd", "description": "x" * 600},
    ])
    a, b = sorted(listed(), key=lambda j: j["url"])
    set_score(a["id"], 100)
    set_score(b["id"], 99)
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    top = page.locator(".job-title")
    expect(top).to_have_text("Junior Data Analyst")
    page.get_by_role("button", name="More details: Junior Data Analyst", exact=True).click()
    page.get_by_role("button", name="Paste description", exact=True).click()
    page.get_by_label("Job description", exact=True).fill("Fully remote role. " + "z" * 681)
    page.get_by_role("button", name="Save description", exact=True).click()
    expect(page.get_by_text("Description saved. This job has been re-scored.", exact=True)).to_be_visible()
    expect(top).to_have_text("Junior Data Analyst")
    conn = db.connect()
    try:
        assert db.get_job(conn, a["id"])["score"] < 99  # the feed order flipped, so the pin is what kept A on top
    finally:
        conn.close()

    page.get_by_role("button", name="Dismiss job: Junior Data Analyst at Gamma", exact=True).click()
    expect(top).to_have_text("Office Manager")


def test_swipe_keyboard(browser):
    j = seed_named(["Job %d Analyst" % i for i in range(5)])
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    top = page.locator(".job-title")
    expect(top).to_have_text(j[0]["title"])

    page.keyboard.press("ArrowRight")  # focus is on the body
    expect(page.get_by_text('Added "%s" to your Apply queue.' % j[0]["title"], exact=True)).to_be_visible()
    assert status_of(j[0]["id"]) == "queued"
    expect(top).to_have_text(j[1]["title"])

    page.get_by_label("Search jobs", exact=True).click()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert status_of(j[1]["id"]) == "new"
    expect(top).to_have_text(j[1]["title"])

    page.locator("h1").focus()
    for combo in ("Alt+ArrowLeft", "Shift+ArrowRight", "Control+ArrowRight"):
        page.keyboard.press(combo)
    page.wait_for_timeout(300)
    assert status_of(j[1]["id"]) == "new" and page.evaluate("location.pathname") == "/"

    page.keyboard.press("ArrowLeft")
    expect(page.get_by_text('Dismissed "%s".' % j[1]["title"], exact=True)).to_be_visible()
    assert status_of(j[1]["id"]) == "dismissed"
    expect(top).to_have_text(j[2]["title"])

    for _ in range(3):  # Playwright marks the 2nd and 3rd down as repeats
        page.keyboard.down("ArrowRight")
    page.keyboard.up("ArrowRight")
    expect(top).to_have_text(j[3]["title"])
    page.wait_for_timeout(300)
    assert status_of(j[2]["id"]) == "queued" and status_of(j[3]["id"]) == "new"

    expect(page.get_by_role("button", name=dismiss_name(j[3]), exact=True)).to_have_attribute("aria-keyshortcuts", "ArrowLeft")
    expect(page.get_by_role("button", name="Apply: %s at Acme" % j[3]["title"], exact=True)).to_have_attribute("aria-keyshortcuts", "ArrowRight")

    page.get_by_role("group", name="View", exact=True).get_by_role("button", name="List", exact=True).click()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert status_of(j[3]["id"]) == "new"


def test_swipe_focus_and_end_of_deck(browser):
    seed_settings({"career_fields": ["Analyst"]})
    j0, j1 = seed_named(["Alpha Analyst", "Beta Nurse"])
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    top = page.locator(".job-title")
    expect(top).to_have_text(j0["title"])
    assert page.evaluate("document.activeElement.tagName") == "BODY"
    group = page.get_by_role("group", name="View", exact=True)
    group.get_by_role("button", name="List", exact=True).click()
    swipe = group.get_by_role("button", name="Swipe", exact=True)
    swipe.click()
    expect(swipe).to_be_focused()
    expect(page.locator("article")).to_have_count(1)

    tab_to_label(page, dismiss_name(j0))
    page.keyboard.press("Enter")
    expect(page.locator("#more-%d" % j1["id"])).to_be_focused()

    tab_until(page, "document.activeElement.textContent === 'Undo'")
    page.keyboard.press("Enter")
    expect(top).to_have_text(j0["title"])
    expect(page.locator("#more-%d" % j0["id"])).to_be_focused()

    page.keyboard.press("ArrowRight")
    expect(page.locator("#more-%d" % j1["id"])).to_be_focused()
    assert status_of(j0["id"]) == "queued"

    page.keyboard.press("ArrowLeft")
    expect(page.get_by_role("heading", level=1)).to_be_focused()
    assert status_of(j1["id"]) == "dismissed"
    expect(page.get_by_text("No new jobs right now", exact=True)).to_be_visible()
    expect(page.locator("article")).to_have_count(0)

    page.get_by_role("button", name="Undo", exact=True).click()  # no wait: Undo inside the 200 ms hide window must cancel the hide
    expect(top).to_have_text(j1["title"])
    expect(page.locator("#more-%d" % j1["id"])).to_be_focused()
    expect(page.get_by_text("No new jobs right now", exact=True)).to_have_count(0)

    seed_jobs([{"url": "https://example.com/arrival", "source": "reed", "title": "Gamma Chef", "company": "Acme", "description": "x" * 600}])
    poll_now(page)
    expect(page.get_by_role("button", name="1 new job", exact=True)).to_be_visible()
    expect(top).to_have_text(j1["title"])


def test_swipe_failed_action(browser):
    j0, j1 = seed_named(["Alpha Analyst", "Beta Nurse"])
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    top = page.locator(".job-title")
    expect(top).to_have_text(j0["title"])

    change_status(j0["id"], "dismiss")  # the real API now answers 409 (D-07)
    page.get_by_role("button", name=dismiss_name(j0), exact=True).click()
    expect(card(page, j0["title"]).get_by_role("alert")).to_have_text("Cannot dismiss a job that is dismissed")
    expect(top).to_have_text(j0["title"])
    expect(page.locator("#more-%d" % j0["id"])).to_be_focused()
    expect(page.get_by_text('Dismissed "%s".' % j0["title"], exact=True)).to_have_count(0)


def drag(page, locator, dx, release=True):
    box = locator.bounding_box()
    x, y = box["x"] + 20, box["y"] + 20  # on the score: away from buttons, links and the textarea
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y, steps=6)
    if release:
        page.mouse.up()


def test_swipe_drag(browser):
    j0, j1, j2 = seed_named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    deck_card = page.locator(".deck-card")
    expect(page.locator(".job-title")).to_have_text(j0["title"])

    drag(page, deck_card, 20)  # under FLICK_MIN_PX, so velocity cannot flip it
    expect(deck_card).to_have_css("transform", "none")
    assert status_of(j0["id"]) == "new"
    expect(page.locator(".job-title")).to_have_text(j0["title"])

    drag(page, deck_card, 150, release=False)  # held: tilted, and the right stamp is fully shown
    expect(page.locator(".deck-stamp-yes")).to_have_css("opacity", "1")
    expect(page.locator(".deck-stamp-no")).to_have_css("opacity", "0")
    assert not re.match(r"^matrix\(1, 0, 0, 1, ", deck_card.evaluate("e => getComputedStyle(e).transform"))
    page.mouse.up()
    expect(page.get_by_text('Added "%s" to your Apply queue.' % j0["title"], exact=True)).to_be_visible()
    assert status_of(j0["id"]) == "queued"
    assert page.evaluate("location.pathname") == "/"
    expect(page.locator(".job-title")).to_have_text(j1["title"])

    drag(page, deck_card, -200)
    expect(page.get_by_text('Dismissed "%s".' % j1["title"], exact=True)).to_be_visible()
    assert status_of(j1["id"]) == "dismissed"
    expect(page.locator(".job-title")).to_have_text(j2["title"])

    page.get_by_role("button", name="Apply: %s at Acme" % j2["title"], exact=True).click()
    expect(page.get_by_text('Added "%s" to your Apply queue.' % j2["title"], exact=True)).to_be_visible()
    assert status_of(j2["id"]) == "queued"

    seed_jobs([{"url": "https://example.com/d0", "source": "reed", "title": "Delta Driver", "company": "Acme", "description": "x" * 600}])  # one more job for the 320px fly-off
    page = new_page(browser, 320, view="swipe")
    page.goto(BASE + "/")
    expect(page.locator(".job-title")).to_have_text("Delta Driver")
    drag(page, page.locator(".deck-card"), -200)
    no_hscroll(page)  # mid fly-off
    expect(page.get_by_text('Dismissed "Delta Driver".', exact=True)).to_be_visible()
    no_hscroll(page)


def center(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def test_swipe_drag_from_controls(browser):
    (j0,) = seed_named(["Alpha Analyst"])
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    deck_card = page.locator(".deck-card")
    more = page.locator("#more-%d" % j0["id"])  # its name flips to "Fewer details" once open
    link = page.get_by_role("link", name=re.compile(r"^Open listing"))
    popups = []
    page.context.on("page", lambda p: popups.append(p))

    for control in (more, link):
        x, y = center(control)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 20, y, steps=6)  # under FLICK_MIN_PX: the card springs back
        page.mouse.up()
        expect(deck_card).to_have_css("transform", "none")
    expect(more).to_have_attribute("aria-expanded", "false")  # the click after the drag did not toggle it
    page.wait_for_timeout(300)  # a new tab opens asynchronously: wait before counting none
    assert popups == [] and status_of(j0["id"]) == "new"

    more.click()  # a plain click still works
    expect(more).to_have_attribute("aria-expanded", "true")
    with page.context.expect_page():
        link.click()
    assert len(popups) == 1
    popups[0].close()

    more.focus()  # a keyboard click after a drag is not swallowed
    page.keyboard.press("Enter")
    expect(more).to_have_attribute("aria-expanded", "false")


def test_swipe_grab_during_flyoff(browser):
    j0, j1, j2 = seed_named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    page = new_page(browser, view="swipe")
    page.goto(BASE + "/")
    deck_card = page.locator(".deck-card")
    expect(page.locator(".job-title")).to_have_text(j0["title"])
    x, y = center(deck_card)

    page.keyboard.press("ArrowRight")  # then grab the card inside the 200 ms fly-off
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y, steps=3)
    page.mouse.up()
    expect(page.get_by_text('Added "%s" to your Apply queue.' % j0["title"], exact=True)).to_be_visible()
    assert status_of(j0["id"]) == "queued"
    expect(page.locator(".job-title")).to_have_text(j1["title"])

    # The Playwright race above may miss the window, so check the mechanism too: a flying card takes no pointer.
    flying = page.evaluate(
        """() => {
        const c = document.querySelector('.deck-card')
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
        return getComputedStyle(c).pointerEvents
    }"""
    )
    assert flying == "none"
    expect(page.locator(".job-title")).to_have_text(j2["title"])
    assert status_of(j1["id"]) == "queued"


def test_swipe_reduced_motion(browser):
    j0, j1, j2 = seed_named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    page = new_page(browser, view="swipe", reduced=True)
    page.goto(BASE + "/")
    deck_card = page.locator(".deck-card")
    expect(page.locator(".job-title")).to_have_text(j0["title"])
    translate_only = re.compile(r"^matrix\(1, 0, 0, 1, ")

    drag(page, deck_card, 30, release=False)  # under FLICK_MIN_PX: Playwright's instant moves would make 60px a flick
    expect(deck_card).to_have_css("transform", translate_only)
    page.mouse.up()
    expect(deck_card).to_have_css("transform", "none")
    assert status_of(j0["id"]) == "new"

    page.keyboard.press("ArrowRight")
    expect(page.get_by_text('Added "%s" to your Apply queue.' % j0["title"], exact=True)).to_be_visible()
    assert status_of(j0["id"]) == "queued"

    page.get_by_role("button", name=dismiss_name(j1), exact=True).click()
    expect(page.get_by_text('Dismissed "%s".' % j1["title"], exact=True)).to_be_visible()

    drag(page, deck_card, -200)
    expect(page.locator(".deck-card")).to_have_count(0)
    assert status_of(j2["id"]) == "dismissed"


def test_swipe_layout_320(browser):
    seed_jobs([{"url": "https://example.com/long", "source": "reed", "title": "A" * 120, "company": "B" * 80, "description": "x" * 600}])
    conn = db.connect()
    try:
        job_id = conn.execute("SELECT id FROM jobs").fetchone()[0]
        pros = ["P" * 200] + ["Pro %d" % i for i in range(1, 20)]
        cons = ["Con %d" % i for i in range(20)]
        with conn:
            conn.execute("UPDATE jobs SET pros = ?, cons = ? WHERE id = ?", (json.dumps(pros), json.dumps(cons), job_id))
    finally:
        conn.close()
    title, who = "A" * 120, "A" * 120 + " at " + "B" * 80
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme, view="swipe")
            page.goto(BASE + "/")
            expect(page.locator(".job-title")).to_have_text(title)
            no_hscroll(page)
            dismiss = page.get_by_role("button", name="Dismiss job: " + who, exact=True)
            buttons = [dismiss, page.get_by_role("button", name="Apply: " + who, exact=True)]
            for name in ("Swipe", "List"):
                buttons.append(page.get_by_role("group", name="View", exact=True).get_by_role("button", name=name, exact=True))
            for i, b in enumerate(buttons):
                b.scroll_into_view_if_needed()
                box = b.bounding_box()
                assert box["x"] >= 0 and box["x"] + box["width"] <= width, box
                if i < 2:
                    assert box["height"] >= 44, box
            page.get_by_role("button", name="More details: " + title, exact=True).click()
            expect(page.locator(".reasons-row > div:first-child li")).to_have_count(20)
            no_hscroll(page)
            dismiss.click()
            expect(page.get_by_role("button", name="Undo", exact=True)).to_be_visible()
            no_hscroll(page)
            change_status(job_id, "undo")


def test_new_jobs_pill(browser):
    seed_named(["Alpha Analyst", "Beta Nurse"])
    page = new_page(browser)
    page.goto(BASE + "/")
    expect(page.locator("article")).to_have_count(2)
    seed_jobs([{"url": "https://example.com/late", "source": "reed", "title": "Gamma Chef", "company": "Acme", "description": "x" * 600}])
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    one = page.get_by_role("button", name="1 new job", exact=True)
    expect(one).to_be_visible()
    expect(page).to_have_title("(1) Jobs \u00b7 Job Helper")
    expect(page.locator("article")).to_have_count(2)

    one.click()
    expect(page.locator("article")).to_have_count(3)
    expect(page).to_have_title("Jobs \u00b7 Job Helper")
    expect(pill(page)).to_have_count(0)
    expect(page.get_by_role("heading", level=1)).to_be_focused()

    change_status(listed()[0]["id"], "dismiss")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator("article")).to_have_count(2)


def test_toast_layout_320(browser):
    title = ("Analyst " * 13)[:100]
    (job,) = seed_named([title])
    assert len(title) == 100
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/")
            page.get_by_role("button", name=dismiss_name(job), exact=True).click()
            undo = page.get_by_role("button", name="Undo", exact=True)
            expect(undo).to_be_visible()
            box = undo.bounding_box()
            assert box["x"] + box["width"] <= width, box
            if width == 320:
                text = page.locator(".toast-text")
                clipped = text.evaluate("e => [getComputedStyle(e).textOverflow, e.scrollWidth > e.clientWidth]")
                assert clipped == ["ellipsis", True], clipped
            no_hscroll(page)
            change_status(job["id"], "undo")


INTRO = "Job Helper opens each application and fills in what it can. You check it and click Submit yourself."


def named(titles):
    by_title = {j["title"]: j for j in seed_named(titles)}
    return [by_title[t] for t in titles]


def queue_jobs(*jobs):
    for j in jobs:
        change_status(j["id"], "queue")


def set_fill(job_id, status, reason=""):  # what the autofill worker would have written
    conn = db.connect()
    try:
        with conn:
            conn.execute("UPDATE jobs SET status = ?, fill_reason = ? WHERE id = ?", (status, reason, job_id))
    finally:
        conn.close()


def qrow(page, title):
    return page.locator("article.queue-row").filter(has=page.get_by_role("heading", name=title, exact=True))


def cont(page, job):
    return page.locator("#continue-%d" % job["id"])


def poll_queue(page):
    with page.expect_response(lambda r: "/api/queue" in r.url):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(150)  # let React render the poll


def test_queue_page(browser):
    alpha, beta, gamma, delta = named(["Alpha Analyst", "Beta Nurse", "Gamma Chef", "Delta Driver"])
    queue_jobs(alpha, beta, gamma)
    set_fill(beta["id"], "ready")
    set_fill(gamma["id"], "needs_input", "Do you require visa sponsorship?")
    page = new_page(browser)
    page.goto(BASE + "/queue")
    expect(page.get_by_role("heading", level=1)).to_have_text("Apply queue")
    expect(page.get_by_text(INTRO, exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Open now (2)", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Waiting (1)", exact=True)).to_be_visible()
    expect(qrow(page, beta["title"]).get_by_text("Ready to submit")).to_be_visible()
    expect(qrow(page, beta["title"]).get_by_text("Check it in the tab, then click Submit there.", exact=True)).to_be_visible()
    expect(qrow(page, gamma["title"]).get_by_text("Needs your input")).to_be_visible()
    expect(qrow(page, gamma["title"]).get_by_text("Do you require visa sponsorship?", exact=True)).to_be_visible()
    expect(qrow(page, alpha["title"]).locator(".queue-status")).to_have_text("")  # a waiting row says nothing: the Waiting heading does
    expect(qrow(page, alpha["title"]).locator(".job-meta")).to_have_text("Acme")
    for name in ("Continue applying", "Skip job", "Mark as applied"):
        expect(page.get_by_role("button", name=re.compile("^%s: " % name))).to_have_count(3)
    expect(page.get_by_role("button", name=re.compile("^Submit"))).to_have_count(0)  # the page never submits

    FAULTS["open_delay"] = 1
    page.get_by_role("button", name="Continue applying: Alpha Analyst at Acme", exact=True).click()
    expect(cont(page, alpha)).to_have_text("Opening…")
    expect(cont(page, alpha)).to_be_disabled()
    expect(page.get_by_role("heading", name="Open now (3)", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name=re.compile(r"^Waiting"))).to_have_count(0)
    expect(qrow(page, alpha["title"]).get_by_text("Filling in the form…", exact=True)).to_be_visible()
    expect(cont(page, alpha)).to_be_focused()
    assert status_of(alpha["id"]) == "filling"

    FAULTS["open_delay"] = 0
    queue_jobs(delta)
    page.reload()
    FAULTS["open"] = "Edge or Chrome is not installed"
    page.get_by_role("button", name="Continue applying: Delta Driver at Acme", exact=True).click()
    expect(qrow(page, delta["title"]).get_by_role("alert")).to_have_text("Edge or Chrome is not installed")
    assert status_of(delta["id"]) == "queued"


def test_queue_skip_undo(browser):
    alpha, beta, gamma = named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    queue_jobs(alpha, beta, gamma)
    page = new_page(browser)
    page.goto(BASE + "/queue")
    expect(page.locator("article.queue-row")).to_have_count(3)

    page.get_by_role("button", name="Skip job: Alpha Analyst at Acme", exact=True).click()
    expect(qrow(page, alpha["title"])).to_have_count(0)
    expect(page.get_by_text('Skipped "Alpha Analyst".', exact=True)).to_be_visible()
    assert status_of(alpha["id"]) == "skipped"
    expect(cont(page, beta)).to_be_focused()

    page.get_by_role("button", name="Skip job: Beta Nurse at Acme", exact=True).click()  # a second skip replaces the toast
    expect(page.get_by_text('Skipped "Beta Nurse".', exact=True)).to_be_visible()
    expect(page.get_by_text('Skipped "Alpha Analyst".', exact=True)).to_have_count(0)
    assert status_of(alpha["id"]) == "skipped" and status_of(beta["id"]) == "skipped"

    FAULTS["undo_delay"] = 1
    page.get_by_role("button", name="Undo", exact=True).click()
    expect(page.get_by_role("button", name="Undoing…", exact=True)).to_be_disabled()
    expect(qrow(page, beta["title"])).to_have_count(1)
    expect(page.get_by_role("heading", name="Waiting (2)", exact=True)).to_be_visible()
    expect(cont(page, beta)).to_be_focused()
    expect(page.locator(".toast")).to_have_count(0)
    assert status_of(beta["id"]) == "queued"

    FAULTS["undo_delay"] = 0
    change_status(gamma["id"], "skip")  # behind the page's back: the real API answers 409
    page.get_by_role("button", name="Skip job: Gamma Chef at Acme", exact=True).click()
    expect(qrow(page, gamma["title"]).get_by_role("alert")).to_have_text("Cannot skip a job that is skipped")
    expect(page.locator(".toast")).to_have_count(0)


def test_queue_skip_open_tab_asks(browser):
    alpha, beta = named(["Alpha Analyst", "Beta Nurse"])
    queue_jobs(alpha, beta)
    set_fill(alpha["id"], "ready")
    page = new_page(browser)
    page.goto(BASE + "/queue")
    skip = page.get_by_role("button", name="Skip job: Alpha Analyst at Acme", exact=True)
    confirm = page.get_by_text('Skip "Alpha Analyst"? Its tab will close, and anything you typed there will be lost.', exact=True)
    skip.click()
    expect(confirm).to_be_visible()
    expect(page.get_by_role("button", name="Not yet", exact=True)).to_be_focused()
    page.keyboard.press("Escape")
    expect(confirm).to_have_count(0)
    expect(skip).to_be_focused()
    assert status_of(alpha["id"]) == "ready"
    skip.click()
    page.get_by_role("button", name="Yes, skip it", exact=True).click()
    expect(page.get_by_text('Skipped "Alpha Analyst".', exact=True)).to_be_visible()
    assert status_of(alpha["id"]) == "skipped"
    page.get_by_role("button", name="Skip job: Beta Nurse at Acme", exact=True).click()  # no tab, nothing to lose: one click
    expect(page.get_by_text('Skipped "Beta Nurse".', exact=True)).to_be_visible()


def test_queue_order_sites_apply_now(browser):
    seed_jobs([{"url": "https://example.com/q%d" % i, "source": s, "title": t, "company": "Acme", "description": "x" * 600}
               for i, (t, s) in enumerate([("Alpha Analyst", "reed"), ("Beta Nurse", "linkedin"), ("Gamma Chef", "reed")])])
    by_title = {j["title"]: j for j in listed()}
    a, b, g = (by_title[t] for t in ("Alpha Analyst", "Beta Nurse", "Gamma Chef"))
    queue_jobs(a, b, g)
    conn = db.connect()
    try:
        with conn:  # queued in title order, whatever their ids
            for n, j in enumerate((a, b, g)):
                conn.execute("UPDATE jobs SET status_changed_at = ? WHERE id = ?", ("2026-01-0%d 00:00:00" % (n + 1), j["id"]))
    finally:
        conn.close()
    page = new_page(browser)
    page.goto(BASE + "/queue")
    titles = page.locator("article.queue-row h3")
    expect(titles).to_have_text(["Gamma Chef", "Beta Nurse", "Alpha Analyst"])  # newest first by default
    page.get_by_label("Sort by").select_option(label="Oldest first")
    expect(titles).to_have_text(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])

    sites = page.get_by_role("group", name="Job sites")
    expect(sites.get_by_role("button")).to_have_count(3)
    sites.get_by_role("button", name="LinkedIn").click()
    expect(titles).to_have_text(["Beta Nurse"])
    page.get_by_role("button", name="Skip job: Beta Nurse at Acme", exact=True).click()
    expect(titles).to_have_text(["Alpha Analyst", "Gamma Chef"])  # the chosen site has no jobs left: everything shows again

    link = page.get_by_role("link", name="Open listing myself: Alpha Analyst at Acme (opens in a new tab)", exact=True)
    assert [link.get_attribute(k) for k in ("href", "target", "rel")] == ["https://example.com/q0", "_blank", "noopener noreferrer"]
    assert status_of(a["id"]) == "queued"


def test_queue_names_expired(browser):
    alpha, beta = named(["Alpha Analyst", "Beta Nurse"])
    queue_jobs(alpha, beta)
    set_fill(alpha["id"], "expired")
    page = new_page(browser, width=320)
    page.goto(BASE + "/queue")
    expect(page.get_by_text("Removed this week because the job has closed: Alpha Analyst at Acme.", exact=True)).to_be_visible()
    expect(page.locator("article.queue-row")).to_have_count(1)
    no_hscroll(page)


def test_queue_browser_problem(browser):
    alpha, = named(["Alpha Analyst"])
    queue_jobs(alpha)
    page = new_page(browser)
    page.goto(BASE + "/queue")
    heading = page.get_by_role("heading", name="Job Helper cannot open its browser", exact=True)
    expect(page.locator("article.queue-row")).to_have_count(1)
    expect(heading).to_have_count(0)
    autofill.problem = "Edge or Chrome is not installed"
    try:
        poll_queue(page)
        expect(heading).to_be_visible()
        expect(page.get_by_text("The problem: Edge or Chrome is not installed.")).to_be_visible()
        no_hscroll(page)
        autofill.problem = ""
        poll_queue(page)
        expect(heading).to_have_count(0)
    finally:
        autofill.problem = ""


def test_queue_monitoring_switch(browser):
    proc, job_browser = FakeSignin(), app.browser  # the module: `browser` here is the Playwright one
    old = (job_browser._signin, job_browser._plain, autofill.monitoring_off, job_browser.close_signin)

    def off(pw):
        job_browser._signin, job_browser._plain = proc, True
        return True

    autofill.monitoring_off, job_browser.close_signin = off, lambda: setattr(proc, "code", 0)
    try:
        page = new_page(browser, width=320)
        page.goto(BASE + "/queue")
        expect(page.get_by_role("heading", name="Page monitoring: on", exact=True)).to_be_visible()
        page.get_by_role("button", name="Turn off page monitoring", exact=True).click()
        expect(page.get_by_role("heading", name="Page monitoring: off", exact=True)).to_be_visible()
        back = page.get_by_role("button", name="Turn monitoring back on", exact=True)
        no_hscroll(page)
        assert back.bounding_box()["height"] >= 44
        back.click()
        expect(page.get_by_role("heading", name="Page monitoring: on", exact=True)).to_be_visible()
        assert proc.code == 0
    finally:
        job_browser._signin, job_browser._plain, autofill.monitoring_off, job_browser.close_signin = old


def test_queue_mark_applied(browser):
    alpha, beta = named(["Alpha Analyst", "Beta Nurse"])
    queue_jobs(alpha, beta)
    page = new_page(browser)
    page.goto(BASE + "/queue")
    mark = page.get_by_role("button", name="Mark as applied: Alpha Analyst at Acme", exact=True)
    confirm = 'Mark "Alpha Analyst" as applied? It will leave this page. Its tab stays open.'
    yes = page.get_by_role("button", name="Yes, mark as applied", exact=True)
    not_yet = page.get_by_role("button", name="Not yet", exact=True)

    mark.click()
    expect(page.get_by_text(confirm, exact=True)).to_be_visible()
    expect(not_yet).to_be_focused()
    expect(cont(page, alpha)).to_have_count(0)  # the action row is replaced
    not_yet.click()
    expect(mark).to_be_focused()
    assert status_of(alpha["id"]) == "queued"
    mark.click()
    expect(not_yet).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.get_by_text(confirm, exact=True)).to_have_count(0)
    expect(mark).to_be_focused()

    mark.click()
    yes.click()
    expect(qrow(page, alpha["title"])).to_have_count(0)
    assert status_of(alpha["id"]) == "applied"
    expect(page.locator(".toast")).to_have_count(0)
    expect(page.get_by_role("button", name="Undo", exact=True)).to_have_count(0)

    change_status(beta["id"], "applied")  # behind the page's back
    page.get_by_role("button", name="Mark as applied: Beta Nurse at Acme", exact=True).click()
    yes.click()
    expect(qrow(page, beta["title"]).get_by_role("alert")).to_have_text("Cannot mark as applied a job that is applied")
    expect(page.locator(".toast")).to_have_count(0)


def test_queue_states(browser):
    alpha, beta = named(["Alpha Analyst", "Beta Nurse"])
    queue_jobs(alpha, beta)
    page = new_page(browser)
    FAULTS["queue"] = 1.0
    page.goto(BASE + "/queue")
    expect(page.get_by_text("Loading your queue…", exact=True)).to_be_visible()
    expect(page.locator("[aria-busy='true']")).to_have_count(1)
    expect(page.get_by_role("heading", name="Waiting (2)", exact=True)).to_be_visible()  # only waiting jobs
    expect(page.locator("[aria-busy='true']")).to_have_count(0)
    expect(page.get_by_role("heading", name="Open now (0)", exact=True)).to_be_visible()
    expect(page.get_by_text("Nothing is open right now. Click Continue applying on a job below to open it.", exact=True)).to_be_visible()

    FAULTS["queue"] = True
    poll_queue(page)
    stale = "Could not refresh. Showing the last list. Trying again soon."
    expect(page.get_by_text(stale, exact=True)).to_be_visible()
    expect(page.locator("article.queue-row")).to_have_count(2)
    FAULTS["queue"] = False
    poll_queue(page)
    expect(page.get_by_text(stale, exact=True)).to_have_count(0)

    change_status(beta["id"], "skip")  # gone behind the page's back
    poll_queue(page)
    expect(qrow(page, beta["title"])).to_have_count(0)
    expect(page.get_by_role("heading", name="Waiting (1)", exact=True)).to_be_visible()

    FAULTS["queue"] = True
    page.reload()
    failed = page.get_by_role("alert").filter(has_text="Could not load your queue. Is the app still running?")
    expect(failed).to_be_visible()
    FAULTS["queue"] = False
    failed.get_by_role("button", name="Try again", exact=True).click()
    expect(qrow(page, alpha["title"])).to_be_visible()

    change_status(alpha["id"], "skip")
    poll_queue(page)
    expect(page.get_by_role("heading", name="Your Apply queue is empty", exact=True)).to_be_visible()
    expect(page.get_by_text("Add jobs from the Jobs page. Job Helper opens the application and fills in what it can, then you check it and click Submit.", exact=True)).to_be_visible()
    page.get_by_role("link", name="Go to Jobs", exact=True).click()
    assert page.evaluate("location.pathname") == "/"


def test_queue_layout_320(browser):
    title = ("Senior Data Analyst " * 7)[:120]
    reason = ("Please answer this question before the form can go on. " * 4)[:200]
    long_job, other = named([title, "Beta Nurse"])
    queue_jobs(long_job, other)
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            set_fill(long_job["id"], "needs_input", reason)
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/queue")
            expect(page.get_by_role("heading", name="Open now (1)", exact=True)).to_be_visible()
            expect(page.get_by_text(reason, exact=True)).to_be_visible()
            no_hscroll(page)
            for row in page.locator("article.queue-row").all():
                inner = row.evaluate("e => { const c = getComputedStyle(e); return e.getBoundingClientRect().width - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) - 2 * parseFloat(c.borderLeftWidth) }")
                boxes = [b.bounding_box() for b in row.locator(".queue-actions .btn").all()]
                assert len(boxes) == 4, boxes  # Continue applying, Open listing myself, Skip job, Mark as applied
                assert all(b["height"] >= 44 for b in boxes), boxes
                if width == 320:
                    assert all(abs(b["width"] - inner) <= 1 for b in boxes), (boxes, inner)
                else:
                    assert len({round(b["y"]) for b in boxes}) == 1, boxes

            if width == 320:
                qrow(page, title).get_by_role("button", name=re.compile("^Mark as applied: ")).click()
                boxes = [b.bounding_box() for b in qrow(page, title).get_by_role("button").all()]
                assert len(boxes) == 2 and all(b["height"] >= 44 for b in boxes), boxes
                no_hscroll(page)
                page.get_by_role("button", name="Not yet", exact=True).click()
            qrow(page, title).get_by_role("button", name=re.compile("^Skip job: ")).click()
            no_hscroll(page)
            page.get_by_role("button", name="Yes, skip it", exact=True).click()
            undo = page.get_by_role("button", name="Undo", exact=True)
            expect(undo).to_be_visible()
            box = undo.bounding_box()
            assert box["height"] >= 44 and box["x"] >= 0 and box["x"] + box["width"] <= width, box
            no_hscroll(page)
            change_status(long_job["id"], "undo")


def ask(question, job, options=None):  # what the autofill worker records when a form asks something it cannot answer
    conn = db.connect()
    try:
        db.record_unanswered(conn, question, options, job["id"])
    finally:
        conn.close()


def saved_answers():  # what the person saved: the starter rows are blank or "Prefer not to say"
    conn = db.connect()
    try:
        return {a["question"]: a["answer"] for a in db.list_answers(conn) if a["answer"] not in ("", "Prefer not to say")}
    finally:
        conn.close()


def qbox(page, text):
    return page.locator("li.question").filter(has_text=text)


def save_btn(block):
    return block.locator("button[type=submit]")


def poll_questions(page):
    with page.expect_response(lambda r: r.url.endswith("/api/questions") and r.request.method == "GET"):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(150)


def test_queue_answer(browser):
    alpha, beta, gamma = named(["Alpha Analyst", "Beta Nurse", "Gamma Chef"])
    queue_jobs(alpha, beta, gamma)
    ask("Do you require visa sponsorship?", alpha, ["Yes", "No"])
    ask("Do you require visa sponsorship?", beta, ["Yes", "No"])
    ask("What is your notice period?", alpha)
    page = new_page(browser)
    page.goto(BASE + "/queue")
    heading = page.get_by_role("heading", name="Questions to answer (2)", exact=True)
    expect(heading).to_be_visible()
    assert heading.bounding_box()["y"] < page.get_by_role("heading", name=re.compile("^Open now")).bounding_box()["y"]
    expect(page.locator("li.question").first).to_contain_text("Do you require visa sponsorship")  # most asked first
    visa, notice = qbox(page, "Do you require visa sponsorship"), qbox(page, "What is your notice period")
    expect(visa.get_by_text("Asked in 2 applications", exact=True)).to_be_visible()
    expect(visa.get_by_role("radio")).to_have_count(2)
    expect(visa.get_by_role("radio", name="Yes", exact=True)).not_to_be_checked()
    expect(visa.get_by_role("radio", name="No", exact=True)).not_to_be_checked()
    expect(notice.get_by_text("Asked in 1 application", exact=True)).to_be_visible()
    expect(notice.get_by_role("textbox")).to_be_visible()

    visa.get_by_role("radio", name="No", exact=True).check()
    page.get_by_role("button", name=re.compile("^Save answer: Do you require visa sponsorship")).click()
    saved = "Saved your answer. Open forms that ask it are being filled in."
    expect(page.get_by_text(saved, exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Questions to answer (1)", exact=True)).to_be_visible()
    assert saved_answers() == {"do you require visa sponsorship": "No"}, saved_answers()  # the key is the API's, not the capitalised display text

    notice.get_by_role("textbox").fill("One month")
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name=re.compile("^Questions to answer"))).to_have_count(0)
    assert saved_answers()["what is your notice period"] == "One month"

    page.get_by_role("button", name="Skip job: Alpha Analyst at Acme", exact=True).click()  # one toast slot
    expect(page.get_by_text('Skipped "Alpha Analyst".', exact=True)).to_be_visible()
    expect(page.get_by_text(saved, exact=True)).to_have_count(0)


def test_queue_questions_rules(browser):
    alpha, beta = named(["Alpha Analyst", "Beta Nurse"])
    queue_jobs(alpha, beta)
    ask("What is your notice period", alpha)
    ask("Do you have the right to work here", alpha, ["Yes", "No"])
    ask("Which office do you prefer", alpha, ["Leeds", "Bath", "York", "Hull", "Ely", "Wells"])
    ask("Do you accept the terms", alpha, ["I agree"])
    page = new_page(browser)
    page.goto(BASE + "/queue")
    notice, right, office, terms = (qbox(page, t) for t in ("What is your notice period", "right to work", "Which office", "accept the terms"))
    box = notice.get_by_role("textbox")
    expect(page.locator("li.question")).to_have_count(4)

    # one failing poll never blanks the other; the stale banner covers either
    stale = "Could not refresh. Showing the last list. Trying again soon."
    FAULTS["questions"] = True
    change_status(beta["id"], "skip")
    poll_queue(page)
    expect(page.get_by_text(stale, exact=True)).to_be_visible()
    expect(qrow(page, beta["title"])).to_have_count(0)
    expect(page.locator("li.question")).to_have_count(4)
    FAULTS["questions"] = False
    poll_questions(page)
    expect(page.get_by_text(stale, exact=True)).to_have_count(0)

    # drafts survive a poll
    right.get_by_role("radio", name="Yes", exact=True).check()
    box.fill("Two weeks")
    poll_questions(page)
    expect(box).to_have_value("Two weeks")
    expect(box).to_be_focused()
    expect(right.get_by_role("radio", name="Yes", exact=True)).to_be_checked()

    # nothing chosen or only whitespace: Save answer stays disabled
    box.fill("   ")
    expect(save_btn(notice)).to_be_disabled()
    expect(save_btn(office)).to_be_disabled()
    expect(save_btn(terms)).to_be_disabled()
    expect(terms.get_by_role("radio")).to_have_count(1)
    expect(office.locator("option")).to_have_count(7)
    assert office.locator("option").first.text_content() == "Choose an answer"
    assert office.locator("option").first.get_attribute("disabled") is not None
    office.get_by_role("combobox").select_option("York")
    expect(save_btn(office)).to_be_enabled()
    expect(office.get_by_role("combobox")).to_have_value("York")

    # a refused answer keeps the question and the typed text
    box.fill("a" * 301)
    save_btn(notice).click()
    expect(notice.get_by_role("alert")).to_have_text("Not saved: longer than 300 characters")
    expect(box).to_have_value("a" * 301)
    expect(save_btn(notice)).to_be_enabled()

    # saving: the button shows it and a second click sends nothing
    box.fill("Two weeks")
    FAULTS["save_delay"] = 1
    save_btn(notice).click()
    expect(save_btn(notice)).to_have_text("Saving…")
    expect(save_btn(notice)).to_be_disabled()
    save_btn(notice).click(force=True)
    expect(notice).to_have_count(0)
    FAULTS["save_delay"] = 0
    assert saved_answers() == {"what is your notice period": "Two weeks"}
    assert re.match(r"qa-\d+$", page.evaluate("document.activeElement.id")), page.evaluate("document.activeElement.outerHTML")  # focus moved on to another question

    for block in (right, office, terms):
        if block is terms:
            block.get_by_role("radio", name="I agree", exact=True).check()
        save_btn(block).click()
        expect(block).to_have_count(0)
    expect(page.locator("main h1")).to_be_focused()  # the last question went: focus falls back to the page heading
    expect(page.get_by_role("heading", name=re.compile("^Questions to answer"))).to_have_count(0)

    # more than 5: the first 5 and a button; the heading keeps the true total
    texts = ["What is your favourite colour", "Which languages do you speak", "Are you willing to relocate", "Have you worked here before",
             "How many years of Python do you have", "Do you hold a driving licence", "What salary are you looking for"]
    for t in texts:
        ask(t, alpha)
    poll_questions(page)
    total = page.get_by_role("heading", name="Questions to answer (7)", exact=True)
    expect(total).to_be_visible()
    expect(page.locator("li.question")).to_have_count(5)
    more = page.get_by_role("button", name="Show 5 more questions", exact=True)
    more.click()
    expect(page.locator("li.question")).to_have_count(7)
    expect(more).to_have_count(0)
    expect(total).to_be_visible()
    for left in range(6, -1, -1):
        page.locator("li.question input[type=text]").first.fill("Two weeks")
        page.keyboard.press("Enter")
        expect(page.locator("li.question")).to_have_count(left)
    expect(page.locator("main h1")).to_be_focused()


def test_queue_questions_layout_320(browser):
    alpha = named(["Alpha Analyst"])[0]
    queue_jobs(alpha)
    long_q = ("Please describe in as much detail as you can your experience of working with long running questions " * 4)[:300]
    long_opt = ("Yes I can start straight away " * 6)[:150]
    ask(long_q, alpha)
    ask("Which city would you prefer", alpha, ["City %d" % i for i in range(40)])
    ask("Can you start soon", alpha, [long_opt, "No"])
    for width in (320, 1280):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/queue")
            expect(page.locator("li.question")).to_have_count(3)
            no_hscroll(page)
            for block in page.locator("li.question").all():
                inner = block.evaluate("e => { const c = getComputedStyle(e); return e.getBoundingClientRect().width - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) - 2 * parseFloat(c.borderLeftWidth) }")
                for control in block.locator("input[type=text], select").all():
                    assert abs(control.bounding_box()["width"] - inner) <= 1, (control.bounding_box(), inner)
                if width == 320:
                    assert abs(save_btn(block).bounding_box()["width"] - inner) <= 1, (save_btn(block).bounding_box(), inner)
                assert save_btn(block).bounding_box()["height"] >= 44
            for row in qbox(page, "Can you start soon").locator(".choice").all():
                box = row.bounding_box()
                assert box["height"] >= 44 and box["x"] + box["width"] <= width, box
            first = qbox(page, "Can you start soon").locator(".choice").first
            first.click(position={"x": first.bounding_box()["width"] - 4, "y": 6})  # the end of a long label still checks it
            expect(qbox(page, "Can you start soon").get_by_role("radio").first).to_be_checked()
            city = qbox(page, "Which city").get_by_role("combobox")
            city.focus()
            page.keyboard.type("City 3")  # type-ahead picks an option with the keyboard alone
            expect(city).to_have_value("City 3")
            expect(save_btn(qbox(page, "Which city"))).to_be_enabled()
            no_hscroll(page)


def backdate(job_id, days):  # moves the job and its status events into an earlier window
    conn = db.connect()
    try:
        with conn:
            conn.execute("UPDATE status_events SET at = datetime('now', ?) WHERE job_id = ?", ("-%d days" % days, job_id))
            conn.execute("UPDATE jobs SET created_at = datetime('now', ?) WHERE id = ?", ("-%d days" % days, job_id))
    finally:
        conn.close()


def poll_stats(page):
    with page.expect_response(lambda r: r.url.endswith("/api/stats")):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(150)  # let React render the poll


def tile(page, label):
    return page.locator("li.tile").filter(has=page.get_by_text(label, exact=True))


def seed_dashboard():
    # this week: found 6, queued 3, applied 2 (average 72.5), dismissed 1; last week: found 3, queued 1, applied 1 (average 50), dismissed 2
    names = [("Reed Analyst %d" % i, "reed") for i in range(3)] + [("LinkedIn Nurse %d" % i, "linkedin") for i in range(2)]
    names += [("Acme Chef", "acme-careers")] + [("Indeed Driver %d" % i, "indeed") for i in range(3)] + [("Old Remote Job", "remotive")]
    seed_jobs([{"url": "https://example.com/d%d" % i, "source": src, "title": t, "company": "Acme", "description": "x" * 600} for i, (t, src) in enumerate(names)])
    ids = {j["title"]: j["id"] for j in listed()}
    for t in ("Reed Analyst 0", "Reed Analyst 1", "LinkedIn Nurse 0"):
        change_status(ids[t], "queue")
    for t, score in (("Reed Analyst 0", 80), ("LinkedIn Nurse 0", 65)):
        change_status(ids[t], "applied")
        set_score(ids[t], score)
    change_status(ids["Reed Analyst 2"], "dismiss")
    change_status(ids["Indeed Driver 0"], "queue")
    change_status(ids["Indeed Driver 0"], "applied")
    set_score(ids["Indeed Driver 0"], 50)
    for t in ("Indeed Driver 1", "Indeed Driver 2", "Old Remote Job"):
        change_status(ids[t], "dismiss")
    for t in ("Indeed Driver 0", "Indeed Driver 1", "Indeed Driver 2"):
        backdate(ids[t], 8)
    backdate(ids["Old Remote Job"], 20)
    return ids


WEEK_TILES = "section[aria-labelledby='this-week'] li.tile"


def test_dashboard_page(browser):
    ids = seed_dashboard()
    set_score(ids["LinkedIn Nurse 1"], 95)
    set_score(ids["Acme Chef"], 40)
    set_score(ids["Reed Analyst 1"], 91)
    set_score(ids["Reed Analyst 2"], 60)
    page = new_page(browser)
    page.goto(BASE + "/dashboard")
    expect(page.get_by_role("heading", level=1)).to_have_text("Dashboard")
    expect(page.get_by_role("heading", name="This week", exact=True)).to_be_visible()
    expect(page.get_by_text("The last 7 days, compared with the 7 days before.", exact=True)).to_be_visible()
    expect(page.locator(WEEK_TILES)).to_have_count(5)
    assert page.locator(WEEK_TILES + " .tile-label").all_text_contents() == ["Jobs found", "Added to queue", "Applied", "Dismissed", "Average match score"]
    assert page.locator(WEEK_TILES + " .tile-num").all_text_contents() == ["6", "3", "2", "1", "73"]
    assert page.locator(WEEK_TILES + " .hint").all_text_contents() == [
        "↑ Up 3 from 3 last week", "↑ Up 2 from 1 last week", "↑ Up 1 from 1 last week", "↓ Down 1 from 2 last week", "↑ Up 23 from 50 last week"]
    expect(page.locator(WEEK_TILES + " .hint span[aria-hidden='true']").first).to_have_text("↑")
    ys = {round(b["y"]) for b in (page.locator(WEEK_TILES).nth(i).bounding_box() for i in range(5))}
    assert len(ys) == 1, ys  # one row at 1280
    colour = "el => getComputedStyle(el).color"
    section_hint = page.locator("section").filter(has=page.get_by_role("heading", name="This week", exact=True)).locator("> p.hint").evaluate(colour)
    for i in range(5):
        assert page.locator(WEEK_TILES + " .hint").nth(i).evaluate(colour) == section_hint  # neutral: direction is never a colour (D-10)
    no_hscroll(page)

    heading = page.get_by_role("heading", name="By job website", exact=True)
    expect(heading).to_be_visible()
    expect(page.get_by_text("Jobs found this week, their average match score, and applications made.", exact=True)).to_be_visible()
    assert page.locator("table.source-table thead th").all_text_contents() == ["Job website", "Found", "Score", "Applied"]
    rows = page.locator("table.source-table tbody tr")
    assert rows.locator("th").all_text_contents() == ["Reed", "LinkedIn", "Acme-careers", "Indeed"]
    assert [rows.nth(i).locator("td").nth(0).text_content() for i in range(4)] == ["3", "2", "1", "0"]
    assert [rows.nth(i).locator("td").nth(1).text_content() for i in range(4)] == ["77", "80", "40", "—No jobs found"]
    assert [rows.nth(i).locator("td").nth(2).text_content() for i in range(4)] == ["1", "1", "0", "0"]
    expect(page.locator("table.source-table").get_by_text("Remotive")).to_have_count(0)
    reed_bar, indeed_bar = rows.nth(0).locator("progress"), rows.nth(3).locator("progress")
    expect(reed_bar).to_have_attribute("max", "3")
    expect(reed_bar).to_have_attribute("value", "3")
    expect(indeed_bar).to_have_attribute("value", "0")
    expect(page.locator("table.source-table progress[aria-hidden='true']")).to_have_count(4)
    assert page.get_by_role("heading", name="This week", exact=True).bounding_box()["y"] < heading.bounding_box()["y"]


def test_dashboard_waiting(browser):
    ids = seed_dashboard()  # Reed Analyst 1 stays in the queue
    set_score(ids["LinkedIn Nurse 1"], 95)
    set_score(ids["Acme Chef"], 89)
    backdate(ids["Reed Analyst 1"], 3)
    conn = db.connect()
    try:
        with conn:
            conn.execute("UPDATE jobs SET status_changed_at = datetime('now', '-3 days') WHERE id = ?", (ids["Reed Analyst 1"],))
    finally:
        conn.close()
    page = new_page(browser)
    page.goto(BASE + "/dashboard")
    waiting = page.locator("section[aria-labelledby='waiting']")
    expect(waiting.get_by_role("heading", name="Waiting for you", exact=True)).to_be_visible()
    assert waiting.locator(".tile-label").all_text_contents() == ["Strong matches", "In your Apply queue"]
    assert waiting.locator(".tile-num").all_text_contents() == ["1", "1"]
    assert waiting.locator(".hint").all_text_contents() == ["New jobs scoring 90 or more", "Oldest added 3 days ago"]
    waiting.get_by_role("link", name="Go to Apply queue", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Apply queue")
    page.goto(BASE + "/dashboard")
    waiting.get_by_role("link", name="Look at jobs", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Jobs")

    change_status(ids["LinkedIn Nurse 1"], "dismiss")
    page.goto(BASE + "/dashboard")
    expect(waiting.locator(".tile-num").first).to_have_text("0")
    expect(waiting.get_by_role("link", name="Look at jobs", exact=True)).to_have_count(0)  # nothing to look at, no link
    change_status(ids["Reed Analyst 1"], "skip")
    poll_stats(page)
    expect(waiting).to_have_count(0)


def test_dashboard_errors(browser):
    seed_dashboard()
    page = new_page(browser)
    FAULTS["stats"] = 1.0
    page.goto(BASE + "/dashboard")
    expect(page.get_by_text("Loading your dashboard…", exact=True)).to_be_visible()
    expect(page.locator("[aria-busy='true']")).to_have_count(1)
    expect(page.get_by_role("heading", level=1)).to_have_text("Dashboard")
    expect(page.locator(WEEK_TILES)).to_have_count(5)
    expect(page.locator("[aria-busy='true']")).to_have_count(0)

    FAULTS["stats"] = True
    poll_stats(page)
    stale = "Could not refresh. Showing the last numbers. Trying again soon."
    expect(page.get_by_text(stale, exact=True)).to_be_visible()
    expect(page.locator(WEEK_TILES)).to_have_count(5)
    FAULTS["stats"] = False
    poll_stats(page)
    expect(page.get_by_text(stale, exact=True)).to_have_count(0)

    FAULTS["stats"] = True
    page.reload()
    failed = page.get_by_role("alert").filter(has_text="Could not load your dashboard. Is the app still running?")
    expect(failed).to_be_visible()
    expect(page.get_by_role("heading", level=1)).to_have_text("Dashboard")
    FAULTS["stats"] = False
    failed.get_by_role("button", name="Try loading again", exact=True).click()
    expect(page.locator(WEEK_TILES)).to_have_count(5)


def test_dashboard_empty(browser):
    page = new_page(browser)
    page.goto(BASE + "/dashboard")
    expect(page.locator(WEEK_TILES)).to_have_count(5)
    assert page.locator(WEEK_TILES + " .tile-num").all_text_contents() == ["0", "0", "0", "0", "—No applied jobs"]
    assert page.locator(WEEK_TILES + " .hint").all_text_contents() == ["Same as last week"] * 4 + ["No applications yet"]
    expect(page.get_by_text("No jobs found in the last 2 weeks.", exact=True)).to_be_visible()
    expect(page.get_by_text("If you are new here, finish Setup so Job Helper can start looking. Otherwise check What to look for in Settings.", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Go to Setup", exact=True)).to_have_attribute("href", "/setup")
    expect(page.get_by_role("link", name="Go to Settings", exact=True)).to_have_attribute("href", "/settings")
    expect(page.get_by_role("heading", name="By job website", exact=True)).to_have_count(0)
    page.get_by_role("link", name="Go to Settings", exact=True).click()
    assert page.evaluate("location.pathname") == "/settings"
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")

    small = new_page(browser, 320)
    small.goto(BASE + "/dashboard")
    expect(small.get_by_role("link", name="Go to Setup", exact=True)).to_be_visible()
    no_hscroll(small)
    for name in ("Go to Setup", "Go to Settings"):
        assert small.get_by_role("link", name=name, exact=True).bounding_box()["height"] >= 44, name


def test_dashboard_layout_320(browser):
    long_source = "longname" * 5
    conn = db.connect()
    try:
        with conn:
            rows = [("https://example.com/l%d" % i, "reed", "Reed job %d" % i, "dismissed") for i in range(1200)]
            for i, src in enumerate(["linkedin", "indeed", "remotive", "cv-library", "totaljobs", "site-a", "site-b", "site-c", long_source]):
                rows.append(("https://example.com/s%d" % i, src, "Other job %d" % i, "dismissed"))
            conn.executemany("INSERT INTO jobs (url, source, title, status) VALUES (?, ?, ?, ?)", rows)
            conn.execute("UPDATE jobs SET score = 100")
            conn.execute("UPDATE jobs SET status = 'new' WHERE source = 'linkedin'")
            conn.execute("UPDATE jobs SET status = 'queued' WHERE source = 'indeed'")
    finally:
        conn.close()
    for scheme in ("light", "dark"):
        page = new_page(browser, 320, scheme)
        page.goto(BASE + "/dashboard")
        expect(page.locator(WEEK_TILES)).to_have_count(5)
        expect(page.locator(WEEK_TILES + " .tile-num").first).to_have_text("1209")
        no_hscroll(page)
        boxes = [page.locator(WEEK_TILES).nth(i).bounding_box() for i in range(5)]
        assert abs(boxes[0]["y"] - boxes[1]["y"]) < 1 and abs(boxes[2]["y"] - boxes[3]["y"]) < 1, boxes
        assert boxes[2]["y"] > boxes[0]["y"] + 1 and boxes[4]["y"] > boxes[2]["y"] + 1, boxes
        tiles_box = page.locator("section[aria-labelledby='this-week'] ul.tiles").bounding_box()
        assert abs(boxes[4]["width"] - tiles_box["width"]) <= 1, (boxes[4], tiles_box)
        num = page.locator(WEEK_TILES + " .tile-num").first.bounding_box()
        assert num["x"] + num["width"] <= boxes[0]["x"] + boxes[0]["width"] + 0.5, (num, boxes[0])

        table = page.locator("table.source-table")
        body = table.locator("tbody tr")
        expect(body).to_have_count(10)
        table_box = table.bounding_box()
        long_row = body.filter(has=page.get_by_role("rowheader", name=long_source.capitalize(), exact=True))
        head = long_row.locator("th").bounding_box()
        assert head["x"] >= table_box["x"] - 0.5 and head["x"] + head["width"] <= table_box["x"] + table_box["width"] + 0.5, (head, table_box)
        assert long_row.locator("progress").bounding_box()["width"] >= 64
        header_x = table.locator("thead th").nth(1).bounding_box()["x"]
        assert abs(header_x - body.first.locator("td").first.bounding_box()["x"]) <= 1
        sizes = page.locator("section").filter(has=table).evaluate("el => [el.scrollHeight <= el.clientHeight, el.scrollWidth <= el.clientWidth]")
        assert sizes == [True, True], sizes
        for cell in table.locator("thead th, tbody tr:first-child td").all():  # headings, 1200 and 100 fit their columns
            assert cell.evaluate("el => el.scrollWidth <= el.clientWidth"), cell.text_content()
        for name in ("LinkedIn", "Indeed", "Remotive", "Totaljobs"):  # real site names never split mid-word
            row = body.filter(has=page.get_by_role("rowheader", name=name, exact=True)).locator("th")
            lines = row.evaluate("el => { const r = document.createRange(); r.selectNodeContents(el); return r.getClientRects().length }")
            assert lines == 1, (name, lines)
        for link in page.locator("section[aria-labelledby='waiting'] a").all():
            assert link.bounding_box()["height"] >= 44


def adzuna_jobs():
    seed_jobs([
        {"url": "https://www.adzuna.co.uk/jobs/details/1000001", "source": "adzuna", "title": "Adzuna Analyst", "company": "Acme", "location": "Leeds", "description": "x" * 500},
        {"url": "https://example.com/r1", "source": "reed", "title": "Reed Analyst", "company": "Acme", "description": "x" * 600},
    ])
    return {j["title"]: j for j in listed()}


def fake_adzuna_site(page):  # the Adzuna link is followed in a test: answer it here so nothing leaves the machine
    page.context.route("https://www.adzuna.co.uk/**", lambda route: route.fulfill(body="<title>Adzuna</title>", content_type="text/html"))


def assert_credit(link):
    expect(link).to_have_attribute("href", "https://www.adzuna.co.uk")
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", "noreferrer")
    expect(link).to_have_accessible_name("Adzuna (opens in a new tab)")
    box = link.bounding_box()
    assert box["width"] >= 116 and box["height"] >= 23, box  # Adzuna's terms


def test_adzuna_credit_on_jobs_and_queue(browser):
    jobs = adzuna_jobs()
    for width in (1280, 320):
        for scheme in ("light", "dark"):
            page = new_page(browser, width, scheme)
            page.goto(BASE + "/")
            adz, reed = card(page, "Adzuna Analyst"), card(page, "Reed Analyst")
            assert_credit(adz.locator(".source-credit"))
            expect(adz.locator(".source-credit")).to_have_count(1)
            expect(adz).to_contain_text("via Adzuna")
            expect(reed).to_contain_text("via Reed")
            expect(reed.locator(".source-credit")).to_have_count(0)  # others stay plain text
            expect(reed.get_by_role("link", name=re.compile("^Reed"))).to_have_count(0)
            box, link = adz.bounding_box(), adz.locator(".source-credit").bounding_box()
            assert link["x"] + link["width"] <= box["x"] + box["width"], (link, box)
            no_hscroll(page)
    page = new_page(browser)
    fake_adzuna_site(page)
    page.goto(BASE + "/")
    with page.context.expect_page() as popup:
        card(page, "Adzuna Analyst").locator(".source-credit").click()
    expect(popup.value).to_have_url(re.compile("^https://www.adzuna.co.uk"))
    popup.value.close()

    queue_jobs(jobs["Adzuna Analyst"], jobs["Reed Analyst"])
    for width in (1280, 320):
        page = new_page(browser, width)
        fake_adzuna_site(page)
        page.goto(BASE + "/queue")
        expect(qrow(page, "Adzuna Analyst")).to_be_visible()
        assert_credit(qrow(page, "Adzuna Analyst").locator(".source-credit"))
        expect(qrow(page, "Reed Analyst").locator(".source-credit")).to_have_count(0)
        expect(qrow(page, "Reed Analyst")).not_to_contain_text("via")
        no_hscroll(page)
    with page.context.expect_page() as popup:
        qrow(page, "Adzuna Analyst").locator(".source-credit").click()
    expect(popup.value).to_have_url(re.compile("^https://www.adzuna.co.uk"))
    popup.value.close()


def test_adzuna_credit_swipe_drag(browser):
    seed_jobs([{"url": "https://www.adzuna.co.uk/jobs/details/1000002", "source": "adzuna", "title": "Adzuna Analyst", "company": "Acme", "description": "x" * 500}])
    (job,) = listed()
    page = new_page(browser, view="swipe")
    fake_adzuna_site(page)
    page.goto(BASE + "/")
    deck_card, link = page.locator(".deck-card"), page.locator(".source-credit")
    assert_credit(link)
    popups = []
    page.context.on("page", lambda p: popups.append(p))
    x, y = center(link)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 20, y, steps=6)  # under FLICK_MIN_PX: the card springs back
    page.mouse.up()
    expect(deck_card).to_have_css("transform", "none")
    page.wait_for_timeout(300)  # a new tab opens asynchronously: wait before counting none
    assert popups == [] and status_of(job["id"]) == "new"  # the drag did not follow the link
    with page.context.expect_page():
        link.click()  # a plain click still does
    assert len(popups) == 1
    expect(popups[0]).to_have_url(re.compile("^https://www.adzuna.co.uk"))
    popups[0].close()
    page.set_viewport_size({"width": 320, "height": 800})
    no_hscroll(page)


def seed_demo():
    # Demo data for the human check (--serve). Every url is unique: INSERT OR IGNORE drops a repeat.
    fresh()
    conn = db.connect()
    try:
        db.save_settings(conn, {"career_fields": ["Data Analyst", "Marketing", "Supercalifragilistic" * 3],
                                "excluded_words": ["night shift"], "reed_api_key": "demo-reed-key-1234"})
    finally:
        conn.close()
    roles = ["Data Analyst", "Marketing Executive", "Junior Data Analyst", "Marketing Manager", "Nurse", "Warehouse Operative", "Chef"]
    sources_ = ["reed", "remotive", "linkedin", "indeed", "cv-library", "totaljobs"]
    bullets = "Responsibilities\n- Build weekly reports for the team\n- Keep the dashboards accurate\n- Work with stakeholders\nRequirements\n- Excel and SQL\n- Clear writing\n- Two years of experience\n"
    rows = []
    for n in range(58):
        src = sources_[n % 6]
        short = src != "reed" and n % 4 == 0  # partial-info: under 500 characters
        rows.append({"url": "https://example.com/demo/%d" % n, "source": src, "title": "%s %d" % (roles[n % 7], n), "company": "Company %d" % (n % 9),
                     "location": "London", "salary": "£%d,000" % (30 + n % 20),
                     "description": "A short advert for this role." if short else (bullets + "Full details of the role. " * 20)})
    rows.append({"url": "https://example.com/demo/long", "source": "reed", "title": "T" * 120, "company": "C" * 60, "description": bullets * 3})
    rows.append({"url": "https://example.com/demo/hundred", "source": "indeed", "title": ("Analyst " * 13)[:100], "company": "Acme", "description": bullets * 3})
    rows.append({"url": "javascript:alert(1)", "source": "linkedin", "title": "Data Analyst with a bad link", "company": "Acme", "description": bullets * 3})
    seed_jobs(rows)
    conn = db.connect()
    try:
        with conn:
            job_id = conn.execute("SELECT id FROM jobs WHERE url = 'https://example.com/demo/long'").fetchone()[0]
            conn.execute("UPDATE jobs SET pros = ?, cons = ? WHERE id = ?",
                         (json.dumps(["Pro %d" % i for i in range(20)]), json.dumps(["Con %d" % i for i in range(20)]), job_id))
    finally:
        conn.close()
    stamp = lambda secs: datetime.fromtimestamp(time.time() - secs, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = db.connect()
    try:  # Dashboard data: real writes, so status events are logged; n is the demo job number
        ids = {int(r["url"].rsplit("/", 1)[1]): r["id"] for r in conn.execute("SELECT id, url FROM jobs WHERE url LIKE 'https://example.com/demo/%'") if r["url"].rsplit("/", 1)[1].isdigit()}
        for n in range(12):
            db.set_status(conn, ids[n], "queue")
        for n, score in zip(range(4), (55, 90, 72, 64)):
            db.set_status(conn, ids[n], "applied")
            conn.execute("UPDATE jobs SET score = ? WHERE id = ?", (score, ids[n]))
        db.set_status(conn, ids[4], "skip")
        for n in range(12, 18):
            db.set_status(conn, ids[n], "dismiss")
        conn.commit()
        for n in (0, 1, 4, 5, 12, 13):
            backdate(ids[n], 9)  # last week
        backdate(ids[17], 20)  # out of both weeks
    finally:
        conn.close()
    watcher.STATUS["reed"] = {"last_poll": stamp(3600), "ok": False, "last_ok_at": stamp(86400),
                              "error": "Reed rejected the API key (401)", "new": 0}
    calls = []

    def fetch_three(fields):  # same parameter list as sources.fetch_remotive; 3 new jobs per Check now
        calls.append(1)
        return [{"url": "https://example.com/fresh/%d-%d" % (len(calls), i), "source": "remotive", "title": "Fresh Data Analyst %d-%d" % (len(calls), i),
                 "company": "Newco", "description": bullets * 2} for i in range(3)]

    sources.fetch_remotive = fetch_three


def serve():
    seed_demo()
    try:
        srv = make_server("127.0.0.1", 8765, app.app, threaded=True)
    except (OSError, SystemExit):  # werkzeug itself exits when the port is taken
        raise SystemExit("Port 8765 is busy: stop the running Job Helper first")
    print("Demo running at http://localhost:8765 (Ctrl+C to stop). Fake Gmail: any address works; App Password wrongwrongwrongw fails.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
        raise SystemExit(0)
    srv = make_server("127.0.0.1", 0, app.app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    BASE = "http://127.0.0.1:%d" % srv.server_port
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    names = sys.argv[1:]  # optional: run only these tests
    for n in names:
        if n not in [f.__name__ for f in tests]:
            raise SystemExit("Unknown test: %s" % n)
    if names:
        tests = [f for f in tests if f.__name__ in names]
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
