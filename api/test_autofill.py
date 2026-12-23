import atexit
import collections
import contextlib
import http.server
import itertools
import logging
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app  # noqa: E402
import autofill  # noqa: E402
import browser  # noqa: E402
import core  # noqa: E402
import db  # noqa: E402
import setup_state  # noqa: E402

core.ALLOW_PRIVATE_HOSTS = True  # the fixture server is on loopback
autofill.HEADLESS = True
autofill.SIG_SECONDS = 0.2  # a re-plan follows each edit within a tick or two; the scheduler subprocess keeps the default

LAUNCHED = []  # (process, profile folder) of every headless browser started here


def _tracking_popen(args, **kw):
    proc = subprocess.Popen(args, **kw)
    if "--headless=new" in args:  # never the --demo window
        LAUNCHED.append((proc, next(a.split("=", 1)[1] for a in args if a.startswith("--user-data-dir="))))
    return proc


@atexit.register
def close_launched():
    """A failed or stopped run skips teardown_module, and a browser nobody quits outlives Python with its profile on disk."""
    # ponytail: SIGKILL runs no exit handlers, so a force-killed run still leaves its browser; a watchdog process if that matters
    for proc, profile in LAUNCHED:
        proc.kill()  # does nothing when it has already quit
        proc.wait()
        shutil.rmtree(profile, ignore_errors=True)


signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # by default SIGTERM skips atexit
browser.subprocess = types.SimpleNamespace(**dict(vars(subprocess), Popen=_tracking_popen))  # everything else is the real module

PAGES = {}  # path -> html
REDIRECTS = {}  # path -> where the server sends the browser (302)
COUNTS = collections.Counter()  # path or "POST path" -> requests seen


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, body):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        COUNTS[path] += 1
        if path in REDIRECTS:
            self.send_response(302)
            self.send_header("Location", REDIRECTS[path])
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif path in PAGES:
            self._send(PAGES[path])
        else:
            self.send_error(404)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        COUNTS["POST " + path] += 1
        self._send(PAGES.get(path, "<html><body>Thanks</body></html>"))

    def log_message(self, *args):
        pass


_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=_server.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % _server.server_address[1]


def serve(path, body):
    PAGES[path] = body
    return BASE + path


serve("/simple", """<html><body><form method="post" action="/post">
<label for="fn">First name *</label><input id="fn" name="first" required>
<label for="ln">Last name</label><input id="ln" name="last">
<label for="em">Email *</label><input id="em" name="email" type="email" required>
<label for="ph">Phone</label><input id="ph" name="phone" type="tel">
<button type="submit">Submit application</button></form></body></html>""")

serve("/edit", """<html><body><form method="post" action="/post">
<label for="fn">First name *</label><input id="fn" name="first" required>
<label for="ln">Last name</label><input id="ln" name="last">
<label for="em">Email *</label><input id="em" name="email" type="email" required>
<label for="mo">Mobile</label><input id="mo" name="mobile" type="number">
<button type="submit">Submit application</button></form></body></html>""")

serve("/rules", """<html><body><form method="post" action="/post">
<label for="em">Email *</label><input id="em" name="email" type="email" required value="keep@site.example">
<input type="hidden" name="tok" value="keep">
<fieldset><legend>Are you willing to relocate?</legend>
<label><input type="radio" name="reloc" value="y"> Yes</label><label><input type="radio" name="reloc" value="n"> No</label></fieldset>
<label><input type="checkbox" name="agree"> I agree to be contacted</label>
<div id="country" role="combobox" aria-label="Country" aria-required="true" tabindex="0">Select a country</div>
<div id="summary" contenteditable="true" aria-label="Summary"></div>
<label for="clf">Cover letter (file)</label><input id="clf" name="clf" type="file">
<iframe id="fr" src="http://localhost:%d/frame" width="400" height="200"></iframe>
</form></body></html>""" % _server.server_address[1])

serve("/frame", """<html><body><label for="np">What is your notice period? *</label><input id="np" name="np" required></body></html>""")

serve("/secret", """<html><body><form method="post" action="/post">
<label for="n">Full name</label><input id="n" name="n">
<label for="pw">Password</label><input id="pw" name="pw" type="password">
<input type="hidden" name="h" value="keep"></form></body></html>""")

serve("/empty", "<html><body><p>Nothing to fill here.</p><p>Really nothing.</p></body></html>")

serve("/many", """<html><body><form method="post" action="/post">%s<button type="submit">Submit application</button></form></body></html>"""
      % "".join('<label for="q%d">Q%d</label><input id="q%d" name="q%d" required>' % (i, i, i, i) for i in range(1, 5)))

for _name in ("form_a", "form_b", "form_widgets"):
    serve("/" + _name, (Path(__file__).parent / "tests" / (_name + ".html")).read_text(encoding="utf-8"))

serve("/board", PAGES["/form_b"])  # a job board's page: the Form B markup stands in for it

serve("/board_popup", """<html><body><h1>Data Analyst at Acme</h1>
<a id="employer" href="/form_b" target="_blank">Apply on company site</a>
<a id="other_board" href="http://localhost:%d/form_b" target="_blank">See similar jobs</a>
<button id="blank" onclick="window.open('about:blank')">Share</button></body></html>""" % _server.server_address[1])

PORT = _server.server_address[1]


def host(name):
    """A loopback name for a site the app must leave alone; stand_ins() makes it a board or a sign-in host."""
    return "http://%s.localhost:%d" % (name, PORT)


# the board's page (served on board.localhost): its links go to the employer, through a 302, to another board and to a Google sign-in
serve("/board_same", """<html><body><h1>Data Analyst at Acme</h1>
<a id="employer" href="%s/form_b">Apply on company site</a><a id="land" href="/land">Apply via the board's redirect</a>
<a id="nothing" href="%s/nothing">Read about the company</a><a id="other" href="%s/board_same">Similar jobs</a>
<a id="signin" href="%s/form_b">Continue with Google</a></body></html>""" % (BASE, BASE, host("board2"), host("signin")))
REDIRECTS["/land"] = BASE + "/form_b"

# an employer's page that sends the person to a Google sign-in, in the same tab or in a popup
serve("/signin_same", """<html><body><h1>Engineer at Acme</h1><p>Sign in to apply.</p>
<a id="google" href="%s/form_b">Sign in with Google</a></body></html>""" % host("signin"))
serve("/signin_popup", """<html><body><h1>Engineer at Acme</h1><p>Sign in to apply.</p>
<a id="google" href="%s/form_b" target="_blank">Sign in with Google</a><a id="employer" href="/form_b" target="_blank">Continue</a></body></html>""" % host("signin"))
serve("/listing_signin", """<html><body><h1>Engineer at Acme</h1><a href="%s/form_b" target="_blank">Apply now</a></body></html>""" % host("signin"))

# a form the page throws away and builds again (server-rendered React does this about a second after load); rebuild(true) keeps the typed values
_REBUILD = """<html><body><div id="host"><form method="post" action="/post">
<label for="fn">First name *</label><input id="fn" name="first" required>
<label for="ln">Last name</label><input id="ln" name="last">
<label for="em">Email *</label><input id="em" name="email" type="email" required>
<label for="ph">Phone</label><input id="ph" name="phone" type="tel">
<button type="submit">Submit application</button></form></div>
<script>
var html = document.getElementById("host").innerHTML;
window.rebuilds = 0; window.inputs = 0;
document.addEventListener("input", function () { window.inputs++; }, true);
function rebuild(keep) {
  var old = {};
  document.querySelectorAll("input").forEach(function (e) { old[e.id] = e.value; });
  document.getElementById("host").innerHTML = html;
  if (keep) document.querySelectorAll("input").forEach(function (e) { e.value = old[e.id]; });
  window.rebuilds++;
}
%s</script></body></html>"""
serve("/rebuild", _REBUILD % "")
# labels the app does not know: only the standard autocomplete hints say what the boxes are
serve("/hints", """<form><label for=a>Known as</label><input id=a autocomplete="given-name"><label for=b>Clan</label><input id=b autocomplete="family-name">
<label for=c>Reach me at</label><input id=c autocomplete="work email"><label for=d>Best number</label><input id=d autocomplete="tel">
<button>Submit application</button></form>""")
serve("/rebuild_auto", _REBUILD % "setTimeout(function () { rebuild(false); }, 1200);")

serve("/listing", """<html><body><h1>Data Analyst at Acme</h1><p>Great job.</p><label for="q">Search jobs</label><input id="q" name="q">
<a href="/form_b">Apply now</a></body></html>""")

serve("/listing_search", """<html><body><h1>Data Analyst</h1><form method="get" action="/jobs">
<label for="k">Keywords</label><input id="k" name="k" type="search"><label for="l">Location</label><input id="l" name="l">
<button type="submit">Search</button></form><a href="/form_b">Apply now</a></body></html>""")

serve("/listing_news", """<html><body><h1>Data Analyst</h1><form method="post" action="/subscribe">
<label for="nn">Name</label><input id="nn" name="nn"><label for="ne">Email</label><input id="ne" name="ne">
<button type="submit">Subscribe</button></form><a href="/form_b">Apply now</a></body></html>""")

serve("/listing_popup", """<html><body><h1>Data Analyst</h1><a href="/form_b" target="_blank">Apply now</a></body></html>""")

serve("/listing_popup_slow", """<html><body><h1>Data Analyst</h1>
<button onclick="setTimeout(function () { window.open('/form_b') }, 2500)">Apply now</button></body></html>""")

serve("/board_emp", """<html><body><h1>Engineer at Acme</h1><a id="employer" href="/emp_listing" target="_blank">Apply on company site</a></body></html>""")

serve("/emp_listing", """<html><body><h1>Engineer</h1><p>About the role.</p><a id="go" href="/sf_job" target="_blank">Apply now</a></body></html>""")

serve("/sf_job", """<html><body><h1>Engineer</h1><p>Sign in or create an account to apply.</p>
<button id="share" onclick="window.open('about:blank')">Share</button><a id="in" href="/form_b" target="_blank">Create an account</a></body></html>""")

serve("/signin_sso", """<html><body><form method="post" action="/post"><label for="e">Email</label><input id="e" name="e" type="email">
<label for="p">Password</label><input id="p" name="p" type="password"></form><a id="sso" href="/form_b" target="_blank">Sign in with Acme ID</a></body></html>""")

serve("/sso_only", """<html><body><h1>Engineer</h1><p>Sign in to apply.</p>
<a id="sso" href="/signin" target="_blank">Sign in with Acme ID</a></body></html>""")

serve("/form_terms", PAGES["/simple"].replace("</form>", '</form><a id="terms" href="/nothing" target="_blank">Terms</a>'))

serve("/login", """<html><body><form method="post" action="/post"><label for="e">Email</label><input id="e" name="e" type="email">
<label for="p">Password</label><input id="p" name="p" type="password"><label><input type="checkbox" name="rm"> Remember me</label>
<button type="submit">Log in</button></form></body></html>""")

serve("/signin", """<html><body><form method="post" action="/post"><label for="u">Username</label><input id="u" name="u">
<label for="p">Password</label><input id="p" name="p" type="password"><button type="submit">Sign in</button></form></body></html>""")

serve("/nothing", "<html><body><p>Nothing to apply for here.</p></body></html>")

serve("/step1", """<html><body><form method="post" action="/step2">
<label for="fn">Full name *</label><input id="fn" name="fn" required><label for="em">Email *</label><input id="em" name="em" type="email" required>
<button type="submit">Next</button></form></body></html>""")

serve("/step2", """<html><body><form method="post" action="/post">
<label for="visa">Will you require visa sponsorship? *</label>
<select id="visa" name="visa" required><option value="">Select...</option><option>Yes</option><option>No</option></select>
<label for="ph">Phone</label><input id="ph" name="phone" type="tel"><button type="submit">Submit application</button></form></body></html>""")

serve("/apply_in_form", """<html><body><form method="post" action="/post"><label for="e">Email</label><input id="e" name="e" type="email">
<button type="submit">Apply</button></form></body></html>""")

serve("/form_apply_button", """<html><body><form method="post" action="/post">
<label for="fn">Full name *</label><input id="fn" name="fn" required><label for="em">Email *</label><input id="em" name="em" type="email" required>
<button type="submit">Apply</button></form></body></html>""")

serve("/listing_deny", """<html><body><button>Apply and send CV</button><a href="/form_b">Save job</a></body></html>""")

serve("/listing_twice", """<html><body><a href="/listing_again">Apply</a></body></html>""")

serve("/listing_again", """<html><body><a href="/form_b">Apply now</a></body></html>""")

serve("/listing_submit_type", """<html><body><button type="submit" onclick="location.href='/form_b'">Apply now</button></body></html>""")

serve("/spa_listing", """<html><body><button onclick="location.href='/form_b'">Apply now</button></body></html>""")

serve("/spa", """<html><body><label for="n">Full name</label><input id="n" name="n"><label for="e">Email</label><input id="e" name="e" type="email">
<button>Next</button><a href="#top">Apply</a><button>Send application</button></body></html>""")

serve("/apply_outside", """<html><body><label for="f">First name</label><input id="f" name="f"><label for="l">Last name</label><input id="l" name="l">
<label for="e">Email</label><input id="e" name="e" type="email"><button>Apply and send CV</button><button>Send me job alerts</button>
<button onclick="location.href='/form_b'">Apply now</button></body></html>""")

# the CV input is hidden: #up behind a button in a drop zone, #resume behind its own label; #later sits in a step not shown yet
serve("/hidden_cv", """<html><body><form method="post" action="/post">
<label for="fn">First name *</label><input id="fn" name="first" required><label for="em">Email *</label><input id="em" name="email" type="email" required>
<label for="ln">Last name</label><input id="ln" name="last">
<div id="zone"><input id="up" name="cv_upload" type="file" style="display:none"><button type="button">Attach</button></div>
<label id="face" for="resume">Attach</label><input id="resume" type="file" hidden>
<div style="display:none"><input id="later" name="cv_again" type="file" required></div>
<button type="submit">Submit application</button></form></body></html>""")

serve("/listing_hidden_cv", """<html><body><h1>Data Analyst at Acme</h1><div><input name="cv" type="file" hidden><button>Upload CV for alerts</button></div>
<a href="/form_b">Apply now</a></body></html>""")

LIVE = {"state": None, "ran": False}
_urls = itertools.count(1)


def reset_autofill(pw):
    for page in list(autofill.PAGES):
        try:
            page.close()
        except autofill.Error:
            pass
    autofill.slots.clear()
    autofill.PAGES.clear()
    autofill._ctx_closed.clear()
    autofill._UNCLAIM.clear()
    autofill.NEW_PAGES.clear()


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    autofill.REQUESTS.clear()  # job ids repeat across temp databases
    COUNTS.clear()
    core.ALLOW_PRIVATE_HOSTS = True
    if LIVE["state"]:
        browser.submit(reset_autofill).result(30)  # one shared context across tests; only a test that closes it relaunches it


def live():
    """True when a real Edge or Chrome can be driven; the first call opens the shared context."""
    if LIVE["state"] is None:
        def open_context(pw):
            if autofill.ctx is None:
                autofill.ctx = autofill._open_context(pw)
        try:
            browser.submit(open_context).result(60)
            LIVE["state"] = True
        except browser.BrowserUnavailable as e:
            print("live browser: skipped (%s)" % e)
            LIVE["state"] = False
    LIVE["ran"] = LIVE["ran"] or LIVE["state"]
    return LIVE["state"]


def quit_browser(ctx):
    """Quit the browser like the person closing it: over CDP a disconnect alone leaves it running."""
    browser.submit(lambda pw: ctx.browser.new_browser_cdp_session().send("Browser.close")).result(30)


def teardown_module():
    if LIVE["state"] and autofill.ctx is not None:
        try:
            quit_browser(autofill.ctx)
        except autofill.Error:
            pass  # already gone


def ticks(until, timeout=20):
    end = time.monotonic() + timeout
    while True:
        browser.submit(autofill.tick).result(60)
        if until():
            return
        if time.monotonic() > end:
            raise AssertionError("timed out waiting for: " + getattr(until, "__name__", "condition"))


def on_page(job_id, fn):
    return browser.submit(lambda pw: fn(autofill.slots[job_id].page)).result(30)


def add_job(path, **cols):
    job = {"url": BASE + path + "?n=%d" % next(_urls), "source": "remotive", "title": "Data Analyst", "company": "Acme",
           "location": "London", "salary": "", "description": "analyse data", "job_type": None, "remote": None}
    score = cols.pop("score", None)
    job.update(cols)
    with contextlib.closing(db.connect()) as conn:
        assert db.insert_jobs(conn, [job], db.get_settings(conn)) == 1
        job_id = conn.execute("SELECT id FROM jobs WHERE url = ?", (job["url"],)).fetchone()["id"]
        if score is not None:
            with conn:
                conn.execute("UPDATE jobs SET score = ? WHERE id = ?", (score, job_id))
    return job_id


def get(job_id):
    with contextlib.closing(db.connect()) as conn:
        return db.get_job(conn, job_id)


def save_profile(**fields):
    with contextlib.closing(db.connect()) as conn:
        db.save_profile(conn, fields or {"name": "Ada Lovelace", "email": "ada@example.com", "phone": "07700 900123"})


def seed_applicant():
    """After fresh(): the profile, a stored CV and the saved visa answer that Form B and the step pages need."""
    save_profile()
    db.store_cv(b"%PDF-1.4 test", "pdf")
    r = app.app.test_client().post("/api/answers", json={"question": "Do you require visa sponsorship?", "answer": "No"})
    assert r.status_code in (200, 201), r.get_json()


def url_path(job_id):
    return urlsplit(on_page(job_id, lambda p: p.url)).path


@contextlib.contextmanager
def patched(obj, name, value):
    old = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, old)


def raises(exc, fn, *args):
    try:
        fn(*args)
    except exc:
        return
    raise AssertionError("%s not raised" % exc.__name__)


class FakeProc:
    """Stands for the sign-in window's process; code = 0 is the person closing the window."""
    code = None

    def poll(self):
        return self.code


class FakeCtx:
    """Stands for a Playwright context: its browser is itself, close() counts and may fail like a dead connection."""
    def __init__(self, fail=False):
        self.browser, self.closed, self.fail = self, 0, fail

    def close(self):
        self.closed += 1
        if self.fail:
            raise autofill.Error("gone")


def test_closed_signal_belongs_to_its_window():
    fresh()
    old = autofill.ctx
    try:
        with contextlib.closing(db.connect()) as conn, unit():
            gone, here = FakeCtx(), FakeCtx()
            autofill.ctx = here
            slot, _ = unit_slot()
            autofill._ctx_closed[:] = [gone, gone]  # an old window's late close plus disconnect
            assert not autofill._lost_context(conn) and not autofill._ctx_closed
            assert autofill.ctx is here and slot.job["id"] in autofill.slots and statuses()[slot.job["id"]] == "filling"
            assert here.closed == 0 and gone.closed == 0
            autofill.ctx = None
            autofill._ctx_closed[:] = [gone]
            assert not autofill._lost_context(conn) and not autofill._ctx_closed  # no connection held, not its signal
            autofill.ctx = here
            second, _ = unit_slot()
            second.done = True
            autofill._ctx_closed[:] = [gone, here, here]
            assert autofill._lost_context(conn)
            assert statuses()[slot.job["id"]] == "queued" and statuses()[second.job["id"]] == "filling"
            assert not autofill.slots and autofill.ctx is None and not autofill._ctx_closed
            assert here.closed == 1, here.closed
            sick = FakeCtx(fail=True)
            autofill.ctx = sick
            third, _ = unit_slot()
            autofill._ctx_closed[:] = [sick]
            assert autofill._lost_context(conn) and autofill.ctx is None and sick.closed == 1
            assert statuses()[third.job["id"]] == "queued"
            fourth, _ = unit_slot()
            autofill._ctx_closed[:] = [None]  # what _plain_window records when the app held no connection
            assert autofill._lost_context(conn) and statuses()[fourth.job["id"]] == "queued" and not autofill.slots
    finally:
        autofill.ctx = old
        autofill._ctx_closed.clear()


def test_tracer_queue_to_ready():
    fresh()
    if not live():
        return
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123")
    job_id = add_job("/simple")
    c = app.app.test_client()
    assert c.post("/api/jobs/%d/queue" % job_id).status_code == 200

    def ready():
        return job_id in [j["id"] for j in c.get("/api/jobs?status=ready").get_json()]

    ticks(ready)
    got = [j for j in c.get("/api/jobs?status=ready").get_json() if j["id"] == job_id][0]
    assert got["fill_reason"] == ""
    values = on_page(job_id, lambda p: [p.input_value(s) for s in ("#fn", "#ln", "#em", "#ph")])
    assert values == ["Ada", "Lovelace", "ada@example.com", "07700 900123"], values
    assert COUNTS["POST /post"] == 0  # nothing submitted


def statuses():
    with contextlib.closing(db.connect()) as conn:
        return {r["id"]: r["status"] for r in conn.execute("SELECT id, status FROM jobs")}


def set_status_sql(job_id, status, reason=""):
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET status = ?, fill_reason = ? WHERE id = ?", (status, reason, job_id))


def queue(client, *job_ids):
    for job_id in job_ids:
        assert client.post("/api/jobs/%d/queue" % job_id).status_code == 200


def run_child(code, **env):
    folder = tempfile.mkdtemp()
    full = dict(os.environ, JOBHELPER_DB=os.path.join(folder, "child.db"), JH_BASE=BASE,
                JH_API=os.path.dirname(os.path.abspath(__file__)), **env)
    try:
        return subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, timeout=120)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


SCHEDULER_CHILD = """
import contextlib, os, sys, threading, time
sys.path.insert(0, os.environ["JH_API"])
import app, autofill, browser, core, db
core.ALLOW_PRIVATE_HOSTS = True
autofill.HEADLESS = True
with contextlib.closing(db.connect()) as conn:
    db.save_profile(conn, {"name": "Ada Lovelace", "email": "ada@example.com"})
    db.insert_jobs(conn, [{"url": os.environ["JH_BASE"] + "/simple", "source": "remotive", "title": "T", "company": "A",
                           "location": "", "salary": "", "description": "d", "job_type": None, "remote": None}], db.get_settings(conn))
c = app.app.test_client()
assert c.post("/api/jobs/1/queue").status_code == 200
autofill.start()
end = time.monotonic() + 40
while time.monotonic() < end:
    with contextlib.closing(db.connect()) as conn:
        if db.get_job(conn, 1)["status"] == "ready":
            print("scheduler: ready")
            print("thread:", any(t.name == "autofill" and t.is_alive() for t in threading.enumerate()))
            sys.stdout.flush()
            browser.submit(lambda pw: autofill.ctx.browser.new_browser_cdp_session().send("Browser.close")).result(30)
            os._exit(0)
    time.sleep(0.2)
sys.stdout.flush()
try:
    if autofill.ctx is not None:
        browser.submit(lambda pw: autofill.ctx.browser.new_browser_cdp_session().send("Browser.close")).result(30)
finally:
    os._exit(1)
"""

IMPORT_CHILD = """
import os, sys, threading
sys.path.insert(0, os.environ["JH_API"])
import app, autofill
print("autofill thread:", any(t.name == "autofill" for t in threading.enumerate()), "ctx:", autofill.ctx)
"""


def test_scheduler_fills_on_its_own():
    fresh()
    if not live():
        return
    r = run_child(SCHEDULER_CHILD)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "scheduler: ready" in r.stdout and "thread: True" in r.stdout, r.stdout


def test_cap_setting_validation():
    fresh()
    c = app.app.test_client()
    assert c.get("/api/settings").get_json()["autofill_tabs"] == 5
    for value, message in ((0, "autofill_tabs must be at least 1"), (11, "autofill_tabs must be at most 10"),
                           (2.5, "autofill_tabs must be a whole number"), (True, "autofill_tabs must be a whole number"),
                           ("3", "autofill_tabs must be a whole number")):
        r = c.put("/api/settings", json={"autofill_tabs": value})
        assert r.status_code == 400 and r.get_json()["error"] == message, (value, r.get_json())
    for value in (1, 10):
        assert c.put("/api/settings", json={"autofill_tabs": value}).status_code == 200
        assert c.get("/api/settings").get_json()["autofill_tabs"] == value


def test_claim_job_guard():
    fresh()
    c = app.app.test_client()
    with contextlib.closing(db.connect()) as conn:
        for st in db.QUEUE_STATUSES + ("new", "dismissed", "applied", "skipped"):
            i = add_job("/simple")
            set_status_sql(i, st, "x" if st == "needs_input" else "")
            with conn:
                conn.execute("UPDATE jobs SET status_changed_at = '2000-01-01 00:00:00' WHERE id = ?", (i,))
            job = db.claim_job(conn, i)
            if st in db.QUEUE_STATUSES:
                assert job["status"] == "filling" and job["fill_reason"] == "" and job["status_changed_at"] == "2000-01-01 00:00:00", (st, job)
            else:
                assert job is None and get(i)["status"] == st, st
        assert db.claim_job(conn, 99999) is None
        undone = add_job("/simple")
        queue(c, undone)
        assert c.post("/api/jobs/%d/undo" % undone).status_code == 200
        assert db.claim_job(conn, undone) is None and get(undone)["status"] == "new"


def test_tracer_continue_opens_tab():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    job_id = add_job("/simple")
    set_status_sql(job_id, "queued")  # no queue request: only Continue applying opens it
    row = [r for r in c.get("/api/queue").get_json() if r["id"] == job_id][0]
    assert row["open"] is False and row["status"] == "queued"
    r = c.post("/api/jobs/%d/open" % job_id)
    assert r.status_code == 200, r.get_json()
    got = r.get_json()
    assert got["id"] == job_id and got["open"] is True and got["status"] in db.FILL_STATUSES, got

    def ready():
        return [r for r in c.get("/api/queue").get_json() if r["id"] == job_id][0]["status"] == "ready"

    ticks(ready)
    row = [r for r in c.get("/api/queue").get_json() if r["id"] == job_id][0]
    assert row["reason"] == "" and row["open"] is True
    assert on_page(job_id, lambda p: p.input_value("#fn")) == "Ada"
    assert COUNTS["POST /post"] == 0  # nothing submitted


def events(job_id):
    with contextlib.closing(db.connect()) as conn:
        return [tuple(r) for r in conn.execute("SELECT status, at FROM status_events WHERE job_id = ? ORDER BY id", (job_id,))]


def test_fill_set_guard():
    fresh()
    job_id = add_job("/simple")
    with contextlib.closing(db.connect()) as conn:
        for status in ("new", "queued", "dismissed", "applied", "skipped"):
            set_status_sql(job_id, status)
            assert db.fill_set(conn, job_id, "ready") is False and get(job_id)["status"] == status
        assert events(job_id) == []  # refused writes and raw SQL log nothing
        set_status_sql(job_id, "queued")
        assert db.claim_job(conn, job_id)["status"] == "filling" and events(job_id) == []  # 08 D-01: a tab opening is not a decision
        with conn:
            conn.execute("UPDATE jobs SET status = 'filling', status_changed_at = '2000-01-01 00:00:00' WHERE id = ?", (job_id,))
        assert db.fill_set(conn, job_id, "ready") is True
        job = get(job_id)
        assert job["status"] == "ready" and job["fill_reason"] == "" and job["status_changed_at"] == "2000-01-01 00:00:00"
        assert db.fill_set(conn, job_id, "needs_input", "First name") is True and get(job_id)["fill_reason"] == "First name"
        assert db.fill_set(conn, job_id, "queued") is True and events(job_id) == []
        set_status_sql(job_id, "filling")
        assert db.fill_set(conn, job_id, "applied") is True
        job = get(job_id)
        assert job["status"] == "applied" and job["status_changed_at"] != "2000-01-01 00:00:00"
        assert events(job_id) == [("applied", job["status_changed_at"])]
        set_status_sql(job_id, "filling")
        raises(ValueError, db.fill_set, conn, job_id, "dismissed")


def test_startup_reset():
    fresh()
    ids = {s: add_job("/simple") for s in db.STATUSES}
    with contextlib.closing(db.connect()) as conn, conn:
        for s, i in ids.items():
            conn.execute("UPDATE jobs SET status = ?, fill_reason = ?, status_changed_at = '2000-01-01 00:00:00' WHERE id = ?",
                         (s, "x" if s in db.FILL_STATUSES else "", i))
    with contextlib.closing(db.connect()) as conn:
        assert db.reset_fill(conn) == 3
    assert all(events(i) == [] for i in ids.values())  # 06 D-03 reset is not a decision (08 D-01)
    for s, i in ids.items():
        job = get(i)
        assert job["status"] == ("queued" if s in db.FILL_STATUSES else s), (s, job["status"])
        assert job["fill_reason"] == "" and job["status_changed_at"] == "2000-01-01 00:00:00"
    launches, old = [], autofill.ctx
    autofill.ctx = None
    try:
        with patched(browser, "launch_visible", lambda *a, **k: launches.append("launch")):  # 06 D-03: nothing reopens them
            assert not autofill._busy()
            assert autofill.tick(None) is None
    finally:
        autofill.ctx = old
    assert launches == []


def test_queue_wakes_autofill():
    fresh()
    a, b, d = add_job("/simple"), add_job("/simple"), add_job("/simple")
    c = app.app.test_client()
    autofill.WAKE.clear()
    assert c.post("/api/jobs/%d/queue" % a).status_code == 200 and autofill.WAKE.is_set()
    assert list(autofill.REQUESTS) == [a]
    autofill.WAKE.clear()
    assert c.post("/api/jobs/%d/dismiss" % b).status_code == 200 and not autofill.WAKE.is_set()
    assert c.post("/api/jobs/%d/queue" % a).status_code == 409 and not autofill.WAKE.is_set()
    assert list(autofill.REQUESTS) == [a]  # not after a dismiss or a 409
    with patched(browser, "_signin", FakeProc()):  # the sign-in window is open: the request still waits (D-01)
        assert c.post("/api/jobs/%d/queue" % d).status_code == 200
    assert list(autofill.REQUESTS) == [a, d]


def test_autofill_not_started_on_import():
    r = run_child(IMPORT_CHILD)
    assert r.returncode == 0 and "autofill thread: False ctx: None" in r.stdout, r.stdout + r.stderr


def test_cap_waiting():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 2)
    ids = [add_job("/simple") for _ in range(4)]
    queue(c, *ids)
    ticks(lambda: len(autofill.slots) == 2 and all(statuses()[i] != "filling" for i in autofill.slots))
    now = statuses()
    assert sorted(i for i, s in now.items() if s in db.FILL_STATUSES) == sorted(ids[:2])  # the first two queued open
    assert sorted(i for i, s in now.items() if s == "queued") == sorted(ids[2:])
    n_ticks(5)
    assert not autofill.REQUESTS and len(autofill.slots) == 2 and statuses()[ids[2]] == "queued" and statuses()[ids[3]] == "queued"
    set_cap(c, 3)
    n_ticks(3)
    assert len(autofill.slots) == 2  # a raised cap opens nothing by itself (D-06)
    set_cap(c, 1)
    n_ticks(3)
    assert len(autofill.slots) == 2 and statuses()[ids[2]] == "queued"  # no tab closed
    fresh()
    n_ticks(2)
    assert not autofill.slots and all(s == "new" for s in statuses().values())  # nothing queued, nothing opened


def n_ticks(n):
    for _ in range(n):
        browser.submit(autofill.tick).result(60)


def in_fill(*job_ids):
    now = statuses()
    return all(now[i] in db.FILL_STATUSES for i in job_ids)


def set_cap(client, n):
    assert client.put("/api/settings", json={"autofill_tabs": n}).status_code == 200


def test_queue_opens_tab():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a)
    assert list(autofill.REQUESTS) == [a]
    n_ticks(1)
    assert a in autofill.slots and not autofill.REQUESTS  # one tick opens it
    ticks(lambda: statuses()[a] == "ready")
    queue(c, b)
    assert c.post("/api/jobs/%d/undo" % b).status_code == 200  # undone before any tick: the claim guard refuses it
    n_ticks(1)
    assert b not in autofill.slots and not autofill.REQUESTS and statuses()[b] == "new"
    assert COUNTS["POST /post"] == 0


def other_tab():
    """Another tab in the window, so closing a job's tab does not close the window."""
    return browser.submit(lambda pw: autofill.ctx.new_page()).result(30)


def test_tab_close_skips():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 1)
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "ready")
    assert statuses()[b] == "queued"
    keep = other_tab()
    try:
        on_page(a, lambda p: p.close())  # the person closes the job's tab and keeps the window
        ticks(lambda: statuses()[a] == "skipped")
        n_ticks(5)
        assert not autofill.slots and statuses()[a] == "skipped" and statuses()[b] == "queued"
        assert [(r["id"], r["open"]) for r in c.get("/api/queue").get_json()] == [(b, False)]
        assert c.post("/api/jobs/%d/undo" % a).status_code == 200 and statuses()[a] == "queued"  # a mistake is undone to Waiting
    finally:
        close_tabs(keep)


def test_last_tab_close_stays_waiting():
    """Closing the only tab closes the window: the job goes back to Waiting, as when the window is closed."""
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    a = add_job("/simple")
    queue(c, a)
    ticks(lambda: statuses()[a] == "ready")
    job_tab = autofill.slots[a].page
    close_tabs(*browser.submit(lambda pw: [p for p in autofill.ctx.pages if p != job_tab]).result(30))
    on_page(a, lambda p: p.close())
    ticks(lambda: statuses()[a] == "queued")
    n_ticks(3)
    assert a not in autofill.slots and statuses()[a] == "queued" and get(a)["fill_reason"] == ""


def test_window_close_stays_waiting():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 2)
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "ready" and statuses()[b] == "ready")
    old = autofill.ctx
    quit_browser(autofill.ctx)
    ticks(lambda: autofill.ctx is None)
    assert statuses()[a] == "queued" and statuses()[b] == "queued" and not autofill.slots
    assert get(a)["fill_reason"] == "" and get(b)["fill_reason"] == ""
    n_ticks(5)
    assert autofill.ctx is None  # no relaunch (06 D-02)
    r = c.post("/api/jobs/%d/open" % a)
    assert r.status_code == 200 and r.get_json()["open"] is True, r.get_json()
    assert autofill.ctx is not None and autofill.ctx is not old
    ticks(lambda: statuses()[a] == "ready")
    assert statuses()[b] == "queued"
    new, page = autofill.ctx, autofill.slots[a].page
    ticks(lambda: bars(page) == 1)
    autofill._ctx_closed.append(old)  # the quit window's close, delivered late; Playwright reports it on a later pump, so the test cannot rely on when it lands
    time.sleep(2.5)  # the bar polls at least once
    n_ticks(2)
    assert autofill.ctx is new and a in autofill.slots and statuses()[a] == "ready" and bars(page) == 1
    assert not autofill._ctx_closed


def test_find_browser():
    root, root2 = tempfile.mkdtemp(), tempfile.mkdtemp()
    chrome = os.path.join(root, "Google", "Chrome", "Application", "chrome.exe")
    edge = os.path.join(root2, "Microsoft", "Edge", "Application", "msedge.exe")
    for path in (chrome, edge):
        os.makedirs(os.path.dirname(path))
        open(path, "w").close()
    with patched(os, "environ", {"ProgramFiles": root}):
        assert browser._executable() == chrome
    with patched(os, "environ", {"ProgramFiles": root, "LOCALAPPDATA": root2}):
        assert browser._executable() == edge  # Edge wins over Chrome, like CHANNELS
    with patched(browser, "_executable", lambda: None):
        try:
            browser.launch_visible(None, Path(tempfile.mkdtemp()), headless=True)  # no DevToolsActivePort: pw is never touched
        except browser.BrowserUnavailable as e:
            assert str(e) == "Edge or Chrome is not installed", str(e)
        else:
            raise AssertionError("BrowserUnavailable not raised")


def test_attach_to_running_window():
    fresh()
    if not live():
        return
    profile = Path(tempfile.mkdtemp()) / "browser-profile"
    profile.mkdir()
    first = browser.submit(lambda pw: browser.launch_visible(pw, profile, headless=True)).result(60)
    try:
        browser.submit(lambda pw: first.new_page().goto(BASE + "/simple")).result(30)
        with patched(browser, "_executable", lambda: None):  # a real start would raise "not installed"
            second = browser.submit(lambda pw: browser.launch_visible(pw, profile, headless=True)).result(60)
        assert second.browser is not first.browser
        paths = browser.submit(lambda pw: [urlsplit(p.url).path for p in second.pages]).result(30)
        assert "/simple" in paths, paths
        # this is how _lost_context drops a connection: the window must stay running and answer the first one
        browser.submit(lambda pw: second.browser.close()).result(30)
        browser.submit(lambda pw: first.cookies()).result(30)
    finally:
        quit_browser(first)


def test_window_icon():
    sent = []
    ctx = mock.MagicMock()
    ctx.browser.new_browser_cdp_session().send = lambda *a: sent.append(a)
    browser.set_icon(ctx)
    assert sent[0][0] == "Browser.setDockTile" and sent[0][1]["image"].startswith("iVBOR"), sent  # a PNG

    def refuse(*a):
        raise browser.Error("not supported")

    ctx.browser.new_browser_cdp_session().send = refuse
    browser.set_icon(ctx)  # an icon never stops autofill


def test_quit_window():
    fresh()
    if not live():
        return
    profile = Path(tempfile.mkdtemp()) / "browser-profile"
    profile.mkdir()
    first = browser.submit(lambda pw: browser.launch_visible(pw, profile, headless=True)).result(60)
    try:
        browser.submit(lambda pw: browser.quit_window(pw, profile)).result(60)
        raises((OSError, ValueError, autofill.Error), browser.submit(lambda pw: browser._attach(pw, profile)).result, 30)
        browser.submit(lambda pw: browser.quit_window(pw, profile)).result(60)  # stale port file, nothing running
    finally:
        try:
            quit_browser(first)
        except autofill.Error:
            pass  # already gone


def test_signin_pauses_autofill():
    fresh()
    c = app.app.test_client()
    one, two = add_job("/simple"), add_job("/simple")
    queue(c, one)
    old, autofill.ctx = autofill.ctx, None
    launches = []

    def launch(pw, profile, headless=False):
        launches.append("launch")
        raise browser.BrowserUnavailable("test")

    proc = FakeProc()
    try:
        with patched(browser, "launch_visible", launch), patched(browser, "_signin", proc):
            assert not autofill._busy()
            queue(c, two)  # queued while the sign-in window is open
            browser.submit(autofill.tick).result(60)
            assert not launches and list(autofill.REQUESTS) == [one, two]
            assert statuses()[one] == "queued" and statuses()[two] == "queued"
            proc.code = 0
            assert autofill._busy()  # the window closed: the waiting requests open without a click (D-01)
            raises(browser.BrowserUnavailable, browser.submit(autofill.tick).result, 60)
            assert launches == ["launch"]
    finally:
        autofill.ctx = old


def test_google_signin_endpoint():
    fresh()
    c = app.app.test_client()
    old, autofill.ctx = autofill.ctx, None
    quits, spawned, proc = [], [], FakeProc()

    def popen(args, **kw):
        spawned.append(args)
        return proc

    fake_sp = types.SimpleNamespace(Popen=popen, DEVNULL=subprocess.DEVNULL)  # not the global module: Playwright's driver needs the real Popen
    try:
        with patched(browser, "_signin", None):
            with patched(browser, "_executable", lambda: None):
                r = c.post("/api/browser/google-signin")
                assert r.status_code == 503 and r.get_json()["error"] == "Edge or Chrome is not installed", r.get_json()
            with patched(browser, "_executable", lambda: "/fake/chrome"), patched(browser, "quit_window", lambda pw, profile: quits.append(profile)), \
                    patched(browser, "subprocess", fake_sp), unit():
                slot, page = unit_slot()
                job_id = slot.job["id"]
                r = c.post("/api/browser/google-signin")
                assert r.status_code == 200 and r.get_json() == {"open": True}, r.get_json()
                profile = db.cv_dir() / "browser-profile"
                assert quits == [profile]
                args = spawned[0]
                assert args[0] == "/fake/chrome" and args[-1] == "https://accounts.google.com/", args
                assert "--user-data-dir=" + str(profile) in args and not any("debugging" in a for a in args), args
                assert statuses()[job_id] == "queued" and get(job_id)["fill_reason"] == ""
                assert not autofill.slots and not autofill.REQUESTS and autofill.ctx is None
                assert c.get("/api/browser/google-signin").get_json() == {"open": True}
                r = c.post("/api/browser/google-signin")
                assert r.status_code == 409 and "error" in r.get_json()
                proc.code = 0
                assert c.get("/api/browser/google-signin").get_json() == {"open": False}
    finally:
        autofill.ctx = old


def test_monitoring_switch():
    """Page monitoring off: the window starts again with no debugging port on the page asked for; Google sign-in is not marked done."""
    fresh()
    c = app.app.test_client()
    old, autofill.ctx = autofill.ctx, None
    spawned, proc = [], FakeProc()

    def popen(args, **kw):
        spawned.append(args)
        return proc

    fake_sp = types.SimpleNamespace(Popen=popen, DEVNULL=subprocess.DEVNULL)
    try:
        with patched(browser, "_signin", None), patched(browser, "_plain", False), patched(browser, "_executable", lambda: "/fake/chrome"), \
                patched(browser, "quit_window", lambda pw, profile: None), patched(browser, "subprocess", fake_sp), \
                patched(autofill, "app_url", "http://localhost:1"), patched(autofill, "_app_page", lambda: object()), patched(autofill, "_reopen", ""), unit():
            assert c.get("/api/browser/monitoring").get_json() == {"on": True, "signin": False}
            slot, page = unit_slot()
            job_id = slot.job["id"]
            assert autofill.monitoring_off(None, "https://www.cv-library.co.uk/login?jobId=1") is True
            assert spawned[0][-2:] == ["https://www.cv-library.co.uk/login?jobId=1", "http://localhost:1/queue"], spawned
            assert not any("debugging" in a for a in spawned[0]) and autofill._reopen == "/queue"
            assert statuses()[job_id] == "queued" and not autofill.slots
            assert c.get("/api/browser/monitoring").get_json() == {"on": False, "signin": False}
            assert c.delete("/api/browser/monitoring").get_json() == {"on": False}  # a second click changes nothing
            assert len(spawned) == 1
            job2 = add_job("/form_a")
            set_status_sql(job2, "queued")
            r = c.post("/api/jobs/%d/open" % job2)
            assert r.status_code == 503 and "Page monitoring is off" in r.get_json()["error"], r.get_json()
            with contextlib.closing(db.connect()) as conn:
                setup_state.setup_state(conn)
                proc.code = 0  # the person closed the plain window
                assert c.get("/api/browser/monitoring").get_json() == {"on": True, "signin": False}
                steps = {s["id"]: s for s in setup_state.setup_state(conn)["steps"]}
                assert not steps["signin"]["done"]  # only a Google sign-in window marks that step
            assert autofill.monitoring_off(None, "javascript:alert(1)") is True
            proc.code = None  # the new plain window is open
            assert spawned[1][-1] == "http://localhost:1/queue", spawned  # only a web address is reopened
            with patched(browser, "close_signin", lambda: setattr(proc, "code", 0)):
                assert c.post("/api/browser/monitoring").get_json() == {"on": True}
            browser._plain = False
            proc.code = None
            browser._signin = proc  # a Google sign-in is open: monitoring cannot be turned off over it
            assert c.get("/api/browser/monitoring").get_json() == {"on": True, "signin": True}
            r = c.delete("/api/browser/monitoring")
            assert r.status_code == 409 and len(spawned) == 2, r.get_json()
    finally:
        autofill.ctx = old


def test_bar_pick_answers():
    """Save my answers lists what would be saved; unticked questions are never saved for that job, not even at Submit."""
    fresh()
    with unit():
        slot, page = unit_slot()
        typed = [item("Can you work weekends?", "Yes"), item("Notice period", "1 month"), item("Visa?", "No", state="amber", filled="No"),
                 item("Empty one", "  ")]
        got = hit(page, "review", typed)
        assert got == {"items": [{"q": "can you work weekends", "label": "Can you work weekends?", "value": "Yes", "on": True},
                                 {"q": "notice period", "label": "Notice period", "value": "1 month", "on": True}]}, got
        got = hit(page, "save", {"items": typed, "pick": {"can you work weekends": True, "notice period": False}})
        assert got == {"saved": 1, "skipped": []}, got
        assert answer_row("Can you work weekends?")["answer"] == "Yes" and answer_row("Notice period") is None
        assert [i["on"] for i in hit(page, "review", typed)["items"]] == [True, False]  # the bar remembers the untick
        assert hit(page, "save", {"items": typed, "pick": "bad"}) == {"saved": 1, "skipped": []}  # a bad pick changes nothing
        assert hit(page, "applied", typed) == {"ok": True}
        flush()
        assert get(slot.job["id"])["status"] == "applied" and answer_row("Notice period") is None


def test_google_signin_finish():
    """The person's button ends the sign-in browser, which on macOS outlives its window; nothing open is not an error."""
    fresh()
    c = app.app.test_client()
    with patched(browser, "_signin", None):
        r = c.delete("/api/browser/google-signin")
        assert r.status_code == 200 and r.get_json() == {"open": False}, r.get_json()
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:  # no window, so on Windows taskkill cannot close it and the forced quit is what is tested
        with patched(browser, "_signin", proc), patched(browser, "SIGNIN_QUIT_SECONDS", 2):
            assert c.get("/api/browser/google-signin").get_json() == {"open": True}
            r = c.delete("/api/browser/google-signin")
            assert r.status_code == 200 and r.get_json() == {"open": False} and proc.poll() is not None, r.get_json()
    finally:
        proc.kill()
        proc.wait()


def test_google_signin_finish_real_browser():
    if os.name != "nt":  # needs a visible window; on macOS SIGTERM is Chrome's own clean quit
        return
    profile = Path(tempfile.mkdtemp())
    with patched(browser, "_signin", None):
        browser.open_signin(browser._executable(), profile, "about:blank")
        proc, kills = browser._signin, []
        try:
            time.sleep(8)
            assert browser.signin_open()
            with patched(proc, "kill", lambda: kills.append(1) or type(proc).kill(proc)):
                browser.close_signin()
            assert not browser.signin_open() and not kills, "the browser had to be forced to quit"
        finally:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            shutil.rmtree(profile, ignore_errors=True)


def test_app_page_in_window():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    url = BASE  # the fixture server stands in for Job Helper's own address
    run = lambda fn: browser.submit(fn).result(60)
    with patched(autofill, "app_url", ""):
        run(lambda pw: autofill.open_app(pw, url, "/nothing"))
        page = run(lambda pw: autofill._app_page())
        assert run(lambda pw: urlsplit(page.url).path) == "/nothing"
        tabs = run(lambda pw: len(autofill.ctx.pages))
        run(lambda pw: page.evaluate("window.kept = 1"))
        run(lambda pw: autofill.open_app(pw, url))  # a second start: the same tab, not loaded again
        assert run(lambda pw: [len(autofill.ctx.pages), page.evaluate("window.kept")]) == [tabs, 1]
        fronts = []
        page.bring_to_front = lambda: fronts.append("app")
        job_id = add_job("/simple")
        queue(c, job_id)
        ticks(lambda: statuses()[job_id] == "ready")
        assert page not in autofill.PAGES and not fronts  # never scanned as an application
        quit_browser(autofill.ctx)  # nothing ticks an idle window: the next start must notice by itself
        time.sleep(2)  # the browser has gone, not just been asked to
        run(lambda pw: autofill.open_app(pw, url, "/nothing"))
        again = run(lambda pw: autofill._app_page())
        assert again is not None and again is not page and statuses()[job_id] == "queued"
        run(lambda pw: again.close())


def test_connection_leaves_pages_alone():
    """A reconnect must not turn Job Helper's page white, and every application tab must still run in the background."""
    profile = Path(tempfile.mkdtemp())
    (profile / "DevToolsActivePort").write_text("1\n/devtools/browser/x")
    pw = mock.MagicMock()
    browser._attach(pw, profile)
    assert pw.chromium.connect_over_cdp.call_args[1]["no_defaults"] is True
    fresh()
    if not live():
        return
    seed_applicant()
    c = app.app.test_client()
    a, b = add_job("/listing"), add_job("/listing_popup")  # a click in the page, and one that opens a new tab
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "ready" and statuses()[b] == "ready")
    assert [on_page(j, lambda p: p.evaluate("[document.visibilityState, document.hasFocus()]")) for j in (a, b)] == [["visible", True]] * 2


def test_app_page_around_signin():
    fresh()
    calls, opened = [], []
    proc = FakeProc()
    with patched(autofill, "app_url", "http://localhost:1"), patched(autofill, "_app_page", lambda: object()), patched(autofill, "_reopen", False), \
            patched(browser, "_signin", None), patched(browser, "_executable", lambda: "/fake/chrome"), patched(browser, "quit_window", lambda pw, p: None), \
            patched(autofill, "ctx", None), patched(browser, "open_url", lambda profile, url: opened.append(url)):
        def open_signin(exe, profile, *urls, plain=False):
            calls.append(urls)
            browser._signin = proc

        with patched(browser, "open_signin", open_signin):
            assert autofill.start_signin(None) is True
        assert calls == [("https://accounts.google.com/", "http://localhost:1/settings#google-signin")], calls
        autofill._reopen_app()
        assert autofill._reopen and not opened  # still signing in
        autofill.open_app(None, "http://localhost:1")  # a second start meanwhile: a tab in the sign-in window
        assert opened == ["http://localhost:1/"]
        proc.code = 0
        with patched(autofill, "open_app", lambda pw, url, path: calls.append(url + path)):
            autofill._reopen_app()
            autofill._reopen_app()
        assert calls[1:] == ["http://localhost:1/setup"], calls  # once


def test_external_skip_closes_tab():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 1)
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "ready")
    page_a = autofill.slots[a].page
    set_status_sql(a, "skipped")
    ticks(lambda: a not in autofill.slots)
    n_ticks(3)
    assert statuses()[a] == "skipped" and statuses()[b] == "queued" and not autofill.slots  # b is not started by the freed slot
    assert browser.submit(lambda pw: page_a.is_closed()).result(30)
    assert c.post("/api/jobs/%d/open" % b).status_code == 200  # b opens only through Continue
    ticks(lambda: statuses()[b] == "ready")
    page_b = autofill.slots[b].page
    set_status_sql(b, "applied")
    ticks(lambda: b not in autofill.slots)
    assert statuses()[b] == "applied" and not browser.submit(lambda pw: page_b.is_closed()).result(30)


def queue_ids(c):
    return [j["id"] for j in c.get("/api/queue").get_json()]


def test_skip_closes_tab():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a)
    ticks(lambda: statuses()[a] == "ready")
    set_status_sql(b, "queued")  # Waiting: no tab
    page_a = autofill.slots[a].page
    r = c.post("/api/jobs/%d/skip" % a)
    assert r.status_code == 200 and r.get_json()["status"] == "skipped", r.get_json()
    ticks(lambda: a not in autofill.slots)
    assert browser.submit(lambda pw: page_a.is_closed()).result(30)
    assert a not in queue_ids(c) and b in queue_ids(c)
    r = c.post("/api/jobs/%d/undo" % a)  # D-16: back to Waiting, tab not reopened
    assert r.status_code == 200 and r.get_json()["status"] == "queued", r.get_json()
    n_ticks(3)
    assert a not in autofill.slots
    assert [(q["id"], q["open"]) for q in c.get("/api/queue").get_json() if q["id"] == a] == [(a, False)]
    r = c.post("/api/jobs/%d/skip" % b)
    assert r.status_code == 200 and r.get_json()["status"] == "skipped"
    assert COUNTS["POST /post"] == 0


def test_mark_applied_keeps_tab():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 1)
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "ready")
    page_a = autofill.slots[a].page
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET status_changed_at = datetime('now', '-1 day') WHERE id = ?", (a,))
        old = conn.execute("SELECT status_changed_at FROM jobs WHERE id = ?", (a,)).fetchone()[0]
    r = c.post("/api/jobs/%d/applied" % a)
    assert r.status_code == 200 and r.get_json()["status"] == "applied", r.get_json()
    ticks(lambda: a not in autofill.slots)
    assert not browser.submit(lambda pw: page_a.is_closed()).result(30)  # the tab stays open (D-11)
    with contextlib.closing(db.connect()) as conn:
        assert conn.execute("SELECT status_changed_at FROM jobs WHERE id = ?", (a,)).fetchone()[0] > old
    assert queue_ids(c) == [b]
    n_ticks(3)
    assert b not in autofill.slots and statuses()[b] == "queued"  # a freed slot opens nothing (D-04)
    assert COUNTS["POST /post"] == 0


def test_continue_opens_past_cap():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 1)
    a, b = add_job("/simple"), add_job("/simple")
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "ready")
    assert b not in autofill.slots and statuses()[b] == "queued"  # D-06
    r = c.post("/api/jobs/%d/open" % b)
    assert r.status_code == 200 and r.get_json()["open"] is True, r.get_json()
    assert len(autofill.slots) == 2  # D-07: the cap only limits queue-action openings
    ticks(lambda: statuses()[b] == "ready")
    assert COUNTS["POST /post"] == 0


def test_continue_fronts_open_tab():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    a = add_job("/simple")
    queue(c, a)
    ticks(lambda: statuses()[a] == "ready")
    page = autofill.slots[a].page
    fronted = []
    pages_before = browser.submit(lambda pw: len(autofill.ctx.pages)).result(30)
    page.bring_to_front = lambda: fronted.append(1)
    try:
        assert c.post("/api/jobs/%d/open" % a).status_code == 200
    finally:
        del page.bring_to_front
    assert fronted == [1] and autofill.slots[a].page is page
    assert browser.submit(lambda pw: len(autofill.ctx.pages)).result(30) == pages_before  # no second tab (D-05)
    browser.submit(lambda pw: page.close()).result(30)  # the person just closed it; no tick has noticed
    assert c.post("/api/jobs/%d/open" % a).status_code == 200
    assert autofill.slots[a].page is not page  # stale handle: reopened fresh (Pitfall 5)
    assert COUNTS["POST /post"] == 0


def test_open_errors():
    fresh()
    c = app.app.test_client()
    r = c.post("/api/jobs/999999/open")
    assert r.status_code == 404 and r.get_json() == {"error": "Job not found"}
    for status in ("new", "dismissed", "applied", "skipped"):
        job_id = add_job("/simple")
        set_status_sql(job_id, status)
        r = c.post("/api/jobs/%d/open" % job_id)
        assert r.status_code == 409 and r.get_json()["error"] == "Cannot open a job that is %s" % status, r.get_json()
    job_id = add_job("/simple")
    set_status_sql(job_id, "queued")
    with patched(browser, "_signin", FakeProc()):  # the sign-in window is open
        r = c.post("/api/jobs/%d/open" % job_id)
    assert r.status_code == 503 and "Finish signing in to Google first" in r.get_json()["error"], r.get_json()
    assert statuses()[job_id] == "queued" and not autofill.slots
    if not live():
        return

    def boom(conn, job):
        raise RuntimeError("tab failed")

    with patched(autofill, "_open_slot", boom):
        r = c.post("/api/jobs/%d/open" % job_id)
    assert r.status_code == 502 and r.get_json() == {"error": "Could not open this job. Try again."}, r.get_json()
    assert statuses()[job_id] == "queued" and not autofill._UNCLAIM and job_id not in autofill.slots


def test_browser_unavailable_keeps_queued():
    fresh()
    c = app.app.test_client()
    job_id = add_job("/simple")
    queue(c, job_id)
    old = autofill.ctx
    autofill.ctx = None

    def unavailable(pw, profile, headless=False):
        raise browser.BrowserUnavailable("Edge or Chrome is not installed")

    sleeps, warnings = [], []

    class Grab(logging.Handler):
        def emit(self, record):
            warnings.append(record.getMessage())

    handler = Grab()
    autofill.log.addHandler(handler)
    try:
        with patched(browser, "launch_visible", unavailable):
            raises(browser.BrowserUnavailable, browser.submit(autofill.tick).result, 60)
            assert statuses()[job_id] == "queued" and get(job_id)["fill_reason"] == "" and not autofill.REQUESTS
            assert c.get("/api/autofill").get_json() == {"problem": "Edge or Chrome is not installed"}
            autofill.problem = ""
            autofill.request_open(job_id)  # nothing retries by itself: this stands for the next Continue or queue
            with patched(time, "sleep", sleeps.append):
                autofill._drain()
            assert not autofill.REQUESTS and autofill.problem == "Edge or Chrome is not installed"
        ok = mock.MagicMock()
        with patched(browser, "launch_visible", lambda *a, **k: ok):
            assert autofill._open_context(None) is ok and c.get("/api/autofill").get_json() == {"problem": ""}
    finally:
        autofill.problem = ""
        autofill.log.removeHandler(handler)
        autofill.ctx = old
    assert sleeps == [browser.START_RETRY_SECONDS], sleeps
    assert len([w for w in warnings if "Autofill paused" in w]) == 1, warnings
    assert statuses()[job_id] == "queued"


def test_idle_never_starts_browser():
    fresh()
    calls = []
    old = autofill.ctx
    autofill.ctx = None
    waiting = add_job("/simple")
    set_status_sql(waiting, "queued")  # queued, but no queue request
    try:
        with patched(browser, "submit", lambda fn: calls.append("submit")), \
                patched(browser, "launch_visible", lambda *a, **k: calls.append("launch")):
            autofill._drain()
            assert autofill.tick(None) is None
        assert calls == []
        assert not autofill._busy()
        autofill.REQUESTS.append(waiting)
        try:
            assert autofill._busy()
        finally:
            autofill.REQUESTS.clear()
        autofill._UNCLAIM.add(99)
        try:
            assert autofill._busy()
        finally:
            autofill._UNCLAIM.discard(99)
        assert not autofill._busy()
    finally:
        autofill.ctx = old


def test_single_thread_ticks_and_details():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    job_id = add_job("/simple")
    queue(c, job_id)
    order = []

    def wrap(tag, fn):
        def run(pw):
            result = fn(pw)
            order.append((tag, threading.current_thread().name))
            return result
        return run

    futures = [browser.submit(wrap("t1", autofill.tick))]
    second = threading.Thread(target=lambda: futures.append(
        browser.submit(wrap("details", lambda pw: browser._load_page(pw, BASE + "/simple")))))
    second.start()
    second.join()
    futures.append(browser.submit(wrap("t2", autofill.tick)))
    for f in futures:
        f.result(60)
    assert order == [("t1", "browser"), ("details", "browser"), ("t2", "browser")], order
    ticks(lambda: statuses()[job_id] == "ready")


def test_bad_url_not_opened():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    bad = add_job("/simple", url="file:///etc/passwd")
    queue(c, bad)
    before = browser.submit(lambda pw: len(autofill.ctx.pages)).result(30)
    ticks(lambda: statuses()[bad] == "needs_input")
    assert get(bad)["fill_reason"] == autofill.REASON_BAD_URL and bad not in autofill.slots
    assert browser.submit(lambda pw: len(autofill.ctx.pages)).result(30) == before
    autofill.log.disabled = True
    calls = []

    def boom(conn, job):
        calls.append(job["id"])
        raise RuntimeError("boom")

    try:
        # a claimed job whose tab cannot open goes back to queued
        one = add_job("/simple")
        queue(c, one)
        with patched(autofill, "_open_slot", boom):
            n_ticks(1)
            assert statuses()[one] == "queued" and get(one)["fill_reason"] == ""
            assert not autofill.slots and not autofill._UNCLAIM
            n_ticks(3)
            assert calls == [one] and statuses()[one] == "queued" and not autofill.slots
        # the write back fails once: the row is retried next tick, never stranded in filling
        two = add_job("/simple")
        queue(c, two)
        real, failures = db.fill_set, []

        def flaky(conn, job_id, to, reason=""):
            if not failures:
                failures.append(1)
                raise sqlite3.OperationalError("database is locked")
            return real(conn, job_id, to, reason)

        with patched(autofill, "_open_slot", boom), patched(db, "fill_set", flaky):
            raises(sqlite3.OperationalError, lambda: browser.submit(autofill.tick).result(60))
            assert statuses()[two] == "filling" and not autofill.slots
            assert two in autofill._UNCLAIM and autofill._busy()
            n_ticks(1)
        assert statuses()[two] == "queued" and not autofill._UNCLAIM
        n_ticks(3)
        assert not autofill.slots and statuses()[one] == "queued" and statuses()[two] == "queued"  # nothing reopens them
        # one tab's failing step never stops another
        three, four = add_job("/simple"), add_job("/simple")
        queue(c, three, four)
        real_step = autofill._step

        def step(conn, slot):
            if slot.job["id"] == three:
                raise RuntimeError("step boom")
            return real_step(conn, slot)

        with patched(autofill, "_step", step):
            ticks(lambda: statuses()[four] == "ready")
        assert three in autofill.slots
    finally:
        autofill.log.disabled = False


def test_person_edit_updates_status():
    fresh()
    if not live():
        return
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123")
    c = app.app.test_client()
    job_id = add_job("/edit")
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "ready")

    def attrs(sel):
        return on_page(job_id, lambda p: p.eval_on_selector(
            sel, "e => [e.dataset.jhOutline || '', e.dataset.jhState || '', e.style.outline, e.style.outlineColor, e.value]"))

    assert attrs("#mo")[:2] == ["red", "red"]  # a number input refuses the phone text
    on_page(job_id, lambda p: p.fill("#fn", ""))
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert get(job_id)["fill_reason"] == "First name"
    out = attrs("#fn")
    assert out[0] == "red" and out[3] == "rgb(217, 48, 37)", out
    n_ticks(3)
    assert attrs("#fn")[4] == "" and get(job_id)["fill_reason"] == "First name"
    assert browser.submit(lambda pw: set(autofill.slots[job_id].cleared)).result(30) == {"first name"}
    # the site adds a field: a full pass runs and still leaves the cleared field alone
    on_page(job_id, lambda p: p.evaluate(
        "() => document.querySelector('form').insertAdjacentHTML('beforeend',"
        " '<label for=mn>Middle name</label><input id=mn name=middle>')"))
    n_ticks(3)
    assert attrs("#fn")[4] == "" and attrs("#fn")[0] == "red" and get(job_id)["fill_reason"] == "First name"
    on_page(job_id, lambda p: p.fill("#fn", "Ada"))
    ticks(lambda: statuses()[job_id] == "ready")
    assert get(job_id)["fill_reason"] == "" and attrs("#fn")[2] == ""
    # a clear and a structure change in the same window
    on_page(job_id, lambda p: (p.fill("#ln", ""), p.evaluate(
        "() => document.querySelector('form').insertAdjacentHTML('beforeend',"
        " '<label for=nn>Nickname</label><input id=nn name=nick>')")))
    n_ticks(3)
    assert attrs("#ln")[4] == "" and attrs("#ln")[0] == "red" and statuses()[job_id] == "ready"
    assert "last name" in browser.submit(lambda pw: set(autofill.slots[job_id].cleared)).result(30)
    on_page(job_id, lambda p: p.fill("#mo", "07700900123"))
    n_ticks(3)
    out = attrs("#mo")
    assert out[2] == "" and out[1] == "red" and statuses()[job_id] == "ready", out  # outline gone, capture state kept


def times_seen(question):
    with contextlib.closing(db.connect()) as conn:
        row = conn.execute("SELECT times_seen FROM unanswered WHERE question = ?", (question,)).fetchone()
    return row["times_seen"] if row else None


def test_form_a_needs_visa():
    fresh()
    if not live():
        return
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123")
    db.store_cv(b"%PDF-1.4 test", "pdf")
    job_id = add_job("/form_a")
    queue(app.app.test_client(), job_id)
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert get(job_id)["fill_reason"] == "Do you require visa sponsorship?", get(job_id)["fill_reason"]
    visa = on_page(job_id, lambda p: p.eval_on_selector("#visa", "e => [e.value, e.dataset.jhState || '']"))
    assert visa == ["", "red"], visa
    got = on_page(job_id, lambda p: [p.eval_on_selector(s, "e => [e.value, e.style.outline]") for s in ("#fn", "#ln", "#em", "#ph")])
    assert got == [["Ada", ""], ["Lovelace", ""], ["ada@example.com", ""], ["07700 900123", ""]], got
    assert on_page(job_id, lambda p: p.eval_on_selector("#cv", "e => e.files.length")) == 1
    assert times_seen("do you require visa sponsorship") == 1
    browser.submit(lambda pw: setattr(autofill.slots[job_id], "sig", None)).result(30)
    n_ticks(2)
    assert times_seen("do you require visa sponsorship") == 1
    assert COUNTS["POST /post"] == 0


VISA = "do you require visa sponsorship"


def visa_value(job_id):
    return on_page(job_id, lambda p: p.eval_on_selector("#visa", "e => e.value"))


def test_answer_fills_open_form():
    fresh()
    if not live():
        return
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123")
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    job_id = add_job("/form_a")
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert c.get("/api/questions").get_json() == [{"question": VISA, "times_seen": 1, "options": ["Yes", "No"]}]
    r = c.post("/api/questions", json={"question": VISA, "answer": "No"})
    assert r.status_code in (200, 201), r.get_json()
    ticks(lambda: statuses()[job_id] == "ready")
    assert visa_value(job_id) == "No"
    assert c.get("/api/questions").get_json() == []
    assert COUNTS["POST /post"] == 0


def test_replan_unit():
    fresh()
    c = app.app.test_client()
    with unit():
        slot, _ = unit_slot()
        slot.sig, slot.next_sig_at = "x", 99.0
        autofill.WAKE.clear()
        assert c.post("/api/questions", json={"question": "Do you hold a licence?", "answer": "Yes"}).status_code == 201
        assert slot.sig is None and slot.next_sig_at == 0.0 and autofill.WAKE.is_set()
        slot.sig, slot.next_sig_at = "x", 99.0
        autofill.WAKE.clear()
        assert c.post("/api/questions", json={"question": "Do you hold a licence?", "answer": "  "}).status_code == 400
        assert slot.sig == "x" and slot.next_sig_at == 99.0 and not autofill.WAKE.is_set()


def test_answer_keeps_person_edits():
    fresh()
    if not live():
        return
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123")
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    a, b = add_job("/form_a"), add_job("/form_a")
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "needs_input" and statuses()[b] == "needs_input")
    on_page(a, lambda p: p.fill("#fn", ""))  # the person clears First name in a
    ticks(lambda: "First name" in get(a)["fill_reason"])
    on_page(b, lambda p: p.select_option("#visa", "Yes"))  # and picks Yes in b
    ticks(lambda: statuses()[b] == "ready")
    assert [q["question"] for q in c.get("/api/questions").get_json()] == [VISA]
    r = c.post("/api/questions", json={"question": VISA, "answer": "No"})
    assert r.status_code in (200, 201), r.get_json()
    ticks(lambda: visa_value(a) == "No")
    n_ticks(3)
    assert on_page(a, lambda p: p.eval_on_selector("#fn", "e => e.value")) == ""  # D-11
    assert statuses()[a] == "needs_input" and "First name" in get(a)["fill_reason"], get(a)
    assert visa_value(b) == "Yes"
    third = add_job("/form_a")
    set_status_sql(third, "queued")  # Waiting, never requested
    assert c.post("/api/jobs/%d/open" % third).status_code == 200
    ticks(lambda: statuses()[third] == "ready")
    assert visa_value(third) == "No"  # D-13
    assert COUNTS["POST /post"] == 0


def test_questions_reopen_not_counted():
    fresh()
    if not live():
        return
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123")
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    a = add_job("/form_a")
    queue(c, a)
    ticks(lambda: statuses()[a] == "needs_input")

    def seen():
        return [q["times_seen"] for q in c.get("/api/questions").get_json()]
    assert seen() == [1]
    assert autofill._on_call({"page": autofill.slots[a].page}, "requeue") == {"ok": True}  # the bar's Add to queue
    ticks(lambda: statuses()[a] == "queued" and a not in autofill.slots)
    assert seen() == [1]  # Waiting is still in the queue
    assert c.post("/api/jobs/%d/open" % a).status_code == 200
    ticks(lambda: statuses()[a] == "needs_input")
    assert seen() == [1] and times_seen(VISA) == 1
    assert c.post("/api/jobs/%d/skip" % a).status_code == 200
    assert c.get("/api/questions").get_json() == []
    assert COUNTS["POST /post"] == 0


def save_visa_no(client):
    r = client.post("/api/answers", json={"question": "Do you require visa sponsorship?", "answer": "No"})
    assert r.status_code in (200, 201), r.get_json()


def test_form_b_ready():
    fresh()
    if not live():
        return
    save_profile()
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    save_visa_no(c)
    job_id = add_job("/form_b")
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "ready")
    assert get(job_id)["fill_reason"] == ""
    visa = on_page(job_id, lambda p: p.eval_on_selector("#visa", "e => [e.value, e.dataset.jhState || '']"))
    assert visa == ["No", "amber"], visa
    name = on_page(job_id, lambda p: p.eval_on_selector("#fn", "e => [e.value, e.style.outline]"))
    assert name == ["Ada Lovelace", ""], name
    with contextlib.closing(db.connect()) as conn:
        letter = db.cover_letter_text(conn, get(job_id))
    assert letter == c.get("/api/jobs/%d/cover-letter" % job_id).get_json()["text"]
    got = on_page(job_id, lambda p: p.eval_on_selector("#cl", "e => [e.value, e.style.outline]"))
    assert got == [letter, ""] and "Acme" in letter, got
    more = on_page(job_id, lambda p: p.eval_on_selector("#more", "e => [e.value, e.dataset.jhState || '']"))
    assert more == ["", "red"], more  # optional and unknown: outlined, but not blocking
    assert COUNTS["POST /post"] == 0


def test_cover_letter_only_when_field_exists():
    fresh()
    if not live():
        return
    save_profile()
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    calls = []
    real = db.cover_letter_text

    def counted(conn, job):
        calls.append(job["id"])
        return real(conn, job)

    with patched(db, "cover_letter_text", counted):
        a = add_job("/form_a")
        queue(c, a)
        ticks(lambda: statuses()[a] == "needs_input")
        n_ticks(2)
        assert calls == []
        b = add_job("/form_b")
        queue(c, b)
        ticks(lambda: statuses()[b] in ("needs_input", "ready"))
    assert calls and set(calls) == {b}, calls


def desc(kind="text", label="Field", empty=True, required=False, options=(), **kw):
    d = {"i": 0, "kind": kind, "label": label, "options": list(options), "required": required, "empty": empty,
         "name": "", "autocomplete": "", "type": ""}
    d.update(kw)
    return d


def ans(question, answer, i=1):
    return {"id": i, "question": core.normalise(question), "answer": answer, "updated_at": "2026-01-01 00:00:00"}


def test_plan_field_order():
    profile = {"name": "Ada Lovelace", "email": "ada@example.com", "phone": "07700 900123", "linkedin": ""}
    cv = Path("/tmp/cv.pdf")

    def plan(d, answers=(), profile=profile, cv_path=None, cover_text=None):
        return autofill.plan_field(d, profile, list(answers), cv_path, cover_text)

    both = [ans("Email", "other@example.com"), ans("Country", "UK")]
    for kind in ("widget", "text", "select", "file"):
        assert plan(desc(kind, "Email", empty=False), both, cv_path=cv)["action"] == "skip"
    r = plan(desc("widget", "Country", required=True), both)
    assert r["action"] == "red" and r["unanswered"] is False  # rich text, a date picker: never picked
    r = plan(desc("widget", "Country", required=True, dropdown=True), both)
    assert (r["action"], r["value"], r["color"]) == ("pick", "UK", None)
    r = plan(desc("widget", "Country of birth", dropdown=True), [ans("Country of birth?", "UK")])
    assert (r["action"], r["color"]) == ("pick", None)
    r = plan(desc("widget", "Which country do you live in", dropdown=True), [ans("Which country do you live in now", "UK")])
    assert (r["action"], r["color"]) == ("pick", "amber"), r
    r = plan(desc("widget", "Gender", required=True, dropdown=True), both)
    assert r["action"] == "red" and r["unanswered"] is True
    assert plan(desc("widget", "Gender", dropdown=True), both)["unanswered"] is False
    cvd = desc("file", "CV / Resume *", required=True)
    assert plan(cvd, cv_path=cv)["action"] == "upload" and plan(cvd, cv_path=cv)["value"] == cv
    r = plan(cvd)
    assert r["action"] == "red" and r["cv_missing"] is True
    assert plan(desc("file", "Cover letter (file)"), cv_path=cv)["action"] == "red"
    assert plan(desc("textarea", "Cover letter"), cover_text="Dear")["value"] == "Dear"
    assert plan(desc("textarea", "Cover letter"))["action"] == "red"
    assert plan(desc("text", "Cover letter"), cover_text="Dear")["action"] == "red"
    assert plan(desc("text", "Phone", autocomplete="email"))["value"] == "ada@example.com"
    first, last = (plan(desc("text", n), profile=dict(profile, name="Ada King Lovelace"))["value"] for n in ("First name", "Last name"))
    assert (first, last) == ("Ada", "King Lovelace")
    assert plan(desc("text", "Company name"))["action"] == "red"
    for label, kw in (("Referee email", {"type": "email"}), ("Manager's phone", {}), ("Emergency contact phone", {"autocomplete": "tel"})):
        assert plan(desc("text", label, **kw))["value"] is None, label  # someone else's details are never the applicant's
    assert plan(desc("text", "Email"), both)["value"] == "ada@example.com"  # the profile rule wins over a saved answer
    r = plan(desc("text", "Country"), both)
    assert (r["action"], r["value"], r["color"]) == ("fill", "UK", None)
    r = plan(desc("text", "What is your notice period length"), [ans("What is your notice period", "One month")])
    assert (r["action"], r["color"]) == ("fill", "amber"), r
    visa = [ans("Do you require visa sponsorship?", "No")]
    r = plan(desc("select", "Will you require visa sponsorship?", options=["Yes", "No"]), visa)
    assert (r["action"], r["value"], r["color"]) == ("select", "No", "amber")
    r = plan(desc("select", "Do you require visa sponsorship?", options=["Maybe", "Perhaps"], required=True), visa)
    assert r["action"] == "red" and r["unanswered"] is True
    assert plan(desc("text", "Anything else", required=True))["unanswered"] is True
    assert plan(desc("text", "Anything else"))["unanswered"] is False
    r = plan(desc("text", "Phone"), [ans("Phone", "01234")], profile=dict(profile, phone=""))
    assert (r["action"], r["value"]) == ("fill", "01234")
    assert plan(desc("text", "Phone"), profile=dict(profile, phone=""))["action"] == "red"
    r = plan(desc("radio", "Willing to relocate?", options=["Yes", "No"]), [ans("Willing to relocate?", "Yes, happy to")])
    assert (r["action"], r["value"]) == ("check", "Yes")
    agree = [ans("I agree to be contacted", "Yes, happy to")]
    assert plan(desc("checkbox", "I agree to be contacted", options=["Yes", "No"]), agree)["action"] == "check"
    no = [ans("I agree to be contacted", "No thanks")]
    assert plan(desc("checkbox", "I agree to be contacted", options=["Yes", "No"]), no)["action"] == "skip"
    r = plan(desc("checkbox", "I agree to be contacted", options=["Yes", "No"], required=True), no)
    assert r["action"] == "red" and r["unanswered"] is False


def test_question_and_display():
    assert autofill._question("Email (required)") == "email"
    assert autofill._question("Do you require visa sponsorship? *") == "do you require visa sponsorship"
    assert autofill._display("Do you require visa sponsorship? *") == "Do you require visa sponsorship?"
    assert len(autofill._display("x" * 200)) <= 60


def unanswered_rows():
    with contextlib.closing(db.connect()) as conn:
        return [r["question"] for r in conn.execute("SELECT question FROM unanswered")]


def test_rules_live():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    for q, a in (("Are you willing to relocate?", "Yes, happy to"), ("What is your notice period?", "One month")):
        assert c.post("/api/answers", json={"question": q, "answer": a}).status_code in (200, 201)
    job_id = add_job("/rules")
    queue(c, job_id)

    def frame_value():
        return on_page(job_id, lambda p: [f.input_value("#np") for f in p.frames if "/frame" in f.url])

    ticks(lambda: statuses()[job_id] == "needs_input" and frame_value() == ["One month"])
    assert get(job_id)["fill_reason"] == "Country", get(job_id)["fill_reason"]

    def state(sel):
        return on_page(job_id, lambda p: p.eval_on_selector(sel, "e => [e.value, e.style.outline, e.hasAttribute('data-jh')]"))

    assert state("#em")[:2] == ["keep@site.example", ""]
    assert state("input[type=hidden]") == ["keep", "", False]
    assert on_page(job_id, lambda p: [p.is_checked("input[value=y]"), p.is_checked("input[value=n]")]) == [True, False]
    assert on_page(job_id, lambda p: p.eval_on_selector("input[value=y]", "e => e.style.outline")) == ""
    for sel in ("input[name=agree]", "#country", "#summary", "#clf"):
        assert on_page(job_id, lambda p: p.eval_on_selector(sel, "e => e.dataset.jhState")) == "red", sel
    assert on_page(job_id, lambda p: p.is_checked("input[name=agree]")) is False
    assert unanswered_rows() == ["country"]  # a required dropdown with no saved answer goes to the Questions box
    # a password input is never tagged, filled or read
    other = add_job("/secret")
    queue(c, other)
    ticks(lambda: statuses()[other] in ("ready", "needs_input"))
    assert on_page(other, lambda p: p.eval_on_selector("#pw", "e => [e.hasAttribute('data-jh'), e.value]")) == [False, ""]
    assert on_page(other, lambda p: p.eval_on_selector("input[type=hidden]", "e => [e.hasAttribute('data-jh'), e.value]")) == [False, "keep"]
    with contextlib.closing(db.connect()) as conn:
        rows = [r["question"] for r in conn.execute("SELECT question FROM unanswered UNION SELECT question FROM answers")]
    assert not any("password" in q for q in rows), rows
    assert COUNTS["POST /post"] == 0


def test_cv_missing_and_present():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    save_visa_no(c)
    job_id = add_job("/form_a")
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert get(job_id)["fill_reason"] == autofill.REASON_CV, get(job_id)["fill_reason"]
    assert on_page(job_id, lambda p: p.input_value("#fn")) == "Ada"
    db.store_cv(b"%PDF-1.4 test", "pdf")  # what the Profile page does; nothing else is reset
    ticks(lambda: statuses()[job_id] == "ready", 10)
    assert get(job_id)["fill_reason"] == ""
    assert on_page(job_id, lambda p: p.eval_on_selector("#cv", "e => e.files.length")) == 1
    on_page(job_id, lambda p: p.select_option("#visa", label="Select..."))  # the person undoes the app's fill
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert get(job_id)["fill_reason"] == "Do you require visa sponsorship?"
    assert on_page(job_id, lambda p: p.eval_on_selector("#visa", "e => e.dataset.jhOutline")) == "red"
    on_page(job_id, lambda p: p.evaluate(  # the site changes: a full pass runs and must leave the cleared select alone
        "() => document.querySelector('form').insertAdjacentHTML('beforeend', '<label for=zz>Nickname</label><input id=zz name=nick>')"))
    n_ticks(3)
    assert on_page(job_id, lambda p: p.eval_on_selector("#visa", "e => [e.value, e.dataset.jhOutline]")) == ["", "red"]


def test_hidden_cv():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    job_id = add_job("/hidden_cv")
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert get(job_id)["fill_reason"] == autofill.REASON_CV, get(job_id)["fill_reason"]  # flagged though not marked required

    def outlined():
        return on_page(job_id, lambda p: [p.eval_on_selector(s, "e => e.style.outline !== ''") for s in ("#zone", "#face", "form")])

    assert outlined() == [True, True, False]  # what the person can see is outlined, not the hidden input
    db.store_cv(b"%PDF-1.4 test", "pdf")
    ticks(lambda: statuses()[job_id] == "ready", 10)
    files = on_page(job_id, lambda p: [p.eval_on_selector(s, "e => e.files.length") for s in ("#up", "#resume", "#later")])
    assert files == [1, 1, 0] and outlined() == [False, False, False], files  # a step that is not shown is left alone
    assert COUNTS["POST /post"] == 0


def test_hidden_file_on_listing_still_applies():
    fresh()
    if not live():
        return
    seed_applicant()
    job_id = add_job("/listing_hidden_cv")
    queue(app.app.test_client(), job_id)
    ticks(lambda: statuses()[job_id] == "ready")
    assert url_path(job_id) == "/form_b"


def test_unanswered_once_per_job():
    fresh()
    if not live():
        return
    save_profile()
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    a = add_job("/form_a")
    queue(c, a)
    ticks(lambda: statuses()[a] == "needs_input")
    for _ in range(3):
        browser.submit(lambda pw: setattr(autofill.slots[a], "sig", None)).result(30)
        n_ticks(2)
    assert times_seen("do you require visa sponsorship") == 1
    b = add_job("/form_a")
    queue(c, b)
    ticks(lambda: statuses()[b] == "needs_input")
    assert times_seen("do you require visa sponsorship") == 2


def test_no_fields_stays_filling():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    job_id = add_job("/empty")
    queue(c, job_id)
    ticks(lambda: job_id in autofill.slots)
    n_ticks(5)
    assert statuses()[job_id] == "filling" and get(job_id)["fill_reason"] == ""


def test_reason_first_three():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    job_id = add_job("/many")
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "needs_input")
    assert get(job_id)["fill_reason"] == "Q1, Q2, Q3", get(job_id)["fill_reason"]


def run_job(path, until, timeout=20):
    c = app.app.test_client()
    job_id = add_job(path)
    queue(c, job_id)
    ticks(lambda: until(job_id), timeout)
    return job_id


def test_tracer_apply_then_fill():
    fresh()
    if not live():
        return
    seed_applicant()
    job_id = run_job("/listing", lambda i: statuses()[i] == "ready")
    assert url_path(job_id) == "/form_b"
    assert on_page(job_id, lambda p: p.input_value("#fn")) == "Ada Lovelace"
    assert on_page(job_id, lambda p: p.input_value("#visa")) == "No"
    assert COUNTS["/listing"] == 1 and COUNTS["/form_b"] == 1 and COUNTS["POST /post"] == 0


def test_listing_boxes_still_apply():
    fresh()
    if not live():
        return
    seed_applicant()
    c = app.app.test_client()
    job_id = add_job("/listing_search")
    queue(c, job_id)
    while True:  # while the tab is on the listing the job is never ready and nothing is outlined
        browser.submit(autofill.tick).result(60)
        if job_id in autofill.slots and url_path(job_id) != "/listing_search":
            break
        assert statuses()[job_id] == "filling", statuses()[job_id]
    ticks(lambda: statuses()[job_id] == "ready")
    assert url_path(job_id) == "/form_b" and COUNTS["/form_b"] == 1 and COUNTS["/jobs"] == 0
    news = add_job("/listing_news")
    queue(c, news)
    ticks(lambda: statuses()[news] == "ready")
    assert url_path(news) == "/form_b" and COUNTS["POST /subscribe"] == 0 and COUNTS["/form_b"] == 2


def test_apply_popup():
    fresh()
    if not live():
        return
    seed_applicant()
    for path in ("/listing_popup", "/listing_popup_slow"):
        before = browser.submit(lambda pw: len([p for p in autofill.ctx.pages if not p.is_closed()])).result(30)
        job_id = add_job(path)
        queue(app.app.test_client(), job_id)
        ticks(lambda: statuses()[job_id] == "ready")
        assert url_path(job_id) == "/form_b"
        if path == "/listing_popup":
            assert on_page(job_id, lambda p: p.evaluate("window.opener")) is None  # only Playwright knows the opener
        pages = browser.submit(lambda pw: [p.url for p in autofill.ctx.pages if not p.is_closed()]).result(30)
        assert len(pages) == before + 1 and not any(path in u for u in pages), pages


def test_login_wall_then_form():
    fresh()
    if not live():
        return
    seed_applicant()
    job_id = run_job("/login", lambda i: statuses()[i] == "needs_input")
    assert get(job_id)["fill_reason"] == autofill.REASON_LOGIN
    n_ticks(5)
    assert statuses()[job_id] == "needs_input" and get(job_id)["fill_reason"] == autofill.REASON_LOGIN
    assert on_page(job_id, lambda p: p.eval_on_selector("#p", "e => [e.value, e.hasAttribute('data-jh')]")) == ["", False]
    assert on_page(job_id, lambda p: p.input_value("#e")) == "ada@example.com"  # the other fields are still filled
    on_page(job_id, lambda p: p.goto(BASE + "/form_b"))  # the person logs in and reaches the form
    ticks(lambda: statuses()[job_id] == "ready")
    assert get(job_id)["fill_reason"] == "" and COUNTS["POST /post"] == 0
    with patched(autofill, "NO_FORM_SECONDS", 1):
        two = run_job("/signin", lambda i: statuses()[i] == "needs_input")
        assert get(two)["fill_reason"] == autofill.REASON_LOGIN
        end = time.monotonic() + 3
        while time.monotonic() < end:  # the timeout never replaces the login reason while the password is visible
            n_ticks(1)
        assert get(two)["fill_reason"] == autofill.REASON_LOGIN and COUNTS["POST /post"] == 0
        on_page(two, lambda p: p.goto(BASE + "/nothing"))  # logged in: no password, no form, no Apply
        ticks(lambda: get(two)["fill_reason"] == autofill.REASON_NO_FORM, 10)


def test_pick_apply():
    def c(text="Apply now", k=0, type="", owned=False, frag=""):
        return {"k": k, "text": text, "type": type, "owned": owned, "frag": frag}

    pick = autofill._pick_apply
    assert pick([c()]) == 0 and pick([c("apply for this role", k=4)]) == 4
    assert pick([c(frag="#apply")]) is None and pick([c(frag="#top")]) is None and pick([c(frag="#", k=3)]) == 3
    assert pick([c(type="submit")]) is None and pick([c(owned=True)]) is None
    for text in ("Apply and send CV", "Save job", "Next", "Continue to apply"):
        assert pick([c(text)]) is None, text
    assert pick([c("Save job", k=1), c("Apply", k=2), c("Apply now", k=3)]) == 2
    for bad in ({"k": "1"}, {"k": True}, {"owned": 0}, {"frag": None}):
        assert pick([dict(c(), **bad)]) is None, bad
    assert pick([{"k": 0, "text": "Apply", "type": "", "frag": ""}]) is None and pick("x") is None and pick(None) is None


def test_no_form_timeout_then_form():
    fresh()
    if not live():
        return
    seed_applicant()
    with patched(autofill, "NO_FORM_SECONDS", 1):
        job_id = run_job("/nothing", lambda i: statuses()[i] == "needs_input")
        assert get(job_id)["fill_reason"] == autofill.REASON_NO_FORM
        on_page(job_id, lambda p: p.goto(BASE + "/form_b"))
        ticks(lambda: statuses()[job_id] == "ready")
        assert get(job_id)["fill_reason"] == ""


def test_multipage_never_clicks_next():
    fresh()
    if not live():
        return
    seed_applicant()
    job_id = run_job("/step1", lambda i: statuses()[i] == "ready")
    n_ticks(5)
    assert COUNTS["POST /step2"] == 0 and url_path(job_id) == "/step1"
    on_page(job_id, lambda p: p.click("text=Next"))
    ticks(lambda: url_path(job_id) == "/step2" and statuses()[job_id] == "ready")
    assert on_page(job_id, lambda p: p.eval_on_selector("#visa", "e => [e.value, e.dataset.jhState]")) == ["No", "amber"]
    assert on_page(job_id, lambda p: p.input_value("#ph")) == "07700 900123" and COUNTS["POST /post"] == 0


def test_never_clicks_submit():
    fresh()
    if not live():
        return
    seed_applicant()
    with patched(autofill, "NO_FORM_SECONDS", 1):
        a = run_job("/apply_in_form", lambda i: statuses()[i] == "needs_input")
        assert get(a)["fill_reason"] == autofill.REASON_NO_FORM and url_path(a) == "/apply_in_form"
        b = run_job("/form_apply_button", lambda i: statuses()[i] == "ready")
        assert url_path(b) == "/form_apply_button"
        d = run_job("/listing_deny", lambda i: statuses()[i] == "needs_input")
        assert url_path(d) == "/listing_deny"
        e = run_job("/listing_submit_type", lambda i: statuses()[i] == "needs_input")
        assert url_path(e) == "/listing_submit_type"
        t = run_job("/listing_twice", lambda i: statuses()[i] == "needs_input")
        assert url_path(t) == "/listing_again"
    assert COUNTS["POST /post"] == 0 and COUNTS["/form_b"] == 0 and COUNTS["/listing_again"] == 1


def test_typeless_apply_button():
    fresh()
    if not live():
        return
    seed_applicant()
    job_id = run_job("/spa_listing", lambda i: statuses()[i] == "ready")
    assert url_path(job_id) == "/form_b" and COUNTS["POST /post"] == 0


def test_tracer_submit_applied():
    fresh()
    if not live():
        return
    save_profile()
    db.store_cv(b"%PDF-1.4 test", "pdf")  # no visa answer: Form A's submitted "No" is the only source of Form B's
    c = app.app.test_client()
    set_cap(c, 1)
    a, b = add_job("/form_a", score=80), add_job("/form_b", score=70)
    queue(c, a, b)
    ticks(lambda: statuses()[a] == "needs_input")
    page_a = autofill.slots[a].page
    on_page(a, lambda p: p.select_option("#visa", label="No"))  # the person answers the red question and submits
    on_page(a, lambda p: p.click("text=Submit application"))
    ticks(lambda: statuses()[a] == "applied")
    assert COUNTS["POST /post"] == 1  # the person's submit only
    with contextlib.closing(db.connect()) as conn:
        row = conn.execute("SELECT * FROM answers WHERE question = 'do you require visa sponsorship'").fetchone()
        assert row["answer"] == "No" and row["source"] == "profile", dict(row)  # the seeded row keeps its source
        assert conn.execute("SELECT 1 FROM unanswered WHERE question = 'do you require visa sponsorship'").fetchone() is None
        assert conn.execute("SELECT status_changed_at > datetime('now', '-1 minute') AS fresh FROM jobs WHERE id = ?", (a,)).fetchone()["fresh"]
    assert a not in autofill.slots and not browser.submit(lambda pw: page_a.is_closed()).result(30)
    n_ticks(3)
    assert statuses()[b] == "queued" and not autofill.slots  # the freed slot opens nothing (06 D-04)
    assert c.post("/api/jobs/%d/open" % b).status_code == 200
    ticks(lambda: statuses()[b] == "ready")
    assert on_page(b, lambda p: p.eval_on_selector("#visa", "e => [e.value, e.dataset.jhState]")) == ["No", "amber"]  # learned from A


class FakePage:
    pass


def unit_slot(path="/form_a", **cols):
    """After fresh(): a job in filling with a slot on a fake page, registered like a tracked tab. Returns (slot, page)."""
    job_id = add_job(path, **cols)
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET status = 'filling' WHERE id = ?", (job_id,))
        slot = autofill.Slot(db.get_job(conn, job_id), None)
    page = FakePage()
    slot.page = page
    autofill.slots[job_id] = slot
    autofill.PAGES[page] = slot
    return slot, page


@contextlib.contextmanager
def unit():
    try:
        yield
    finally:
        autofill.slots.clear()
        autofill.PAGES.clear()


def item(label, value, state="red", filled="", kind="text"):
    return {"label": label, "value": value, "state": state, "filled": filled, "kind": kind}


def hit(page, op, payload=None, text="Submit application"):
    return autofill._on_call({"page": page}, op, payload, text)


def flush():
    with contextlib.closing(db.connect()) as conn:
        autofill._flush(conn)


def answer_row(question):
    with contextlib.closing(db.connect()) as conn:
        row = conn.execute("SELECT * FROM answers WHERE question = ?", (core.normalise(question),)).fetchone()
    return dict(row) if row else None


def answer_count():
    with contextlib.closing(db.connect()) as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM answers").fetchone()["n"]


def test_capture_rules():
    fresh()
    with unit():
        slot, page = unit_slot(company="Acme Ltd")
        with contextlib.closing(db.connect()) as conn:
            db.save_answer(conn, "Can you work from home?", "No", "text", "profile")
        hit(page, "submit", [
            item("Can you work weekends?", "Yes"),
            item("Middle name", ""),
            item("Notice period", "One month", "amber", "One month", "select"),
            item("Can you work from home?", "Yes", "amber", "No"),
            item("Why this role?", "I admire Acme a lot"),
            item("Tell us more", "x" * 301, kind="textarea"),
        ])
        flush()
        assert get(slot.job["id"])["status"] == "applied" and slot.done
        weekends = answer_row("Can you work weekends?")
        assert weekends["answer"] == "Yes" and weekends["source"] == "learned", weekends
        home = answer_row("Can you work from home?")
        assert home["answer"] == "Yes" and home["source"] == "profile", home  # the newest answer wins, the source stays
        for q in ("Middle name", "Notice period", "Why this role?", "Tell us more"):
            row = answer_row(q)
            assert row is None or row["answer"] == "", (q, row)


def test_payload_validation():
    fresh()
    with unit():
        slot, page = unit_slot()
        good = item("Q", "a")
        for bad in ("x", None, 5, {"label": "Q"}, [good] * 101, [dict(good, label=5)], [dict(good, state="ok")],
                    [dict(good, kind="file")], [dict(good, kind="checkbox")], [dict(good, kind="password")],
                    [dict(good, label="q" * 501)], [dict(good, value=5)], [dict(good, value="v" * 2001)], ["x", 3]):
            assert autofill._clean_items(bad) == [], bad
            hit(page, "typed", bad)
        assert slot.typed == {} and autofill._clean_items([good, dict(good, state="x")]) == [good]
        assert hit(page, "bogus", [good]) is None and hit(page, ["submit"]) is None and slot.submitted is None
        assert autofill._on_call(None, "state") is None
        autofill.log.disabled = True  # an unhashable page is logged with a traceback and answered None
        try:
            assert autofill._on_call({"page": []}, "state") is None
        finally:
            autofill.log.disabled = False


def test_submit_idempotent():
    fresh()
    with unit():
        slot, page = unit_slot()
        job_id = slot.job["id"]
        hit(page, "submit", [item("Can you work weekends?", "Yes")])
        flush()
        assert get(job_id)["status"] == "applied" and slot.done
        with contextlib.closing(db.connect()) as conn, conn:
            conn.execute("UPDATE jobs SET status_changed_at = '2000-01-01 00:00:00' WHERE id = ?", (job_id,))
        before = answer_count()
        hit(page, "submit", [item("Another question?", "Yes")])
        assert hit(page, "applied", [item("Another question?", "Yes")]) is None
        flush()
        assert get(job_id)["status_changed_at"] == "2000-01-01 00:00:00" and answer_count() == before
        assert answer_row("Another question?") is None


def test_submit_after_external_skip():
    fresh()
    with unit():
        slot, page = unit_slot()
        set_status_sql(slot.job["id"], "skipped")
        hit(page, "submit", [item("Can you work weekends?", "Yes")])
        flush()
        assert get(slot.job["id"])["status"] == "skipped" and slot.done


def test_typed_accumulates():
    fresh()
    with unit():
        slot, page = unit_slot()
        hit(page, "typed", item("Can you work weekends?", "Yes"))
        hit(page, "submit", [item("Do you drive?", "No")])
        flush()
        assert answer_row("Can you work weekends?")["answer"] == "Yes" and answer_row("Do you drive?")["answer"] == "No"


def test_untracked_and_self_click():
    fresh()
    with unit():
        slot, page = unit_slot()
        stranger = FakePage()
        before = answer_count()
        for op in autofill.OPS:
            assert hit(stranger, op, [item("Q?", "a")]) is None
        flush()
        assert answer_count() == before and get(slot.job["id"])["status"] == "filling"
        slot.clicking = True  # the app's own Apply click
        assert hit(page, "submit", [item("Q?", "a")]) is None and slot.submitted is None
        assert hit(page, "click", [item("Q?", "a")], "Submit") is None and slot.submitted is None
        flush()
        assert get(slot.job["id"])["status"] == "filling"
        slot.clicking, slot.done = False, True
        for op in autofill.OPS:
            assert hit(page, op, [item("Q?", "a")]) is None
        assert slot.submitted is None and slot.typed == {}


def test_submit_text_rule():
    fresh()
    with unit():
        for text in ("Next", "Continue", "Save and continue", "Back", "Previous", "", None, 5, "Save and submit",
                     "Send", "Apply", "Send code", "Send me a code", "Apply filters", "Apply now"):
            slot, page = unit_slot()
            hit(page, "submit", [item("Q?", "a")], text)
            flush()
            assert slot.submitted is None and not slot.done and get(slot.job["id"])["status"] == "filling", text
            autofill.slots.clear()
        for text in ("Submit", "Submit application", "Send application", "Send the form", " Submit my application! "):
            slot, page = unit_slot()
            hit(page, "submit", [], text)
            flush()
            assert get(slot.job["id"])["status"] == "applied", text
        slot, page = unit_slot()
        slot.pw = True  # a login page's "Submit" is not the application
        hit(page, "submit", [], "Submit")
        hit(page, "click", [], "Submit")
        assert slot.submitted is None
        for text in ("Apply", "Apply now", "apply for this job", "Apply and send CV", "Send me job alerts", "Next", "", None):
            slot, page = unit_slot()
            hit(page, "click", [], text)
            assert slot.submitted is None, text
        for text in ("Submit", "Send application", "Submit my application", " Submit now! "):
            slot, page = unit_slot()
            hit(page, "click", [], text)
            assert slot.submitted == [], text
        assert autofill._is_final("Save and submit") is False and autofill._is_final("Submit application")
        assert autofill._is_final("x" * 200 + "Submit") is False and autofill._is_final("Submit" + " " * 300 + "next") is True


def test_submit_db_error_retries():
    fresh()
    with unit():
        slot, page = unit_slot()
        job_id = slot.job["id"]
        real, failures = db.fill_set, []

        def flaky(conn, jid, to, reason=""):
            if not failures:
                failures.append(1)
                raise sqlite3.OperationalError("database is locked")
            return real(conn, jid, to, reason)

        hit(page, "submit", [item("Can you work weekends?", "Yes")])
        with patched(db, "fill_set", flaky):
            raises(sqlite3.OperationalError, flush)
            assert not slot.done and slot.submitted is not None and get(job_id)["status"] == "filling"
            flush()
        assert get(job_id)["status"] == "applied" and slot.done and slot.submitted is None
        assert answer_row("Can you work weekends?")["answer"] == "Yes" and answer_count() == len(db.SEED_QUESTIONS) + 1


def person_setup(path="/form_a"):
    """Profile and CV saved, no visa answer: Form A's required visa select stays red."""
    fresh()
    save_profile()
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c = app.app.test_client()
    job_id = add_job(path)
    queue(c, job_id)
    ticks(lambda: statuses()[job_id] == "needs_input")
    return job_id


def test_false_submit_detection():
    if not live():
        return
    # (a) native validation blocks the submit: the event never fires
    a = person_setup()
    on_page(a, lambda p: p.click("text=Submit application"))
    n_ticks(3)
    assert statuses()[a] == "needs_input" and COUNTS["POST /post"] == 0
    # (b) a script-created submit event is not trusted
    on_page(a, lambda p: p.evaluate("() => document.querySelector('form').dispatchEvent(new Event('submit', {cancelable: true}))"))
    n_ticks(3)
    assert statuses()[a] == "needs_input" and a in autofill.slots
    # (c) controls outside a form
    fresh()
    seed_applicant()
    c = run_job("/spa", lambda i: statuses()[i] == "ready")
    on_page(c, lambda p: p.click("text=Next"))
    on_page(c, lambda p: p.click("a"))
    n_ticks(3)
    assert statuses()[c] == "ready" and c in autofill.slots
    on_page(c, lambda p: p.click("text=Send application"))
    ticks(lambda: statuses()[c] == "applied")
    # (d) Next inside a form
    fresh()
    seed_applicant()
    d = run_job("/step1", lambda i: statuses()[i] == "ready")
    on_page(d, lambda p: p.click("text=Next"))
    ticks(lambda: url_path(d) == "/step2" and statuses()[d] == "ready")
    assert COUNTS["POST /step2"] == 1 and statuses()[d] == "ready" and d in autofill.slots
    on_page(d, lambda p: p.click("text=Submit application"))
    ticks(lambda: statuses()[d] == "applied")
    assert COUNTS["POST /post"] == 1
    # (e) non-form clicks over filled fields
    fresh()
    seed_applicant()
    e = run_job("/apply_outside", lambda i: statuses()[i] == "ready")
    for text in ("Apply and send CV", "Send me job alerts"):
        on_page(e, lambda p: p.click("text=" + text))
        n_ticks(3)
        assert statuses()[e] == "ready" and e in autofill.slots, text
    on_page(e, lambda p: p.click("text=Apply now"))
    ticks(lambda: url_path(e) == "/form_b" and statuses()[e] == "ready")
    assert e in autofill.slots and COUNTS["POST /post"] == 0


def test_bar_ops():
    fresh()
    with unit():
        slot, page = unit_slot()
        slot.status, slot.reason = "needs_input", "Visa"
        assert hit(page, "state") == {"title": "Data Analyst", "status": "needs_input", "reason": "Visa", "board": False, "pos": None}
        with patched(autofill, "bar_pos", None):
            assert hit(page, "move", [0.25, 1.5]) == {"ok": True} and hit(page, "state")["pos"] == [0.25, 1.0]  # kept inside the window
            hit(page, "move", ["x", 0.1])
            hit(page, "move", [float("nan"), 0.1])
            assert autofill.bar_pos == [0.25, 1.0]
        got = hit(page, "save", [item("Can you work weekends?", "Yes"), item("Why Acme?", "I love Acme")])
        assert got == {"saved": 1, "skipped": [{"question": "why acme", "reason": "Not saved: mentions the company"}]}, got
        assert get(slot.job["id"])["status"] == "filling" and not slot.done
        records = []

        class Grab(logging.Handler):
            def emit(self, record):
                records.append(record)

        def boom(*a, **k):
            raise sqlite3.OperationalError("database is locked")

        grab = Grab()
        autofill.log.addHandler(grab)
        try:
            with patched(db, "save_answer", boom):
                assert hit(page, "save", [item("Another question?", "Yes")]) is None
        finally:
            autofill.log.removeHandler(grab)
        assert len(records) == 1 and records[0].levelno == logging.ERROR, records
        assert "save" in records[0].getMessage() and str(slot.job["id"]) in records[0].getMessage()
        assert hit(page, "applied", [item("Do you drive?", "No")]) == {"ok": True}
        flush()
        assert get(slot.job["id"])["status"] == "applied" and slot.done and answer_row("Do you drive?")["answer"] == "No"


def test_bar_requeue():
    fresh()
    with unit():
        slot, page = unit_slot()
        assert hit(page, "requeue") == {"ok": True}
        assert get(slot.job["id"])["status"] == "queued" and get(slot.job["id"])["fill_reason"] == ""
        assert hit(page, "requeue") is None  # no longer in a tab: the bar says it could not
        assert hit(page, "skip") is None  # the old op is gone
    if not live():
        return
    a = person_setup()
    page_a = autofill.slots[a].page
    assert autofill._on_call({"page": page_a}, "requeue") == {"ok": True}
    n_ticks(1)
    assert statuses()[a] == "queued" and a not in autofill.slots
    assert browser.submit(lambda pw: page_a.is_closed()).result(30) and COUNTS["POST /post"] == 0
    n_ticks(3)
    assert statuses()[a] == "queued" and a not in autofill.slots  # not reopened, and its closed tab is not a skip (06 D-02)


def bars(page):
    return browser.submit(lambda pw: page.evaluate("document.querySelectorAll('[data-jh-bar]').length")).result(30)


def open_popup(job_id, selector):
    """The person clicks a link on the job's tab and the page opens a new tab."""
    def click(pw):
        page = autofill.slots[job_id].page
        with page.expect_popup() as info:
            page.click(selector)
        return info.value
    return browser.submit(click).result(30)


def close_tabs(*pages):
    """Close untracked tabs a test opened; fresh() only closes tabs in autofill.PAGES."""
    browser.submit(lambda pw: [p.close() for p in pages if p is not None and not p.is_closed()]).result(30)


def no_bar_for(page, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:  # a bar built just before the slot was dropped goes at the next 2 s poll
        n_ticks(1)
    assert bars(page) == 0


def test_bar_live():
    if not live():
        return
    a = person_setup()  # Form A, needs_input: the visa question
    page_a = autofill.slots[a].page
    ticks(lambda: bars(page_a) == 1, 3)
    stranger = browser.submit(lambda pw: autofill.ctx.new_page()).result(30)  # a tab the app does not track
    browser.submit(lambda pw: stranger.goto(BASE + "/form_b")).result(30)
    no_bar_for(stranger)
    assert on_page(a, lambda p: p.evaluate("n => typeof window[n]", autofill.BINDING)) == "undefined"  # page scripts cannot call the binding
    state = autofill._on_call({"page": page_a}, "state")  # the bar's poll has just done the same through the page (bars == 1 above)
    assert state["status"] == "needs_input" and state["reason"] == "Do you require visa sponsorship?", state
    assert set(state) == {"title", "status", "reason", "board", "pos"}
    on_page(a, lambda p: p.select_option("#visa", label="No"))
    on_page(a, lambda p: p.click("text=Submit application"))
    ticks(lambda: statuses()[a] == "applied")
    no_bar_for(page_a)  # the confirmation page is no longer tracked
    browser.submit(lambda pw: stranger.close()).result(30)
    seed_applicant()
    j = run_job("/listing_popup", lambda i: statuses()[i] == "ready")
    popup = autofill.slots[j].page
    assert url_path(j) == "/form_b"
    ticks(lambda: bars(popup) == 1, 5)
    n_ticks(3)
    assert bars(popup) == 1


def panel(job_id):
    """The panel operation for the job tab's top frame, as the bar calls it (the page can no longer call the binding itself)."""
    return autofill._on_call({"page": autofill.slots[job_id].page, "frame": FakeFrame()}, "panel")


def test_tracer_board_panel():
    fresh()
    if not live():
        return
    seed_applicant()  # profile, CV and the saved visa answer "No"
    c = app.app.test_client()
    set_cap(c, 1)
    board = add_job("/board", source="linkedin", score=80)
    other = add_job("/form_b", score=70)  # lower score, normal job
    queue(c, board, other)
    ticks(lambda: statuses()[board] == "needs_input")
    assert get(board)["fill_reason"] == "Job board: copy answers from the panel"
    n_ticks(5)
    assert statuses()[other] == "queued"  # the board tab holds its cap slot (D-19)
    assert get(board)["status"] == "needs_input" and url_path(board) == "/board"
    untouched = on_page(board, lambda p: p.evaluate("""() => [document.querySelectorAll('[data-jh],[data-jh-apply]').length,
        [...document.querySelectorAll('input,select,textarea')].every(e => e.value === '' && e.style.outline === '')]"""))
    assert untouched == [0, True], untouched
    assert COUNTS["POST /post"] == 0
    got = panel(board)
    assert set(got) == {"profile", "answers", "cover"}, got
    assert ["Full name", "Ada Lovelace"] in got["profile"] and ["Last name", "Lovelace"] in got["profile"], got["profile"]
    assert ["do you require visa sponsorship", "No"] in [a[:2] for a in got["answers"]], got["answers"]
    assert all(a and type(i) is int for _, a, i in got["answers"]) and all(v for _, v in got["profile"])
    with contextlib.closing(db.connect()) as conn:
        assert got["cover"] == db.cover_letter_text(conn, get(board)) and "Ada Lovelace" in got["cover"]
    ticks(lambda: bars(autofill.slots[board].page) == 1, 5)


class FakeFrame:
    def __init__(self, parent=None):
        self.parent_frame = parent


def panel_call(page, parent=None):
    return autofill._on_call({"page": page, "frame": FakeFrame(parent)}, "panel")


def test_panel_gate():
    fresh()
    seed_applicant()
    with unit():
        plain, plain_page = unit_slot()
        board, board_page = unit_slot(source="linkedin")
        board.board = True
        assert set(panel_call(plain_page)) == {"profile", "answers", "cover"}  # Show answers is on every application tab
        assert panel_call(board_page, FakeFrame()) is None  # an iframe
        assert panel_call(FakePage()) is None  # an untracked page
        got = panel_call(board_page)
        assert got is not None and set(got) == {"profile", "answers", "cover"}, got
        board.done = True
        assert panel_call(board_page) is None  # a finished job


def test_bar_forget():
    """Remove on a saved answer in Show answers deletes it; a bad id or a second click changes nothing."""
    fresh()
    seed_applicant()
    with unit():
        slot, page = unit_slot()
        visa = next(a for a in panel_call(page)["answers"] if a[0] == "do you require visa sponsorship")
        assert hit(page, "forget", "1") is None and hit(page, "forget", True) is None  # only an int id
        assert answer_row("Do you require visa sponsorship?") is not None
        assert hit(page, "forget", visa[2]) == {"ok": True}
        assert answer_row("Do you require visa sponsorship?") is None
        assert visa[0] not in [a[0] for a in panel_call(page)["answers"]]
        assert hit(page, "forget", visa[2]) == {"ok": False}  # already gone
        slot.done = True
        assert hit(page, "forget", 1) is None  # a finished job's tab has no bar


def test_board_never_operated():
    fresh()
    if not live():
        return
    seed_applicant()
    with patched(autofill, "NO_FORM_SECONDS", 1):
        job_id = add_job("/listing", source="indeed")
        queue(app.app.test_client(), job_id)
        ticks(lambda: statuses()[job_id] == "needs_input")
        n_ticks(10)
    assert get(job_id)["fill_reason"] == autofill.REASON_BOARD and COUNTS["/form_b"] == 0 and COUNTS["POST /post"] == 0
    assert on_page(job_id, lambda p: p.evaluate("document.querySelectorAll('[data-jh],[data-jh-apply]').length")) == 0


def test_board_tab_close_skips():
    fresh()
    if not live():
        return
    save_profile()
    c = app.app.test_client()
    set_cap(c, 1)
    a = add_job("/board", source="reed")
    queue(c, a)
    ticks(lambda: statuses()[a] == "needs_input")
    keep = other_tab()
    try:
        on_page(a, lambda p: p.close())  # the person closes the board tab
        ticks(lambda: statuses()[a] == "skipped")
        n_ticks(3)
        assert a not in autofill.slots and statuses()[a] == "skipped"
    finally:
        close_tabs(keep)


def test_board_popup_adopted():
    fresh()
    if not live():
        return
    seed_applicant()
    with patched(core, "BOARD_DOMAINS", core.BOARD_DOMAINS + ("localhost",)):  # localhost stands in for a second board host
        j = add_job("/board_popup", source="linkedin")
        queue(app.app.test_client(), j)
        ticks(lambda: statuses()[j] == "needs_input")
        board_page = autofill.slots[j].page
        other, blank = open_popup(j, "#other_board"), open_popup(j, "#blank")
        stranger = browser.submit(lambda pw: autofill.ctx.new_page()).result(30)
        browser.submit(lambda pw: stranger.goto(BASE + "/form_b")).result(30)
        n_ticks(5)
        assert autofill.slots[j].page is board_page and autofill.slots[j].board
        assert statuses()[j] == "needs_input" and get(j)["fill_reason"] == autofill.REASON_BOARD
        assert not any(p in autofill.PAGES for p in (other, blank, stranger))
        for p in (other, blank, stranger):
            browser.submit(lambda pw, p=p: p.close()).result(30)
        popup = open_popup(j, "#employer")
        ticks(lambda: statuses()[j] == "ready")
    assert autofill.slots[j].page is popup and url_path(j) == "/form_b"
    assert on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"
    assert autofill._on_call({"page": popup}, "state")["board"] is False
    assert board_page not in autofill.PAGES and browser.submit(lambda pw: board_page.is_closed()).result(30) is False
    ticks(lambda: bars(popup) == 1, 5)
    no_bar_for(board_page)
    assert COUNTS["POST /post"] == 0
    browser.submit(lambda pw: board_page.close()).result(30)


def test_board_popup_same_board():
    """A board tab's popup on the same board (Totaljobs opens its application form in one) takes the job and the bar, still as a board."""
    fresh()
    if not live():
        return
    seed_applicant()
    c = app.app.test_client()
    with stand_ins():
        j = board_job("/board_popup")  # its Apply on company site link stays on board.localhost here
        queue(c, j)
        ticks(lambda: statuses()[j] == "needs_input")
        board_page = autofill.slots[j].page
        popup = open_popup(j, "#employer")
        ticks(lambda: autofill.slots[j].page is popup)
        n_ticks(3)
        slot = autofill.slots[j]
        assert slot.board and slot.board_page is board_page and get(j)["fill_reason"] == autofill.REASON_BOARD
        assert scanned(j) == 0 and on_page(j, lambda p: p.input_value("#fn")) == ""  # a board page is never filled
        ticks(lambda: bars(popup) == 1, 5)
        on_page(j, lambda p: p.close())  # back to the board tab when the application tab closes
        ticks(lambda: autofill.slots[j].page is board_page)
        assert autofill.slots[j].board and statuses()[j] == "needs_input"
        ticks(lambda: bars(board_page) == 1, 5)
    assert COUNTS["POST /post"] == 0


def test_board_popup_falls_back():
    fresh()
    if not live():
        return
    seed_applicant()
    j = add_job("/board_popup", source="indeed")
    queue(app.app.test_client(), j)
    ticks(lambda: statuses()[j] == "needs_input")
    board_page = autofill.slots[j].page
    open_popup(j, "#employer")
    ticks(lambda: statuses()[j] == "ready")
    assert autofill.slots[j].board_page is board_page
    with patched(core, "BOARD_DOMAINS", core.BOARD_DOMAINS + ("localhost",)):
        on_page(j, lambda p: p.goto("http://localhost:%d/simple" % _server.server_address[1]))  # the employer's tab moves on to a board host
        n_ticks(5)
        assert on_page(j, lambda p: p.input_value("#fn")) == ""
        assert on_page(j, lambda p: p.evaluate("document.querySelectorAll('[data-jh]').length")) == 0
        on_page(j, lambda p: p.close())
        ticks(lambda: j in autofill.slots and autofill.slots[j].page is board_page)
    assert autofill.slots[j].board and statuses()[j] == "needs_input" and get(j)["fill_reason"] == autofill.REASON_BOARD
    ticks(lambda: bars(board_page) == 1, 5)
    keep = other_tab()
    try:
        on_page(j, lambda p: p.close())  # and then the board tab: the person does not want the job
        ticks(lambda: statuses()[j] == "skipped")
        n_ticks(3)
        assert j not in autofill.slots and statuses()[j] == "skipped"
    finally:
        close_tabs(keep)


def test_own_browser_popup():
    """A board tab's popup that is already on a site that blocks Job Helper's window takes the job and is opened in the person's own browser."""
    fresh()
    if not live():
        return
    seed_applicant()
    opened = []
    with patched(core, "BOARD_DOMAINS", core.BOARD_DOMAINS + ("localhost",)), patched(core, "OWN_BROWSER_DOMAINS", ("localhost",)), \
            patched(autofill.browser, "open_own", opened.append):
        j = add_job("/board_popup", source="linkedin")
        queue(app.app.test_client(), j)
        ticks(lambda: statuses()[j] == "needs_input")
        board_page = autofill.slots[j].page
        popup = open_popup(j, "#other_board")
        ticks(lambda: autofill.slots[j].page is popup)
        n_ticks(3)
        assert len(opened) == 1 and urlsplit(opened[0]).hostname == "localhost" and urlsplit(opened[0]).path == "/form_b", opened
        assert statuses()[j] == "needs_input" and get(j)["fill_reason"] == autofill.REASON_HANDOFF
        assert browser.submit(lambda pw: popup.input_value("#fn")).result(30) == ""  # never filled
        close_tabs(popup)
        ticks(lambda: autofill.slots[j].page is board_page)
        assert len(opened) == 1
    assert COUNTS["POST /post"] == 0


@contextlib.contextmanager
def stand_ins():
    """Two boards (board.localhost, board2.localhost) and a Google sign-in (signin.localhost) on the loopback server."""
    with patched(core, "BOARD_DOMAINS", core.BOARD_DOMAINS + ("board.localhost", "board2.localhost")):
        with patched(core, "SIGNIN_DOMAINS", core.SIGNIN_DOMAINS + ("signin.localhost",)):
            yield


def board_job(path, url=None):
    """A job whose own link is on the board stand-in."""
    return add_job(path, url=url or "%s%s?n=%d" % (host("board"), path, next(_urls)), source="adzuna")


def scanned(job_id):
    return on_page(job_id, lambda p: p.evaluate("document.querySelectorAll('[data-jh]').length"))


def host_of(job_id):
    return urlsplit(on_page(job_id, lambda p: p.url)).hostname


def test_board_same_tab_fills():
    """A board tab that itself moves to the employer (a link, a 302 after a click, a 302 on opening) is the job's tab like an adopted popup."""
    fresh()
    if not live():
        return
    seed_applicant()
    c = app.app.test_client()
    set_cap(c, 6)
    with stand_ins():
        for link in ("#employer", "#land"):
            j = board_job("/board_same")
            queue(c, j)
            ticks(lambda: statuses()[j] == "needs_input")
            assert get(j)["fill_reason"] == autofill.REASON_BOARD and autofill.slots[j].board
            n_ticks(3)
            assert scanned(j) == 0
            on_page(j, lambda p: p.click(link))
            ticks(lambda: statuses()[j] == "ready")
            assert url_path(j) == "/form_b" and host_of(j) == "127.0.0.1"
            assert on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"
            state = autofill._on_call({"page": autofill.slots[j].page}, "state")  # what the bar shows
            assert state["board"] is False and state["status"] == "ready" and state["reason"] == "", state
            assert autofill.slots[j].board_page is None and not autofill.slots[j].board
        opened = board_job("/land")  # the board's own link answers with a 302 to the employer's form
        queue(c, opened)
        ticks(lambda: statuses()[opened] == "ready")
        assert url_path(opened) == "/form_b" and on_page(opened, lambda p: p.input_value("#fn")) == "Ada Lovelace"
        # an employer page with no form yet: the bar leaves the board reason
        quiet = board_job("/board_same")
        queue(c, quiet)
        ticks(lambda: statuses()[quiet] == "needs_input")
        on_page(quiet, lambda p: p.click("#nothing"))
        ticks(lambda: not autofill.slots[quiet].board)
        state = autofill._on_call({"page": autofill.slots[quiet].page}, "state")
        assert state["board"] is False and state["reason"] == "" and state["status"] == "filling", state
        assert url_path(quiet) == "/nothing"
    assert COUNTS["POST /post"] == 0


def test_board_tab_stops_on_boards():
    """Another board, a sign-in page and the board again are never the employer: nothing is scanned or filled until the tab is on the employer."""
    fresh()
    if not live():
        return
    seed_applicant()
    with stand_ins():
        j = board_job("/board_same")
        queue(app.app.test_client(), j)
        ticks(lambda: statuses()[j] == "needs_input")

        def stays_board():
            n_ticks(5)
            slot = autofill.slots[j]
            assert slot.board and statuses()[j] == "needs_input" and get(j)["fill_reason"] == autofill.REASON_BOARD
            assert scanned(j) == 0 and on_page(j, lambda p: p.evaluate("document.querySelectorAll('input').length ? [...document.querySelectorAll('input')].every(e => e.value === '') : true"))

        on_page(j, lambda p: p.click("#other"))
        assert host_of(j) == "board2.localhost"
        stays_board()
        on_page(j, lambda p: p.click("#signin"))
        assert host_of(j) == "signin.localhost" and url_path(j) == "/form_b"
        stays_board()
        on_page(j, lambda p: p.goto(BASE + "/form_b"))  # signed in: the employer
        ticks(lambda: statuses()[j] == "ready")
        assert on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace" and not autofill.slots[j].board
        on_page(j, lambda p: p.goto(host("board") + "/form_b"))  # back to a board: filling stops
        n_ticks(5)
        assert scanned(j) == 0 and on_page(j, lambda p: p.input_value("#fn")) == ""
        on_page(j, lambda p: p.goto(BASE + "/form_b"))  # and carries on at the employer
        ticks(lambda: on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace")
    assert COUNTS["POST /post"] == 0


def test_board_source_off_board_link_stays_board():
    """A board-source job whose own link is not on a board host cannot show it left a board: it never flips, however the tab moves."""
    fresh()
    if not live():
        return
    seed_applicant()
    j = add_job("/board_same", source="adzuna")  # the link is on the loopback host, which is no board
    queue(app.app.test_client(), j)
    ticks(lambda: statuses()[j] == "needs_input")
    assert get(j)["fill_reason"] == autofill.REASON_BOARD
    with stand_ins():
        on_page(j, lambda p: p.click("#employer"))
        assert url_path(j) == "/form_b"
        n_ticks(6)
    assert autofill.slots[j].board and get(j)["fill_reason"] == autofill.REASON_BOARD
    assert scanned(j) == 0 and on_page(j, lambda p: p.input_value("#fn")) == "" and COUNTS["POST /post"] == 0


class UrlPage:
    """A page that knows only its address and whether it has loaded; any other use is a scan, a fill or a click."""
    def __init__(self, url, ready="complete"):
        self.url, self.ready = url, ready

    def evaluate(self, js):
        if isinstance(self.ready, Exception):
            raise self.ready
        assert js == "document.readyState", js
        return self.ready

    def __getattr__(self, name):
        raise AssertionError("the page was used: " + name)


def test_left_board_rules():
    fresh()
    with unit():
        slot, _ = unit_slot(url="https://www.adzuna.co.uk/jobs/details/9", source="adzuna")

        def left(url, ready="complete", job_url=None):
            slot.job["url"] = job_url or "https://www.adzuna.co.uk/jobs/details/9"
            slot.page = UrlPage(url, ready)
            return autofill._left_board(slot)

        assert left("https://boards.greenhouse.io/acme/jobs/1") and left("https://boards.greenhouse.io/acme/jobs/1", "interactive")
        assert left("http://example.com/apply")
        assert not left("https://boards.greenhouse.io/acme/jobs/1", "loading")  # a hop still loading
        assert not left("https://boards.greenhouse.io/acme/jobs/1", autofill.Error("navigating"))
        for url in ("about:blank", "", "chrome-error://chromewebdata/", "file:///etc/passwd", "data:text/html,hi"):
            assert not left(url), url  # blank and error pages
        for url in ("https://www.linkedin.com/jobs/view/1", "https://www.adzuna.co.uk/jobs/land/ad/1", "https://accounts.google.com/o/oauth2/auth",
                    "https://login.microsoftonline.com/common", "https://appleid.apple.com/auth"):
            assert not left(url), url  # a board and a sign-in are not the employer
        assert not left("https://boards.greenhouse.io/acme/jobs/1", job_url="https://click.example.com/r?x=1")  # its own link is no board


def test_hosts_never_scanned():
    """Every board and sign-in host, and its subdomains, is left alone by a step of any tab: the fake page fails on any scan, fill or click."""
    fresh()
    opened = []
    with unit(), contextlib.closing(db.connect()) as conn, patched(autofill.browser, "open_own", opened.append):  # a real browser never opens in tests
        for domain in core.BOARD_DOMAINS + core.SIGNIN_DOMAINS:
            for url in ("https://%s/x" % domain, "https://www.%s/jobs/1?q=2" % domain):
                slot, _ = unit_slot(source="remotive", title="Job %d" % next(_urls))
                slot.page = UrlPage(url)
                slot.sig = None
                autofill._step(conn, slot)  # an employer-style slot that is now on the host
                assert slot.sig is None and not slot.board, url
                board, _ = unit_slot(url="https://www.linkedin.com/jobs/view/%d" % next(_urls), source="linkedin", title="Job %d" % next(_urls))
                board.board, board.page = True, UrlPage(url)
                autofill._step(conn, board)
                assert board.board and board.sig is None, url
        lookalike, _ = unit_slot(source="remotive", title="Lookalike")
        lookalike.page = UrlPage("https://accounts.google.com.evil.io/x")
        raises(AssertionError, autofill._step, conn, lookalike)  # not a sign-in host: the step goes on to scan it
    assert len(opened) == 4 and all(core.own_browser(u) for u in opened), opened  # cv-library.co.uk: two addresses, an employer-style and a board slot each


def test_own_browser_handoff():
    """A tab on a site that blocks Job Helper's window is opened once in the person's own browser, never scanned, and the job says so."""
    fresh()
    opened = []
    cv = "https://www.cv-library.co.uk/job/225939425/net-software-developer?utm_source=adz"
    with unit(), contextlib.closing(db.connect()) as conn, patched(autofill.browser, "open_own", opened.append):
        slot, _ = unit_slot(url="https://www.adzuna.co.uk/jobs/details/%d" % next(_urls), source="adzuna", title="Job %d" % next(_urls))
        slot.board, slot.page = True, UrlPage(cv)
        for _ in range(3):
            autofill._step(conn, slot)
        assert opened == [cv], opened
        assert slot.status == "needs_input" and slot.reason == autofill.REASON_HANDOFF
        assert statuses()[slot.job["id"]] == "needs_input" and get(slot.job["id"])["fill_reason"] == autofill.REASON_HANDOFF
        del opened[:]
        login = "https://www.cv-library.co.uk/login?jobId=1"  # stands for the Blocked page: the address stays CV-Library's
        emp, _ = unit_slot(source="remotive", title="Job %d" % next(_urls))
        emp.page, emp.sig = UrlPage(login), None
        autofill._step(conn, emp)
        assert opened == [login] and emp.reason == autofill.REASON_HANDOFF and get(emp.job["id"])["fill_reason"] == autofill.REASON_HANDOFF
        emp.started -= autofill.NO_FORM_SECONDS + 5  # long past the no-form wait: the reason stays
        autofill._step(conn, emp)
        assert opened == [login] and emp.reason == autofill.REASON_HANDOFF
        del opened[:]
        reed, _ = unit_slot(url="https://www.reed.co.uk/jobs/%d" % next(_urls), source="reed", title="Job %d" % next(_urls))
        reed.board, reed.page = True, UrlPage("https://www.reed.co.uk/jobs/1")
        autofill._step(conn, reed)
        assert opened == [] and reed.reason != autofill.REASON_HANDOFF


def test_signin_same_tab_left_alone():
    fresh()
    if not live():
        return
    seed_applicant()
    with stand_ins():
        j = add_job("/signin_same")
        queue(app.app.test_client(), j)
        ticks(lambda: j in autofill.slots and autofill.slots[j].sig is not None)
        on_page(j, lambda p: p.click("#google"))
        assert host_of(j) == "signin.localhost"
        n_ticks(6)
        assert scanned(j) == 0 and on_page(j, lambda p: p.input_value("#fn")) == "" and statuses()[j] != "ready"
        on_page(j, lambda p: p.goto(BASE + "/form_b"))  # signed in: the employer's page
        ticks(lambda: statuses()[j] == "ready")
        assert on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"
        on_page(j, lambda p: p.goto(host("signin") + "/form_b"))  # the same form's address on the way back from a sign-in is a new page
        n_ticks(4)
        assert scanned(j) == 0 and on_page(j, lambda p: p.input_value("#fn")) == ""
        on_page(j, lambda p: p.goto(BASE + "/form_b"))
        ticks(lambda: on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace")
    assert COUNTS["POST /post"] == 0


def test_signin_popup_never_takes_over():
    fresh()
    if not live():
        return
    seed_applicant()
    c = app.app.test_client()
    popups = []
    try:
        with stand_ins():
            j = add_job("/signin_popup")
            queue(c, j)
            ticks(lambda: j in autofill.slots and autofill.slots[j].sig is not None)
            page = autofill.slots[j].page
            popups.append(open_popup(j, "#google"))
            n_ticks(6)
            assert autofill.slots[j].page is page and popups[0] not in autofill.PAGES
            assert browser.submit(lambda pw: popups[0].evaluate("document.querySelectorAll('[data-jh]').length")).result(30) == 0
            assert browser.submit(lambda pw: popups[0].input_value("#fn")).result(30) == ""
            popups.append(open_popup(j, "#employer"))  # control: the employer's own popup is adopted
            ticks(lambda: statuses()[j] == "ready")
            assert autofill.slots[j].page is popups[1] and on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"
            # the app's own Apply click that opens a sign-in popup: the listing stays the job's tab and is not closed
            a = add_job("/listing_signin")
            queue(c, a)
            ticks(lambda: a in autofill.slots and autofill.slots[a].clicked_apply)
            n_ticks(6)
            listing = autofill.slots[a].page
            assert url_path(a) == "/listing_signin" and browser.submit(lambda pw: listing.is_closed()).result(30) is False
            sign = browser.submit(lambda pw: [p for p in autofill.ctx.pages if p not in autofill.PAGES and "signin.localhost" in p.url]).result(30)
            assert sign and not any(p in autofill.PAGES for p in sign)
            popups.extend(sign)
    finally:
        close_tabs(*popups)
    assert COUNTS["POST /post"] == 0


def test_popup_after_board_fallback():
    """G-06-4: board -> employer -> SuccessFactors tab closes -> board again -> the person's own popup is still tracked and filled."""
    fresh()
    if not live():
        return
    seed_applicant()
    c = app.app.test_client()
    j = add_job("/board_emp", source="linkedin")
    queue(c, j)
    ticks(lambda: statuses()[j] == "needs_input")
    board_page = autofill.slots[j].page
    d = blank = sso = None
    try:
        assert get(j)["fill_reason"] == autofill.REASON_BOARD
        a = open_popup(j, "#employer")  # the app clicks Apply on the employer listing; the SF tab takes over
        ticks(lambda: autofill.slots[j].page is not a and url_path(j) == "/sf_job")
        b = autofill.slots[j].page
        browser.submit(lambda pw: b.close()).result(30)
        ticks(lambda: autofill.slots[j].page is board_page and autofill.slots[j].board)
        open_popup(j, "#employer")  # clicked_apply must have been reset: this fresh employer tab gets its own Apply click
        ticks(lambda: autofill.slots[j].page is not board_page and url_path(j) == "/sf_job")
        d = autofill.slots[j].page
        blank = open_popup(j, "#share")
        n_ticks(3)
        assert autofill.slots[j].page is d and blank not in autofill.PAGES
        browser.submit(lambda pw: blank.close()).result(30)  # _open_slot reuses untracked blank tabs
        autofill.replan()  # d is unscanned again: the person's popup must wait for its first scan
        e = open_popup(j, "#in")
        browser.submit(lambda pw: e.wait_for_url("**/form_b")).result(30)
        n_ticks(1)
        assert autofill.slots[j].page is d
        ticks(lambda: statuses()[j] == "ready")
        assert autofill.slots[j].page is e and url_path(j) == "/form_b"
        assert on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"
        assert browser.submit(lambda pw: d.is_closed()).result(30) is False and d not in autofill.PAGES and autofill.slots[j].parent_page is d
        assert board_page not in autofill.PAGES and browser.submit(lambda pw: board_page.is_closed()).result(30) is False
        s = add_job("/signin_sso")  # a login page keeps its own popups
        queue(c, s)
        ticks(lambda: statuses()[s] == "needs_input" and get(s)["fill_reason"] == autofill.REASON_LOGIN)
        sso = open_popup(s, "#sso")
        browser.submit(lambda pw: sso.wait_for_url("**/form_b")).result(30)
        n_ticks(5)
        assert url_path(s) == "/signin_sso" and sso not in autofill.PAGES
        assert browser.submit(lambda pw: sso.evaluate("document.querySelectorAll('[data-jh]').length")).result(30) == 0  # never scanned or filled
        assert COUNTS["POST /post"] == 0
    finally:
        close_tabs(board_page, d, blank, sso)


def test_sso_popup_falls_back_to_opener():
    """CR-01: a person-path sign-in popup keeps its opener open; when the popup closes the job returns to the opener and fills."""
    fresh()
    if not live():
        return
    seed_applicant()
    j = add_job("/sso_only")
    queue(app.app.test_client(), j)
    ticks(lambda: j in autofill.slots and autofill.slots[j].sig is not None)
    opener = autofill.slots[j].page
    popup = None
    try:
        popup = open_popup(j, "#sso")
        ticks(lambda: autofill.slots[j].page is popup and get(j)["fill_reason"] == autofill.REASON_LOGIN)
        assert browser.submit(lambda pw: opener.is_closed()).result(30) is False, "the opener was closed"
        assert opener not in autofill.PAGES and autofill.slots[j].parent_page is opener
        browser.submit(lambda pw: popup.close()).result(30)  # an OAuth popup closes itself after sign-in
        n_ticks(1)
        assert j in autofill.slots, "the job was requeued"
        slot = autofill.slots[j]
        assert slot.page is opener and autofill.PAGES.get(opener) is slot and not slot.board
        assert statuses()[j] in db.FILL_STATUSES and statuses()[j] != "queued"
        on_page(j, lambda p: p.goto(BASE + "/form_b"))
        ticks(lambda: statuses()[j] == "ready")
        assert url_path(j) == "/form_b" and on_page(j, lambda p: p.input_value("#fn")) == "Ada Lovelace"
        assert COUNTS["POST /post"] == 0
    finally:
        close_tabs(opener, popup)


def test_stranger_popup_not_adopted():
    """WR-02: a popup opened by a different, untracked tab is never adopted (the opener check)."""
    fresh()
    if not live():
        return
    seed_applicant()
    j = add_job("/sso_only")
    queue(app.app.test_client(), j)
    ticks(lambda: j in autofill.slots and autofill.slots[j].sig is not None)
    page = autofill.slots[j].page
    other = stray = own = None
    try:
        def stray_popup(pw):
            other_page = autofill.ctx.new_page()
            other_page.goto(BASE + "/sso_only")
            with other_page.expect_popup() as info:
                other_page.click("#sso")
            info.value.wait_for_url("**/signin")
            return other_page, info.value
        other, stray = browser.submit(stray_popup).result(30)
        n_ticks(3)
        assert autofill.slots[j].page is page
        assert other not in autofill.PAGES and stray not in autofill.PAGES
        own = open_popup(j, "#sso")  # positive control: the job's own popup is adopted
        ticks(lambda: autofill.slots[j].page is own)
        assert stray not in autofill.PAGES and COUNTS["POST /post"] == 0
    finally:
        close_tabs(other, stray, own, page)


def test_form_page_keeps_popups():
    """WR-02: a page with a form keeps its popups (the has_form guard)."""
    fresh()
    if not live():
        return
    save_profile()
    j = add_job("/form_terms")
    queue(app.app.test_client(), j)
    ticks(lambda: statuses()[j] == "ready")
    page = autofill.slots[j].page
    terms = None
    try:
        terms = open_popup(j, "#terms")
        browser.submit(lambda pw: terms.wait_for_url("**/nothing")).result(30)
        n_ticks(3)
        assert autofill.slots[j].page is page and browser.submit(lambda pw: page.is_closed()).result(30) is False
        assert terms not in autofill.PAGES and statuses()[j] == "ready" and COUNTS["POST /post"] == 0
    finally:
        close_tabs(terms)


def rebuilt(job_id):
    return on_page(job_id, lambda p: p.evaluate("window.rebuilds"))


def values(job_id):
    return on_page(job_id, lambda p: [p.input_value(s) for s in ("#fn", "#ln", "#em", "#ph")])


FILLED = ["Ada", "Lovelace", "ada@example.com", "07700 900123"]


def test_autocomplete_hints_read_from_the_page():
    fresh()
    if not live():
        return
    save_profile()
    j = run_job("/hints", lambda i: statuses()[i] in db.FILL_STATUSES and statuses()[i] != "filling")
    assert on_page(j, lambda p: [p.input_value(x) for x in ("#a", "#b", "#c", "#d")]) == FILLED


def test_form_rebuilt_after_load():
    """Server-rendered React pages (Greenhouse) throw the form away and build it again about a second after load: it ends filled."""
    fresh()
    if not live():
        return
    save_profile()
    j = run_job("/rebuild_auto", lambda i: statuses()[i] == "ready")
    ticks(lambda: rebuilt(j) == 1)
    ticks(lambda: values(j) == FILLED)
    n_ticks(3)
    assert values(j) == FILLED and statuses()[j] == "ready" and not autofill.slots[j].cleared and COUNTS["POST /post"] == 0


def test_form_rebuilt_repeatedly():
    """A page that keeps rebuilding its form is filled again a few times, not for ever."""
    fresh()
    if not live():
        return
    save_profile()
    j = run_job("/rebuild", lambda i: statuses()[i] == "ready")
    assert values(j) == FILLED
    for k in range(autofill.MAX_REBUILDS):
        on_page(j, lambda p: p.evaluate("rebuild(false)"))
        ticks(lambda: values(j) == FILLED)
        assert statuses()[j] == "ready" and not autofill.slots[j].cleared
    on_page(j, lambda p: p.evaluate("rebuild(false)"))
    fills = on_page(j, lambda p: p.evaluate("window.inputs"))
    n_ticks(6)
    assert values(j) == ["", "", "", ""] and on_page(j, lambda p: p.evaluate("window.inputs")) == fills  # no fill fights the page
    assert statuses()[j] == "needs_input" and COUNTS["POST /post"] == 0


def test_cleared_field_stays_empty_after_rebuild():
    fresh()
    if not live():
        return
    save_profile()
    j = run_job("/rebuild", lambda i: statuses()[i] == "ready")
    on_page(j, lambda p: p.fill("#fn", ""))  # the person empties the field in the same element (D-11, D-14)
    ticks(lambda: statuses()[j] == "needs_input")
    n_ticks(4)
    assert values(j)[0] == "" and values(j)[1:] == FILLED[1:]
    on_page(j, lambda p: p.evaluate("rebuild(false)"))  # and the page builds the form again: the other fields are filled, that one is not
    ticks(lambda: values(j)[1:] == FILLED[1:])
    n_ticks(4)
    assert values(j)[0] == "" and get(j)["fill_reason"] == "First name"


def test_typed_text_survives_rebuild():
    """A rebuild that keeps what the person typed is no cause to fill anything; an element the page keeps but strips of the app's marks is still its element."""
    fresh()
    if not live():
        return
    save_profile()
    j = run_job("/rebuild", lambda i: statuses()[i] == "ready")
    on_page(j, lambda p: p.fill("#ph", "07700 111111"))
    n_ticks(3)
    inputs = on_page(j, lambda p: p.evaluate("window.inputs"))
    on_page(j, lambda p: p.evaluate("rebuild(true)"))
    n_ticks(6)
    assert values(j) == FILLED[:3] + ["07700 111111"] and on_page(j, lambda p: p.evaluate("window.inputs")) == inputs
    on_page(j, lambda p: p.evaluate("""() => document.querySelectorAll('input').forEach(e => {
        [...e.attributes].filter(a => a.name.startsWith('data-jh')).forEach(a => e.removeAttribute(a.name)); e.style.outline = ''; })"""))
    on_page(j, lambda p: p.fill("#em", ""))  # the same elements, marks gone: the person's clear is still the person's
    n_ticks(6)
    assert values(j)[2] == "" and values(j)[3] == "07700 111111"
    assert on_page(j, lambda p: p.evaluate("window.inputs")) == inputs + 1  # only the person's own fill
    assert COUNTS["POST /post"] == 0


CONV = "Do you have any criminal convictions? *"


def scan_by_label(job_id):
    return {d["label"]: d for d in on_page(job_id, lambda p: p.evaluate(autofill.BINDING + "_fn.scan()"))}


def widgets_shown(job_id):
    """What the react-select Country, the bob convictions question and the bob country of residence show."""
    return on_page(job_id, lambda p: p.evaluate("['rs-value', 'conv', 'res'].map(id => document.getElementById(id).textContent)"))


def widget_facts(job_id):
    """[opens per dropdown, clicks on the phone country list, whether any list is still open, Escape presses]"""
    return on_page(job_id, lambda p: p.evaluate("""[window.opens, window.phonePicks,
        !!document.querySelector('.cdk-overlay-container, #react-select-country-listbox, [aria-expanded=true]:not(#phone-search)'),
        window.escapes]"""))


def save_answers(*pairs):
    c = app.app.test_client()
    for q, a in pairs:
        assert c.post("/api/answers", json={"question": q, "answer": a}).status_code in (200, 201)


def test_widget_scan():
    fresh()
    if not live():
        return
    save_profile()
    j = run_job("/form_widgets", lambda i: statuses()[i] == "needs_input")
    ds = scan_by_label(j)
    for label in ("Country *", CONV, "Country of residence"):
        assert ds[label]["kind"] == "widget" and ds[label]["dropdown"] and ds[label]["empty"], ds[label]
    assert ds["Country *"]["required"] and ds[CONV]["required"] and not ds["Country of residence"]["required"]
    assert ds["Phone country"]["kind"] == "widget" and not ds["Phone country"]["dropdown"]  # a list always open is not a dropdown
    assert get(j)["fill_reason"] == "Country, Do you have any criminal convictions?", get(j)["fill_reason"]
    assert sorted(unanswered_rows()) == ["country", "do you have any criminal convictions"]
    # a dropdown the person opens: its own search box is never a field
    on_page(j, lambda p: p.click("#res"))
    open_scan = scan_by_label(j)
    assert sorted(open_scan) == sorted(ds) and not any(d["type"] == "search" for d in open_scan.values())
    on_page(j, lambda p: p.keyboard.press("Escape"))
    # the options come from the opened list only, never from the phone field's country list that is always there
    on_page(j, lambda p: p.click("#country"))
    opts = on_page(j, lambda p: p.evaluate(autofill.BINDING + "_fn.widgetOptions(%d)" % open_scan["Country *"]["i"]))
    assert len(opts) == 9 and {"k": 7, "text": "United Kingdom +44"} in opts, opts
    assert on_page(j, lambda p: p.evaluate("[...document.querySelectorAll('[data-jh-opt-pick]')].every(e => e.closest('#react-select-country-listbox'))"))
    on_page(j, lambda p: p.keyboard.press("Escape"))
    # chosen by hand: no longer empty, and nothing required is missing any more
    on_page(j, lambda p: (p.click("#country"), p.click("#react-select-country-listbox >> text=France")))
    on_page(j, lambda p: (p.click("#conv"), p.click("[role=treeitem] >> text=Yes")))
    ds = scan_by_label(j)
    assert not ds["Country *"]["empty"] and not ds[CONV]["empty"] and ds["Country of residence"]["empty"]
    ticks(lambda: statuses()[j] == "ready")
    assert widgets_shown(j) == ["France", "Yes", ""] and widget_facts(j)[1:3] == [0, False] and COUNTS["POST /post"] == 0


def test_widget_pick():
    fresh()
    if not live():
        return
    save_profile()
    save_answers(("Country", "United Kingdom"), ("Do you have any criminal convictions?", "No"), ("Country of residence", "United Kingdom"))
    j = run_job("/form_widgets", lambda i: statuses()[i] == "ready")
    assert widgets_shown(j) == ["United Kingdom", "No", "United Kingdom"]
    # "United Kingdom +44" is worded differently from the saved answer: amber; the exact ones settle
    states = on_page(j, lambda p: p.evaluate("['#country', '#conv', '#res'].map(s => document.querySelector(s).dataset.jhState)"))
    assert states == ["amber", "ok", "ok"], states
    assert widget_facts(j) == [{"country": 1, "conv": 1, "res": 1}, 0, False, 0]  # each pick closed its list: no Escape needed
    n_ticks(4)
    assert widget_facts(j)[0] == {"country": 1, "conv": 1, "res": 1} and statuses()[j] == "ready"  # never opened again
    # a dropdown the person set before the app saw the page is left alone
    k = add_job("/form_widgets", url=BASE + "/form_widgets?preset=1&n=%d" % next(_urls))
    queue(app.app.test_client(), k)
    ticks(lambda: statuses()[k] == "ready")
    assert widgets_shown(k) == ["United Kingdom", "No", "France"] and widget_facts(k)[0]["res"] == 0
    assert on_page(j, lambda p: p.input_value("#np")) == ""  # the built-in select with no answer is untouched
    assert COUNTS["POST /post"] == 0


def test_widget_no_match():
    fresh()
    if not live():
        return
    save_profile()
    save_answers(("Country", "Atlantis"), ("Do you have any criminal convictions?", "Maybe later"))
    j = run_job("/form_widgets", lambda i: statuses()[i] == "needs_input")
    assert widgets_shown(j) == ["", "", ""] and on_page(j, lambda p: p.input_value("#country")) == ""  # what was typed is gone
    assert widget_facts(j) == [{"country": 1, "conv": 1, "res": 0}, 0, False, 2]  # tried once each, both lists closed with Escape
    assert {"country", "do you have any criminal convictions"} <= autofill.slots[j].cleared
    assert get(j)["fill_reason"] == "Country, Do you have any criminal convictions?", get(j)["fill_reason"]
    assert on_page(j, lambda p: p.evaluate("['#country', '#conv'].map(s => document.querySelector(s).dataset.jhState)")) == ["red", "red"]
    n_ticks(4)
    assert widget_facts(j)[0] == {"country": 1, "conv": 1, "res": 0} and COUNTS["POST /post"] == 0


DEMO_STEPS = """
Job Helper demo: a visible window opens on its own with the fixture jobs (cap 5). Check, in order:
 1. Five tabs: Form A, the listing, Form B, the multi-page form and the board stand-in.
 2. Form A: name, email, phone and CV filled; the visa question is red; the bar reads "Needs your input: Do you require visa sponsorship?".
 3. Listing: Apply clicked once, Form B loaded and filled.
 4. Answer "No" on Form A and click Submit application: it stays on Thanks, the bar goes, nothing else opens on its own (06 D-04).
    curl -s 'http://localhost:8765/api/jobs?status=applied'   curl -s http://localhost:8765/api/answers
 5. Form B: visa "No" in amber, cover letter filled, "Anything else" red, bar "Ready to submit"; try Save my answers.
 6. Multi-page form: page 1 filled, Next not clicked; click Next yourself, page 2 fills.
 7. Board stand-in: nothing filled; Show answers lists your details, answers and cover letter; Copy and Remove work.
 8. Close one unsubmitted tab: its job is skipped (curl -s http://localhost:8765/api/queue no longer lists it). Add to queue on
    another tab's bar puts that job back as Waiting (listed with open false) and closes the tab.
    curl -s -X POST http://localhost:8765/api/jobs/<id>/open reopens it.
 9. Any real link you gave: fills what it can, never submits.
Ctrl+C to stop
"""


def demo(urls):
    """Whole-phase check in a visible window on local fixtures: python api/test_autofill.py --demo [url ...]"""
    from werkzeug.serving import make_server
    autofill.HEADLESS = False
    fresh()
    save_profile(name="Ada Lovelace", email="ada@example.com", phone="07700 900123", linkedin="https://www.linkedin.com/in/ada")
    db.store_cv(b"%PDF-1.4 demo", "pdf")
    with contextlib.closing(db.connect()) as conn:
        db.save_settings(conn, {"autofill_tabs": 5})
    plan = [("/form_a", "remotive", 90), ("/listing", "remotive", 80), ("/form_b", "remotive", 70), ("/step1", "remotive", 60),
            ("/board", "linkedin", 50)]
    ids = [add_job(path, source=source, score=score) for path, source, score in plan]
    for u in urls:
        ids.append(add_job("/x", url=u, source="remotive", score=40))
    with contextlib.closing(db.connect()) as conn:
        for job_id in ids:
            db.set_status(conn, job_id, "queue")
            autofill.request_open(job_id)  # 06 D-01: what the queue route does
    try:
        srv = make_server("127.0.0.1", 8765, app.app, threaded=True)
    except (OSError, SystemExit):
        raise SystemExit("Port 8765 is busy: stop the running Job Helper first")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    autofill.start()
    print(DEMO_STEPS)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        print("fixture POSTs: %d" % sum(n for k, n in COUNTS.items() if k.startswith("POST ")))


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo(sys.argv[sys.argv.index("--demo") + 1:])
        raise SystemExit(0)
    tests = {n: f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)}
    names = sys.argv[1:] or list(tests)
    for n in names:
        if n not in tests:
            raise SystemExit("unknown test: %s" % n)
    started = time.monotonic()
    for n in names:
        tests[n]()
    teardown_module()
    print("ok: %d tests in %.1f s" % (len(names), time.monotonic() - started))
    if LIVE["ran"]:
        print("live browser: ok")
