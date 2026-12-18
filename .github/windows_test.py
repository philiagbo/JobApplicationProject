"""Windows checks for a throwaway GitHub runner. `start`: Start.bat in fresh clones. `suites`: the test files with Edge.
Results are also written as annotations, which anyone can read without signing in to GitHub."""
import json, os, shutil, stat, subprocess, sys, tempfile, time, urllib.request

REPO = os.environ.get("GITHUB_SERVER_URL", "https://github.com") + "/" + os.environ.get("GITHUB_REPOSITORY", "")
results = []


def annotate(kind, title, text):
    print("::%s title=%s::%s" % (kind, title, text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")), flush=True)


def check(name, ok, extra=""):
    results.append((bool(ok), name))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " | %s" % (extra,) if extra != "" else ""), flush=True)
    if not ok:
        annotate("error", name, str(extra)[-3000:] or "failed")


def finish(title):
    bad = sum(1 for ok, _ in results if not ok)
    annotate("notice", title, "%d/%d passed\n" % (len(results) - bad, len(results))
             + "\n".join(("PASS " if ok else "FAIL ") + n for ok, n in results))
    sys.exit(1 if bad else 0)


# --- Start.bat ---------------------------------------------------------------

ROOT = os.path.join(tempfile.gettempdir(), "win clone test")
OPENED = os.path.join(tempfile.gettempdir(), "opened.txt")
STUB = os.path.join(tempfile.gettempdir(), "browser.bat")
SYS32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
CLOSE = """
import ctypes, sys
from ctypes import wintypes as w
k, u = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('user32', use_last_error=True)
k.GetConsoleWindow.restype = w.HWND
u.GetAncestor.argtypes, u.GetAncestor.restype = [w.HWND, w.UINT], w.HWND
u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u.IsWindowVisible.argtypes = [w.HWND]
u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
def cls(h):
    b = ctypes.create_unicode_buffer(200); u.GetClassNameW(h, b, 200); return b.value
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): print('attach failed', ctypes.get_last_error()); sys.exit(2)
h = k.GetConsoleWindow()
k.FreeConsole()
if not h: print('no console window'); sys.exit(3)
top = u.GetAncestor(h, 3) or h  # Windows Terminal owns the console's hidden window, and its own window has the X button
print('console', cls(h), 'visible', u.IsWindowVisible(h), '| top', cls(top), 'visible', u.IsWindowVisible(top))
ok = u.PostMessageW(top, 0x0010, 0, 0)  # WM_CLOSE: the X button
print('posted', ok, ctypes.get_last_error()); sys.exit(0 if ok else 4)
"""
SHOT = """
import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    try:
        g = b.new_page(); errs = []; g.on("pageerror", lambda e: errs.append(str(e)))
        g.goto("http://localhost:8765/"); g.wait_for_url("**/setup", timeout=20000); g.wait_for_selector("h1")
        print(g.url, "| h1:", g.inner_text("h1"), "| js errors:", errs); sys.exit(bool(errs))
    finally: b.close()
"""


class Window:
    """One double-click: cmd in its own console window, with Enter waiting for any `pause`."""
    n = 0

    def __init__(self, folder, path_dirs, **env):
        Window.n += 1
        self.log = os.path.join(ROOT, "out%d.txt" % Window.n)
        keys = os.path.join(ROOT, "keys.txt")
        with open(keys, "w") as f:
            f.write("\n" * 20)
        e = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PY", "PIP", "GITHUB", "RUNNER", "ACTIONS"))}
        e.update(PATH=os.pathsep.join(list(path_dirs) + [SYS32]), BROWSER=STUB.replace("\\", "/") + " %s",
                 PIP_NO_CACHE_DIR="1", PYTHONUNBUFFERED="1", **env)
        self.p = subprocess.Popen('"%s" /c ""%s""' % (os.path.join(SYS32, "cmd.exe"), os.path.join(folder, "Start.bat")),
                                  cwd="C:\\", env=e, stdin=open(keys), stdout=open(self.log, "w"), stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NEW_CONSOLE)

    def text(self):
        with open(self.log, errors="replace") as f:
            return f.read()

    def wait(self, secs):
        try:
            return self.p.wait(secs)
        except subprocess.TimeoutExpired:
            return None

    def close(self):
        r = subprocess.run([sys.executable, "-c", CLOSE, str(self.p.pid)], capture_output=True, text=True)
        self.closed = (r.stdout + r.stderr).strip().replace("\n", " ") + " | cmd exit: %s" % self.wait(15)
        return r.returncode

    def kill(self):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.p.pid)], capture_output=True)


def up():
    try:
        return json.load(urllib.request.urlopen("http://127.0.0.1:8765/api/health", timeout=2))
    except Exception:
        return None


def wait_up(w, secs):
    start = time.time()
    while time.time() - start < secs:
        if up() is not None:
            return time.time() - start
        if w.wait(0.3) is not None:
            return None
    return None


def wait_down(secs=15):
    end = time.time() + secs
    while time.time() < end and servers():
        time.sleep(0.5)
    return not servers()


def servers():
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    return sorted({ln.split()[-1] for ln in out.splitlines() if ":8765 " in ln and "LISTENING" in ln})


def opened():
    time.sleep(1)
    if not os.path.exists(OPENED):
        return []
    with open(OPENED) as f:
        got = [ln.strip() for ln in f if ln.strip()]
    os.remove(OPENED)
    return got


def git(folder, *args):
    return subprocess.run(["git", "-C", folder] + list(args), capture_output=True, text=True).stdout.strip()


def rmtree(path):
    def writable(fn, p, _):  # git marks its object files read-only
        os.chmod(p, stat.S_IWRITE)
        fn(p)
    shutil.rmtree(path, onerror=writable)


def stop(w):
    w.close()
    if not wait_down():
        w.kill()
        for pid in servers():
            subprocess.run(["taskkill", "/T", "/F", "/PID", pid], capture_output=True)
        wait_down()


def alive(pid):
    return str(pid) in subprocess.run(["tasklist", "/FI", "PID eq %s" % pid, "/NH"], capture_output=True, text=True).stdout


def close_control():
    """Does closing a window this way stop a trivial program? If not, a surviving app says nothing about Start.bat."""
    notes = []
    for host in ("default", "conhost"):
        for redirect in (True, False):
            pidfile = os.path.join(tempfile.gettempdir(), "pid-%s-%s.txt" % (host, redirect))
            prog = os.path.join(tempfile.gettempdir(), "sleeper.py")
            with open(prog, "w") as f:
                f.write("import os, sys, time\nopen(sys.argv[1], 'w').write(str(os.getpid()))\ntime.sleep(600)\n")
            cmd = '"%s" "%s" "%s"' % (sys.executable, prog, pidfile)
            if host == "conhost":
                cmd = '"%s" %s' % (os.path.join(SYS32, "conhost.exe"), cmd)
            io = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) if redirect else {}
            p = subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE, **io)
            for _ in range(40):
                time.sleep(0.5)
                if os.path.exists(pidfile) and os.path.getsize(pidfile):
                    break
            pid = open(pidfile).read() if os.path.exists(pidfile) else ""
            if not pid:
                notes.append("%s redirect=%s: never started" % (host, redirect))
                continue
            r = subprocess.run([sys.executable, "-c", CLOSE, pid], capture_output=True, text=True)
            time.sleep(10)
            notes.append("%s redirect=%s: %s | %s" % (host, redirect, "STILL RUNNING" if alive(pid) else "stopped",
                                                       (r.stdout + r.stderr).strip().replace("\n", " ")))
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
            subprocess.run(["taskkill", "/T", "/F", "/PID", pid], capture_output=True)
            os.remove(pidfile)
    annotate("notice", "Closing a trivial program's window", "\n".join(notes))


def start():
    close_control()
    if os.path.exists(ROOT):
        rmtree(ROOT)
    os.makedirs(ROOT)
    with open(STUB, "w") as f:
        f.write('@echo %%1>>"%s"\n' % OPENED)
    subprocess.run(["git", "config", "--global", "core.autocrlf", "true"], check=True)  # Git for Windows' default
    base = os.path.join(ROOT, "Job Helper")
    r = subprocess.run(["git", "clone", "-q", "-b", os.environ["GITHUB_REF_NAME"], REPO, base], capture_output=True, text=True)
    check("clone from GitHub into a folder with a space", r.returncode == 0, r.stderr.strip() or git(base, "log", "-1", "--format=%h %s"))
    with open(os.path.join(base, "Start.bat"), "rb") as f:
        raw = f.read()
    check("Start.bat has Windows line endings", raw.count(b"\n") == raw.count(b"\r\n"))
    check("built UI is in the clone", os.path.exists(os.path.join(base, "api", "static", "index.html")))

    w = Window(base, [])
    c = w.wait(30)
    check("no Python: explains what to install, exits", c == 1 and "Python is not installed" in w.text(), (c, w.text()))
    w.kill()
    lone = os.path.join(ROOT, "lone")
    os.makedirs(lone)
    shutil.copy2(os.path.join(base, "Start.bat"), lone)
    w = Window(lone, [])
    c = w.wait(30)
    check("Start.bat copied out alone: explains", c == 1 and "cannot find its files" in w.text(), (c, w.text()))
    w.kill()

    setups = [(v, [os.path.dirname(os.environ["PY" + v.replace(".", "")])]) for v in ("3.12", "3.9", "3.14")]
    windir = os.path.dirname(SYS32)
    if os.path.exists(os.path.join(windir, "py.exe")):
        setups.append(("py launcher only", [windir]))  # Python installed with the PATH box left unticked
    else:
        annotate("notice", "Not tested", "py launcher only: this runner has no py.exe in the Windows folder")
    for i, (v, dirs) in enumerate(setups):
        n = v if v.startswith("py") else "Python " + v
        d = os.path.join(ROOT, "Job Helper " + v)
        subprocess.run(["git", "clone", "-q", "-b", os.environ["GITHUB_REF_NAME"], REPO, d], check=True)
        print("\n== " + n, flush=True)
        if i == 0:  # simulated: pip is pointed at a dead address
            w = Window(d, dirs, PIP_INDEX_URL="http://127.0.0.1:9/simple", PIP_RETRIES="0")
            c = w.wait(240)
            check(n + ": install without internet shows the message", c == 1 and "Check your internet and try again" in w.text(), (c, w.text()))
            w.kill()
        w = Window(d, dirs)
        s = wait_up(w, 420)
        check(n + ": first start installs and serves", s is not None, "%.0fs" % s if s is not None else w.text())
        if s is None:
            stop(w)
            continue
        time.sleep(3)
        o = opened()
        check(n + ": opens one browser tab", len(o) == 1 and "localhost:8765" in o[0], o)
        check(n + ": window says how to stop, no request lines, no errors", "Close this window to stop Job Helper" in w.text()
              and "GET /" not in w.text() and "Traceback" not in w.text(), w.text())
        r = subprocess.run([os.path.join(d, ".venv", "Scripts", "python.exe"), "-c", SHOT], capture_output=True, text=True, timeout=120)
        check(n + ": fresh install lands on Setup in Edge", r.returncode == 0, r.stdout.strip() or r.stderr)
        check(n + ": git tree still clean", git(d, "status", "--porcelain") == "", git(d, "status", "--porcelain"))
        w2 = Window(d, dirs)
        c = w2.wait(60)
        o = opened()
        check(n + ": second start opens a tab, closes itself, one server", c == 0 and len(o) == 1 and len(servers()) == 1, (c, o, servers(), w2.text()))
        w2.kill()
        code = w.close()
        check(n + ": closing the window stops the app", wait_down() and code == 0, "close code %s, still listening: %s, %s" % (code, servers(), w.closed))
        stop(w)
        w = Window(d, dirs)
        s = wait_up(w, 90)
        check(n + ": next start skips the install", s is not None and "Installing what" not in w.text(), "%.1fs" % s if s is not None else w.text())
        stop(w)
        if i == 0:
            with open(os.path.join(d, "api", "requirements.txt"), "a") as f:
                f.write("# touched\n")
            w = Window(d, dirs)
            s = wait_up(w, 180)
            check(n + ": changed requirements.txt installs again", s is not None and "Installing what" in w.text(), w.text())
            stop(w)
            git(d, "checkout", "--", "api/requirements.txt")
            cfg = os.path.join(d, ".venv", "pyvenv.cfg")
            with open(cfg) as f:
                lines = f.read().splitlines()
            with open(cfg, "w") as f:  # the Python the .venv was made with has been uninstalled
                f.write("\n".join("home = C:\\gone" if ln.startswith("home") else "executable = C:\\gone\\python.exe"
                                  if ln.startswith("executable") else ln for ln in lines) + "\n")
            w = Window(d, dirs)
            s = wait_up(w, 420)
            check(n + ": broken .venv is rebuilt", s is not None and "for the first time" in w.text(), w.text())
            stop(w)
        opened()
    finish("Start.bat on Windows")


# --- the test files ----------------------------------------------------------

def suites():
    for name in ("core", "api", "watcher", "gmail", "details", "setup", "autofill", "ui_smoke"):
        cmd = [sys.executable, "test_%s.py" % name] if name == "ui_smoke" else [
            sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "test_%s.py" % name]
        print("\n== " + name, flush=True)
        try:
            r = subprocess.run(cmd, cwd="api", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=900)
            code, out = r.returncode, r.stdout
        except subprocess.TimeoutExpired as e:
            code, out = None, (e.stdout or b"").decode("utf8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "") + "\nTIMED OUT"
        print(out, flush=True)
        last = out.strip().splitlines()[-1] if out.strip() else "no output"
        check("test_%s (%s)" % (name, last[:120]), code == 0, out)
    finish("Test suites on Windows")


if __name__ == "__main__":
    {"start": start, "suites": suites}[sys.argv[1]]()
