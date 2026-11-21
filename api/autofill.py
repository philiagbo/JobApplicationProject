import logging
import re
import secrets
import threading
import time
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
FILL_ACTIONS = ("fill", "select", "upload", "check")  # actions that put a value in a field (a person's clear is remembered for these)
IDLE_SECONDS = 2  # the autofill thread polls the queue this often when nothing woke it
TICK_TIMEOUT_SECONDS = 120
REQUEUE_COOLDOWN_SECONDS = 600  # a job put back (closed tab, failed open) is not reopened for this long (D-03)

WAKE = threading.Event()  # set when a job is queued, so the window does not wait out the poll
_thread = None  # type: Optional[threading.Thread]

# All of this is owned by the browser thread.
ctx = None
slots = {}  # type: Dict[int, Slot]
PAGES = {}  # type: Dict[object, Slot]
_ctx_closed = []  # type: List[bool]
COOLDOWN = {}  # type: Dict[int, float]  # job id -> monotonic time it was put back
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


def _open_context(pw):
    profile = db.cv_dir() / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    c = browser.launch_visible(pw, profile, headless=HEADLESS)
    c.set_default_timeout(DEFAULT_TIMEOUT_MS)
    c.add_init_script(script=JS)
    # handlers only record: calling Playwright from one deadlocks (RESEARCH Pitfall 1), and it must be a Python function
    c.on("close", lambda _c: _ctx_closed.append(True))
    return c


def tick(pw):
    """One short unit of work on the browser thread: open the window if needed, claim jobs, step every tab."""
    global ctx
    conn = db.connect()
    try:
        _lost_context(conn)
        _unclaim(conn)
        if ctx is None:
            if not slots and db.next_queued_id(conn, _cooling()) is None:
                return  # idle: no window, Playwright untouched
            ctx = _open_context(pw)  # BrowserUnavailable stops here, before any job is claimed
        live = [p for p in ctx.pages if not p.is_closed()]
        try:
            if live:
                live[0].wait_for_timeout(PUMP_MS)  # page events are only delivered inside a Playwright call
            else:
                ctx.cookies()  # same, and raises when the window is gone
        except Error:
            if not live:
                _ctx_closed.append(True)
        if _lost_context(conn):
            return  # the next tick opens a new window if jobs are waiting
        _reap(conn)
        _start(conn)
        for slot in list(slots.values()):
            try:
                _step(conn, slot)
            except Exception:  # one tab never stops the others; the pass is retried
                log.exception("Autofill step failed for job %s", slot.job["id"])
                slot.sig = None
    finally:
        conn.close()


def _lost_context(conn):
    """The person closed the whole window: every unfinished job goes back to queued (D-03)."""
    global ctx
    if not _ctx_closed:
        return False
    for slot in list(slots.values()):
        _drop(slot) if slot.done else _requeue(conn, slot)
    ctx = None
    _ctx_closed.clear()
    return True


def _cooling():
    # ponytail: the cooldown lives in memory, so a restart clears it (a restart resets jobs to queued anyway, D-27)
    now = time.monotonic()
    for job_id in [i for i, t in COOLDOWN.items() if now - t >= REQUEUE_COOLDOWN_SECONDS]:
        del COOLDOWN[job_id]
    return set(COOLDOWN)


def _drop(slot):
    slots.pop(slot.job["id"], None)
    PAGES.pop(slot.page, None)


def _requeue(conn, slot):
    db.fill_set(conn, slot.job["id"], "queued")
    COOLDOWN[slot.job["id"]] = time.monotonic()
    _drop(slot)


def _close(slot):
    try:
        slot.page.close()
    except Error:
        pass
    _drop(slot)


def _reap(conn):
    for slot in list(slots.values()):
        if slot.page.is_closed():  # the person closed the tab before Submit
            _drop(slot) if slot.done else _requeue(conn, slot)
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


def _start(conn):
    cap = db.get_settings(conn)["autofill_tabs"]  # read every tick, so a settings change applies live
    while len(slots) < cap:
        job = db.claim_next(conn, _cooling())
        if job is None:
            return
        try:
            _open_slot(conn, job)
        except Exception:
            log.exception("Could not open a tab for job %s", job["id"])
            slot = slots.pop(job["id"], None)
            if slot is not None:
                PAGES.pop(slot.page, None)
                try:
                    slot.page.close()
                except Error:
                    pass
            _UNCLAIM.add(job["id"])
            COOLDOWN[job["id"]] = time.monotonic()  # before the write back, so the cooldown holds even when it raises
            _unclaim(conn)  # an exception from here leaves the id in _UNCLAIM for the next tick
            return


def _unclaim(conn):
    for job_id in list(_UNCLAIM):
        db.fill_set(conn, job_id, "queued")  # guarded: only a row still filling, ready or needs_input changes
        _UNCLAIM.discard(job_id)


def _open_slot(conn, job):
    if not core.http_url(job["url"]):
        db.fill_set(conn, job["id"], "needs_input", REASON_BAD_URL)
        return
    page = next((p for p in ctx.pages if not p.is_closed() and p.url == "about:blank" and p not in PAGES), None) or ctx.new_page()
    slot = Slot(job, page)
    slots[job["id"]] = slot
    PAGES[page] = slot
    try:
        page.goto(job["url"], wait_until="domcontentloaded", timeout=browser.GOTO_TIMEOUT_MS)
    except Error:  # the tab stays open: the signature loop fills the form if the person reloads it
        _set(conn, slot, "needs_input", REASON_NO_LOAD)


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
    now = time.monotonic()
    if slot.done or now < slot.next_sig_at:
        return
    slot.next_sig_at = now + SIG_SECONDS
    structure, empties = _signature(slot)
    cv = db.cv_file_name()
    if structure != slot.sig or cv != slot.cv:  # a new page, new fields or a new stored CV: fill what is empty (D-07, D-17)
        slot.sig, slot.cv = structure, cv  # the CV stays out of sig: it is the page's own structure
        _fill_pass(conn, slot)
        slot.empties = _signature(slot)[1]  # after the fills, so only the person's edits count as changes
    elif empties != slot.empties:  # the person filled or cleared a field: re-plan, fill nothing (D-14, D-11)
        slot.empties = empties
        _fill_pass(conn, slot, act=False)


def _act(frame, d, p):
    sel = '[data-jh="%d"]' % d["i"]  # fields are only ever addressed by the integer tag the scan set (T-05-06)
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


def _fill_pass(conn, slot, act=True):
    profile = db.get_profile(conn)
    answers = db.list_answers(conn)
    cv_name = db.cv_file_name()
    cv_path = db.cv_dir() / cv_name if cv_name else None
    cover = None  # built the first time a cover-letter box is seen, so a form without one never generates a letter
    page = slot.page
    url = page.url.split("#", 1)[0]
    if url != slot.url:  # a new page starts fresh
        slot.filled, slot.cleared, slot.url = set(), set(), url
    seen = False
    unfilled = []  # fields the app did not fill and the person has not
    now_filled = set()  # type: Set[str]
    for frame in page.frames:
        try:
            descs = frame.evaluate(BINDING + "_fn.scan()")
        except Error:
            continue
        spec = []
        for d in descs:
            seen = True
            if cover is None and d["empty"] and _is_cover(d):
                cover = db.cover_letter_text(conn, slot.job)
            p = plan_field(d, profile, answers, cv_path, cover)
            q = _question(d["label"])
            if d["empty"] and p["action"] in FILL_ACTIONS and q in slot.filled:
                slot.cleared.add(q)  # the person emptied it; recorded before any fill is decided
            if p["action"] == "skip":
                spec.append({"i": d["i"], "color": "settle", "state": None})
                now_filled.add(q)
                continue
            entry = {"i": d["i"], "color": "red", "state": None if (not act or q in slot.cleared) else "red"}
            if act and p["action"] in FILL_ACTIONS and q not in slot.cleared:
                try:
                    _act(frame, d, p)
                    entry = {"i": d["i"], "color": p["color"], "state": "amber" if p["color"] == "amber" else "ok",
                             "filled": p["value"]}
                    now_filled.add(q)
                except Error:
                    pass
            if entry["color"] == "red":
                unfilled.append((d, p["cv_missing"]))
                if act and p["unanswered"] and q not in slot.counted:
                    db.record_unanswered(conn, q)  # once per job per question (RESEARCH Pitfall 6)
                    slot.counted.add(q)
            spec.append(entry)
        if spec:
            try:
                frame.evaluate("s => window['%s_fn'].mark(s)" % BINDING, spec)
            except Error:
                pass
    if not seen:
        return  # no field anywhere: the job stays as it is
    slot.filled = now_filled
    needs = [(d, no_cv) for d, no_cv in unfilled if d["required"]]
    if needs:
        others = [_display(d["label"]) for d, no_cv in needs if not no_cv][:3]
        parts = ([REASON_CV] if any(no_cv for d, no_cv in needs) else []) + ([", ".join(others)] if others else [])
        _set(conn, slot, "needs_input", "; ".join(parts))
    else:
        _set(conn, slot, "ready")


# ponytail: label and required detection are heuristics proven only on the fixtures; real ATS variety lands some jobs in
# needs_input (D-12/D-14 accept that)
# ponytail: D-12, native fields only; custom comboboxes need per-ATS code, add a Workday or React-Select handler if too many
# jobs land in needs_input
# ponytail: Pitfall 7, several checkboxes sharing a name are treated as one widget
def plan_field(desc, profile, answers, cv_path=None, cover_text=None):
    def result(action, value=None, color=None, unanswered=False, cv_missing=False):
        return {"action": action, "value": value, "color": color, "unanswered": unanswered, "cv_missing": cv_missing}

    kind = desc["kind"]
    if not desc["empty"]:
        return result("skip")  # D-11: only empty fields are filled
    if kind == "widget":
        return result("red")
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
    if slots or _UNCLAIM:  # a pending write back keeps ticks coming, so the row is never stranded in filling
        return True
    with closing(db.connect()) as conn:
        return db.next_queued_id(conn, _cooling()) is not None


def _drain():
    while _busy():
        try:
            browser.submit(tick).result(timeout=TICK_TIMEOUT_SECONDS)
        except browser.BrowserUnavailable as e:
            log.warning("Autofill paused: %s", e)
            time.sleep(browser.START_RETRY_SECONDS)
            return
        except Exception:
            log.exception("Autofill tick failed")
            time.sleep(5)
            return


def _loop():
    while True:
        WAKE.wait(IDLE_SECONDS)
        WAKE.clear()
        _drain()


def start():
    global _thread
    with closing(db.connect()) as conn:
        n = db.reset_fill(conn)  # D-27: here, not in init_db, which tests and imports call repeatedly
    if n:
        log.info("Put %d unfinished application(s) back in the queue", n)
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, name="autofill", daemon=True)
        _thread.start()
