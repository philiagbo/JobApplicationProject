import collections
import logging
import re
import secrets
import threading
import time
import webbrowser
from contextlib import closing
from pathlib import Path
from typing import Dict, List, Optional, Set

from playwright.sync_api import Error

import browser
import core
import db

log = logging.getLogger("jobhelper.autofill")

PUMP_MS = 250  # a tick starts by running Playwright this long so page events are delivered (RESEARCH Pitfall 2)
SIG_SECONDS = 2  # how often a tab's page signature is compared
DEFAULT_TIMEOUT_MS = 5000  # one bad field costs 5 s, not Playwright's 30
HEADLESS = False  # tests set True
# a per-process name so it never collides with page globals; not a secret (page scripts can list window properties)
BINDING = "__jh" + secrets.token_hex(6)
JS = (Path(__file__).parent / "autofill.js").read_text(encoding="utf-8").replace("__JH__", BINDING)
REASON_BAD_URL = "Link is not a public web page"
REASON_NO_LOAD = "Page did not load"
REASON_CV = "Upload your CV on the Profile page"
REASON_BOARD = "Job board: copy answers from the panel"
REASON_HANDOFF = "The site blocks Job Helper's window, so the page opened in your own browser. Apply there, then click Mark as applied"
SIGNIN_URL = "https://accounts.google.com/"
FILL_ACTIONS = ("fill", "select", "upload", "check", "pick")  # actions that put a value in a field (a person's clear is remembered for these)
WIDGET_WAIT_MS = 2000  # how long a script-built dropdown gets to show matching options, after opening and again after typing (some search a server)
MAX_TYPED_CHARS = 60  # what is typed into a dropdown's search box
IDLE_SECONDS = 2  # the autofill thread polls the queue this often when nothing woke it
TICK_TIMEOUT_SECONDS = 120
APPLY_WAIT_MS = 1500  # how long the page gets to react to the one Apply click
NO_FORM_SECONDS = 30  # no form this long after the tab opened: needs_input, and a popup after Apply is still adopted (D-09, D-06)
MAX_REBUILDS = 3  # how many times a page that replaces its form is filled again; then what it wiped counts as the person's clear
SMALL_PAGE_FIELDS = 2  # a page with no file input and at most this many non-search fields may be a listing: Apply is tried first
REASON_LOGIN = "Log in to continue"
REASON_NO_FORM = "Couldn't find the application form"
# the only Apply word lists: autofill.js reports controls, this file decides (RESEARCH Pattern 4); fullmatch / search
APPLY_RE = re.compile(r"apply|apply now|apply here|apply online|apply for this (job|role|position)|start (your )?application", re.I)
APPLY_DENY_RE = re.compile(r"submit|send|next|continue|save", re.I)
# the only final-submit word lists (D-20): autofill.js reports the control's text, this file decides. Both rules are whole-text
# matches: a native form submit says "Submit", or submit, send or apply plus application or form; bare "Send" and "Apply" never
# count ("Send code", "Apply filters" are not the application). A non-form click needs a whole-text submit wording.
FINAL_RE = re.compile(r"submit( now)?|(submit|send|apply)( (my|your|the))? (application|form)( now)?", re.I)
CLICK_FINAL_RE = re.compile(r"(submit|send)( (my|your|the))?( (application|form))?( now)?", re.I)
OPS = ("state", "typed", "submit", "click", "review", "save", "applied", "requeue", "panel", "forget", "plain", "move")
MAX_ITEMS = 100
MAX_VALUE_CHARS = 2000
MAX_TEXT_CHARS = 200
ITEM_KINDS = ("text", "textarea", "select", "radio")

WAKE = threading.Event()  # set when a job is queued, so the window does not wait out the poll
# job ids a queue action asked to open (06 D-01), drained by the tick; lost on restart (the job stays Waiting)
REQUESTS = collections.deque()  # type: collections.deque
_thread = None  # type: Optional[threading.Thread]
app_url = ""  # Job Helper's own address, once its page has been opened in the window
_reopen = ""  # where Job Helper's page comes back when the plain window closes; "" when it was not in the window
bar_pos = None  # where the person last dragged the bar, [x, y] as fractions of the window; one place for every tab
problem = ""  # why the job browser last failed to start, for the Apply queue page; "" once it has started

# All of this is owned by the browser thread.
ctx = None
slots = {}  # type: Dict[int, Slot]
PAGES = {}  # type: Dict[object, Slot]
_ctx_closed = []  # type: List[object]  # each entry is the context that reported itself closed (None when the app held no connection)
NEW_PAGES = []  # type: List[tuple]  # (page, monotonic time) of tabs the context opened; the tick adopts a popup from a job's tab (whoever clicked) or from a board tab
_UNCLAIM = set()  # type: Set[int]  # claimed jobs whose tab failed to open and whose row still has to go back to queued


class Slot:
    def __init__(self, job, page):
        self.job = job
        self.page = page
        self.started = time.monotonic()
        self.sig = None  # joined page structure at the previous full pass
        self.cv = None  # stored CV file name at the previous full pass; a change re-plans the tab (D-17)
        self.empties = None  # joined field emptiness at the previous pass
        self.next_sig_at = 0.0
        self.status = "filling"
        self.reason = ""
        self.done = False
        self.url = None  # the page URL without its fragment at the previous pass
        self.filled = set()  # type: Set[str]  # questions of fields that were non-empty after the previous pass
        self.cleared = set()  # type: Set[str]  # questions of fields the person emptied; never refilled
        self.counted = set()  # type: Set[str]  # questions already recorded in unanswered for this job
        self.clicked_apply = False  # the one Apply click per tab the board hands over has been used
        self.clicking = False  # set around that click (Plan 04's binding ignores submit reports meanwhile)
        self.board_page = None  # the job-board tab this slot's tab was adopted from; the slot goes back to it if the adopted tab closes before Submit
        self.parent_page = None  # the page the person's popup was opened from; it stays open and untracked, and the slot goes back to it if the popup closes before Submit
        self.handed_off = False  # the page was opened in the person's own browser, once per job's tab, so a tab never opens window after window
        self.has_form = False  # the last pass found the application form
        self.pw = False  # the last pass saw a password input
        self.apply_sig = None  # page structure when Apply was clicked; while it is unchanged nothing on the page is filled
        self.apply_at = None  # monotonic time just before the Apply click
        self.typed = {}  # type: Dict[str, dict]  # question -> what the person typed into a red or amber field (all pages)
        self.unsaved = set()  # type: Set[str]  # questions the person unticked on the bar: never saved for this job, not even at Submit
        self.submitted = None  # the person's submit, recorded by the binding and written by _flush on the tick
        self.board = False  # a job-board tab is opened and never scanned, clicked or filled (D-18)
        self.rebuilds = 0  # passes on this page that filled fields the page had replaced with new, empty ones
        self.gone = False  # the tab was seen closed on an earlier tick


def _profile():
    profile = db.cv_dir() / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _open_context(pw):
    global problem
    try:
        c = browser.launch_visible(pw, _profile(), headless=HEADLESS)
    except browser.BrowserUnavailable as e:
        problem = str(e)
        raise
    problem = ""
    browser.set_icon(c)
    c.set_default_timeout(DEFAULT_TIMEOUT_MS)
    c.expose_binding(BINDING, _on_call)
    c.add_init_script(script=JS)
    # handlers only record: calling Playwright from one deadlocks (RESEARCH Pitfall 1), and it must be a Python function
    c.on("close", lambda _c: _ctx_closed.append(c))
    c.browser.on("disconnected", lambda _b: _ctx_closed.append(c))  # an attached browser that is quit may only disconnect
    c.on("page", lambda p: NEW_PAGES.append((p, time.monotonic())))
    return c


def tick(pw):
    """One short unit of work on the browser thread: open the window if a job was requested, open the requested tabs, step every tab."""
    global ctx
    conn = db.connect()
    try:
        _flush(conn)  # a submit that arrived with a window close is written first, so _lost_context never requeues an applied job
        _lost_context(conn)
        _unclaim(conn)
        if browser.signin_open():
            return  # the person is signing in to Google: nothing attaches, launches or claims until that window closes
        wanted = _take_requests()  # after the sign-in check, so a paused tick keeps them (D-01)
        if ctx is None:
            if not slots and not wanted:
                return  # idle: no window, Playwright untouched
            # ponytail: BrowserUnavailable here drops the requests just taken; the jobs stay Waiting and Continue applying is the
            # retry, because retrying a browser that is not installed would warn every minute forever
            ctx = _open_context(pw)  # stops here, before any job is claimed
        live = [p for p in ctx.pages if not p.is_closed()]
        try:
            if live:
                live[0].wait_for_timeout(PUMP_MS)  # page events are only delivered inside a Playwright call
            else:
                ctx.cookies()  # same, and raises when the window is gone
        except Error:
            if not live:
                _ctx_closed.append(ctx)
        _flush(conn)  # a submit seen during the pump is written in this tick, before a closed window could requeue it
        if _lost_context(conn):
            return  # a closed window opens nothing by itself (06 D-02)
        _reap(conn)
        _open_wanted(conn, wanted)
        for slot in list(slots.values()):
            try:
                _step(conn, slot)
            except Exception:  # one tab never stops the others; the pass is retried
                log.exception("Autofill step failed for job %s", slot.job["id"])
                slot.sig = None
        now = time.monotonic()
        NEW_PAGES[:] = [(p, t) for p, t in NEW_PAGES if now - t <= NO_FORM_SECONDS and not p.is_closed()]
    finally:
        conn.close()


def start_signin(pw):
    """Browser thread only: quit the autofill window and open the portless sign-in window; False when one is already open.
    When Job Helper's page was in that window it opens beside Google's, because its button ends the sign-in."""
    return _plain_window(pw, [SIGNIN_URL], "/settings#google-signin", "/setup")


def monitoring_off(pw, url=""):
    """Browser thread only: page monitoring off. The window starts again as a plain browser with no debugging port, on url and
    Job Helper's Apply queue, so a site sees an ordinary browser: one started with a debugging port tells every page it is
    automated (navigator.webdriver), and some job sites block it. Nothing is scanned or filled until monitoring is on again."""
    return _plain_window(pw, [url] if core.http_url(url) else [], "/queue", "/queue", plain=True)


def _plain_window(pw, urls, app_path, back, plain=False):
    """Quit the autofill window and open it again with no debugging port: the only way Google allows sign-in, and a browser
    no site can tell from the person's own. False when one is already open. Job Helper's page, if it was in the window,
    opens beside urls at app_path, and comes back at back when the plain window closes."""
    global _reopen
    if browser.signin_open():
        return False
    exe = browser._executable()
    if exe is None:
        raise browser.BrowserUnavailable("Edge or Chrome is not installed")  # before anything is quit
    profile = _profile()
    had_app = _app_page() is not None
    try:
        browser.quit_window(pw, profile)  # found through the profile folder, so it works even if this app holds no connection
        _ctx_closed.append(ctx)  # we just quit it (ctx may be None, matching a None ctx): run the lost-window path now, not when Playwright delivers the disconnect
        browser.open_signin(exe, profile, *urls, *([app_url + app_path] if had_app else []), plain=plain)
    finally:
        _reopen = back if had_app else ""  # last, so the autofill thread never sees it before the plain window exists
    tick(pw)  # with the plain window open this only flushes, requeues the held jobs (Waiting, 06 D-02) and clears ctx
    return True


def _bar_monitoring_off(pw, slot):
    """The bar's Turn off page monitoring, queued by the binding: the page the person is on opens again in the plain window."""
    try:
        monitoring_off(pw, slot.page.url if not slot.page.is_closed() else slot.job["url"])
    except Exception:
        log.exception("Could not turn page monitoring off for job %s", slot.job["id"])


def _lost_context(conn):
    """The person closed the whole window: every unfinished job goes back to queued and stays Waiting until Continue applying (06 D-02)."""
    global ctx
    if not any(x is ctx for x in _ctx_closed):
        _ctx_closed.clear()  # an earlier window's late signal says nothing about this one
        return False
    for slot in list(slots.values()):
        _drop(slot) if slot.done else _requeue(conn, slot)
    if ctx is not None:
        try:
            ctx.browser.close()  # over CDP this only drops our connection and the window stays open; the old context's late events now carry it and are ignored
        except Error:
            pass
    ctx = None
    _ctx_closed.clear()
    return True


def _drop(slot):
    slots.pop(slot.job["id"], None)
    PAGES.pop(slot.page, None)


def _requeue(conn, slot):
    db.fill_set(conn, slot.job["id"], "queued")
    _drop(slot)


def _close(slot):
    try:
        slot.page.close()
    except Error:
        pass
    _drop(slot)


# ponytail: closing the only tab in the window counts as closing the window, so that job goes back to Waiting, not skipped.
# Upgrade path: tell the two apart from Chrome's window events.
def _reap(conn):
    window_open = ctx is not None and any(not p.is_closed() for p in ctx.pages)
    for slot in list(slots.values()):
        if slot.page.is_closed():  # the person closed the tab before Submit
            bp, pp = slot.board_page, slot.parent_page
            if slot.done:
                _drop(slot)
            elif pp is not None and not pp.is_closed() and pp not in PAGES:
                # the person's popup (a sign-in, a terms page) closed, so the page that opened it is the job's tab again and is rescanned
                PAGES.pop(slot.page, None)
                slot.page, slot.parent_page = pp, None
                PAGES[pp] = slot
                _rescan(slot)
            elif bp is not None and not bp.is_closed() and bp not in PAGES:
                # a tab adopted from a board may be a sign-in popup or a page the person closes: the board tab is still the job's tab
                PAGES.pop(slot.page, None)
                slot.page, slot.board, slot.board_page = bp, True, None
                PAGES[bp] = slot
                _set(conn, slot, "needs_input", REASON_BOARD)  # D-19
            elif not slot.gone:
                slot.gone = True  # decided on the next tick, so a window whose tabs close one by one is not read as tabs closed
            elif window_open:
                # the person closed this job's tab and kept the window: they do not want the job (undo puts it back in Waiting)
                try:
                    db.set_status(conn, slot.job["id"], "skip")
                except (KeyError, ValueError):
                    pass  # applied, skipped or deleted elsewhere meanwhile
                _drop(slot)
            else:
                _requeue(conn, slot)  # the whole window closed: every job goes back to Waiting (06 D-02)
    if not slots:
        return
    marks = ",".join("?" * len(slots))
    now = {r["id"]: r["status"] for r in conn.execute("SELECT id, status FROM jobs WHERE id IN (%s)" % marks, list(slots))}
    for slot in list(slots.values()):
        status = now.get(slot.job["id"])
        if slot.done or status == "applied":
            _drop(slot)  # finished: the tab stays open for the person (D-24)
        elif status not in db.FILL_STATUSES:
            _close(slot)  # skipped or undone elsewhere: never resurrected, the slot is freed


def request_open(job_id):
    """Flask thread: a queue action asks for this job's tab (06 D-01). Always appended, so a job queued while the sign-in
    window is open waits in REQUESTS and opens once the window closes."""
    REQUESTS.append(job_id)
    WAKE.set()


def replan():
    """Flask thread: a saved answer marks every open tab for a fill pass. Only plain attributes are written; the next _step
    sees a changed signature and runs _fill_pass, which fills empty fields from the answers it reads then. Fields the person
    cleared (slot.cleared) or filled are left alone (D-11). It never calls Playwright."""
    for slot in list(slots.values()):
        slot.sig = None
        slot.next_sig_at = 0.0
    WAKE.set()


def _take_requests():
    out = []
    while REQUESTS:
        out.append(REQUESTS.popleft())
    return out


def _open_wanted(conn, ids):
    cap = db.get_settings(conn)["autofill_tabs"]  # read every tick, so a settings change applies live
    for job_id in ids:
        if job_id in slots:
            continue
        if len(slots) >= cap:
            break  # 06 D-06: the rest stay Waiting and are never retried
        _open_job(conn, job_id)


def _open_job(conn, job_id):
    """The one place a tab is opened (06 D-04): fronts the job's own tab when it has one, else claims and opens it."""
    slot = slots.get(job_id)
    if slot is not None:
        try:
            if not slot.page.is_closed():
                slot.page.bring_to_front()
                return True
        except Error:
            pass  # closed a moment ago (RESEARCH Pitfall 5)
        _requeue(conn, slot)
    job = db.claim_job(conn, job_id)
    if job is None:
        return False  # it left the queue meanwhile
    try:
        _open_slot(conn, job)
    except Exception:
        log.exception("Could not open a tab for job %s", job_id)
        slot = slots.pop(job_id, None)
        if slot is not None:
            PAGES.pop(slot.page, None)
            try:
                slot.page.close()
            except Error:
                pass
        _UNCLAIM.add(job_id)
        _unclaim(conn)  # an exception from here leaves the id in _UNCLAIM for the next tick
        return False
    return job_id in slots  # a bad link sets needs_input and opens no tab


def _ready(pw, conn):
    """Browser thread only: the window is open and connected after this. BrowserUnavailable when it cannot be."""
    global ctx
    if ctx is not None:
        try:
            ctx.cookies()  # nothing pumps an idle window, so one closed meanwhile is only noticed by asking
        except Error:
            _ctx_closed.append(ctx)
    _flush(conn)
    _lost_context(conn)
    if ctx is None:
        ctx = _open_context(pw)


def _app_page():
    if ctx is None or not app_url:
        return None
    return next((p for p in ctx.pages if not p.is_closed() and p not in PAGES and (p.url + "/").startswith(app_url + "/")), None)


def open_app(pw, url, path="/"):
    """Browser thread only: Job Helper's own page, as a tab in the window the applications use. One that is already there is
    brought to the front as it is, so nothing typed in it is lost."""
    global app_url
    first, app_url = app_url != url, url
    if browser.signin_open():
        return browser.open_url(_profile(), url + path)  # that window has no connection to ask
    with closing(db.connect()) as conn:
        _ready(pw, conn)
    page = _app_page()
    if page is None or first:  # a page left from an earlier run of the app may be an older version: load it again
        page = page or _blank_page() or ctx.new_page()
        page.goto(url + path, wait_until="domcontentloaded", timeout=browser.GOTO_TIMEOUT_MS)
    page.bring_to_front()


def _blank_page():
    return next((p for p in ctx.pages if not p.is_closed() and p.url == "about:blank" and p not in PAGES), None)


def _background_page():
    """A new tab that does not take the person away from the one they are on, which may be Job Helper's."""
    with ctx.expect_page(lambda p: p.url == "about:blank") as opened:
        ctx.browser.new_browser_cdp_session().send("Target.createTarget", {"url": "about:blank", "background": True})
    return opened.value


def _keep_awake(page):
    """A browser pauses a tab nobody is looking at, and a click in it then never finishes; this one counts as looked at."""
    try:
        ctx.new_cdp_session(page).send("Emulation.setFocusEmulationEnabled", {"enabled": True})
    except Error:
        pass  # closed a moment ago; _reap sees it


def open_job(pw, job_id):
    """Browser thread only: Continue applying (06 D-05). No cap check (D-07); only opens or fronts a tab, never clicks."""
    if browser.monitoring_off():
        raise browser.BrowserUnavailable("Page monitoring is off: turn it back on at the top of the Apply queue, then try again")
    if browser.signin_open():
        raise browser.BrowserUnavailable("Finish signing in to Google first: in Settings, click I've finished signing in, then try again")
    with closing(db.connect()) as conn:
        _ready(pw, conn)  # BrowserUnavailable propagates before any claim
        had_tab = job_id in slots  # _open_job fronts a tab that was already open
        if _open_job(conn, job_id) and not had_tab:
            try:
                slots[job_id].page.bring_to_front()
            except Error:
                pass  # closed a moment ago: the next tick puts the job back
    WAKE.set()  # the autofill thread ticks and fills the form


def _unclaim(conn):
    for job_id in list(_UNCLAIM):
        db.fill_set(conn, job_id, "queued")  # guarded: only a row still filling, ready or needs_input changes
        _UNCLAIM.discard(job_id)


def _open_slot(conn, job):
    if not core.http_url(job["url"]):
        db.fill_set(conn, job["id"], "needs_input", REASON_BAD_URL)
        return
    page = _blank_page() or _background_page()
    _keep_awake(page)
    slot = Slot(job, page)
    slot.board = core.is_board(job["url"], job.get("source", ""))
    slots[job["id"]] = slot
    PAGES[page] = slot
    try:
        page.goto(job["url"], wait_until="domcontentloaded", timeout=browser.GOTO_TIMEOUT_MS)
    except Error:  # the tab stays open: the signature loop fills the form if the person reloads it
        if not slot.board:
            _set(conn, slot, "needs_input", REASON_NO_LOAD)
    if slot.board:
        _set(conn, slot, "needs_input", REASON_BOARD)  # D-19: holds a cap slot until Submit, Mark as applied or a closed tab


def _set(conn, slot, to, reason=""):
    ok = db.fill_set(conn, slot.job["id"], to, reason)
    if ok:
        slot.status, slot.reason = to, reason
    elif not slot.done:
        _close(slot)  # the row changed elsewhere: free the slot
    return ok


def _signature(slot):
    structures, empties = [], []
    for frame in slot.page.frames:
        try:
            r = frame.evaluate(BINDING + "_fn.sig()")
        except Error:
            r = None
        ok = isinstance(r, list) and len(r) == 2 and all(isinstance(x, str) for x in r)
        structures.append(r[0] if ok else "")
        empties.append(r[1] if ok else "")
    return "||".join(structures), "||".join(empties)


def _step(conn, slot):
    if slot.done or slot.submitted is not None:
        return
    was_board = slot.board
    _adopt(slot)
    if slot.board and _left_board(slot):
        slot.board, slot.started, slot.clicked_apply = False, time.monotonic(), False
        _rescan(slot)
    if was_board and not slot.board:
        slot.status, slot.reason = "filling", ""  # the bar stops showing the board reason and Show answers; the first pass sets the real status
    if core.own_browser(slot.page.url):  # the site blocks this window: the person's own browser gets the page, and nothing here touches it
        # ponytail: opened once per tracked job's tab; a tab that leaves the site and comes back does not open it again. Upgrade path: reset
        # handed_off when the tab leaves the host.
        if not slot.handed_off:
            slot.handed_off = True
            browser.open_own(slot.page.url)
            _set(conn, slot, "needs_input", REASON_HANDOFF)
        return
    if slot.board:  # a job-board page is never scanned, filled or clicked (D-18, D-19)
        return
    now = time.monotonic()
    if now < slot.next_sig_at:
        return
    slot.next_sig_at = now + SIG_SECONDS
    # before the comparison: an unchanged page skips the pass (D-09). A visible password keeps the login reason.
    if not slot.has_form and not slot.pw and now - slot.started > NO_FORM_SECONDS and slot.reason != REASON_NO_FORM:
        if not _set(conn, slot, "needs_input", REASON_NO_FORM):
            return
    if _off_limits(slot.page.url):  # D-18: any tab on a board or sign-in host is left alone; filling resumes once it is off them
        _rescan(slot)  # and what it comes back to, even the same address, is a new page: scanned and filled afresh
        return
    structure, empties = _signature(slot)
    cv = db.cv_file_name()
    if structure != slot.sig or cv != slot.cv:  # a new page, new fields or a new stored CV: fill what is empty (D-07, D-17)
        slot.sig, slot.cv = structure, cv  # the CV stays out of sig: it is the page's own structure
        _fill_pass(conn, slot)
        slot.empties = _signature(slot)[1]  # after the fills, so only the person's edits count as changes
    elif empties != slot.empties:  # the person filled or cleared a field: re-plan, fill nothing (D-14, D-11)
        slot.empties = empties
        _fill_pass(conn, slot, act=False)


def _off_limits(url):
    """A page the app never scans, fills or clicks: a job board, or the sign-in of Google, Microsoft or Apple."""
    return core.is_board(url) or core.is_signin(url)


def _rescan(slot):
    """The tab shows a new page for this job: the next step scans it afresh and what was filled or cleared before is forgotten."""
    slot.sig = slot.empties = slot.apply_sig = slot.apply_at = slot.url = None
    slot.next_sig_at = 0.0
    slot.cleared, slot.filled = set(), set()


# ponytail: a board tab that moves to the employer in the same tab flips only when the job's own link is on a board host. A board-source job
# with any other link (a tracker) never shows it left a board, so it stays a board job as before (261121-slu). Upgrade path: remember that the
# tab was seen on a board host. A redirect hop that stays loaded across a tick counts as the employer; the next tick on a board stops it again.
def _left_board(slot):
    """A job-board tab that moved itself to a page that can be the employer's: blank and error pages, a page still loading, another
    board and a sign-in page are not."""
    url = slot.page.url
    if not (core.is_board(slot.job["url"]) and core.http_url(url)) or _off_limits(url):
        return False
    try:
        return slot.page.evaluate("document.readyState") != "loading"
    except Error:
        return False


# ponytail: a board tab's popup on the same board (its application form, or "similar jobs" there) takes the job over, so the bar
# follows the person; on another board it never does, except a site in core.OWN_BROWSER_DOMAINS: that popup takes the job so _step can open it in the
# person's own browser. Upgrade path: adopt only a popup opened by a click on an Apply control.
# ponytail: any http popup the person (or the page) opens from a scanned page with no form and no password takes the job over: a privacy
# link, a chat window, an SSO popup. That page stays open and untracked as slot.parent_page and _reap moves the job back to it when the
# popup closes before Submit. One level only: a popup's own popup replaces the parent and the older page stays open, untracked. A Submit on
# the parent while the popup is the job's tab is not recorded (_on_call answers tracked pages only); Mark as applied covers it.
# Upgrade path: track the parent in PAGES as well, or keep a stack of parents.
def _adopt(slot):
    """A tab the slot's page opens becomes the job's tab, whoever clicked, while that page has been scanned and has no form and no
    password. After the app's own Apply click the old page closes (D-06). After anyone else's click it stays open and untracked as
    slot.parent_page, and _reap returns the job to it if the new tab closes before Submit. From a job-board tab, a popup on an
    employer site takes over, the board tab stays open and untracked (D-18), and the employer tab gets one Apply click."""
    board = slot.board
    if not board and (slot.has_form or slot.pw):
        return
    app_click = not board and slot.apply_at is not None and time.monotonic() - slot.apply_at <= NO_FORM_SECONDS
    if not (board or app_click) and slot.sig is None:  # an unscanned page keeps the job
        return
    since = slot.apply_at if app_click else slot.started
    for p, t in NEW_PAGES:
        if t < since or p in PAGES or p.is_closed():
            continue
        same_board = board and core.board_of(p.url) != "" and core.board_of(p.url) == core.board_of(slot.page.url)
        if core.is_signin(p.url) or (not app_click and (not core.http_url(p.url) or (core.is_board(p.url) and not same_board and not core.own_browser(p.url)))):
            continue  # a sign-in never takes the job over; still blank, an error page or another board: look again next tick
        try:
            mine = p.opener() == slot.page  # Playwright knows the opener even when Chrome gave the tab no window.opener
        except Error:
            continue
        if mine:
            old = slot.page
            PAGES.pop(old, None)  # point the slot at the new page first, so _reap never sees the listing's close as the person's
            slot.page = p
            PAGES[p] = slot
            _keep_awake(p)
            _rescan(slot)
            if same_board:  # the board's own application tab (Totaljobs opens one): still a board, never filled, but it has the bar
                slot.board_page, slot.started = old, time.monotonic()
                return
            if board:
                slot.board, slot.board_page, slot.started = False, old, time.monotonic()
                slot.clicked_apply = False  # one Apply click per tab the board hands over
                return
            if not app_click:
                slot.parent_page = old
                return
            try:
                old.close()  # only the app's own Apply click closes the listing (D-06)
            except Error:
                pass
            return


# --- the person's own actions, reported by the page through the one context-wide binding (FILL-05) ---

def _is_final(text):
    """A form submit whose submitting control reads like a final one: "Submit application" yes, "Next", "Send code" no."""
    return isinstance(text, str) and FINAL_RE.fullmatch(_plain(text)) is not None


def _plain(text):
    return re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", " ".join(text[:MAX_TEXT_CHARS].split()))


def _click_final(text):
    # outside a form there is no validation, so only a whole-text submit wording counts; "Apply" never does (D-05)
    return isinstance(text, str) and CLICK_FINAL_RE.fullmatch(_plain(text)) is not None


def _clean_items(payload):
    """Page data is untrusted: keep only well-formed red or amber text, textarea, select and radio items."""
    if not isinstance(payload, list) or len(payload) > MAX_ITEMS:
        return []
    out = []
    for it in payload:
        if not isinstance(it, dict):
            continue
        label, value, filled = it.get("label"), it.get("value"), it.get("filled", "")
        if (isinstance(label, str) and 1 <= len(label.strip()) <= core.MAX_QUESTION_CHARS
                and isinstance(value, str) and len(value) <= MAX_VALUE_CHARS
                and isinstance(filled, str) and len(filled) <= MAX_VALUE_CHARS
                and it.get("state") in ("red", "amber") and it.get("kind") in ITEM_KINDS):
            out.append({"label": label.strip(), "value": value, "filled": filled, "state": it["state"], "kind": it["kind"]})
    return out


# ponytail: autofill.js captures the binding and deletes its window global before page scripts run, so a page cannot call it; a
# script that races the init script (none runs earlier) could still mark its own job applied or add a learned answer the person
# can delete on the Profile page; save_answer's 300-character and company rules bound the damage. A submit with no readable
# control text (Enter in a form without a button, an icon-only button) and a script-only submit without a button are missed;
# the bar's "Mark as applied" covers them (D-21).
def _on_call(source, op, payload=None, text=""):
    """Runs on the browser thread during a pump: reads and writes Slot memory and sqlite only, never calls Playwright (Pitfall 1).
    It never writes the applied status itself; _flush does that on the tick."""
    global bar_pos
    slot = None
    try:
        slot = PAGES.get(source.get("page")) if isinstance(source, dict) else None
        if slot is None or slot.done or op not in OPS:
            return None
        if op == "typed":
            for item in _clean_items([payload]):
                slot.typed[_question(item["label"])] = item
        elif op in ("submit", "click"):
            # a login or create-account page (a password input) is never the application's final submit
            if not slot.clicking and not slot.pw and (_is_final(text) if op == "submit" else _click_final(text)):
                slot.submitted = _clean_items(payload)
        elif op == "panel":  # Show answers, on every application tab: it only reads, so a board page is still never operated (D-18)
            if source["frame"].parent_frame is None:  # the top frame only: a local property, not a Playwright call
                with closing(db.connect()) as conn:
                    return _panel(conn, slot)
        elif op == "forget":  # Remove on a saved answer in Show answers: the same delete as the Profile page's
            if type(payload) is int:
                with closing(db.connect()) as conn:
                    try:
                        db.delete_answer(conn, payload)
                    except KeyError:
                        return {"ok": False}  # already gone
                return {"ok": True}
        elif op == "state":
            return {"title": slot.job.get("title", ""), "status": slot.status, "reason": slot.reason, "board": slot.board, "pos": bar_pos}
        elif op == "move":  # the person dragged the bar
            if isinstance(payload, list) and len(payload) == 2 and all(type(v) in (int, float) and v == v for v in payload):
                bar_pos = [min(max(float(v), 0.0), 1.0) for v in payload]
            return {"ok": True}
        elif op == "review":  # what Save my answers would save, for the person to tick
            return {"items": [{"q": q, "label": _display(i["label"]), "value": i["value"].strip()[:MAX_TEXT_CHARS], "on": q not in slot.unsaved}
                              for q, i in _candidates(slot, _clean_items(payload)).items()]}
        elif op == "save":  # a list of items, or {"items": [...], "pick": {question: ticked}} from the review
            pick = payload.get("pick") if isinstance(payload, dict) else None
            if isinstance(pick, dict) and len(pick) <= MAX_ITEMS:
                for q, on in pick.items():
                    if isinstance(q, str) and isinstance(on, bool):
                        (slot.unsaved.discard if on else slot.unsaved.add)(q)
            with closing(db.connect()) as conn:
                saved, skipped = _capture(conn, slot, _clean_items(payload.get("items") if isinstance(payload, dict) else payload))
            return {"saved": saved, "skipped": [{"question": q, "reason": r} for q, r in skipped]}
        elif op == "plain":  # Turn off page monitoring: queued, because the binding never calls Playwright; runs after this tick
            browser.submit(lambda pw: _bar_monitoring_off(pw, slot))
            return {"ok": True}
        elif op == "requeue":  # the bar's Add to queue: back to Waiting; _reap closes the tab on the next tick and nothing reopens it
            with closing(db.connect()) as conn:
                return {"ok": True} if db.fill_set(conn, slot.job["id"], "queued") else None
        else:  # applied: the bar's Mark as applied
            slot.submitted = _clean_items(payload)
            return {"ok": True}
    except Exception:
        log.exception("Binding call %s failed for job %s", op, slot.job["id"] if slot is not None else None)
    return None


def _panel(conn, slot):
    """What Show answers lists: details, saved answers (with their ids, for Remove) and the filled cover letter."""
    profile = db.get_profile(conn)
    words = (profile["name"] or "").split()
    rows = [("Full name", " ".join(words)), ("First name", words[0] if words else ""), ("Last name", " ".join(words[1:])),
            ("Email", profile["email"]), ("Phone", profile["phone"]), ("LinkedIn", profile["linkedin"]),
            ("Skills", ", ".join(profile["skills"]))]
    return {"profile": [[k, v] for k, v in rows if v],
            "answers": [[a["question"], a["answer"], a["id"]] for a in db.list_answers(conn) if a["answer"]],
            "cover": db.cover_letter_text(conn, slot.job)}


def _candidates(slot, items):
    """question -> item for what the person typed into red fields and changed in amber ones (D-22); newest answer wins (D-23)."""
    merged = dict(slot.typed)
    merged.update({_question(i["label"]): i for i in items})
    return {q: i for q, i in merged.items()
            if i["value"].strip() and not (i["state"] == "amber" and i["value"].strip() == i["filled"].strip())}


def _capture(conn, slot, items):
    """Save the candidates, except the questions the person unticked on the bar for this job."""
    saved, skipped = 0, []
    for question, item in _candidates(slot, items).items():
        value = item["value"].strip()
        if question in slot.unsaved:
            continue
        try:
            db.save_answer(conn, question, value, item["kind"], "learned", company=slot.job.get("company", ""))
            saved += 1
        except ValueError as e:  # the D-12 block rule: mentions the company, or too long
            skipped.append((question, str(e)))
    return saved, skipped


def _apply(conn, slot):
    db.fill_set(conn, slot.job["id"], "applied")  # guarded: a job skipped or undone elsewhere is never resurrected
    slot.done = True  # _reap drops the slot without closing the tab; nothing else opens (06 D-04)
    slot.status = "applied"


# ponytail: a failed write is raised, not swallowed: _drain logs it with a traceback and the next tick retries, because
# submitted stays set. CLAUDE.md says raise and crash, but a dead autofill thread would stop all autofill silently while Flask
# keeps serving, whereas a retry lands the write once a transient lock clears. A pending submit is lost only if the app exits
# first; D-27 then requeues the job. Upgrade path: persist pending submits if that ever matters.
def _flush(conn):
    for slot in list(slots.values()):
        if slot.submitted is not None and not slot.done:
            _capture(conn, slot, slot.submitted)
            _apply(conn, slot)
            slot.submitted = None


def _act(frame, d, p):
    """Put the planned value in the field; returns what went in, or None when a dropdown's pick did not happen."""
    sel = '[data-jh="%d"]' % d["i"]  # fields are only ever addressed by the integer tag the scan set (T-05-06)
    if p["action"] == "pick":
        return _pick(frame, d["i"], p["value"])
    if p["action"] == "fill":
        frame.locator(sel).fill(p["value"])
    elif p["action"] == "select":
        frame.locator(sel).select_option(label=p["value"])
    elif p["action"] == "upload":
        frame.locator(sel).set_input_files(str(p["value"]))  # the path comes from db.cv_file_name, never from the page
    elif d["kind"] == "radio":
        frame.locator('[data-jh="%d"][data-jh-opt="%d"]' % (d["i"], d["options"].index(p["value"]))).check()
    else:
        frame.locator(sel).check()
    return p["value"]


# ponytail: only the ARIA pattern (a control or the search box it opens names its list with aria-controls / aria-owns, and the
# options have role option, treeitem or menuitem). Workday's controls, lists with no such names and multi-selects stay red. A
# list that searches a server gets the saved answer typed once and WIDGET_WAIT_MS to answer. Upgrade path: a per-ATS handler,
# Workday first.
def _pick(frame, i, answer):
    """Choose a script-built dropdown's option for a saved answer: open it, look for the option, type the answer into its own
    search box if it is not shown, click that one option, close the list, and check the control shows it. Clicks only the
    control and one option; never Submit, Next or anything outside the dropdown. The option chosen, or None."""
    fn = BINDING + "_fn."
    option = None
    try:
        frame.locator('[data-jh="%d"]' % i).click()
        option = _match_option(frame, i, answer)
        if option is None and frame.evaluate(fn + "widgetBox(%d)" % i) is True:
            box = frame.locator("[data-jh-box]")
            box.press_sequentially(answer[:MAX_TYPED_CHARS], delay=30)
            option = _match_option(frame, i, answer)
            if option is None:
                box.fill("")  # what was typed is not left in the field
        if option is not None:
            frame.locator('[data-jh-opt-pick="%d"]' % option[0]).click()  # a validated int, never the page's text
    finally:
        try:
            if frame.evaluate(fn + "widgetOpen(%d)" % i):
                frame.page.keyboard.press("Escape")  # every list the app opened is closed again, also when the pick failed
        except Error:
            pass
    if option is None:
        return None
    shown = frame.evaluate(fn + "widgetValue(%d)" % i)
    a, b = set(core.normalise(shown if isinstance(shown, str) else "").split()), set(core.normalise(option[1]).split())
    return option[1] if a and (a <= b or b <= a) else None  # Greenhouse shows "+44" for "United Kingdom +44"


def _match_option(frame, i, answer):
    """(k, text) of the open list's option the answer means, waiting up to WIDGET_WAIT_MS; None when no option matches."""
    end, last, same = time.monotonic() + WIDGET_WAIT_MS / 1000, None, 0
    while True:
        opts = frame.evaluate(BINDING + "_fn.widgetOptions(%d)" % i)
        opts = [o for o in opts if isinstance(o, dict) and type(o.get("k")) is int and isinstance(o.get("text"), str)] if isinstance(opts, list) else []
        texts = [o["text"] for o in opts]
        hit = core.map_option(answer, texts) if texts else None
        if hit is not None:
            return next((o["k"], o["text"]) for o in opts if o["text"] == hit)
        same = same + 1 if texts == last else 0
        if (texts and same >= 2) or time.monotonic() > end:
            return None  # the list stayed the same for a few polls without the answer, or never came
        last = texts
        frame.wait_for_timeout(200)


def _fill_pass(conn, slot, act=True):
    profile = db.get_profile(conn)
    answers = db.list_answers(conn)
    cv_name = db.cv_file_name()
    cv_path = db.cv_dir() / cv_name if cv_name else None
    cover = None  # built the first time a cover-letter box is seen, so a form without one never generates a letter
    page = slot.page
    url = page.url.split("#", 1)[0]
    if url != slot.url:  # a new page starts fresh
        slot.filled, slot.cleared, slot.url, slot.rebuilds = set(), set(), url, 0
    scans = []
    for frame in page.frames:
        try:
            scans.append((frame, frame.evaluate(BINDING + "_fn.scan()")))
        except Error:
            continue
    by_frame = [ds for _, ds in scans]
    pw = any(_pw(f) for f in page.frames)
    if slot.pw and not pw:
        slot.started = time.monotonic()  # the person left the login page: the no-form clock restarts (D-09)
    slot.pw = pw
    if not pw:
        if slot.apply_sig is not None:
            if slot.sig == slot.apply_sig:
                return  # still the page Apply was clicked on: never filled, D-09 gives the reason if nothing changes
            slot.apply_sig = None
        # This is the only click the app ever makes: never Submit, Next, Continue or Save, and Apply only on a page that may be
        # a listing, before anything on it is filled. The page script reports facts; _pick_apply decides.
        if act and not slot.clicked_apply and _apply_first(by_frame):
            try:
                k = _pick_apply(page.main_frame.evaluate(BINDING + "_fn.applyCandidates()"))
            except Error:
                k = None
            if k is not None:
                slot.clicked_apply = True
                slot.has_form = False
                slot.apply_sig, slot.apply_at = slot.sig, time.monotonic()
                slot.clicking = True
                try:
                    page.locator('[data-jh-apply="%d"]' % k).click()  # k is a validated int
                    page.wait_for_timeout(APPLY_WAIT_MS)
                except Error:
                    pass
                finally:
                    slot.clicking = False
                slot.sig, slot.next_sig_at = None, 0.0  # the next step re-scans the page Apply led to (D-05)
                _adopt(slot)
                return
    slot.has_form = _has_form(by_frame)
    if not slot.has_form:
        if pw:
            _login(conn, slot)
        return  # nothing filled; the job stays as it is and D-09 gives the reason later
    unfilled = []  # fields the app did not fill and the person has not
    now_filled = set()  # type: Set[str]
    replaced = False
    for frame, descs in scans:
        spec = []
        for d in sorted(descs, key=lambda d: d["kind"] == "widget"):  # dropdowns last: opening one changes the page
            if cover is None and d["empty"] and _is_cover(d):
                cover = db.cover_letter_text(conn, slot.job)
            p = plan_field(d, profile, answers, cv_path, cover)
            q = _question(d["label"])
            if d["empty"] and p["action"] in FILL_ACTIONS and q in slot.filled:
                # empty in the element that was filled = the person emptied it; recorded before any fill is decided. A new element
                # (the page rebuilt its form) was never filled, so it is filled again, a few times at most
                if d["marked"] or slot.rebuilds >= MAX_REBUILDS:
                    slot.cleared.add(q)
                else:
                    replaced = True
            if p["action"] == "skip":
                spec.append({"i": d["i"], "color": "settle", "state": None})
                now_filled.add(q)
                continue
            entry = {"i": d["i"], "color": "red", "state": None if (not act or q in slot.cleared) else "red"}
            if act and p["action"] in FILL_ACTIONS and q not in slot.cleared:
                try:
                    value = _act(frame, d, p)
                except Error:
                    value = None
                if value is not None:
                    # a dropdown option worded differently from the saved answer is amber too: a wrong pick is easy to miss
                    color = p["color"] or ("amber" if p["action"] == "pick" and core.normalise(value) != core.normalise(p["value"]) else None)
                    entry = {"i": d["i"], "color": color, "state": "amber" if color == "amber" else "ok", "filled": p["value"]}
                    now_filled.add(q)
                elif p["action"] == "pick":
                    slot.cleared.add(q)  # a dropdown that could not be picked is never opened again on this page
            if entry["color"] == "red":
                unfilled.append((d, p["cv_missing"]))
                if act and p["unanswered"] and q not in slot.counted:
                    db.record_unanswered(conn, q, d["options"], slot.job["id"])  # once per job per question (RESEARCH Pitfall 6)
                    slot.counted.add(q)
            spec.append(entry)
        if spec:
            try:
                frame.evaluate("s => window['%s_fn'].mark(s)" % BINDING, spec)
            except Error:
                pass
    slot.filled = now_filled
    slot.rebuilds += replaced
    if pw:
        _login(conn, slot)  # never ready on a login wall, whatever the field results (D-08)
        return
    # a hidden CV upload is rarely marked required, because a browser cannot point at it, so an empty one always needs the person
    needs = [(d, no_cv) for d, no_cv in unfilled if d["required"] or (d.get("hidden") and _is_cv(d))]
    if needs:
        others = [_display(d["label"]) for d, no_cv in needs if not no_cv][:3]
        parts = ([REASON_CV] if any(no_cv for d, no_cv in needs) else []) + ([", ".join(others)] if others else [])
        _set(conn, slot, "needs_input", "; ".join(parts))
    else:
        _set(conn, slot, "ready")


def _pw(frame):
    try:
        return frame.evaluate(BINDING + "_fn.hasPassword()") is True
    except Error:
        return False


def _login(conn, slot):
    if not (slot.status == "needs_input" and slot.reason == REASON_LOGIN):
        _set(conn, slot, "needs_input", REASON_LOGIN)


def _pick_apply(cands):
    """The click decision, checked in Python on what the page reported: the k of the first control that is an Apply control
    outside every form with no submit type, else None."""
    if not isinstance(cands, list):
        return None
    for c in cands:
        if not (isinstance(c, dict) and type(c.get("k")) is int and isinstance(c.get("owned"), bool)
                and all(isinstance(c.get(f), str) for f in ("text", "type", "frag"))):
            continue
        text = " ".join(c["text"].split())
        # a same-page anchor (#top, #apply) leads nowhere; a bare "#" with a script handler is kept
        if (APPLY_RE.fullmatch(text) and not APPLY_DENY_RE.search(text) and c["type"] != "submit" and not c["owned"]
                and len(c["frag"]) <= 1):
            return c["k"]
    return None


def _is_search(d):
    words = core.normalise((d["label"] or "") + " " + (d.get("name") or ""))
    return d.get("type") == "search" or re.search(r"\b(search|keywords?|location|postcode|post code|zip)\b", words) is not None


def _page_facts(by_frame):
    flat = [d for ds in by_frame for d in ds]
    n = sum(1 for d in flat if d["kind"] in ("text", "textarea", "select", "radio", "checkbox") and not _is_search(d))
    # a hidden upload never makes a page the form: on a listing it would stop the Apply click
    return any(d["kind"] == "file" and not d.get("hidden") for d in flat), n


# ponytail: page kind is a heuristic. Search boxes never count; a page with no file input and at most SMALL_PAGE_FIELDS other
# fields tries Apply first. A listing with 3+ non-search fields, or Apply wording outside APPLY_RE, counts as the form and is
# filled; the person clicks Apply and D-07 fills the real form.
def _has_form(by_frame):
    file_input, n = _page_facts(by_frame)
    return file_input or n >= 2


def _apply_first(by_frame):
    file_input, n = _page_facts(by_frame)
    return not file_input and n <= SMALL_PAGE_FIELDS


# ponytail: label and required detection are heuristics proven only on the fixtures; real ATS variety lands some jobs in
# needs_input (D-12/D-14 accept that)
# ponytail: Pitfall 7, several checkboxes sharing a name are treated as one widget
def plan_field(desc, profile, answers, cv_path=None, cover_text=None):
    def result(action, value=None, color=None, unanswered=False, cv_missing=False):
        return {"action": action, "value": value, "color": color, "unanswered": unanswered, "cv_missing": cv_missing}

    kind = desc["kind"]
    if not desc["empty"]:
        return result("skip")  # D-11: only empty fields are filled
    if kind == "widget":
        if not desc.get("dropdown"):
            return result("red")  # rich text, date pickers, multi-selects: the person's
        # a dropdown's options are known only once it is open: _pick matches the answer to them then
        hit = core.find_answer(_question(desc["label"]), answers)
        if hit:
            return result("pick", hit["answer"], None if hit["ratio"] == 1.0 else "amber")
        return result("red", unanswered=bool(desc["required"]))  # its choices are unknown, so the Questions box offers a text box
    if kind == "file":
        if _is_cv(desc):
            return result("upload", cv_path, None) if cv_path else result("red", cv_missing=True)  # D-17
        return result("red")  # a cover-letter file is never generated (D-16); any other file is the person's
    if _is_cover(desc):
        return result("fill", cover_text) if cover_text else result("red")
    if kind == "text":
        value = _profile_value(desc, profile)
        if value is not None:
            return result("fill", value)
    hit = core.find_answer(_question(desc["label"]), answers, desc["options"] or None)
    if hit:
        color = None if hit["ratio"] == 1.0 else "amber"  # D-13
        if kind == "select":
            return result("select", hit["option"], color)
        if kind in ("text", "textarea"):
            return result("fill", hit["answer"], color)
        if kind == "radio":
            return result("check", hit["option"], color)
        if kind == "checkbox":
            if hit["option"] == "Yes":
                return result("check", "Yes", color)
            if not desc["required"]:
                return result("skip")  # an optional box left unchecked counts as answered
            return result("red")  # a required box left unchecked is not filled (D-14)
    return result("red", unanswered=bool(desc["required"]) and kind in ("text", "textarea", "select", "radio", "checkbox"))


def _is_cover(desc):
    label = core.normalise(desc["label"])
    return desc["kind"] == "textarea" and ("cover letter" in label or "covering letter" in label)


def _is_cv(desc):
    words = core.normalise(desc["label"] + " " + (desc.get("name") or ""))
    return desc["kind"] == "file" and re.search(r"\bcv\b|r[eé]sum[eé]|curriculum", words) is not None


_AUTOCOMPLETE = {"given-name": "first", "family-name": "last", "name": "full", "email": "email", "tel": "phone"}


_OTHER_PERSON = ("referee", "reference", "manager", "supervisor", "emergency", "employer", "recruiter", "friend")


def _label_key(label):
    if any(w in label for w in ("first name", "given name", "forename")):
        return "first"
    if any(w in label for w in ("last name", "surname", "family name")):
        return "last"
    if label in ("name", "full name", "your name", "your full name"):
        return "full"
    if "email" in label or "e mail" in label:
        return "email"
    if any(w in label for w in ("phone", "mobile", "telephone")):
        return "phone"
    if "linkedin" in label:
        return "linkedin"
    return None


def _profile_value(desc, profile):
    if any(w in core.normalise(desc["label"]) for w in _OTHER_PERSON):
        return None  # "Referee email", "Manager's phone": someone else's details, never the applicant's own (even with type=email)
    words = (profile.get("name") or "").split()
    values = {"first": words[0] if words else "", "last": " ".join(words[1:]), "full": " ".join(words),
              "email": profile.get("email") or "", "phone": profile.get("phone") or "",
              "linkedin": profile.get("linkedin") or ""}
    key = next((_AUTOCOMPLETE[t] for t in (desc.get("autocomplete") or "").lower().split() if t in _AUTOCOMPLETE), None)
    key = key or {"email": "email", "tel": "phone"}.get(desc.get("type") or "") or _label_key(core.normalise(desc["label"]))
    return values.get(key) or None


def _question(label):
    return re.sub(r"\s*\brequired$", "", core.normalise(label))


def _display(label):
    label = re.sub(r"\s*(\*|\(required\))\s*$", "", label)
    return " ".join(label.split())[:60]


# --- the autofill thread: it only queues ticks to the one browser thread and never touches Playwright (FILL-01) ---

def _busy():
    if browser.signin_open():
        return False  # paused: _drain must not spin on a tick that returns at once; the loop wakes every IDLE_SECONDS and resumes by itself
    # a pending write back keeps ticks coming, so the row is never stranded in filling; a queued job alone does not (06 D-04)
    return bool(slots or _UNCLAIM or REQUESTS)


def _drain():
    global problem
    while _busy():
        try:
            browser.submit(tick).result(timeout=TICK_TIMEOUT_SECONDS)
        except browser.BrowserUnavailable as e:
            problem = str(e).split("\n")[0]  # also covers Playwright itself not starting, which never reaches _open_context
            log.warning("Autofill paused: %s", e)
            time.sleep(browser.START_RETRY_SECONDS)
            return
        except Exception:
            log.exception("Autofill tick failed")
            time.sleep(5)
            return


def _reopen_app():
    """The plain window closed, by a button or by the person: Job Helper's page comes back in the autofill window (Setup after a
    Google sign-in, which shows the step done; the Apply queue after page monitoring was off)."""
    global _reopen
    if not _reopen or browser.signin_open():
        return
    path, _reopen = _reopen, ""
    try:
        browser.submit(lambda pw: open_app(pw, app_url, path)).result(timeout=TICK_TIMEOUT_SECONDS)
    except Exception:
        log.exception("Could not reopen Job Helper's page in its window")
        webbrowser.open(app_url)


def _loop():
    while True:
        WAKE.wait(IDLE_SECONDS)
        WAKE.clear()
        try:
            _reopen_app()
            _drain()
        except Exception:  # e.g. a locked database in _busy: the thread must outlive it, or autofill stops until restart
            log.exception("Autofill loop error")
            time.sleep(5)


def start():
    global _thread
    with closing(db.connect()) as conn:
        n = db.reset_fill(conn)  # 06 D-03: jobs left mid-fill become Waiting and nothing reopens them; here, not in init_db
    if n:
        log.info("Put %d unfinished application(s) back in the queue", n)
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, name="autofill", daemon=True)
        _thread.start()
