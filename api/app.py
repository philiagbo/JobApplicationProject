import concurrent.futures
import json
import logging
import os
import sqlite3
import threading
import time
import urllib.request
import webbrowser
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import keyring.errors
from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import alerts
import autofill
import browser
import core
import cv
import db
import setup_state
import sources
import watcher

PORT = 8765
HEALTH_POLL_SECONDS = 0.5
HEALTH_TRIES = 120  # about a minute
STATIC = Path(__file__).parent / "static"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# Saving any of these makes the watcher poll now; interval keys are re-read every tick instead.
WAKE_KEYS = frozenset({"reed_api_key", "career_fields", "location", "min_salary"})
ADZUNA_WAKE_KEYS = ("career_fields", "location", "min_salary")  # Adzuna polls only when its own search changed
# ponytail: a read cap (not MAX_CONTENT_LENGTH) gives the specific 400; Flask's limit would 413 every oversize request, JSON included.
MAX_CV_BYTES = 10 * 1024 * 1024
SUGGESTIONS = 12
SUGGESTION_FIELDS = 3
USED_UP = "Today's free Adzuna searches are used up. Try again tomorrow."
# ponytail: kept in memory, so a restart asks again; first three career fields -> (day, suggestions)
_suggestions = {}

app = Flask(__name__, static_folder=None)
db.init_db()


@app.before_request
def local_only():
    # Blocks DNS rebinding and cross-site requests: the API returns keys and can trigger fetches.
    if not request.path.startswith("/api/"):
        return None
    host = urlsplit("//" + request.host).hostname
    origin = request.headers.get("Origin")
    if host not in LOCAL_HOSTS or (origin is not None and urlsplit(origin).hostname not in LOCAL_HOSTS):
        return jsonify(error="Forbidden: local requests only"), 403
    return None


@app.errorhandler(HTTPException)
def api_http_error(e):
    if request.path.startswith("/api/"):
        return jsonify(error=e.name), e.code
    return e


@app.errorhandler(Exception)
def api_unhandled_error(e):
    app.logger.exception("Unhandled error")
    if request.path.startswith("/api/"):
        return jsonify(error="Internal server error"), 500
    return "Internal server error", 500


def get_db():
    if "db" not in g:
        g.db = db.connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.get("/api/health")
def health():
    return jsonify(ok=True)


def mask(key):
    # the UI only needs to know a key is set; PUT ignores this exact echo so a form save can't overwrite the key
    return "" if not key else "\u2022" * 4 + key[-4:] if len(key) > 8 else "\u2022" * 8


def public(settings):
    return dict(settings, reed_api_key=mask(settings["reed_api_key"]))


@app.get("/api/settings")
def settings_get():
    return jsonify(public(db.get_settings(get_db())))


@app.put("/api/settings")
def settings_put():
    conn = get_db()
    body = request.get_json(silent=True)
    old = db.get_settings(conn)
    if isinstance(body, dict) and body.get("reed_api_key") == mask(old["reed_api_key"]):
        body = {k: v for k, v in body.items() if k != "reed_api_key"}
    try:
        db.save_settings(conn, body)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    if WAKE_KEYS & body.keys():
        watcher.WAKE.set()
    settings = db.get_settings(conn)
    if any(settings[k] != old[k] for k in ADZUNA_WAKE_KEYS):  # the form sends every field on every save
        watcher.ADZUNA_WAKE.set()  # and that check covers any companies changed in the same save
    elif settings["watched_companies"] != old["watched_companies"] and db.adzuna_keys(conn):
        watcher.adzuna_poll_in(conn, timedelta(minutes=watcher.ADZUNA_COMPANY_MINUTES))  # several picks in a row share one check
    if settings["location"] != old["location"]:
        watcher.DETAILS_WAKE.set()  # the worker looks up the new place, then re-scores
    db.rescore_new(conn, settings)
    return jsonify(public(settings))


@app.get("/api/stats")
def stats_get():
    return jsonify(db.stats(get_db()))


@app.post("/api/fetch")
def fetch_now():
    conn = get_db()
    settings = db.get_settings(conn)
    if not settings["career_fields"] and not watcher.gmail_account(conn):  # Gmail alone is enough (D-04)
        return jsonify(error="Choose at least one career field in settings"), 400
    if not watcher.FETCH_LOCK.acquire(blocking=False):
        return jsonify(error="Fetch already running"), 409
    try:
        result = watcher.run_fetch(conn, settings)
    finally:
        watcher.FETCH_LOCK.release()
    if result["errors"] and not result["by_source"]:
        return jsonify(error=next(iter(result["errors"].values())), errors=result["errors"]), 502
    return jsonify(result)


@app.get("/api/watcher")
def watcher_status():
    # in-memory status only: never reads settings, so it cannot return a saved key
    return jsonify(watcher.status())


@app.get("/api/setup")
def setup_get():
    return jsonify(setup_state.setup_state(get_db()))


@app.post("/api/setup/skip")
def setup_skip():
    conn = get_db()
    db.set_raw(conn, "setup_skipped", "1")
    return jsonify(setup_state.setup_state(conn))


@app.errorhandler(keyring.errors.KeyringError)
def _store_down(e):
    return jsonify(error="Could not use the system credential store: %s: %s" % (type(e).__name__, e)), 503


@app.get("/api/gmail")
def gmail_get():
    address = db.get_raw(get_db(), "gmail_address") or ""
    if not address:
        return jsonify(address="", connected=False)
    return jsonify(address=address, connected=alerts.gmail_password(address) is not None)


@app.put("/api/gmail")
def gmail_put():
    body = request.get_json(silent=True)
    if not (isinstance(body, dict) and set(body) == {"address", "app_password"}
            and all(isinstance(v, str) for v in body.values())):
        return jsonify(error="Send address and app_password"), 400
    address = body["address"]
    if "@" not in address or len(address) > 254 or not address.isascii() or address != "".join(address.split()):
        return jsonify(error="Enter your Gmail address"), 400
    password = "".join(body["app_password"].split())  # Google shows the App Password in four groups
    if not password or len(password) > 64 or not password.isascii():
        return jsonify(error="Paste the Google App Password (letters only, spaces are fine)"), 400
    try:
        alerts.gmail_login(address, password).logout()  # test the login before anything is stored
    except alerts.GmailAuthError as e:
        return jsonify(error=str(e)), 400
    except sources.SourceError as e:
        return jsonify(error=str(e)), 502
    conn = get_db()
    old = db.get_raw(conn, "gmail_address")
    alerts.store_password(address, password)
    if old and old != address:
        alerts.forget_password(old)
    db.set_raw(conn, "gmail_address", address)
    if old != address:
        db.set_raw(conn, "gmail_last_poll", None)  # a new account starts with the 7-day lookback
    watcher.GMAIL_WAKE.set()  # not WAKE: that would trigger an unwanted API poll
    return jsonify(address=address, connected=True)


@app.delete("/api/gmail")
def gmail_delete():
    conn = get_db()
    address = db.get_raw(conn, "gmail_address")
    if address:
        alerts.forget_password(address)
    db.set_raw(conn, "gmail_address", None)
    db.set_raw(conn, "gmail_last_poll", None)
    return jsonify(address="", connected=False)


@app.get("/api/adzuna")
def adzuna_get():
    return jsonify(connected=db.adzuna_keys(get_db()) is not None)


@app.put("/api/adzuna")
def adzuna_put():
    body = request.get_json(silent=True)
    if not (isinstance(body, dict) and set(body) == {"app_id", "app_key"} and all(isinstance(v, str) for v in body.values())):
        return jsonify(error="Send app_id and app_key"), 400
    keys = (body["app_id"].strip(), body["app_key"].strip())
    if not all(0 < len(k) <= 64 and k.isascii() and k.isalnum() for k in keys):
        return jsonify(error="Paste the Application ID and the Application Key, letters and numbers only"), 400
    conn = get_db()
    settings = db.get_settings(conn)
    field, location = (settings["career_fields"] or [""])[0], settings["location"]
    if not db.adzuna_spend(conn, 1, watcher.ADZUNA_DAY_LIMIT):
        return jsonify(error="Today's free Adzuna searches are used up. Try again tomorrow."), 429
    params = {"results_per_page": 1}  # with no career field yet this still proves the keys work
    if field:
        params["what"] = field
    if location:
        params.update(where=location, distance=25)
    try:
        jobs = int(sources.adzuna_get("search/1", keys, params)["count"])  # one real search: only keys that work are saved
    except sources.SourceAuthError:
        return jsonify(error="Adzuna did not accept those. Check you copied all of both."), 400
    except sources.SourceError as e:
        return jsonify(error=str(e)), 502
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Adzuna gave an answer this app could not read"), 502
    db.set_raw(conn, "adzuna_app_id", json.dumps(keys[0]))
    db.set_raw(conn, "adzuna_app_key", json.dumps(keys[1]))
    db.set_raw(conn, "adzuna_next_poll", None)  # due now
    watcher.ADZUNA_WAKE.set()
    return jsonify(connected=True, jobs=jobs, field=field, location=location)


def _adzuna_spend(conn, n):
    """The error to send when n more calls do not fit in today's 30, else None."""
    if not db.adzuna_spend(conn, n, watcher.ADZUNA_DAY_LIMIT):
        return jsonify(error=USED_UP), 429
    return None


@app.get("/api/adzuna/companies")
def adzuna_companies():
    """No name: who is hiring for the first career fields. ?name=X: whether Adzuna has any jobs under that name."""
    conn = get_db()
    keys = db.adzuna_keys(conn)
    if keys is None:
        return jsonify(error="Connect Adzuna first."), 400
    name = request.args.get("name")
    if name is not None:
        name = name.strip()
        if not name:
            return jsonify(error="Type the name of a company."), 400
        if len(name) > db.MAX_COMPANY_CHARS:
            return jsonify(error="Company names can be up to %d characters." % db.MAX_COMPANY_CHARS), 400
    fields = tuple(db.get_settings(conn)["career_fields"][:SUGGESTION_FIELDS])
    if name is None:
        today = date.today().isoformat()
        if not fields:
            return jsonify(companies=[])
        if _suggestions.get(fields, (None,))[0] == today:
            return jsonify(companies=_suggestions[fields][1])
    refused = _adzuna_spend(conn, 1 if name is not None else len(fields))
    if refused:
        return refused
    try:
        if name is not None:
            count = int(sources.adzuna_get("search/1", keys, {"company": name, "results_per_page": 1})["count"])
            if count < 1:
                return jsonify(error="Adzuna has no jobs from that name right now. Check the spelling or pick one above."), 404
            return jsonify(name=name, count=count)
        total = {}  # lower-case name -> [name, jobs]
        for field in fields:
            for row in sources.adzuna_get("top_companies", keys, {"what": field})["leaderboard"]:
                n, c = str(row["canonical_name"] or "").strip(), row["count"]
                if n and len(n) <= db.MAX_COMPANY_CHARS and isinstance(c, int) and not isinstance(c, bool):
                    total.setdefault(n.lower(), [n, 0])[1] += c
    except sources.SourceError as e:
        return jsonify(error=str(e)), 502
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Adzuna gave an answer this app could not read"), 502
    best = sorted(total.values(), key=lambda p: (-p[1], p[0]))[:SUGGESTIONS]
    _suggestions[fields] = (today, [{"name": n, "count": c} for n, c in best])
    return jsonify(companies=_suggestions[fields][1])


@app.delete("/api/adzuna")
def adzuna_delete():
    conn = get_db()
    for key in ("adzuna_app_id", "adzuna_app_key", "adzuna_next_poll"):  # the jobs and today's count stay
        db.set_raw(conn, key, None)
    return jsonify(connected=False)


@app.get("/api/jobs")
def jobs_list():
    status = request.args.get("status", "new")
    if status not in db.STATUSES:
        return jsonify(error="Unknown status: %s" % status), 400
    return jsonify(db.list_jobs(get_db(), status))


# ponytail: applied through the API skips the answer capture, so answers typed into red fields of that tab are not saved;
# the in-tab bar's Mark as applied and the person's own Submit still capture. Upgrade: a browser.submit that captures first.
@app.post("/api/jobs/<int:job_id>/<any(dismiss, queue, undo, skip, applied):action>")
def job_action(job_id, action):
    try:
        job = db.set_status(get_db(), job_id, action)
        if action == "queue":
            autofill.request_open(job_id)  # 06 D-01: opens its tab on the next tick, up to the cap; also wakes the thread
        return jsonify(job)
    except KeyError:
        return jsonify(error="Job not found"), 404
    except ValueError as e:
        return jsonify(error=str(e)), 409


@app.get("/api/queue")
def queue_list():
    return jsonify(db.list_queue(get_db()))


@app.get("/api/queue/expired")
def queue_expired():
    return jsonify(db.expired_from_queue(get_db()))


@app.get("/api/autofill")
def autofill_state():
    return jsonify(problem=autofill.problem)


@app.post("/api/jobs/<int:job_id>/open")
def job_open(job_id):
    """Continue applying (06 D-05): the browser thread opens the job's tab; this route never touches a Page."""
    conn = get_db()
    try:
        status = db.get_job(conn, job_id)["status"]
    except KeyError:
        return jsonify(error="Job not found"), 404
    if status not in db.QUEUE_STATUSES:
        return jsonify(error="Cannot open a job that is %s" % status), 409
    fut = browser.submit(lambda pw: autofill.open_job(pw, job_id))
    try:
        fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
    except browser.BrowserUnavailable as e:
        return jsonify(error=str(e)), 503
    except concurrent.futures.TimeoutError:
        fut.cancel()
        return jsonify(error="The job browser is busy. Try again in a minute."), 503
    row = next((r for r in db.list_queue(conn) if r["id"] == job_id), None)
    if row is None or not row["open"]:
        return jsonify(error="Could not open this job. Try again."), 502
    return jsonify(row)


@app.get("/api/answers")
def answers_list():
    return jsonify(db.list_answers(get_db()))


@app.post("/api/answers")
def answers_post():
    body = request.get_json(silent=True)
    try:
        db.check_answer_body(body, partial=False)
        # company is only for the check; it is never stored
        row, created = db.save_answer(get_db(), body["question"], body["answer"], body.get("field_type", ""),
                                      "profile", body.get("company", ""))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    autofill.replan()  # after the commit in save_answer: the next fill pass reads the new answer
    return jsonify(row), 201 if created else 200


@app.get("/api/questions")
def questions_list():
    return jsonify(db.list_unanswered(get_db()))


@app.post("/api/questions")
def questions_post():
    body = request.get_json(silent=True)
    if isinstance(body, dict) and isinstance(body.get("answer"), str) and not body["answer"].strip():
        return jsonify(error="Type or choose an answer first"), 400
    return answers_post()  # same validation and save (source profile), then replan


@app.put("/api/answers/<int:answer_id>")
def answers_put(answer_id):
    body = request.get_json(silent=True)
    try:
        db.check_answer_body(body, partial=True)
        row = db.update_answer(get_db(), answer_id, body)
        autofill.replan()
        return jsonify(row)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except KeyError:
        return jsonify(error="Answer not found"), 404
    except sqlite3.IntegrityError:
        return jsonify(error="An answer for that question already exists"), 409


@app.delete("/api/answers/<int:answer_id>")
def answers_delete(answer_id):
    try:
        db.delete_answer(get_db(), answer_id)
    except KeyError:
        return jsonify(error="Answer not found"), 404
    return jsonify(ok=True)


def _profile_json(conn):
    return dict(db.get_profile(conn), cv_file=db.cv_file_name(),
                cover_letter=db.get_settings(conn)["cover_letter_template"],
                cover_letter_default=db.DEFAULT_COVER_LETTER.read_text(encoding="utf-8"))


@app.get("/api/profile")
def profile_get():
    return jsonify(_profile_json(get_db()))


@app.put("/api/profile")
def profile_put():
    conn = get_db()
    try:
        db.save_profile(conn, request.get_json(silent=True))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    db.rescore_new(conn, db.get_settings(conn))  # D-09: after the save, so the new profile is the one used
    return jsonify(_profile_json(conn))


@app.post("/api/profile/cv")
def profile_cv():
    f = request.files.get("cv")
    if f is None or not f.filename:
        return jsonify(error="No file uploaded"), 400
    ext = os.path.splitext(f.filename.lower())[1]  # the client filename is used for nothing else
    if ext not in (".pdf", ".docx"):
        return jsonify(error="Upload a PDF or DOCX file"), 400
    kind = ext[1:]
    data = f.stream.read(MAX_CV_BYTES + 1)
    if len(data) > MAX_CV_BYTES:
        return jsonify(error="CV is larger than 10 MB"), 400
    try:
        text = cv.read_cv_text(data, kind)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    conn = get_db()
    extracted = core.extract_profile(text, db.get_settings(conn)["known_skills"])
    db.store_cv(data, kind)  # parse first, store second: a 400 never changes the file or the profile
    db.save_profile(conn, core.merge_profile(db.get_profile(conn), extracted))
    db.rescore_new(conn, db.get_settings(conn))
    return jsonify(_profile_json(conn))


@app.get("/api/jobs/<int:job_id>/cover-letter")
def job_cover_letter(job_id):
    conn = get_db()
    try:
        job = db.get_job(conn, job_id)
    except KeyError:
        return jsonify(error="Job not found"), 404
    return jsonify(text=db.cover_letter_text(conn, job))


@app.put("/api/jobs/<int:job_id>/description")
def job_description(job_id):
    body = request.get_json(silent=True)
    raw = body.get("description") if isinstance(body, dict) else None
    empty = jsonify(error="Paste the job description first"), 400
    if not isinstance(raw, str) or not raw.strip():
        return empty
    if len(raw) > core.MAX_DESCRIPTION_CHARS:
        return jsonify(error="That description is too long. Keep it under %d characters." % core.MAX_DESCRIPTION_CHARS), 400
    # ponytail: plain_text drops anything between < and >, so pasted 'salary <£50k and >£30k' loses that span
    # (RESEARCH Pitfall 5); D-08 mandates plain_text; get_json reads the whole body before the length check,
    # acceptable for a local-only route
    text = core.plain_text(raw)
    if not text:
        return empty
    try:
        return jsonify(db.paste_description(get_db(), job_id, text))
    except KeyError:
        return jsonify(error="Job not found. It may have been removed from the list."), 404


@app.post("/api/window")
def window_post():
    """Job Helper's own page, in the window the applications use. main() asks for it, also for an instance already running."""
    fut = browser.submit(lambda pw: autofill.open_app(pw, "http://localhost:%d" % PORT))
    try:
        fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
    except browser.BrowserUnavailable as e:
        return jsonify(error=str(e)), 503
    except concurrent.futures.TimeoutError:
        fut.cancel()  # the caller falls back to the default browser, so it must not open later as well
        return jsonify(error="The job browser is busy. Try again in a minute."), 503
    return jsonify(ok=True)


@app.post("/api/open-own")
def open_own_post():
    # help pages go to the person's own browser: Google refuses sign-in in the job window
    body = request.get_json(silent=True)
    url = body.get("url") if isinstance(body, dict) else None
    if not core.http_url(url):
        return jsonify(error="That is not a web link."), 400
    browser.open_own(url)
    return jsonify(ok=True)


@app.get("/api/browser/google-signin")
def google_signin_get():
    # a sibling GET, not a new key on /api/health or /api/watcher: those answers are documented shapes
    return jsonify(open=browser.signin_open())


@app.post("/api/browser/google-signin")
def google_signin_post():
    fut = browser.submit(autofill.start_signin)  # Playwright and the browser processes belong to the browser thread
    try:
        started = fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
    except browser.BrowserUnavailable as e:
        return jsonify(error=str(e)), 503
    except concurrent.futures.TimeoutError:
        fut.cancel()  # dropped if still queued, so no window opens later
        return jsonify(error="The job browser is busy. Try again in a minute."), 503
    if not started:
        return jsonify(error="The sign-in window is already open"), 409
    return jsonify(open=True)


@app.delete("/api/browser/google-signin")
def google_signin_delete():
    return _close_plain() or jsonify(open=browser.signin_open())


def _close_plain():
    """Quit the plain window; an error response, or None once it is closed."""
    fut = browser.submit(lambda pw: browser.close_signin())  # on the browser thread, like the opening
    try:
        fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
    except (browser.BrowserUnavailable, concurrent.futures.TimeoutError):
        fut.cancel()
        return jsonify(error="The job browser is busy. Try again in a minute."), 503
    autofill.WAKE.set()  # brings Job Helper's page back now if it was in the window that just closed
    return None


@app.get("/api/browser/monitoring")
def monitoring_get():
    # signin: a Google sign-in window is open, so monitoring cannot be turned off until it is finished
    return jsonify(on=not browser.monitoring_off(), signin=browser.signin_open() and not browser.monitoring_off())


@app.post("/api/browser/monitoring")
def monitoring_on():
    if not browser.monitoring_off():
        return jsonify(on=True)  # already on: a second click, or the window was closed meanwhile
    return _close_plain() or jsonify(on=not browser.monitoring_off())


@app.delete("/api/browser/monitoring")
def monitoring_delete():
    fut = browser.submit(autofill.monitoring_off)
    try:
        started = fut.result(timeout=browser.RESULT_TIMEOUT_SECONDS)
    except browser.BrowserUnavailable as e:
        return jsonify(error=str(e)), 503
    except concurrent.futures.TimeoutError:
        fut.cancel()  # dropped if still queued, so no window opens later
        return jsonify(error="The job browser is busy. Try again in a minute."), 503
    if not started and not browser.monitoring_off():
        return jsonify(error="Finish signing in to Google first: in Settings, click I've finished signing in"), 409
    return jsonify(on=False)


# Serve the built React app; unknown paths fall back to index.html so client-side routes work.
@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def ui(path):
    if path.startswith("api/"):
        return jsonify(error="not found"), 404
    if path and (STATIC / path).is_file():
        return send_from_directory(STATIC, path)
    if not (STATIC / "index.html").is_file():
        return "UI not built yet: run `npm run build` in ui/", 503
    return send_from_directory(STATIC, "index.html")


def _up():
    # No system proxy for loopback; /api/health proves it is Job Helper, not just any open port.
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/api/health" % PORT, timeout=2).close()
        return True
    except OSError:
        return False


def _show():
    """Open Job Helper in its own window; the default browser when that cannot be done (no Edge or Chrome, or an older copy running)."""
    ask = urllib.request.Request("http://127.0.0.1:%d/api/window" % PORT, method="POST")
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask, timeout=browser.RESULT_TIMEOUT_SECONDS + 10).close()
    except OSError:
        webbrowser.open("http://localhost:%d" % PORT)


def _open_when_up():
    for _ in range(HEALTH_TRIES):
        if _up():
            _show()
            print("Job Helper is open in its own window. Close this window to stop Job Helper.")
            return
        time.sleep(HEALTH_POLL_SECONDS)  # giving up is silent: the server's own error is already on the console


def main():
    open_tab = os.environ.get("JOBHELPER_OPEN") == "1"  # set by Start.bat and Start.command; plain dev runs leave the browser alone
    if _up():
        # Must stay before autofill.start(): its db.reset_fill would requeue the running instance's jobs (D-06).
        if open_tab:
            _show()
        return
    debug = os.environ.get("JOBHELPER_DEBUG") == "1"
    # the debug reloader runs this file twice; only the child (WERKZEUG_RUN_MAIN) starts the watcher
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        watcher.start()
        autofill.start()
    if not debug:
        logging.getLogger("werkzeug").setLevel(logging.WARNING)  # per-request lines would bury the console message
    if open_tab and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        threading.Thread(target=_open_when_up, daemon=True).start()
    app.run(host="127.0.0.1", port=PORT, debug=debug)


if __name__ == "__main__":
    main()
