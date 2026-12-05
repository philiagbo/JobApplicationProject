import contextlib
import logging
import os
import socket
import sys
import tempfile
import threading
import time

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import app  # noqa: E402
import browser  # noqa: E402
import db  # noqa: E402
import watcher  # noqa: E402

STORE = {}  # address -> App Password: stands in for the system credential store
alerts.gmail_password = STORE.get


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    watcher.STATUS.clear()
    STORE.clear()
    browser._signin = None


def client():
    return app.app.test_client()


def setup(c):
    return c.get("/api/setup").get_json()


def step(body, step_id):
    return next(s for s in body["steps"] if s["id"] == step_id)


def raw_set(key, value):
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, key, value)


def raw_get(key):
    with contextlib.closing(db.connect()) as conn:
        return db.get_raw(conn, key)


def test_setup_required_steps():
    fresh()
    c = client()
    r = c.get("/api/setup")
    body = r.get_json()
    assert r.status_code == 200 and set(body) == {"skipped", "browser_found", "gmail_address", "steps"}
    assert [s["id"] for s in body["steps"]] == ["cv", "look", "reed", "gmail", "alerts", "signin", "cover", "answers"]
    assert [s["required"] for s in body["steps"]] == [True] * 4 + [False] * 4
    assert not any(s["done"] for s in body["steps"]) and body["gmail_address"] == ""
    assert step(body, "cv")["missing"] == ["cv", "name", "email", "phone"]
    assert step(body, "look")["missing"] == ["career_fields", "location"]
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c.put("/api/profile", json={"name": "Jane", "email": "jane@example.com"})
    cv = step(setup(c), "cv")
    assert cv["missing"] == ["phone"] and not cv["done"]
    c.put("/api/profile", json={"phone": "07123456789"})
    cv = step(setup(c), "cv")
    assert cv["done"] and cv["missing"] == []
    c.put("/api/settings", json={"career_fields": ["Data Analyst"]})
    look = step(setup(c), "look")
    assert look["missing"] == ["location"] and not look["done"]
    c.put("/api/settings", json={"location": "Leeds"})
    assert step(setup(c), "look")["done"]
    c.put("/api/settings", json={"reed_api_key": "abc123456789"})
    assert step(setup(c), "reed")["done"]
    raw_set("gmail_address", "me@gmail.com")
    body = setup(c)
    assert not step(body, "gmail")["done"] and body["gmail_address"] == ""
    STORE["me@gmail.com"] = "pw"
    body = setup(c)
    assert step(body, "gmail")["done"] and body["gmail_address"] == "me@gmail.com"
    real = browser._executable
    try:
        browser._executable = lambda: "/x/msedge.exe"
        assert setup(c)["browser_found"] is True
        browser._executable = lambda: None
        assert setup(c)["browser_found"] is False
    finally:
        browser._executable = real


def test_setup_skip():
    fresh()
    c = client()
    assert setup(c)["skipped"] is False
    r = c.post("/api/setup/skip")
    assert r.status_code == 200 and r.get_json()["skipped"] is True
    assert setup(c)["skipped"] is True and raw_get("setup_skipped") == "1"
    assert "setup_skipped" not in c.get("/api/settings").get_json()
    assert c.put("/api/settings", json={"setup_skipped": "1"}).status_code == 400


def test_setup_local_only():
    fresh()
    c = client()
    assert c.get("/api/setup", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/setup/skip", base_url="http://evil.example").status_code == 403
    assert raw_get("setup_skipped") is None


def add_job(source, url):
    with contextlib.closing(db.connect()) as conn:
        with conn:
            conn.execute("INSERT INTO jobs (source, title, company, url) VALUES (?, 't', 'c', ?)", (source, url))


def test_setup_alert_boards():
    fresh()
    c = client()
    alerts_step = step(setup(c), "alerts")
    assert not alerts_step["done"]
    assert alerts_step["boards"] == {"linkedin": False, "indeed": False, "cv-library": False, "totaljobs": False}
    add_job("remotive", "https://r/1")
    add_job("reed", "https://r/2")
    assert not step(setup(c), "alerts")["done"]
    add_job("indeed", "https://i/1")
    alerts_step = step(setup(c), "alerts")
    assert alerts_step["done"] and alerts_step["boards"] == {"linkedin": False, "indeed": True, "cv-library": False,
                                                              "totaljobs": False}
    add_job("totaljobs", "https://t/1")
    boards = step(setup(c), "alerts")["boards"]
    assert boards["totaljobs"] and boards["indeed"] and not boards["linkedin"]


class FakeProc:
    def __init__(self, code):
        self.code = code

    def poll(self):
        return self.code


def test_setup_signin_flag():
    fresh()
    c = client()
    assert not step(setup(c), "signin")["done"] and raw_get("google_signin_done") is None
    browser._signin = FakeProc(None)  # window open
    assert not step(setup(c), "signin")["done"] and raw_get("google_signin_done") is None
    browser._signin = FakeProc(0)  # window closed
    assert step(setup(c), "signin")["done"] and raw_get("google_signin_done") == "1"
    browser._signin = None  # a restart
    assert step(setup(c), "signin")["done"]


def test_setup_cover_letter():
    fresh()
    c = client()
    default = db.DEFAULT_COVER_LETTER.read_text(encoding="utf-8")
    assert not step(setup(c), "cover")["done"]
    p = c.get("/api/profile").get_json()
    assert p["cover_letter"] == "" and p["cover_letter_default"] == default
    c.put("/api/settings", json={"cover_letter_template": "Dear {company}"})
    assert step(setup(c), "cover")["done"]
    assert c.get("/api/profile").get_json()["cover_letter"] == "Dear {company}"
    c.put("/api/settings", json={"cover_letter_template": "   "})
    assert not step(setup(c), "cover")["done"]
    c.put("/api/settings", json={"cover_letter_template": default})
    assert step(setup(c), "cover")["done"]
    body = c.put("/api/profile", json={"name": "Jane"}).get_json()
    assert body["cover_letter"] == default.strip() and body["cover_letter_default"] == default  # saves strip


def test_setup_answers_seed_aware():
    fresh()
    c = client()
    with contextlib.closing(db.connect()) as conn:
        assert len(db.list_answers(conn)) == 16
    assert not step(setup(c), "answers")["done"]
    c.post("/api/answers", json={"question": "What is your gender?", "answer": "Prefer not to say"})
    assert not step(setup(c), "answers")["done"]
    c.post("/api/answers", json={"question": "Do you require visa sponsorship?", "answer": "No"})
    assert step(setup(c), "answers")["done"]
    fresh()
    c = client()
    c.post("/api/answers", json={"question": "How many years of Python?", "answer": "3"})
    assert step(setup(c), "answers")["done"]


def test_setup_no_secrets():
    fresh()
    c = client()
    c.put("/api/settings", json={"reed_api_key": "SECRET-REED-KEY-123456"})
    STORE["me@gmail.com"] = "SECRET-APP-PASSWORD"
    raw_set("gmail_address", "me@gmail.com")
    allowed = {"skipped", "browser_found", "gmail_address", "steps", "id", "required", "done", "missing", "warning",
               "boards", "linkedin", "indeed", "cv-library", "totaljobs"}

    def keys(x):
        if isinstance(x, dict):
            return set(x) | set().union(*[keys(v) for v in x.values()])
        if isinstance(x, list):
            return set().union(*[keys(v) for v in x])
        return set()

    for r in (c.get("/api/setup"), c.post("/api/setup/skip")):
        assert b"SECRET-REED-KEY" not in r.data and b"SECRET-APP-PASSWORD" not in r.data
        assert keys(r.get_json()) <= allowed


def test_setup_auth_warnings():
    fresh()
    c = client()
    c.put("/api/settings", json={"reed_api_key": "abc123456789"})
    STORE["me@gmail.com"] = "pw"
    raw_set("gmail_address", "me@gmail.com")
    for name in ("reed", "gmail"):
        watcher.STATUS[name] = {"ok": False, "auth": True, "error": "x"}
        st = step(setup(c), name)
        assert st["done"] and st["warning"] is True
        watcher.STATUS[name] = {"ok": True, "auth": False}
        assert step(setup(c), name)["warning"] is False
        watcher.STATUS[name] = {"ok": False}  # older hand-written shape: no auth key
        assert step(setup(c), name)["warning"] is False
    watcher.STATUS["reed"] = {"ok": False, "auth": True}
    watcher.STATUS["gmail"] = {"ok": False, "auth": True}
    c.put("/api/settings", json={"reed_api_key": ""})
    STORE.clear()
    body = setup(c)
    for name in ("reed", "gmail"):
        assert not step(body, name)["done"] and step(body, name)["warning"] is False


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_main_end_to_end():
    from werkzeug.serving import make_server

    fresh()
    with contextlib.closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    opened, started, runs, servers = [], [], [], []

    def fake_run(**kw):
        runs.append(kw)
        srv = make_server("127.0.0.1", port, app.app, threaded=True)
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def reset():
        del opened[:], started[:], runs[:]

    saved = (app.PORT, app.HEALTH_POLL_SECONDS, app.webbrowser.open, app.watcher.start, app.autofill.start, app.app.run)
    env = {k: os.environ.pop(k, None) for k in ("JOBHELPER_DEBUG", "WERKZEUG_RUN_MAIN", "JOBHELPER_OPEN", "http_proxy")}
    wlog = logging.getLogger("werkzeug")
    level = wlog.level
    try:
        app.PORT, app.HEALTH_POLL_SECONDS = port, 0.05
        app.webbrowser.open = opened.append
        app.watcher.start = lambda: started.append("watcher")
        app.autofill.start = lambda: started.append("autofill")
        app.app.run = fake_run
        url = "http://localhost:%d" % port
        os.environ["JOBHELPER_OPEN"] = "1"
        app.main()
        deadline = time.time() + 5
        while not opened and time.time() < deadline:
            time.sleep(0.05)
        assert opened == [url], opened
        assert started == ["watcher", "autofill"]
        assert runs == [{"host": "127.0.0.1", "port": port, "debug": False}], runs
        assert wlog.level == logging.WARNING
        # already running (D-06): only the tab opens, no threads, no run
        reset()
        app.main()
        assert opened == [url] and started == [] and runs == []
        del os.environ["JOBHELPER_OPEN"]
        reset()
        app.main()
        assert opened == [] and started == [] and runs == []
        os.environ["http_proxy"] = "http://127.0.0.1:9"  # a dead proxy must not catch the loopback probe
        assert app._up() is True
        del os.environ["http_proxy"]
        servers[0].shutdown()
        servers[0].server_close()
        assert app._up() is False
        reset()
        app.main()
        time.sleep(0.3)
        assert started == ["watcher", "autofill"] and len(runs) == 1 and opened == []
    finally:
        for srv in servers:
            srv.shutdown()
            srv.server_close()
        app.PORT, app.HEALTH_POLL_SECONDS, app.webbrowser.open, app.watcher.start, app.autofill.start, app.app.run = saved
        wlog.setLevel(level)
        for k, v in env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def test_start_bat_static():
    raw = open(os.path.join(ROOT, "Start.bat"), "rb").read()
    assert all(b < 128 for b in raw)
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode("ascii")
    for needle in ['pushd "%~dp0"', "py -3", "python -c", "sys.version_info < (3, 9)",
                   "https://www.python.org/downloads/release/python-31210/", "3.12", "Add python.exe to PATH",
                   "-m venv .venv", "fc /b", "requirements.done", "-m pip install", '-r "api\\requirements.txt"',
                   "JOBHELPER_OPEN=1", "Close this window to stop Job Helper", "Check your internet and try again",
                   "Extract All", "8765", "pause", "api\\app.py"]:
        assert needle in text, needle
    assert text.count("pip install") == 1
    assert text.index('set "JOBHELPER_OPEN=1"') < text.index('"%VPY%" api\\app.py')
    lines = text.split("\r\n")
    labels = {l.strip() for l in lines if l.startswith(":")}
    for l in lines:
        if "goto :" in l:
            assert ":" + l.split("goto :")[1].split()[0] in labels, l
    low = text.lower()
    for bad in ("playwright install", "powershell", "curl", "enabledelayedexpansion", "wget", "bitsadmin",
                "certutil", "invoke-webrequest", "jobhelper_debug", ".log"):
        assert bad not in low, bad


def test_package_zip():
    import zipfile
    from pathlib import Path

    sys.path.insert(0, ROOT)
    import package

    tmp = Path(tempfile.mkdtemp())
    files = {
        "Start.bat": b"@echo off\nrem x\n", "README.txt": b"one\ntwo\n",
        "api/app.py": b"x", "api/setup_state.py": b"x", "api/autofill.js": b"x", "api/cover_letter.txt": b"x",
        "api/requirements.txt": b"x", "api/static/index.html": b"x", "api/static/assets/app.js": b"x",
        "api/data/jobhelper.db": b"x", "api/data/cv.pdf": b"x", "api/tests/form_a.html": b"x",
        "api/samples/linkedin.eml": b"x", "api/__pycache__/app.cpython-39.pyc": b"x", "api/test_api.py": b"x",
        "api/.DS_Store": b"x", "ui/src/App.tsx": b"x", ".venv/pyvenv.cfg": b"x", "node_modules/x/index.js": b"x",
    }
    for name, data in files.items():
        (tmp / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp / name).write_bytes(data)
    saved = package.ROOT
    try:
        package.ROOT = tmp
        out = package.build_zip(tmp / "dist" / "JobHelper.zip", build=False)
        with zipfile.ZipFile(out) as z:
            names = set(z.namelist())
            assert names == {"JobHelper/" + n for n in (
                "Start.bat", "README.txt", "api/app.py", "api/setup_state.py", "api/autofill.js", "api/cover_letter.txt",
                "api/requirements.txt", "api/static/index.html", "api/static/assets/app.js")}, names
            assert z.read("JobHelper/Start.bat") == b"@echo off\r\nrem x\r\n"
            assert z.read("JobHelper/README.txt") == b"one\r\ntwo\r\n"
        (tmp / "api/static/index.html").unlink()
        try:
            package.build_zip(tmp / "dist" / "again.zip", build=False)
            raise AssertionError("expected SystemExit")
        except SystemExit:
            pass
    finally:
        package.ROOT = saved


def test_readme_static():
    raw = open(os.path.join(ROOT, "README.txt"), "rb").read()
    assert all(b < 128 for b in raw) and b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode("ascii")
    assert len([l for l in text.split("\r\n") if l.strip()]) <= 8
    for needle in ("Start.bat", "More info", "Run anyway", "Extract All", "Desktop", "api\\data"):
        assert needle in text, needle
    assert "close" in text.lower()


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    names = sys.argv[1:]  # optional: run only these tests
    for n in names:
        if n not in [f.__name__ for f in tests]:
            raise SystemExit("Unknown test: %s" % n)
    if names:
        tests = [f for f in tests if f.__name__ in names]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
