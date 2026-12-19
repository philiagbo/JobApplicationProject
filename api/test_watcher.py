import contextlib
import logging
import os
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import app  # noqa: E402
import browser  # noqa: E402
import db  # noqa: E402
import sources  # noqa: E402
import watcher  # noqa: E402

sources.REMOTIVE_GAP_SECONDS = 0
watcher.TICK_SECONDS = 0.05
watcher.DETAILS_GAP_SECONDS = 0
watcher.DETAILS_IDLE_SECONDS = 0.05

calls = []  # (url, params, headers)
FAIL = set()  # URL substrings that raise OSError

REED_ITEMS = [
    {"jobId": 1, "jobUrl": "https://www.reed.co.uk/jobs/a/1", "jobTitle": "Data Analyst", "employerName": " Acme ",
     "locationName": "London", "minimumSalary": 50000, "maximumSalary": 60000, "jobDescription": "analyse data"},
    {"jobId": 2, "jobUrl": "https://www.reed.co.uk/jobs/b/2", "jobTitle": "Analyst", "employerName": "Beta",
     "locationName": "Leeds", "jobDescription": "no salary shown"},
]

def fake_get_json(url, params, headers=None):
    calls.append((url, params, headers))
    if any(f in url for f in FAIL):
        raise OSError("down")
    if "reed.co.uk" in url:
        return {"results": REED_ITEMS}
    if "remotive.com" in url:
        slug = params["search"].replace(" ", "-")
        return {"jobs": [{"url": "https://remotive.com/remote-jobs/" + slug, "title": "Remote " + params["search"],
                          "company_name": "Rem", "job_type": "full_time", "description": "x"}]}
    raise AssertionError(url)


sources.get_json = fake_get_json


def offline_page(url):
    raise OSError("offline in tests")  # no test may reach a real job site


sources.get_page = offline_page


def no_browser(url):
    raise browser.BrowserUnavailable("no browser in tests")  # the details thread must never start a real browser


browser.fetch_page = no_browser


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    sources.get_json = fake_get_json  # re-install: another test module may have swapped it
    sources.get_page = offline_page
    browser.fetch_page = no_browser
    del calls[:]
    FAIL.clear()
    watcher.STATUS.clear()
    watcher.WAKE.clear()


def save(**changes):
    with contextlib.closing(db.connect()) as conn:
        db.save_settings(conn, changes)


def test_import_does_not_start_watcher():
    assert watcher._thread is None and watcher._details_thread is None


class Records(logging.Handler):
    def __init__(self):
        logging.Handler.__init__(self)
        self.records = []

    def emit(self, record):
        self.records.append(record)


@contextlib.contextmanager
def captured():
    h = Records()
    watcher.log.addHandler(h)
    try:
        yield h.records
    finally:
        watcher.log.removeHandler(h)


def reed_calls():
    return [c for c in calls if "reed.co.uk" in c[0]]


def test_poll_interval_defaults():
    fresh()
    assert db.DEFAULTS["gmail_poll_minutes"] == 5 and db.DEFAULTS["api_poll_minutes"] == 60
    with contextlib.closing(db.connect()) as conn:
        s = db.get_settings(conn)
    assert s["gmail_poll_minutes"] == 5 and s["api_poll_minutes"] == 60


def test_reed_request_params():
    fresh()
    sources.fetch_reed(["data analyst", "python"], "key", "London", 40000)
    got = reed_calls()
    assert len(got) == 2
    for (url, params, headers), field in zip(got, ["data analyst", "python"]):
        assert url == sources.REED_URL
        assert params == {"keywords": field, "resultsToTake": 50, "locationName": "London", "minimumSalary": 40000}
        assert headers["Authorization"] == "Basic a2V5Og=="
    del calls[:]
    sources.fetch_reed(["python"], "key")
    assert set(reed_calls()[0][1]) == {"keywords", "resultsToTake"}


def test_reed_mapping_and_salary():
    fresh()
    jobs = sources.fetch_reed(["a", "b"], "key")
    assert len(jobs) == 2  # same jobUrls returned for both fields
    keys = {"url", "source", "title", "company", "location", "salary", "description", "job_type", "remote", "expires"}
    assert all(set(j) == keys and j["source"] == "reed" for j in jobs)
    assert jobs[0]["company"] == "Acme" and jobs[0]["salary"] == "\u00a350,000 - \u00a360,000"
    assert jobs[1]["salary"] == ""
    assert sources._salary_text(45000, None) == "\u00a345,000"
    assert sources._salary_text(None, None) == ""


def test_reed_failures_raise_source_error():
    fresh()
    FAIL.add("reed.co.uk")
    for _ in range(2):
        try:
            sources.fetch_reed(["python"], "key")
            assert False, "expected SourceError"
        except sources.SourceError as e:
            assert str(e).startswith("Reed fetch failed")
        FAIL.clear()
        sources.get_json = lambda url, params, headers=None: {"oops": []}
    sources.get_json = fake_get_json


def test_tick_polls_immediately():
    fresh()
    save(career_fields=["data analyst"], reed_api_key="key")
    assert isinstance(watcher._tick(None), float)
    assert len(reed_calls()) == 1 and len(calls) == 2


def test_tick_quiet_without_fields():
    fresh()
    with captured() as records:
        assert watcher._tick(None) is None
    assert calls == [] and records == []


def test_interval_change_applies_without_restart():
    fresh()
    save(career_fields=["python"], api_poll_minutes=60)
    watcher.SECONDS_PER_MINUTE = 0.01
    try:
        last = watcher._tick(None)
        n = len(calls)
        assert watcher._tick(last) == last and len(calls) == n
        save(api_poll_minutes=1)
        time.sleep(0.1)
        assert watcher._tick(last) != last and len(calls) > n
    finally:
        watcher.SECONDS_PER_MINUTE = 60


def test_failing_source_isolated_and_retried():
    fresh()
    save(career_fields=["python"], reed_api_key="key")
    FAIL.add("reed.co.uk")
    with captured() as records:
        watcher._tick(None)
    st = watcher.STATUS
    assert st["reed"]["ok"] is False and st["reed"]["error"].startswith("Reed fetch failed")
    assert st["remotive"]["ok"] is True and st["remotive"]["new"] == 1
    assert [r.levelno for r in records] == [logging.WARNING]
    n = len(reed_calls())
    watcher.WAKE.set()
    watcher._tick(time.monotonic())
    assert len(reed_calls()) == n + 1


def test_failed_poll_retried_soon():
    fresh()
    save(career_fields=["python"], reed_api_key="key")
    FAIL.update({"reed.co.uk", "remotive.com"})
    last = watcher._tick(None)
    assert 3600 - watcher.RETRY_SECONDS <= time.monotonic() - last < 3600  # due after ~RETRY_SECONDS
    n = len(calls)
    assert watcher._tick(last) == last and len(calls) == n  # not due yet
    FAIL.clear()
    assert time.monotonic() - watcher._tick(None) < 5  # a clean poll waits the full interval


def test_settings_saved_during_fetch_are_used_for_scoring():
    fresh()
    save(career_fields=["python"])

    def slow(url, params, headers=None):
        save(career_fields=["unrelated"])  # user saves settings while the fetch is in flight
        return fake_get_json(url, params, headers)

    sources.get_json = slow
    try:
        with contextlib.closing(db.connect()) as conn:
            watcher.run_fetch(conn, db.get_settings(conn))
            before = [j["score"] for j in db.list_jobs(conn)]
            db.rescore_new(conn, db.get_settings(conn))
            assert before and before == [j["score"] for j in db.list_jobs(conn)]
            db.rescore_new(conn, dict(db.get_settings(conn), career_fields=["python"]))
            assert before != [j["score"] for j in db.list_jobs(conn)]  # old settings would score differently
    finally:
        sources.get_json = fake_get_json


def test_unexpected_source_error_isolated():
    fresh()
    save(career_fields=["python"], reed_api_key="key")

    def boom(url, params, headers=None):
        if "reed.co.uk" in url:
            raise RuntimeError("secret detail")
        return fake_get_json(url, params, headers)

    sources.get_json = boom
    watcher.log.disabled = True
    try:
        with contextlib.closing(db.connect()) as conn:
            result = watcher.run_fetch(conn, db.get_settings(conn))
    finally:
        sources.get_json = fake_get_json
        watcher.log.disabled = False
    assert result["errors"] == {"reed": "reed fetch failed unexpectedly (see console)"}
    assert result["by_source"]["remotive"] == 1


def test_tick_skips_when_fetch_running():
    fresh()
    save(career_fields=["python"])
    assert watcher.FETCH_LOCK.acquire(blocking=False)
    try:
        assert watcher._tick(None) is None and calls == []
    finally:
        watcher.FETCH_LOCK.release()


def test_reed_skipped_without_key():
    fresh()
    save(career_fields=["python"])
    with contextlib.closing(db.connect()) as conn:
        result = watcher.run_fetch(conn, db.get_settings(conn))
    assert result["by_source"] == {"remotive": 1} and result["errors"] == {}
    assert "reed" not in watcher.STATUS and reed_calls() == []


def test_failure_text_never_contains_key():
    fresh()
    key = "SECRET-REED-KEY"
    save(career_fields=["python"], reed_api_key=key)
    FAIL.add("reed.co.uk")
    with captured() as records:
        with contextlib.closing(db.connect()) as conn:
            result = watcher.run_fetch(conn, db.get_settings(conn))
    texts = [str(v) for s in watcher.STATUS.values() for v in s.values()]
    texts += list(result["errors"].values()) + [r.getMessage() for r in records]
    assert texts and not any(key in t for t in texts)


def test_two_sources_one_poll():
    fresh()
    save(career_fields=["python"], reed_api_key="key")
    watcher._tick(None)
    hosts = [h for u, _, _ in calls for h in ("reed.co.uk", "remotive.com") if h in u]
    assert hosts == ["reed.co.uk", "remotive.com"]
    assert all(watcher.STATUS[n]["ok"] is True for n in ("reed", "remotive"))
    with contextlib.closing(db.connect()) as conn:
        assert {j["source"] for j in db.list_jobs(conn)} == {"reed", "remotive"}


def test_failing_tick_with_wake_set_does_not_spin():
    fresh()
    real, count, stop = watcher._tick, [0], []

    def broken(last):
        if stop:
            raise SystemExit  # ends the thread quietly
        count[0] += 1
        raise RuntimeError("db locked")

    watcher._tick = broken
    watcher.log.disabled = True
    try:
        watcher.WAKE.set()
        t = threading.Thread(target=watcher._loop, daemon=True)
        t.start()
        time.sleep(0.3)
        stop.append(1)
        t.join(2)
        assert not t.is_alive() and count[0] < 20, count[0]  # ~6 ticks at 0.05 s, thousands if it spun
    finally:
        watcher._tick = real
        watcher.log.disabled = False
        watcher.WAKE.clear()


def test_watcher_thread_end_to_end():
    fresh()
    c = app.app.test_client()
    assert c.put("/api/settings", json={"career_fields": ["data analyst"], "reed_api_key": "key"}).status_code == 200
    real, failures = db.get_settings, []

    def flaky(conn):
        if not failures:
            failures.append(1)
            raise sqlite3.OperationalError("database is locked")
        return real(conn)

    db.get_settings = flaky
    watcher.log.disabled = True  # keep the expected traceback out of test output
    try:
        watcher.start()
        deadline, reed = time.monotonic() + 15, []
        while not reed and time.monotonic() < deadline:
            reed = [j for j in c.get("/api/jobs").get_json() if j["source"] == "reed"]
            time.sleep(0.05)
        assert reed, "no reed job appeared"
        assert len(failures) == 1
        deadline = time.monotonic() + 15
        while any(j["details_status"] == "pending" for j in reed) and time.monotonic() < deadline:
            reed = [j for j in c.get("/api/jobs").get_json() if j["source"] == "reed"]
            time.sleep(0.05)
        assert len(reed) == 2 and all(j["details_status"] == "blocked" for j in reed)  # offline
        assert watcher._details_thread.is_alive()
        assert watcher._thread.is_alive()
        st = watcher.status()
        assert st["running"] is True and st["sources"]["reed"]["ok"] is True
        first = [x for x in calls if "reed.co.uk" in x[0]][0]
        assert first[2]["Authorization"] == "Basic a2V5Og=="
        assert [j for j in reed if j["title"] == "Data Analyst"][0]["summary"]["salary_annual"] == 55000
        deadline = time.monotonic() + 15
        while watcher.FETCH_LOCK.locked() and time.monotonic() < deadline:
            time.sleep(0.02)
        r = c.post("/api/fetch")
        assert r.status_code == 200
        assert r.get_json() == {"new": 0, "by_source": {"reed": 0, "remotive": 0}, "errors": {}}
        thread = watcher._thread
        watcher.start()
        assert watcher._thread is thread
    finally:
        db.get_settings = real
        watcher.log.disabled = False
        # stop the thread so it cannot poll other tests' databases when files share a process
        tick = watcher._tick
        watcher._tick = lambda last: sys.exit()
        try:
            watcher._thread.join(2)
            assert not watcher._thread.is_alive()
        finally:
            watcher._tick = tick
            watcher._thread = None
            step = watcher._details_step
            watcher._details_step = lambda: sys.exit()
            watcher.DETAILS_WAKE.set()
            try:
                watcher._details_thread.join(2)
                assert not watcher._details_thread.is_alive()
            finally:
                watcher._details_step = step
                watcher._details_thread = None


def test_reed_auth_error_sets_auth_flag():
    fresh()
    key = "SECRET-REED-KEY"
    save(career_fields=["python"], reed_api_key=key)

    def rejecting(code):
        def get_json(url, params, headers=None):
            if "reed.co.uk" in url:
                raise urllib.error.HTTPError(url + "?k=" + key, code, "Unauthorized", None, None)
            return fake_get_json(url, params, headers)
        return get_json

    try:
        for code, auth, text in ((401, True, "Reed rejected the API key"), (403, True, "Reed rejected the API key"),
                                 (500, False, "Reed fetch failed")):
            sources.get_json = rejecting(code)
            with captured() as records:
                with contextlib.closing(db.connect()) as conn:
                    result = watcher.run_fetch(conn, db.get_settings(conn))
            st = watcher.STATUS["reed"]
            assert st["ok"] is False and st["auth"] is auth and st["error"].startswith(text), st
            texts = [str(v) for v in st.values()] + list(result["errors"].values()) + [r.getMessage() for r in records]
            assert not any(key in t for t in texts)
        sources.get_json = fake_get_json
        with contextlib.closing(db.connect()) as conn:
            watcher.run_fetch(conn, db.get_settings(conn))
        assert watcher.STATUS["reed"]["ok"] is True and watcher.STATUS["reed"]["auth"] is False
    finally:
        sources.get_json = fake_get_json


def test_gmail_auth_error_sets_auth_flag():
    fresh()
    assert issubclass(alerts.GmailAuthError, sources.SourceAuthError) and issubclass(alerts.GmailAuthError, sources.SourceError)
    real_pw, real_fetch = watcher.alerts.gmail_password, watcher.alerts.fetch_gmail_alerts

    def reject(address, since, warn):
        raise alerts.GmailAuthError(alerts.APP_PASSWORD_HINT)

    try:
        watcher.alerts.gmail_password = lambda address: "pw"
        watcher.alerts.fetch_gmail_alerts = reject
        with contextlib.closing(db.connect()) as conn:
            db.set_raw(conn, "gmail_address", "me@gmail.com")
            watcher.run_fetch(conn, db.get_settings(conn), ("gmail",))
        assert watcher.STATUS["gmail"]["auth"] is True and watcher.STATUS["gmail"]["ok"] is False
    finally:
        watcher.alerts.gmail_password, watcher.alerts.fetch_gmail_alerts = real_pw, real_fetch


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
