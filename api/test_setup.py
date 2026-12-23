import contextlib
import logging
import os
import shutil
import socket
import subprocess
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
    assert [s["id"] for s in body["steps"]] == ["cv", "look", "reed", "adzuna", "gmail", "alerts", "signin", "cover", "answers"]
    assert [s["required"] for s in body["steps"]] == [True, True, False, False, True] + [False] * 4
    assert not any(s["done"] for s in body["steps"]) and body["gmail_address"] == ""
    assert step(body, "cv")["missing"] == ["cv", "name", "email"]
    assert step(body, "look")["missing"] == ["career_fields", "location"]
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c.put("/api/profile", json={"name": "Jane"})
    cv = step(setup(c), "cv")
    assert cv["missing"] == ["email"] and not cv["done"]
    c.put("/api/profile", json={"email": "jane@example.com"})
    cv = step(setup(c), "cv")  # the phone stays empty: it is optional
    assert cv["done"] and cv["missing"] == []
    c.put("/api/settings", json={"career_fields": ["Data Analyst"]})
    look = step(setup(c), "look")
    assert look["missing"] == ["location"] and not look["done"]
    c.put("/api/settings", json={"location": "Leeds"})
    assert step(setup(c), "look")["done"]
    c.put("/api/settings", json={"reed_api_key": "abc123456789"})
    assert step(setup(c), "reed")["done"]
    assert not step(setup(c), "adzuna")["done"]
    raw_set("adzuna_app_id", '"TESTID1"')
    assert not step(setup(c), "adzuna")["done"]  # both or nothing
    raw_set("adzuna_app_key", '"TESTKEY1"')
    assert step(setup(c), "adzuna")["done"]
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
        assert len(db.list_answers(conn)) == 19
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
    raw_set("adzuna_app_id", '"SECRETADZID"')
    raw_set("adzuna_app_key", '"SECRETADZKEY"')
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
        assert b"SECRETADZID" not in r.data and b"SECRETADZKEY" not in r.data
        assert keys(r.get_json()) <= allowed


def test_setup_auth_warnings():
    fresh()
    c = client()
    c.put("/api/settings", json={"reed_api_key": "abc123456789"})
    raw_set("adzuna_app_id", '"TESTID1"')
    raw_set("adzuna_app_key", '"TESTKEY1"')
    STORE["me@gmail.com"] = "pw"
    raw_set("gmail_address", "me@gmail.com")
    for name in ("reed", "adzuna", "gmail"):
        watcher.STATUS[name] = {"ok": False, "auth": True, "error": "x"}
        st = step(setup(c), name)
        assert st["done"] and st["warning"] is True
        watcher.STATUS[name] = {"ok": True, "auth": False}
        assert step(setup(c), name)["warning"] is False
        watcher.STATUS[name] = {"ok": False}  # older hand-written shape: no auth key
        assert step(setup(c), name)["warning"] is False
    watcher.STATUS["reed"] = {"ok": False, "auth": True}
    watcher.STATUS["gmail"] = {"ok": False, "auth": True}
    watcher.STATUS["adzuna"] = {"ok": False, "auth": True}
    c.put("/api/settings", json={"reed_api_key": ""})
    raw_set("adzuna_app_key", None)
    STORE.clear()
    body = setup(c)
    for name in ("reed", "adzuna", "gmail"):
        assert not step(body, name)["done"] and step(body, name)["warning"] is False


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_main_end_to_end():
    from werkzeug.serving import make_server

    fresh()
    with contextlib.closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    opened, shown, started, runs, servers = [], [], [], [], []

    def fake_run(**kw):
        runs.append(kw)
        srv = make_server("127.0.0.1", port, app.app, threaded=True)
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def reset():
        del opened[:], shown[:], started[:], runs[:]

    def unavailable(pw, url):
        raise app.browser.BrowserUnavailable("Edge or Chrome is not installed")

    saved = (app.PORT, app.HEALTH_POLL_SECONDS, app.webbrowser.open, app.watcher.start, app.autofill.start, app.app.run, app.autofill.open_app)
    env = {k: os.environ.pop(k, None) for k in ("JOBHELPER_DEBUG", "WERKZEUG_RUN_MAIN", "JOBHELPER_OPEN", "http_proxy")}
    wlog = logging.getLogger("werkzeug")
    level = wlog.level
    try:
        app.PORT, app.HEALTH_POLL_SECONDS = port, 0.05
        app.webbrowser.open = opened.append
        app.autofill.open_app = lambda pw, url: shown.append(url)
        app.watcher.start = lambda: started.append("watcher")
        app.autofill.start = lambda: started.append("autofill")
        app.app.run = fake_run
        url = "http://localhost:%d" % port
        os.environ["JOBHELPER_OPEN"] = "1"
        app.main()
        deadline = time.time() + 5
        while not shown and time.time() < deadline:
            time.sleep(0.05)
        assert shown == [url] and opened == [], (shown, opened)  # in Job Helper's window, not the default browser
        assert started == ["watcher", "autofill"]
        assert runs == [{"host": "127.0.0.1", "port": port, "debug": False}], runs
        assert wlog.level == logging.WARNING
        # already running (D-06): only the tab opens, no threads, no run
        reset()
        app.main()
        assert shown == [url] and opened == [] and started == [] and runs == []
        app.autofill.open_app = unavailable  # no Edge or Chrome: the default browser
        reset()
        app.main()
        assert opened == [url] and shown == []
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
        app.PORT, app.HEALTH_POLL_SECONDS, app.webbrowser.open, app.watcher.start, app.autofill.start, app.app.run, app.autofill.open_app = saved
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
                   "8765", "pause", "api\\app.py"]:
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
                "certutil", "invoke-webrequest", "jobhelper_debug", ".log", "extract", "zip"):
        assert bad not in low, bad


def test_start_command_static():
    path = os.path.join(ROOT, "Start.command")
    raw = open(path, "rb").read()
    assert all(b < 128 for b in raw) and b"\r" not in raw
    text = raw.decode("ascii")
    assert text.split("\n")[0] == "#!/bin/bash"
    for needle in ['cd "$(dirname "$0")"', "python3 -c", "sys.version_info < (3, 9)",
                   "https://www.python.org/downloads/macos/", "Start.command again", "-m venv .venv", "cmp -s",
                   "requirements.done", "-m pip install", "-r api/requirements.txt", "JOBHELPER_OPEN=1",
                   "Close this window to stop Job Helper", "Check your internet and try again", "8765", "read -r",
                   "api/app.py", "# ponytail:", "export SSL_CERT_FILE=/etc/ssl/cert.pem"]:
        assert needle in text, needle
    assert text.count("pip install") == 1
    assert text.index("JOBHELPER_OPEN=1") < text.rindex("api/app.py")
    low = text.lower()
    for bad in ("playwright install", "curl", "wget", "sudo", "brew ", "--user", "jobhelper_debug", ".log"):
        assert bad not in low, bad
    if os.name != "nt":
        assert os.stat(path).st_mode & 0o111


def test_start_command_run():
    if os.name == "nt":
        print("start.command run: skipped (Windows)")
        return
    base = tempfile.mkdtemp()
    app_dir = os.path.join(base, "Job Helper")
    os.makedirs(os.path.join(app_dir, "api"))
    script = os.path.join(app_dir, "Start.command")
    shutil.copy(os.path.join(ROOT, "Start.command"), script)
    req = os.path.join(app_dir, "api", "requirements.txt")
    marker = os.path.join(app_dir, ".venv", "requirements.done")
    opened = os.path.join(base, "opened.txt")
    with open(os.path.join(app_dir, "api", "app.py"), "w") as f:
        f.write('import os\nprint("RUN", os.environ.get("JOBHELPER_OPEN"), os.getcwd())\n')

    def write_req(text):
        with open(req, "w") as f:
            f.write(text)

    def make_bin(name, python3):
        d = os.path.join(base, name)
        os.makedirs(d)
        if python3 == "real":
            os.symlink(sys.executable, os.path.join(d, "python3"))
        else:
            with open(os.path.join(d, "python3"), "w") as f:
                f.write("#!/bin/sh\nexit 1\n")
            os.chmod(os.path.join(d, "python3"), 0o755)
        with open(os.path.join(d, "open"), "w") as f:
            f.write('#!/bin/sh\necho "$@" >> "$JH_OPENED"\n')
        os.chmod(os.path.join(d, "open"), 0o755)
        return d

    good, none = make_bin("bin-good", "real"), make_bin("bin-none", "stub")
    env = {k: v for k, v in os.environ.items() if k not in ("JOBHELPER_OPEN", "JOBHELPER_DEBUG")}
    env["JH_OPENED"] = opened

    def run(path, script_path=script, bin_dir=good):
        e = dict(env, PATH=bin_dir + (os.pathsep + path if path else ""))
        p = subprocess.run([script_path], cwd=base, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=180)
        return p.returncode, p.stdout

    write_req("# none\n")
    rc, out = run(os.environ["PATH"])
    assert rc == 0, out
    assert "Installing what Job Helper needs" in out and "Close this window to stop Job Helper" in out, out
    assert "RUN 1 " + os.path.realpath(app_dir) in out, out
    assert os.path.exists(os.path.join(app_dir, ".venv", "bin", "python"))
    assert open(marker, "rb").read() == open(req, "rb").read()
    rc, out = run(os.environ["PATH"])  # unchanged requirements: pip skipped (D-04)
    assert rc == 0 and "Installing" not in out and "RUN 1" in out, out
    write_req("this is not valid ===\n")  # pip rejects it locally, no network
    rc, out = run(os.environ["PATH"])
    assert rc == 1 and "Check your internet and try again" in out and "RUN" not in out, out
    assert open(marker).read() == "# none\n"  # marker only after success (D-07)
    write_req("# none\n# changed\n")
    rc, out = run(os.environ["PATH"])
    assert rc == 0 and "Installing" in out, out
    assert open(marker, "rb").read() == open(req, "rb").read()
    os.remove(os.path.join(app_dir, ".venv", "bin", "python"))  # a broken venv is rebuilt
    rc, out = run(os.environ["PATH"])
    assert rc == 0 and "Setting up Job Helper for the first time" in out, out
    rc, out = run("/usr/bin:/bin", bin_dir=none)  # no usable Python
    assert rc == 1 and "Start.command again" in out and "RUN" not in out, out
    assert "https://www.python.org/downloads/macos/" in open(opened).read()
    lonely = os.path.join(base, "lonely")
    os.makedirs(lonely)
    shutil.copy(os.path.join(ROOT, "Start.command"), lonely)
    rc, out = run(os.environ["PATH"], os.path.join(lonely, "Start.command"))  # guard: no api folder
    assert rc == 1 and "cannot find its files" in out, out


def test_start_command_certificates():
    """A python.org Python has no root certificates: the script hands the app the macOS list, and only when it is needed."""
    if os.name == "nt" or not os.path.isfile("/etc/ssl/cert.pem"):
        print("start.command certificates: skipped (no /etc/ssl/cert.pem)")
        return
    base = tempfile.mkdtemp()
    os.makedirs(os.path.join(base, "api"))
    os.makedirs(os.path.join(base, ".venv", "bin"))
    script = shutil.copy(os.path.join(ROOT, "Start.command"), base)
    for name in ("api/requirements.txt", ".venv/requirements.done"):  # the same, so pip is skipped
        with open(os.path.join(base, name), "w") as f:
            f.write("# none\n")
    with open(os.path.join(base, "api", "app.py"), "w") as f:
        f.write('import os\nprint("CERTS", os.environ.get("SSL_CERT_FILE"))\n')
    python = os.path.join(base, ".venv", "bin", "python")  # answers the certificate question as told, runs everything else
    with open(python, "w") as f:
        f.write('#!/bin/sh\ncase "$2" in *get_ca_certs*) exit "$JH_NO_CERTS";; esac\nexec "%s" "$@"\n' % sys.executable)
    os.chmod(python, 0o755)

    def certs(no_certs, **extra):
        env = {k: v for k, v in os.environ.items() if k != "SSL_CERT_FILE"}
        env.update(extra, JH_NO_CERTS=no_certs, PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"])
        p = subprocess.run([script], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
        assert p.returncode == 0, p.stdout
        return p.stdout.split("CERTS ")[1].strip()

    assert certs("1") == "/etc/ssl/cert.pem"
    assert certs("0") == "None"  # Python has its own list: left alone
    assert certs("1", SSL_CERT_FILE="/my/own.pem") == "/my/own.pem"  # the person's own choice wins


def test_ui_build_fresh():
    # ponytail: compares with a local rebuild, so it needs ui/node_modules (dev machines only) and relies on vite output
    # being deterministic for one lockfile; switch to a recorded hash of ui/src and the lockfile if builds ever differ between machines.
    vite = shutil.which("vite", path=os.path.join(ROOT, "ui", "node_modules", ".bin"))
    if vite is None:
        print("ui build: skipped (ui/node_modules missing)")
        return
    tmp = tempfile.mkdtemp()
    subprocess.run([vite, "build", "--outDir", tmp, "--emptyOutDir", "--logLevel", "error"],
                   cwd=os.path.join(ROOT, "ui"), check=True)

    def tree(d):
        out = {}
        for dirpath, _, names in os.walk(d):
            for n in names:
                if n != ".DS_Store":
                    full = os.path.join(dirpath, n)
                    out[os.path.relpath(full, d).replace(os.sep, "/")] = open(full, "rb").read()
        return out

    built, committed = tree(tmp), tree(os.path.join(ROOT, "api", "static"))
    if built != committed:
        names = sorted(k for k in built.keys() | committed.keys() if built.get(k) != committed.get(k))
        raise AssertionError("api/static is stale: run npm --prefix ui run build and commit api/static. Differs: " + ", ".join(names))
    print("ui build: fresh")


def test_readme_static():
    assert os.path.isfile(os.path.join(ROOT, "README.md")) and not os.path.exists(os.path.join(ROOT, "README.txt"))
    text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    for needle in ("git clone", "Download ZIP", "Start.bat", "Start.command", "Python 3.9", "git pull", "api/data",
                   "localhost:8765", "More info", "Run anyway", "Open Anyway"):
        assert needle in text, needle
    assert "close" in text.lower()
    zip_at = text.index("## If you used Download ZIP")  # the SmartScreen and Gatekeeper hints sit only under the fallback (D-36)
    assert zip_at < text.index("More info") and zip_at < text.index("Open Anyway")
    assert len([l for l in text.splitlines() if l.strip()]) <= 40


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
