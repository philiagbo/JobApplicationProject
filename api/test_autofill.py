import collections
import contextlib
import http.server
import itertools
import os
import subprocess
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
    full = dict(os.environ, JOBHELPER_DB=os.path.join(tempfile.mkdtemp(), "child.db"), JH_BASE=BASE,
                JH_API=os.path.dirname(os.path.abspath(__file__)), **env)
    return subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, timeout=120)


SCHEDULER_CHILD = """
import contextlib, os, sys, threading, time
sys.path.insert(0, os.environ["JH_API"])
import app, autofill, core, db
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
            os._exit(0)
    time.sleep(0.2)
sys.stdout.flush()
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


def test_claim_order_and_atomic():
    fresh()
    a, b, d = add_job("/simple", score=50), add_job("/simple", score=80), add_job("/simple", score=80)
    other = add_job("/simple", score=99)  # stays new
    gone = add_job("/simple", score=99)
    c = app.app.test_client()
    queue(c, a, b, d)
    assert c.post("/api/jobs/%d/dismiss" % gone).status_code == 200
    with contextlib.closing(db.connect()) as conn:
        assert [db.claim_next(conn)["id"] for _ in range(3)] == [b, d, a]
        assert db.claim_next(conn) is None  # new and dismissed rows are never claimed
        queue(c, other)
        assert c.post("/api/jobs/%d/undo" % other).status_code == 200
        with patched(db, "next_queued_id", lambda conn, skip_ids=(): other):  # an undo won the race after the pick
            assert db.claim_next(conn) is None
    assert statuses()[other] == "new"
    assert c.post("/api/jobs/%d/undo" % a).status_code == 409  # a filling job cannot be undone


def test_fill_set_guard():
    fresh()
    job_id = add_job("/simple")
    with contextlib.closing(db.connect()) as conn:
        for status in ("new", "queued", "dismissed", "applied", "skipped"):
            set_status_sql(job_id, status)
            assert db.fill_set(conn, job_id, "ready") is False and get(job_id)["status"] == status
        with conn:
            conn.execute("UPDATE jobs SET status = 'filling', status_changed_at = '2000-01-01 00:00:00' WHERE id = ?", (job_id,))
        assert db.fill_set(conn, job_id, "ready") is True
        job = get(job_id)
        assert job["status"] == "ready" and job["fill_reason"] == "" and job["status_changed_at"] == "2000-01-01 00:00:00"
        assert db.fill_set(conn, job_id, "needs_input", "First name") is True and get(job_id)["fill_reason"] == "First name"
        assert db.fill_set(conn, job_id, "applied") is True
        job = get(job_id)
        assert job["status"] == "applied" and job["status_changed_at"] != "2000-01-01 00:00:00"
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
    for s, i in ids.items():
        job = get(i)
        assert job["status"] == ("queued" if s in db.FILL_STATUSES else s), (s, job["status"])
        assert job["fill_reason"] == "" and job["status_changed_at"] == "2000-01-01 00:00:00"


def test_queue_wakes_autofill():
    fresh()
    a, b = add_job("/simple"), add_job("/simple")
    c = app.app.test_client()
    autofill.WAKE.clear()
    assert c.post("/api/jobs/%d/queue" % a).status_code == 200 and autofill.WAKE.is_set()
    autofill.WAKE.clear()
    assert c.post("/api/jobs/%d/dismiss" % b).status_code == 200 and not autofill.WAKE.is_set()
    assert c.post("/api/jobs/%d/queue" % a).status_code == 409 and not autofill.WAKE.is_set()


def test_autofill_not_started_on_import():
    r = run_child(IMPORT_CHILD)
    assert r.returncode == 0 and "autofill thread: False ctx: None" in r.stdout, r.stdout + r.stderr


def test_cap_live():
    fresh()
    if not live():
        return
    c = app.app.test_client()
    ids = [add_job("/simple", score=s) for s in (60, 90, 70, 80)]
    queue(c, *ids)
    assert c.put("/api/settings", json={"autofill_tabs": 2}).status_code == 200
    ticks(lambda: len(autofill.slots) == 2 and all(statuses()[i] != "filling" for i in autofill.slots))
    now = statuses()
    assert sorted(i for i, s in now.items() if s in db.FILL_STATUSES) == sorted([ids[1], ids[3]])  # scores 90 and 80
    assert sorted(i for i, s in now.items() if s == "queued") == sorted([ids[0], ids[2]])
    assert c.put("/api/settings", json={"autofill_tabs": 3}).status_code == 200
    ticks(lambda: len(autofill.slots) == 3)
    assert statuses()[ids[2]] in db.FILL_STATUSES  # score 70 is next
    assert c.put("/api/settings", json={"autofill_tabs": 1}).status_code == 200
    for _ in range(3):
        browser.submit(autofill.tick).result(60)
    assert len(autofill.slots) == 3 and statuses()[ids[0]] == "queued"  # no tab closed, nothing new claimed
    fresh()
    for _ in range(2):
        browser.submit(autofill.tick).result(60)
    assert not autofill.slots and all(s == "new" for s in statuses().values())  # nothing queued, nothing claimed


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
