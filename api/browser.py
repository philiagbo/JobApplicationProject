import concurrent.futures
import logging
import os
import queue
import socket
import subprocess
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Callable, Tuple

from playwright.sync_api import Error, sync_playwright

import core

log = logging.getLogger("jobhelper.browser")

CHANNELS = ("msedge", "chrome")  # the installed browsers, never a download (D-15)
LAUNCH_TIMEOUT_MS = 20000
GOTO_TIMEOUT_MS = 20000
IDLE_TIMEOUT_MS = 5000
RESULT_TIMEOUT_SECONDS = 60  # above launch + goto + idle, so one task fits its own budget
START_RETRY_SECONDS = 60  # a failed Playwright start is tried again after this, not remembered for the process
EXE_PARTS = (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))  # Edge first, like CHANNELS
EXE_ROOTS = ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
EXE_MAC = ("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
POLL_SECONDS = 0.25
SIGNIN_QUIT_SECONDS = 10  # how long the sign-in browser gets to save the login and quit by itself
MISSING_MARKS = ("is not found", "Executable doesn't exist")  # Playwright's words for a channel that is not installed


class BrowserUnavailable(Exception):
    pass


_q = queue.Queue()
_thread = None
_lock = threading.Lock()
_unavailable = None  # set only when neither browser is installed; remembered for the process
_signin = None  # the Popen of the one-off Google sign-in window; written on the browser thread, read by the request and autofill threads


def _start_playwright():
    return sync_playwright().start()


def _run(q):
    # Playwright's sync API is not thread-safe: this one thread owns it and every task runs here (D-14)
    pw, failure, retry_at = None, "", 0.0
    while True:
        fn, fut = q.get()
        if not fut.set_running_or_notify_cancel():
            continue
        if pw is None and time.monotonic() >= retry_at:
            try:
                pw = _start_playwright()
            except Exception as e:
                log.exception("Playwright could not start")
                failure, retry_at = str(e), time.monotonic() + START_RETRY_SECONDS
        if pw is None:
            fut.set_exception(BrowserUnavailable("Playwright could not start: " + failure))
            continue
        try:
            fut.set_result(fn(pw))
        except BaseException as e:  # one task must never kill the thread
            fut.set_exception(e)


def submit(fn: Callable) -> Future:
    """Run fn(playwright) on the single browser thread; its result or exception lands in the Future."""
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_run, args=(_q,), name="browser", daemon=True)
            _thread.start()
    fut = Future()
    _q.put((fn, fut))
    return fut


def _launch(start):
    """start(channel) for each installed browser in turn; the channel loop behind launch_headless."""
    global _unavailable
    if _unavailable:
        raise BrowserUnavailable(_unavailable)
    missing = 0
    for channel in CHANNELS:
        try:
            return start(channel)
        except Error as e:  # Playwright's "install" hint is never shown or followed
            missing += any(m in str(e) for m in MISSING_MARKS)
    if missing < len(CHANNELS):
        raise BrowserUnavailable("Edge or Chrome could not start")  # timeout, updating, antivirus: tried again next time
    # ponytail: remembered for the process, so installing Edge or Chrome needs an app restart
    _unavailable = "Edge or Chrome is not installed"
    raise BrowserUnavailable(_unavailable)


def launch_headless(pw):
    return _launch(lambda channel: pw.chromium.launch(channel=channel, headless=True, timeout=LAUNCH_TIMEOUT_MS))


def _executable():
    """Edge, then Chrome, from the standard install folders (the macOS paths are for dev); None when neither exists."""
    roots = [os.environ[r] for r in EXE_ROOTS if os.environ.get(r)]
    for parts in EXE_PARTS:
        for root in roots:
            path = os.path.join(root, *parts)
            if os.path.isfile(path):
                return path
    return next((p for p in EXE_MAC if os.path.isfile(p)), None)


def _attach(pw, profile_dir):
    """The default context of the browser running on this profile folder; OSError, ValueError or Error when none is."""
    port, path = (Path(profile_dir) / "DevToolsActivePort").read_text().split()
    # connecting to the exact browser id is what makes a stale file harmless
    return pw.chromium.connect_over_cdp("ws://127.0.0.1:%d%s" % (int(port), path), timeout=LAUNCH_TIMEOUT_MS).contexts[0]


def launch_visible(pw, profile_dir, headless=False):
    """The autofill window: Edge or Chrome started as a normal program so Google allows sign-in, on its own profile
    folder (D-01, D-02), and attached over CDP. A window that is already open on the folder is attached to, not restarted."""
    try:
        return _attach(pw, profile_dir)
    except (OSError, ValueError, Error):
        pass
    exe = _executable()
    if exe is None:
        raise BrowserUnavailable("Edge or Chrome is not installed")
    args = [exe, "--user-data-dir=" + str(profile_dir), "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check"]
    if headless:
        args.append("--headless=new")
    try:
        # ponytail: the debugging port is 127.0.0.1 only and random, but while the window is open any program on this PC
        # can drive this browser and its signed-in sessions. Fine for a single-user PC; revisit if the PC is shared.
        subprocess.Popen(args + ["about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise BrowserUnavailable("Edge or Chrome could not start")
    end = time.monotonic() + LAUNCH_TIMEOUT_MS / 1000
    while time.monotonic() < end:
        try:
            return _attach(pw, profile_dir)
        except (OSError, ValueError, Error):
            time.sleep(POLL_SECONDS)
    raise BrowserUnavailable("Edge or Chrome could not start")  # left running: the next call attaches to a slow start


def signin_open():
    return _signin is not None and _signin.poll() is None


def quit_window(pw, profile_dir):
    """Quit the browser running on this profile folder, if any, and return only once it has gone."""
    # the folder can only be used by one browser process, and a launch on one that is still closing is handed to it
    try:
        port = int((Path(profile_dir) / "DevToolsActivePort").read_text().split()[0])
        ctx = _attach(pw, profile_dir)
    except (OSError, ValueError, IndexError, Error):
        return  # none is running (a stale port file fails the attach)
    try:
        ctx.browser.new_browser_cdp_session().send("Browser.close")
    except Error:
        pass  # the connection drops as the browser quits; the wait below confirms it
    end = time.monotonic() + LAUNCH_TIMEOUT_MS / 1000
    while time.monotonic() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        except OSError:
            return
        time.sleep(POLL_SECONDS)
    raise BrowserUnavailable("The autofill window did not close")


def open_signin(exe, profile_dir, url):
    """The same browser on the same profile folder as a plain program with no debugging port, which is the only way
    Google allows sign-in."""
    global _signin
    # ponytail: the window's own process is the handle, so on Windows closing the last window ends it; on macOS the browser
    # keeps running without a window, so the person finishes with the button in Settings (close_signin). A sign-in window
    # left open across an app restart is not tracked, and autofill then retries every START_RETRY_SECONDS until it is closed.
    try:
        _signin = subprocess.Popen([exe, "--user-data-dir=" + str(profile_dir), "--no-first-run", "--no-default-browser-check", url],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise BrowserUnavailable("Edge or Chrome could not start")


def close_signin():
    """Quit the sign-in browser, never the person's own one: only the process open_signin started."""
    if not signin_open():
        return
    if os.name == "nt":  # asks its windows to close; terminate() would kill it before the login is saved
        subprocess.run(["taskkill", "/PID", str(_signin.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        _signin.terminate()
    try:
        _signin.wait(SIGNIN_QUIT_SECONDS)
    except subprocess.TimeoutExpired:
        _signin.kill()
        _signin.wait()


def _guard(route):
    # every routed request (the first URL, frames, subresources, script navigations) is checked before it is sent
    if core.fetchable(route.request.url):
        route.continue_()
    else:
        route.abort()


def _load_page(pw, url: str) -> Tuple[int, str]:
    """Open, wait, read, close. Never clicks, types or waits out a challenge page (D-16)."""
    browser = launch_headless(pw)
    try:
        page = browser.new_page()
        refused = []
        try:
            page.route("**/*", _guard)
            # ponytail: Playwright routes only the first URL of a server redirect, so a refused navigation hop is seen
            # here after it was sent and the page is thrown away; urllib refused chains never reach the browser. A
            # filtering proxy would stop the hop itself.
            page.on("request", lambda r: r.is_navigation_request() and not core.fetchable(r.url) and refused.append(r.url))
            response = page.goto(url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS)
            try:
                page.wait_for_load_state("networkidle", timeout=IDLE_TIMEOUT_MS)
            except Error:
                pass  # best effort for script-rendered pages
            if refused or not core.fetchable(page.url):
                return 0, ""
            return (response.status if response is not None else 0), page.content()
        finally:
            page.close()
    finally:
        browser.close()


def fetch_page(url: str) -> Tuple[int, str]:
    """(status, html) read in the real browser; raises BrowserUnavailable, Error or concurrent.futures.TimeoutError."""
    fut = submit(lambda pw: _load_page(pw, url))
    try:
        return fut.result(timeout=RESULT_TIMEOUT_SECONDS)
    except concurrent.futures.TimeoutError:
        fut.cancel()  # dropped if still queued; a running task finishes and its result is ignored
        raise
