import collections
import contextlib
import http.server
import itertools
import os
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app  # noqa: E402
import autofill  # noqa: E402
import browser  # noqa: E402
import core  # noqa: E402
import db  # noqa: E402

core.ALLOW_PRIVATE_HOSTS = True  # the fixture server is on loopback
autofill.HEADLESS = True
autofill.SIG_SECONDS = 0.2  # a re-plan follows each edit within a tick or two; the scheduler subprocess keeps the default

PAGES = {}  # path -> html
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
        if path in PAGES:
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
    getattr(autofill, "COOLDOWN", {}).clear()


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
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
        db.save_profile(conn, fields)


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


if __name__ == "__main__":
    tests = {n: f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)}
    names = sys.argv[1:] or list(tests)
    for n in names:
        if n not in tests:
            raise SystemExit("unknown test: %s" % n)
    started = time.monotonic()
    for n in names:
        tests[n]()
    print("ok: %d tests in %.1f s" % (len(names), time.monotonic() - started))
    if LIVE["ran"]:
        print("live browser: ok")
