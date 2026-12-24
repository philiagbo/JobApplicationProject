import contextlib
import http.client
import json
import logging
import os
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import app  # noqa: E402
import browser  # noqa: E402
import core  # noqa: E402
import db  # noqa: E402
import sources  # noqa: E402
import watcher  # noqa: E402

sources.REMOTIVE_GAP_SECONDS = 0
watcher.TICK_SECONDS = 0.05
watcher.DETAILS_GAP_SECONDS = 0
watcher.PLACES_GAP_SECONDS = 0
watcher.DETAILS_IDLE_SECONDS = 0.05

calls = []  # (url, params, headers)
FAIL = set()  # URL substrings that raise OSError

REED_ITEMS = [
    {"jobId": 1, "jobUrl": "https://www.reed.co.uk/jobs/a/1", "jobTitle": "Data Analyst", "employerName": " Acme ",
     "locationName": "London", "minimumSalary": 50000, "maximumSalary": 60000, "jobDescription": "analyse data"},
    {"jobId": 2, "jobUrl": "https://www.reed.co.uk/jobs/b/2", "jobTitle": "Analyst", "employerName": "Beta",
     "locationName": "Leeds", "jobDescription": "no salary shown"},
]

ADZ_KEYS = ("TESTID1", "TESTKEY1")  # made-up values, not real credentials


def adz_ad(ad_id, title="Data Analyst", company="Acme", where="London", **extra):
    # redirect_url as Adzuna sends it: the Application ID rides in utm_source and the rest changes on every search
    ad = {"id": ad_id, "title": title, "company": {"display_name": company}, "location": {"display_name": where},
          "description": "analyse data", "redirect_url": "https://www.adzuna.co.uk/jobs/land/ad/%s?se=SE&utm_source=%s&v=V" % (ad_id, ADZ_KEYS[0])}
    ad.update(extra)
    return ad


ADZUNA_ADS = [
    adz_ad("1001", salary_min=50000, salary_max=60000, salary_is_predicted="0", contract_time="full_time"),
    adz_ad("1002", title="Contractor", company=None, location=None, salary_min=30000, salary_max=40000, salary_is_predicted="1",
           contract_type="contract"),
    adz_ad("1003", title="Part timer", salary_min=20000, salary_max=20000, salary_is_predicted=1, contract_time="part_time"),
    adz_ad(1004, title="Plain"),  # the id as a number
]
ADZUNA = {"data analyst": ADZUNA_ADS, "python": ADZUNA_ADS[:1]}
ADZUNA_BY_COMPANY = {"NHS": [adz_ad("7001", title="Senior Data Analyst", company="NHS", where="Leeds"), adz_ad("7002", title="Porter", company="NHS", where="Leeds"),
                             adz_ad("7003", title="Python Developer", company="NHS", where="Leeds"), adz_ad("1001", company="NHS")],
                     "Tesco": [adz_ad("7101", title="Data Analyst", company="Tesco", where="Leeds")]}


def api_place(name, lat, lon, kind="Town", region="South East", name_2=None):
    """A /places hit as postcodes.io sends it, with its many extra fields."""
    return {"code": "osgb4000000074552296", "name_1": name, "name_2": name_2, "local_type": kind, "outcode": "XX1", "county_unitary": "Somewhere",
            "region": region, "country": "England", "latitude": lat, "longitude": lon, "eastings": 515179, "northings": 187073}


PLACES = {  # what the fake postcodes.io knows, by search text
    "london": [api_place("London", 51.5074, -0.1278, "City", "London"), api_place("Little London", 52.0, -1.0), api_place("London Fields", 51.54, -0.06, "Suburban Area", "London")],
    "dartford": [api_place("Dartford", 51.4462, 0.2170), api_place("Dartford Heath", 51.43, 0.2)],
    "harrow": [api_place("Harrow", 51.5708, -0.3395, "Other Settlement", "London")],
    "leeds": [api_place("Leeds", 53.7997, -1.5492, "City", "Yorkshire and The Humber"), api_place("Leeds", 51.2605, 0.6274, "Village")],
}


def fake_postcodes(url, params):
    if url.endswith("/places"):
        return {"status": 200, "result": PLACES.get(params["q"], [])}  # no match is an empty list, not a 404
    code = url.rsplit("/", 1)[1]
    if "/postcodes/" in url and code == "ec3r8ee":
        return {"status": 200, "result": {"postcode": "EC3R 8EE", "latitude": 51.5105, "longitude": -0.0834, "region": "London", "admin_district": "City of London"}}
    if "/outcodes/" in url and code == "ec3r":
        return {"status": 200, "result": {"outcode": "EC3R", "latitude": 51.5105, "longitude": -0.0834, "admin_district": ["City of London"]}}
    raise urllib.error.HTTPError(url, 404, "Not Found", None, None)


def fake_get_json(url, params, headers=None):
    calls.append((url, params, headers))
    if any(f in url for f in FAIL):
        raise OSError("down")
    if "postcodes.io" in url:
        return fake_postcodes(url, params)
    if "adzuna.com" in url and "company" in params:
        return {"count": 50, "results": ADZUNA_BY_COMPANY.get(params["company"], [])}
    if "adzuna.com" in url:
        return {"count": 1204, "results": ADZUNA.get(params["what"], ADZUNA_ADS[:1])}
    if "reed.co.uk" in url:
        return {"results": REED_ITEMS}
    if "remotive.com" in url:
        slug = params["search"].replace(" ", "-")
        return {"jobs": [{"url": "https://remotive.com/remote-jobs/" + slug, "title": "Remote " + params["search"],
                          "company_name": "Rem", "job_type": "full_time", "description": "x"}]}
    raise AssertionError(url)


REAL_GET_JSON = sources.get_json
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
    watcher.ADZUNA_WAKE.clear()
    watcher._places_after, watcher._places_dirty = 0.0, False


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


def adzuna_calls():
    return [c for c in calls if "adzuna.com" in c[0]]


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


def test_adzuna_request_params():
    fresh()
    sources.fetch_adzuna(["data analyst", "python"], ADZ_KEYS, "London", 40000)
    got = adzuna_calls()
    assert len(got) == 2
    for (url, params, headers), field in zip(got, ["data analyst", "python"]):
        assert url == sources.ADZUNA_URL + "search/1" and "/jobs/gb/search/1" in url
        assert params == {"app_id": "TESTID1", "app_key": "TESTKEY1", "what": field, "results_per_page": 50, "sort_by": "date",
                          "max_days_old": 30, "where": "London", "distance": 25, "salary_min": 40000, "salary_include_unknown": 1}
    del calls[:]
    sources.fetch_adzuna(["python"], ADZ_KEYS)
    assert set(adzuna_calls()[0][1]) == {"app_id", "app_key", "what", "results_per_page", "sort_by", "max_days_old"}


def test_adzuna_mapping_and_details_link():
    fresh()
    bad = [adz_ad(i) for i in ("", "12a", "-5", "1 2", "\uff11\uff12", None, True, 1.5, "10/../x")]
    sources.get_json = lambda url, params, headers=None: {"results": ADZUNA_ADS + bad}
    try:
        jobs = sources.fetch_adzuna(["data analyst"], ADZ_KEYS)
    finally:
        sources.get_json = fake_get_json
    assert len(jobs) == 4  # every ad with an id that is not plain digits is skipped
    keys = {"url", "source", "title", "company", "location", "salary", "description", "job_type", "remote"}
    assert all(set(j) == keys and j["source"] == "adzuna" and j["remote"] is None for j in jobs)
    assert [j["url"] for j in jobs] == ["https://www.adzuna.co.uk/jobs/details/%d" % n for n in (1001, 1002, 1003, 1004)]
    a, b, c, d = jobs
    assert (a["company"], a["location"], a["salary"], a["job_type"]) == ("Acme", "London", "\u00a350,000 - \u00a360,000", "Full-time")
    assert (b["company"], b["location"], b["salary"], b["job_type"]) == ("", "", "", "Contract")  # a predicted salary is blank
    assert (c["salary"], c["job_type"]) == ("", "Part-time")  # predicted as the number 1
    assert d["job_type"] is None and d["salary"] == ""
    assert not any(k in str(j) for j in jobs for k in ADZ_KEYS + ("utm_", "redirect", "?", "se="))  # no Application ID, no tracking
    again = sources.fetch_adzuna(["data analyst"], ADZ_KEYS)
    assert [j["url"] for j in again] == [j["url"] for j in jobs]  # the same link on every search


def test_adzuna_failures_hide_keys():
    fresh()

    def failing(exc):
        def get_json(url, params, headers=None):
            raise exc(url + "?" + "&".join("%s=%s" % kv for kv in params.items()))
        return get_json

    def http(code):
        return lambda url, params, headers=None: (_ for _ in ()).throw(
            urllib.error.HTTPError(url + "?app_id=%s&app_key=%s" % ADZ_KEYS, code, "Unauthorized", None, None))

    try:
        for code, auth, text in ((401, True, "Adzuna rejected the ID or key"), (403, True, "Adzuna rejected the ID or key"),
                                 (429, False, "Adzuna says today's free searches are used up"), (500, False, "Adzuna fetch failed: HTTP Error 500")):
            sources.get_json = http(code)
            try:
                sources.fetch_adzuna(["python"], ADZ_KEYS)
                assert False, "expected SourceError"
            except sources.SourceError as e:
                assert isinstance(e, sources.SourceAuthError) is auth and str(e).startswith(text), (code, str(e))
                assert not any(k in str(e) for k in ADZ_KEYS)
        for exc in (OSError, ValueError):  # an exception whose own text holds the whole link, keys included
            sources.get_json = failing(exc)
            try:
                sources.fetch_adzuna(["python"], ADZ_KEYS)
                assert False, "expected SourceError"
            except sources.SourceError as e:
                assert str(e).startswith("Adzuna fetch failed") and not any(k in str(e) for k in ADZ_KEYS), str(e)
        sources.get_json = fake_get_json
        FAIL.add("adzuna.com")
        try:
            sources.fetch_adzuna(["python"], ADZ_KEYS)
            assert False, "expected SourceError"
        except sources.SourceError as e:
            assert str(e) == "Adzuna fetch failed: down"
        FAIL.clear()
        for body in ({"oops": []}, {"results": [{"id": "1"}, 5]}, {"results": None}):
            sources.get_json = lambda url, params, headers=None, body=body: body
            try:
                sources.fetch_adzuna(["python"], ADZ_KEYS)
                assert False, "expected SourceError"
            except sources.SourceError as e:
                assert str(e).startswith("Adzuna fetch failed")
    finally:
        sources.get_json = fake_get_json


def adzuna_job(ad_id, title="Data Analyst", company="Acme", where="London", **extra):
    return dict({"url": "https://www.adzuna.co.uk/jobs/details/%s" % ad_id, "source": "adzuna", "title": title, "company": company,
                 "location": where, "salary": "", "description": "analyse data", "job_type": None, "remote": None}, **extra)


def stored_urls():
    with contextlib.closing(db.connect()) as conn:
        return sorted(r["url"] for r in conn.execute("SELECT url FROM jobs"))


def insert(*jobs):
    with contextlib.closing(db.connect()) as conn:
        return db.insert_jobs(conn, list(jobs), db.get_settings(conn))


def reed_job(url, title="Data Analyst", company="Acme", where="London", **extra):
    return dict({"url": url, "source": "reed", "title": title, "company": company, "location": where, "salary": "",
                 "description": "x", "job_type": None, "remote": None}, **extra)


def test_adzuna_insert_twice_adds_nothing():
    fresh()
    jobs = sources.fetch_adzuna(["data analyst"], ADZ_KEYS)
    assert insert(*jobs) == 4 and insert(*jobs) == 0
    assert len(stored_urls()) == 4
    with contextlib.closing(db.connect()) as conn:
        assert all(r[0] is None for r in conn.execute("SELECT dedupe_key FROM jobs"))  # the unique key is for alert links only
    # the same title at the same company in the same town is two rows when both are Adzuna's: they are different ads
    assert insert(adzuna_job("2001"), adzuna_job("2002")) == 2


def test_adzuna_copy_of_another_source_not_added():
    fresh()
    assert insert(reed_job("https://www.reed.co.uk/jobs/a/1", company="Acme Ltd", where="Leeds, West Yorkshire")) == 1
    assert insert(adzuna_job("3001", company="ACME Limited", where="Leeds")) == 0  # same job, shared location word
    assert insert(adzuna_job("3002", company="Acme", where="")) == 0  # no location to compare
    assert insert(adzuna_job("3003", where="Bristol")) == 1  # the same title at the same company in another town
    assert insert(adzuna_job("3004", title="Data Engineer", where="Leeds")) == 1  # another title
    assert insert(adzuna_job("3005", company="Other Co", where="Leeds")) == 1  # another company
    assert insert(adzuna_job("3006", company="", where="Leeds")) == 1  # no company: nothing to compare
    assert len(stored_urls()) == 5
    # a Reed row with no location blocks the same job anywhere
    insert(reed_job("https://www.reed.co.uk/jobs/b/2", title="Nurse", company="NHS", where=""))
    assert insert(adzuna_job("3007", title="Nurse", company="NHS", where="Cardiff")) == 0
    # a dismissed or applied copy still blocks, so the ad does not come back as new
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET status = 'dismissed' WHERE url LIKE '%reed%'")
    assert insert(adzuna_job("3008", title="Nurse", company="NHS", where="Cardiff")) == 0
    # one way: Adzuna stored first, Reed later, shows twice
    assert insert(adzuna_job("3009", title="Chef", company="Cafe", where="Bath")) == 1
    assert insert(reed_job("https://www.reed.co.uk/jobs/c/3", title="Chef", company="Cafe", where="Bath")) == 1


def test_adzuna_dedupe_only_looks_back_30_days():
    fresh()
    insert(reed_job("https://www.reed.co.uk/jobs/a/1"))
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET created_at = datetime('now', '-31 days')")
    assert insert(adzuna_job("4001")) == 1
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET created_at = datetime('now', '-29 days') WHERE source = 'reed'")
    assert insert(adzuna_job("4002")) == 0


# --- Adzuna: keys, timer, daily limit -----------------------------------------

def connect_adzuna(*fields):
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, "adzuna_app_id", json.dumps(ADZ_KEYS[0]))
        db.set_raw(conn, "adzuna_app_key", json.dumps(ADZ_KEYS[1]))
    if fields:
        save(career_fields=list(fields))


def raw(key):
    with contextlib.closing(db.connect()) as conn:
        return db.get_raw(conn, key)


def set_raw(key, value):
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, key, value)


def hours_to_next_poll():
    due = datetime.strptime(raw("adzuna_next_poll"), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (due - datetime.now(timezone.utc)).total_seconds() / 3600


def used_today():
    got = json.loads(raw("adzuna_calls") or "null")
    return got["n"] if got and got["day"] == date.today().isoformat() else 0


def test_adzuna_keys_read_json_quoted_rows():
    fresh()
    with contextlib.closing(db.connect()) as conn:
        assert db.adzuna_keys(conn) is None
        db.set_raw(conn, "adzuna_app_id", json.dumps("TESTID1"))
        assert db.adzuna_keys(conn) is None  # both or nothing
        db.set_raw(conn, "adzuna_app_key", json.dumps("TESTKEY1"))
        assert db.adzuna_keys(conn) == ("TESTID1", "TESTKEY1")  # a row from the removed version looks the same
        db.set_raw(conn, "adzuna_app_key", json.dumps(""))
        assert db.adzuna_keys(conn) is None
        assert "adzuna_app_id" not in db.get_settings(conn) and "adzuna_calls" not in db.get_settings(conn)
        try:
            db.save_settings(conn, {"adzuna_app_id": "x"})
            assert False, "expected ValueError"
        except ValueError:
            pass


def test_adzuna_spend_limit_and_new_day():
    fresh()
    with contextlib.closing(db.connect()) as conn:
        assert db.adzuna_spend(conn, 5, 20) and db.adzuna_spend(conn, 15, 20)
        assert not db.adzuna_spend(conn, 1, 20) and used_today() == 20  # refused: the count stays
        assert db.adzuna_spend(conn, 1, 30) and used_today() == 21  # the 30 a day cap is a different limit
        assert not db.adzuna_spend(conn, 10, 30) and used_today() == 21  # nothing is added when it does not all fit
        db.set_raw(conn, "adzuna_calls", json.dumps({"day": (date.today() - timedelta(days=1)).isoformat(), "n": 30}))
        assert db.adzuna_spend(conn, 20, 20) and used_today() == 20  # a new day starts from zero


def test_adzuna_spend_is_atomic_across_threads():
    fresh()
    results = []

    def spend():
        with contextlib.closing(db.connect()) as conn:
            for _ in range(10):
                results.append(db.adzuna_spend(conn, 1, 30))

    threads = [threading.Thread(target=spend) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert len(results) == 80 and results.count(True) == 30 and used_today() == 30


def test_adzuna_timer_hours_follow_the_searches():
    fresh()
    for n, hours in ((1, 12), (4, 12), (6, 12), (10, 20)):
        set_raw("adzuna_next_poll", None)
        set_raw("adzuna_calls", None)
        del calls[:]
        connect_adzuna(*["field %d" % i for i in range(n)])
        watcher._tick_adzuna()
        assert len(adzuna_calls()) == n and used_today() == n
        assert abs(hours_to_next_poll() - hours) < 0.01, (n, hours_to_next_poll())


def test_adzuna_not_polled_early_after_a_restart():
    fresh()
    connect_adzuna("python")
    set_raw("adzuna_next_poll", (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ"))  # saved by an earlier run
    watcher._tick_adzuna()
    assert adzuna_calls() == []
    watcher.ADZUNA_WAKE.set()  # connecting or changing the search still polls at once
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 1 and not watcher.ADZUNA_WAKE.is_set()
    set_raw("adzuna_next_poll", (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 2
    set_raw("adzuna_next_poll", None)  # never polled
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 3


def test_adzuna_tick_quiet_until_connected_with_fields():
    fresh()
    watcher._tick_adzuna()
    connect_adzuna()
    watcher._tick_adzuna()  # keys but no career field
    save(career_fields=["python"])
    set_raw("adzuna_app_key", None)
    watcher._tick_adzuna()  # a field but half a key
    assert calls == [] and "adzuna" not in watcher.STATUS and raw("adzuna_next_poll") is None


def test_adzuna_busy_lock_stays_due():
    fresh()
    connect_adzuna("python")
    watcher.ADZUNA_WAKE.set()
    assert watcher.FETCH_LOCK.acquire(blocking=False)
    try:
        watcher._tick_adzuna()
        assert calls == [] and watcher.ADZUNA_WAKE.is_set()
    finally:
        watcher.FETCH_LOCK.release()
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 1 and not watcher.ADZUNA_WAKE.is_set()
    assert not watcher.FETCH_LOCK.locked()


def test_adzuna_poll_limit_of_20_a_day():
    fresh()
    connect_adzuna(*["field %d" % i for i in range(21)])
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 20 and used_today() == 20  # the first 20 only
    assert "first 20" in watcher.STATUS["adzuna"]["error"] and watcher.STATUS["adzuna"]["ok"] is True
    assert abs(hours_to_next_poll() - 40) < 0.01
    save(career_fields=["python"])
    set_raw("adzuna_next_poll", None)
    del calls[:]
    watcher._tick_adzuna()  # due, but today's 20 are spent: nothing is sent
    assert calls == []
    st = watcher.STATUS["adzuna"]
    assert st["ok"] is True and st["error"] == "Today's Adzuna searches are used up. Checking again tomorrow." and st["new"] == 0
    assert 0.9 < hours_to_next_poll() <= 1  # asks again in an hour, with no request, until the day changes
    with contextlib.closing(db.connect()) as conn:
        assert watcher.run_fetch(conn, db.get_settings(conn))["by_source"]["adzuna"] == 0  # Check now stops at the same limit
    assert adzuna_calls() == []
    set_raw("adzuna_calls", json.dumps({"day": (date.today() - timedelta(days=1)).isoformat(), "n": 20}))
    set_raw("adzuna_next_poll", None)
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 1 and used_today() == 1


def test_adzuna_failure_retried_in_an_hour_and_others_still_run():
    fresh()
    connect_adzuna("python")
    FAIL.add("adzuna.com")
    with contextlib.closing(db.connect()) as conn:
        result = watcher.run_fetch(conn, db.get_settings(conn))
    assert result["errors"] == {"adzuna": "Adzuna fetch failed: down"} and result["by_source"] == {"remotive": 1}
    assert watcher.STATUS["adzuna"]["auth"] is False and watcher.STATUS["remotive"]["ok"] is True
    assert 0.9 < hours_to_next_poll() <= 1
    FAIL.clear()
    set_raw("adzuna_next_poll", (datetime.now(timezone.utc) - timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    watcher._tick_adzuna()
    assert watcher.STATUS["adzuna"]["ok"] is True and abs(hours_to_next_poll() - 12) < 0.01


def test_adzuna_rejected_key_waits_the_full_time():
    fresh()
    connect_adzuna("python")

    def rejecting(url, params, headers=None):
        raise urllib.error.HTTPError(url + "?app_id=%s&app_key=%s" % ADZ_KEYS, 401, "Unauthorized", None, None)

    sources.get_json = rejecting
    try:
        watcher._tick_adzuna()
    finally:
        sources.get_json = fake_get_json
    st = watcher.STATUS["adzuna"]
    assert st["ok"] is False and st["auth"] is True and st["error"] == "Adzuna rejected the ID or key"
    assert abs(hours_to_next_poll() - 12) < 0.01  # the same key would fail the same way


def test_adzuna_in_check_now_but_not_the_hourly_poll():
    fresh()
    save(reed_api_key="key")
    connect_adzuna("python")
    assert "adzuna" in watcher.ALL_SOURCES and "adzuna" not in watcher.API_SOURCES
    watcher._tick(None)
    assert adzuna_calls() == [] and watcher.STATUS["reed"]["ok"] is True
    with contextlib.closing(db.connect()) as conn:
        result = watcher.run_fetch(conn, db.get_settings(conn))
    assert [h for u, _, _ in calls[2:] for h in ("reed.co.uk", "adzuna.com", "remotive.com") if h in u] == ["reed.co.uk", "adzuna.com", "remotive.com"]
    # Check now asks Adzuna, after Reed; Reed stored the same Data Analyst job at Acme first, so the Adzuna copy is dropped
    assert result["by_source"] == {"reed": 0, "adzuna": 0, "remotive": 0}


def test_adzuna_jobs_stored_once_and_ranked():
    fresh()
    connect_adzuna("data analyst")
    with contextlib.closing(db.connect()) as conn:
        assert watcher.run_fetch(conn, db.get_settings(conn), ("adzuna",))["by_source"] == {"adzuna": 4}
        assert watcher.run_fetch(conn, db.get_settings(conn), ("adzuna",))["by_source"] == {"adzuna": 0}
        rows = db.list_jobs(conn)
    assert len(rows) == 4 and all(r["source"] == "adzuna" and r["score"] > 0 for r in rows)
    assert all(core.PARTIAL_CON in r["cons"] for r in rows)  # an ad is cut short, so it is scored as a snippet
    assert not any(k in json.dumps(r) for r in rows for k in ADZ_KEYS + ("utm_",))


def test_adzuna_keys_never_in_output():
    fresh()
    connect_adzuna("python")
    seen = []

    def leaky(url, params, headers=None):
        n = len(seen)
        seen.append(1)
        if n == 0:
            raise OSError("connection to %s?%s failed" % (url, "&".join("%s=%s" % kv for kv in params.items())))
        if n == 1:
            raise urllib.error.HTTPError(url + "?app_id=%s&app_key=%s" % ADZ_KEYS, 500, "boom", None, None)
        raise http.client.BadStatusLine("%s %s" % (url, params))  # not an OSError, and its text holds the keys

    sources.get_json = leaky
    try:
        with captured() as records:
            outputs = []
            for _ in range(3):
                set_raw("adzuna_next_poll", None)
                with contextlib.closing(db.connect()) as conn:
                    result = watcher.run_fetch(conn, db.get_settings(conn), ("adzuna",))
                outputs += list(result["errors"].values())
            outputs += [str(v) for s in watcher.STATUS.values() for v in s.values()] + [r.getMessage() for r in records]
            outputs += [logging.Formatter().formatException(r.exc_info) for r in records if r.exc_info]
    finally:
        sources.get_json = fake_get_json
    assert len(outputs) > 6 and not any(k in t for t in outputs for k in ADZ_KEYS)


def test_adzuna_tick_failure_does_not_stop_the_loop():
    fresh()
    real, count, stop = watcher._tick_adzuna, [0], []

    def broken():
        if stop:
            raise SystemExit
        count[0] += 1
        raise RuntimeError("db locked")

    watcher._tick_adzuna = broken
    watcher.log.disabled = True
    try:
        t = threading.Thread(target=watcher._loop, daemon=True)
        t.start()
        time.sleep(0.3)
        assert t.is_alive() and 1 <= count[0] < 20, count[0]  # kept going, and did not spin
        stop.append(1)
        t.join(2)
        assert not t.is_alive()
    finally:
        watcher._tick_adzuna = real
        watcher.log.disabled = False


# --- Adzuna: watched companies ----------------------------------------------------

def searched():  # what each Adzuna search asked for, in order
    return [p.get("what") or p.get("company") for _, p, _ in adzuna_calls()]


def test_adzuna_company_search_params():
    fresh()
    sources.fetch_adzuna(["data analyst", "Python"], ADZ_KEYS, "London", 40000, ["NHS", "Tesco"])
    got = adzuna_calls()
    assert len(got) == 4  # one search for each field, then one for each company
    common = {"app_id": "TESTID1", "app_key": "TESTKEY1", "results_per_page": 50, "sort_by": "date", "max_days_old": 30, "where": "London",
              "distance": 25, "salary_min": 40000, "salary_include_unknown": 1}
    assert got[0][1] == dict(common, what="data analyst") and got[1][1] == dict(common, what="Python")
    for (url, params, headers), name in zip(got[2:], ["NHS", "Tesco"]):  # the same location, salary and age rules
        assert url == sources.ADZUNA_URL + "search/1" and params == dict(common, company=name, what_or="data analyst python"), params
    del calls[:]
    sources.fetch_adzuna(["Data Analyst", "Data Scientist"], ADZ_KEYS, "", 0, ["NHS"])
    assert adzuna_calls()[2][1] == {"app_id": "TESTID1", "app_key": "TESTKEY1", "results_per_page": 50, "sort_by": "date", "max_days_old": 30,
                                    "company": "NHS", "what_or": "data analyst scientist"}  # each word once; no location, no salary
    del calls[:]
    sources.fetch_adzuna(["python"], ADZ_KEYS)
    assert len(adzuna_calls()) == 1  # no companies, no extra searches


def test_adzuna_company_search_keeps_only_titles_that_match_a_field():
    fresh()
    jobs = sources.fetch_adzuna(["data analyst", "python"], ADZ_KEYS, "", 0, ["NHS"])
    by_url = {j["url"]: j for j in jobs}
    nhs = [j for j in jobs if j["company"] == "NHS"]
    assert sorted(j["title"] for j in nhs) == ["Python Developer", "Senior Data Analyst"]  # the porter is dropped; ad 1001 is Acme's from the field search
    assert "https://www.adzuna.co.uk/jobs/details/7002" not in by_url
    assert len(by_url) == len(jobs) and "https://www.adzuna.co.uk/jobs/details/1001" in by_url  # an ad both searches find is one job
    assert not any(k in str(j) for j in jobs for k in ADZ_KEYS + ("utm_", "redirect"))
    assert sources.fetch_adzuna(["nurse"], ADZ_KEYS, "", 0, ["NHS"]) != []  # the field search still gives its own jobs
    assert [j["title"] for j in sources.fetch_adzuna(["data analyst"], ADZ_KEYS, "", 0, ["Nobody"]) if j["company"] == "Nobody"] == []


def test_adzuna_company_search_failure_hides_keys():
    fresh()
    FAIL.add("adzuna.com")
    try:
        sources.fetch_adzuna(["python"], ADZ_KEYS, "", 0, ["NHS"])
        assert False, "expected SourceError"
    except sources.SourceError as e:
        assert str(e) == "Adzuna fetch failed: down"
    FAIL.clear()
    sources.get_json = lambda url, params, headers=None: {"results": [{"id": "1", "title": "Data Analyst"}, 5]} if "company" in params else {"results": []}
    try:
        sources.fetch_adzuna(["python"], ADZ_KEYS, "", 0, ["NHS"])
        assert False, "expected SourceError"
    except sources.SourceError as e:
        assert str(e).startswith("Adzuna fetch failed") and not any(k in str(e) for k in ADZ_KEYS)
    finally:
        sources.get_json = fake_get_json


def test_adzuna_spend_counts_polls_apart_from_the_picker():
    fresh()
    with contextlib.closing(db.connect()) as conn:
        assert db.adzuna_spend(conn, 4, 30)  # the picker and the connection check: all calls, but not polls
        assert db.adzuna_spend(conn, 20, 30, 20) and used_today() == 24 and json.loads(raw("adzuna_calls"))["polls"] == 20
        assert not db.adzuna_spend(conn, 1, 30, 20) and used_today() == 24  # 20 searches by polls, though 24 of 30 calls
        assert db.adzuna_spend(conn, 6, 30) and used_today() == 30  # the picker may still use what is left
        assert not db.adzuna_spend(conn, 1, 30) and not db.adzuna_spend(conn, 1, 30, 20)
        db.set_raw(conn, "adzuna_calls", json.dumps({"day": date.today().isoformat(), "n": 5}))  # a count saved before polls were counted apart
        assert db.adzuna_spend(conn, 20, 30, 20) and used_today() == 25
        db.set_raw(conn, "adzuna_calls", json.dumps({"day": (date.today() - timedelta(days=1)).isoformat(), "n": 30, "polls": 20}))
        assert db.adzuna_spend(conn, 20, 30, 20) and json.loads(raw("adzuna_calls")) == {"day": date.today().isoformat(), "n": 20, "polls": 20}
        db.set_raw(conn, "adzuna_calls", json.dumps({"day": date.today().isoformat(), "n": 15}))
        assert not db.adzuna_spend(conn, 20, 30, 20) and used_today() == 15  # 35 calls do not fit: nothing is added


def test_adzuna_poll_searches_fields_and_companies():
    fresh()
    connect_adzuna("data analyst", "python")
    save(watched_companies=["NHS", "Tesco"])
    watcher._tick_adzuna()
    assert searched() == ["data analyst", "python", "NHS", "Tesco"] and used_today() == 4
    assert abs(hours_to_next_poll() - 12) < 0.01
    st = watcher.STATUS["adzuna"]
    assert st["ok"] is True and st["error"] is None and st["new"] == 7  # 4 field ads, NHS's Senior Data Analyst and Python Developer, and Tesco's: its ad 1001 is already stored
    with contextlib.closing(db.connect()) as conn:
        by_company = {r["company"]: r for r in db.list_jobs(conn)}
    assert "One of the companies you watch" in by_company["NHS"]["pros"] and "One of the companies you watch" in by_company["Tesco"]["pros"]
    assert "One of the companies you watch" not in by_company["Acme"]["pros"]
    set_raw("adzuna_next_poll", None)
    del calls[:]
    save(career_fields=["a", "b", "c", "d", "e", "f"], watched_companies=["NHS", "Tesco", "Monzo", "Lloyds"])  # 10 searches
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 10 and abs(hours_to_next_poll() - 20) < 0.01  # two hours for each search


def test_adzuna_poll_leaves_room_for_every_watched_company():
    fresh()
    names = ["Co %d" % i for i in range(10)]
    connect_adzuna(*["field %d" % i for i in range(15)])
    save(watched_companies=names)
    watcher._tick_adzuna()
    assert searched() == ["field %d" % i for i in range(10)] + names  # 25 would not fit in 20: the extra fields give way, never a company
    assert used_today() == 20 and "first 10 career fields" in watcher.STATUS["adzuna"]["error"] and watcher.STATUS["adzuna"]["ok"] is True
    assert abs(hours_to_next_poll() - 40) < 0.01
    fresh()
    connect_adzuna(*["field %d" % i for i in range(25)])  # with no companies it is as before: the first 20 fields
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 20 and "first 20 career fields" in watcher.STATUS["adzuna"]["error"]
    fresh()
    connect_adzuna("python")
    save(watched_companies=names)
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 11 and watcher.STATUS["adzuna"]["error"] is None


def test_adzuna_picker_calls_do_not_use_up_the_polls():
    fresh()
    connect_adzuna(*["field %d" % i for i in range(10)])
    save(watched_companies=["Co %d" % i for i in range(10)])
    with contextlib.closing(db.connect()) as conn:
        assert db.adzuna_spend(conn, 1 + 3 + 4, watcher.ADZUNA_DAY_LIMIT)  # connecting, three suggestions, four names checked
    watcher._tick_adzuna()
    assert len(adzuna_calls()) == 20 and used_today() == 28 and watcher.STATUS["adzuna"]["error"] is None  # all twenty still run
    set_raw("adzuna_next_poll", None)
    del calls[:]
    watcher._tick_adzuna()  # a second check today is more than the 20 a day for checks, with calls still to spare
    assert calls == [] and watcher.STATUS["adzuna"]["error"] == "Today's Adzuna searches are used up. Checking again tomorrow." and used_today() == 28
    assert 0.9 < hours_to_next_poll() <= 1  # said so, and asks again in an hour with no request


def test_adzuna_poll_refused_when_all_calls_would_pass_30():
    fresh()
    connect_adzuna(*["field %d" % i for i in range(10)])
    save(watched_companies=["Co %d" % i for i in range(10)])
    with contextlib.closing(db.connect()) as conn:
        assert db.adzuna_spend(conn, 11, watcher.ADZUNA_DAY_LIMIT)  # the picker was used a lot today
    watcher._tick_adzuna()
    assert calls == [] and used_today() == 11  # 31 calls would be too many: nothing is sent
    st = watcher.STATUS["adzuna"]
    assert st["ok"] is True and st["error"] == "Today's Adzuna searches are used up. Checking again tomorrow." and st["new"] == 0
    set_raw("adzuna_calls", json.dumps({"day": (date.today() - timedelta(days=1)).isoformat(), "n": 30}))
    set_raw("adzuna_next_poll", None)
    watcher._tick_adzuna()  # tomorrow the companies are searched
    assert len(adzuna_calls()) == 20


def test_adzuna_companies_changed_during_a_check_get_their_own_check():
    fresh()
    connect_adzuna("data analyst")
    save(watched_companies=["NHS"])

    def picking(url, params, headers=None):
        if "company" not in params and not any("company" in c[1] for c in calls):
            save(watched_companies=["NHS", "Tesco"])  # the person clicks while the search is running
        return fake_get_json(url, params, headers)

    sources.get_json = picking
    try:
        watcher._tick_adzuna()
    finally:
        sources.get_json = fake_get_json
    assert searched() == ["data analyst", "NHS"]  # Tesco was picked after the settings were read
    assert 1.9 < hours_to_next_poll() * 60 <= 2  # so the next check is in two minutes, not twelve hours
    del calls[:]
    set_raw("adzuna_next_poll", (datetime.now(timezone.utc) - timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    watcher._tick_adzuna()
    assert searched() == ["data analyst", "NHS", "Tesco"] and abs(hours_to_next_poll() - 12) < 0.01
    assert raw("adzuna_next_poll") > watcher._now()


def test_adzuna_company_search_needs_a_career_field_and_keys():
    fresh()
    save(watched_companies=["NHS"])
    watcher._tick_adzuna()  # not connected
    connect_adzuna()
    watcher._tick_adzuna()  # connected, but no career field to match titles against
    assert calls == []


def test_adzuna_company_jobs_rescored_with_the_watch_for_reed_too():
    fresh()
    with contextlib.closing(db.connect()) as conn:
        db.save_settings(conn, {"career_fields": ["data analyst"], "watched_companies": ["NHS"]})
        assert db.insert_jobs(conn, [reed_job("https://www.reed.co.uk/jobs/n/1", company="NHS Ltd"), reed_job("https://www.reed.co.uk/jobs/n/2", company="Other")],
                              db.get_settings(conn)) == 2
        rows = {r["company"]: r for r in db.list_jobs(conn)}
    assert rows["NHS Ltd"]["score"] == rows["Other"]["score"] + 10 and rows["NHS Ltd"]["pros"][-1] == "One of the companies you watch"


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


# --- places: postcodes.io lookups and the details worker's place step ---

def place_calls():
    return [c for c in calls if "postcodes.io" in c[0]]


def add_jobs(*places, base="p", **extra):
    rows = [dict({"url": "https://example.com/%s/%d" % (base, n), "source": "remotive", "title": "Data Analyst", "company": "Acme", "location": where, "salary": "",
                  "description": "analyse data", "job_type": None, "remote": None}, **extra) for n, where in enumerate(places)]
    with contextlib.closing(db.connect()) as conn:
        db.insert_jobs(conn, rows, db.get_settings(conn))


def saved_places():
    with contextlib.closing(db.connect()) as conn:
        return {r["name"]: json.loads(r["hits"]) for r in conn.execute("SELECT * FROM places")}


def drain_places():
    n = 0
    while watcher._places_step():
        n += 1
        assert n < 50
    return n


def scores():
    with contextlib.closing(db.connect()) as conn:
        return {j["location"]: j["score"] for j in db.list_jobs(conn)}


def test_lookup_place_shapes():
    fresh()
    hits = sources.lookup_place("london")
    assert [h["name_1"] for h in hits] == ["London", "Little London", "London Fields"]  # partial matches are kept, core.miles ignores them
    assert set(hits[0]) == {"name_1", "name_2", "local_type", "region", "latitude", "longitude"}  # only what is used
    assert sources.lookup_place("nowhere") == []  # no match
    pc = sources.lookup_place("ec3r8ee")
    assert pc == [{"name_1": "ec3r8ee", "name_2": None, "local_type": None, "region": "London", "latitude": 51.5105, "longitude": -0.0834}]
    out = sources.lookup_place("ec3r")
    assert len(out) == 1 and out[0]["name_1"] == "ec3r" and out[0]["region"] is None
    assert sources.lookup_place("zz99") == [] and sources.lookup_place("zz99zz") == []  # unknown: HTTP 404
    assert [c[0] for c in place_calls()] == ["https://api.postcodes.io/places", "https://api.postcodes.io/places", "https://api.postcodes.io/postcodes/ec3r8ee",
                                             "https://api.postcodes.io/outcodes/ec3r", "https://api.postcodes.io/outcodes/zz99", "https://api.postcodes.io/postcodes/zz99zz"]
    assert [c[1] for c in place_calls()][:2] == [{"q": "london", "limit": 100}, {"q": "nowhere", "limit": 100}]
    assert all(not c[2] for c in place_calls())  # no headers, no key


def test_lookup_place_failures_and_odd_answers():
    fresh()
    real = sources.get_json
    for bad in (urllib.error.HTTPError("u", 500, "Server Error", None, None), urllib.error.URLError("no route"), OSError("down"), http.client.IncompleteRead(b""),
                ValueError("not json")):
        def boom(url, params, headers=None, bad=bad):
            raise bad
        sources.get_json = boom
        try:
            sources.lookup_place("dartford")
            raise AssertionError("no SourceError for %r" % bad)
        except sources.SourceError as e:
            assert "Place lookup failed" in str(e)
    for odd in ({"oops": 1}, {"result": 5}, {"result": [None]}, [], None):
        sources.get_json = lambda url, params, headers=None, odd=odd: odd
        try:
            sources.lookup_place("dartford")
            raise AssertionError("no SourceError for %r" % (odd,))
        except sources.SourceError:
            pass  # an answer that is not an answer is a failure to retry later, never "no such place"
    sources.get_json = lambda url, params, headers=None: {"result": None}
    assert sources.lookup_place("dartford") == []
    sources.get_json = lambda url, params, headers=None: {"result": [dict(api_place("Dartford", None, None)), dict(api_place("Dartford", "x", 1)), api_place("Dartford", 51.4, 0.2)]}
    assert [h["latitude"] for h in sources.lookup_place("dartford")] == [51.4]  # a hit with no usable position is dropped
    sources.get_json = real


def test_lookup_place_encodes_and_caps_the_place():
    fresh()
    seen = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b'{"status": 200, "result": []}'

    real_open = sources.urllib.request.urlopen
    sources.urllib.request.urlopen = lambda req, timeout=None: seen.append(req.full_url) or Answer()
    sources.get_json = REAL_GET_JSON
    try:
        sources.lookup_place("x&y=1#z/../?")
        sources.lookup_place("stoke on trent")
        sources.lookup_place("x" * (core.MAX_PLACE_CHARS + 1))  # too long to be a place: no request at all
        sources.lookup_place("")
    finally:
        sources.urllib.request.urlopen = real_open
        sources.get_json = fake_get_json
    assert seen == ["https://api.postcodes.io/places?q=x%26y%3D1%23z%2F..%2F%3F&limit=100", "https://api.postcodes.io/places?q=stoke+on+trent&limit=100"]


def test_missing_certificates_message():
    """A Python with no root certificates gets words a person can act on; any other certificate problem keeps its own."""
    def failure(code):
        e = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
        e.verify_code = code
        return e

    real_open, real_imap = sources.urllib.request.urlopen, alerts.imap_factory
    sources.get_json = REAL_GET_JSON
    try:
        for code, plain in ((20, True), (10, False)):  # no local issuer; an expired certificate
            def refuse(*a, code=code, **k):
                raise urllib.error.URLError(failure(code))

            def refuse_imap(*a, code=code, **k):
                raise failure(code)

            sources.urllib.request.urlopen, alerts.imap_factory = refuse, refuse_imap
            for ask in (lambda: sources.adzuna_get("search/1", ADZ_KEYS, {}), lambda: sources.fetch_reed(["x"], "key"),
                        lambda: sources.fetch_remotive(["x"]), lambda: alerts.gmail_login("me@gmail.com", "x")):
                try:
                    ask()
                    raise AssertionError("no error")
                except sources.SourceError as e:
                    assert (sources.NO_CERTS in str(e)) is plain and ("CERTIFICATE_VERIFY_FAILED" in str(e)) is not plain, e
    finally:
        sources.urllib.request.urlopen, alerts.imap_factory = real_open, real_imap
        sources.get_json = fake_get_json


def test_places_step_one_request_per_distinct_place():
    fresh()
    save(location=" London ")
    add_jobs("Dartford", "Dartford, Kent", "dartford", "Harrow, London", "Remote", "", "Nowhere", "Nowhere, UK")
    add_jobs("Brighton")  # the first job's url again: not a new job, so its place is not asked about
    assert drain_places() == 4  # London, Dartford, Harrow, Nowhere
    assert sorted(c[1]["q"] for c in place_calls()) == ["dartford", "harrow", "london", "nowhere"]
    assert [c[1]["q"] for c in place_calls()][0] == "london"  # the person's own first
    assert set(saved_places()) == {"london", "dartford", "harrow", "nowhere"} and saved_places()["nowhere"] == []
    assert watcher._places_step() is False and len(place_calls()) == 4
    watcher._places_dirty = False  # a restart: the saved places are still known
    assert watcher._places_step() is False and len(place_calls()) == 4
    add_jobs("Dartford", base="q")  # a new job in a place already known
    assert drain_places() == 0 and len(place_calls()) == 4


def test_places_step_sends_only_the_place():
    fresh()
    save(location="London, UK", min_salary=60000, career_fields=["data analyst"], reed_api_key="SECRET-REED-KEY")
    add_jobs("Dartford, Kent", title="Secret Title", company="Secret Co", description="private text")
    drain_places()
    assert place_calls()
    for url, params, headers in place_calls():
        assert url == "https://api.postcodes.io/places" and set(params) == {"q", "limit"} and not headers, (url, params, headers)
        assert params["q"] in ("london", "dartford")
    blob = str(place_calls()).lower()
    assert not any(word in blob for word in ("secret", "60000", "analyst", "private", "acme", "example.com")), blob


def test_places_step_nothing_without_a_location_or_when_home_unknown():
    fresh()
    add_jobs("Dartford", "Harrow")
    assert watcher._places_step() is False and not place_calls()  # no Location
    save(location="Nowhere")
    assert watcher._places_step() is True and watcher._places_step() is False  # asked once; not known, so no job place is asked
    assert [c[1]["q"] for c in place_calls()] == ["nowhere"]
    save(location="London")
    assert drain_places() == 3 and len(place_calls()) == 4  # the new place, then the jobs'


def test_places_step_404_is_remembered():
    fresh()
    save(location="ec3r 8ee")
    add_jobs("ZZ99 9ZZ", "ZZ99")
    assert drain_places() == 3
    assert sorted(c[0].rsplit("/", 2)[-2] for c in place_calls()) == ["outcodes", "postcodes", "postcodes"]
    assert saved_places()["zz999zz"] == [] and saved_places()["zz99"] == [] and len(saved_places()["ec3r8ee"]) == 1
    n = len(place_calls())
    assert drain_places() == 0 and len(place_calls()) == n  # never asked again


def test_places_step_rescores_once_when_none_are_missing():
    fresh()
    save(location="London", career_fields=["data analyst"], min_salary=40000)
    add_jobs("Dartford", "Harrow, London", "Leeds", salary="\u00a345,000")
    with contextlib.closing(db.connect()) as conn:
        db.save_profile(conn, {"skills": ["SQL"]})
        db.rescore_new(conn, db.get_settings(conn))
    assert set(scores().values()) == {90}
    real, rescored = db.rescore_new, []
    db.rescore_new = lambda conn, settings, profile=None: rescored.append(1) or real(conn, settings, profile)
    try:
        assert [watcher._places_step() for _ in range(4)] == [True] * 4  # London, then the three job places: more are missing
        assert not rescored and set(scores().values()) == {90}
        assert watcher._places_step() is False and rescored == [1]  # none missing: once
        assert watcher._places_step() is False and rescored == [1]
    finally:
        db.rescore_new = real
    assert scores() == {"Dartford": 60, "Harrow, London": 75, "Leeds": 60}  # 15, 10 and 36 miles away (the Leeds nearest London is in Kent)


def test_saved_scores_are_refreshed_once_at_startup():
    # an update can change the rules, so jobs scored by the old version must not sit beside new ones
    out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'api'); import watcher; print(watcher._places_dirty)"],
                         capture_output=True, text=True, cwd=str(Path(__file__).parent.parent))
    assert out.stdout.strip() == "True", out.stderr
    fresh()
    add_jobs("Leeds")  # and no Location: nothing to look up, still re-scored
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute("UPDATE jobs SET score = 99")
    watcher._places_dirty = True
    assert watcher._places_step() is False and set(scores().values()) == {40} and not place_calls()


def test_places_failure_waits_30_minutes_and_keeps_the_places_it_has():
    fresh()
    save(location="London", career_fields=["data analyst"], min_salary=40000)
    add_jobs("Dartford", "Harrow", salary="\u00a345,000")
    assert watcher._places_step() is True  # London
    FAIL.add("postcodes.io")
    with captured() as records:
        assert watcher._places_step() is False
    assert len(records) == 1 and "Place lookup failed" in records[0].getMessage()
    assert watcher.PLACES_BACKOFF_SECONDS == 1800 and 1700 < watcher._places_after - time.monotonic() <= 1800
    FAIL.clear()
    n = len(place_calls())
    assert watcher._places_step() is False and len(place_calls()) == n  # waiting: no request
    assert set(saved_places()) == {"london"}  # the failed one was not saved, so it is asked again
    watcher._places_after = 0.0
    assert drain_places() == 2 and set(saved_places()) == {"london", "dartford", "harrow"}


def test_places_failure_does_not_stop_the_other_worker_steps():
    fresh()
    save(location="London")
    add_jobs("Dartford", source="linkedin")  # decided with no network: no key, so no lookup
    FAIL.add("postcodes.io")
    stop, real_step = [], watcher._details_step
    seen = []

    def step():
        if stop:
            sys.exit()  # ends the thread quietly
        seen.append(1)
        return real_step()

    watcher._details_step = step
    watcher.log.disabled = True
    t = threading.Thread(target=watcher._details_loop, daemon=True)
    try:
        t.start()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            with contextlib.closing(db.connect()) as conn:
                if conn.execute("SELECT details_status FROM jobs").fetchone()[0] != "pending":
                    break
            time.sleep(0.02)
        with contextlib.closing(db.connect()) as conn:
            assert conn.execute("SELECT details_status FROM jobs").fetchone()[0] == "blocked"  # its description was still looked for (offline here)
        assert len(place_calls()) == 1 and seen  # one failed lookup, then nothing for 30 minutes
        time.sleep(0.2)
        assert len(place_calls()) == 1
    finally:
        stop.append(1)
        watcher.DETAILS_WAKE.set()
        t.join(3)
        watcher._details_step = real_step
        watcher.log.disabled = False
        assert not t.is_alive()


def test_places_worker_looks_up_then_rescores_end_to_end():
    fresh()
    c = app.app.test_client()
    assert c.put("/api/settings", json={"career_fields": ["data analyst"], "min_salary": 40000}).status_code == 200
    add_jobs("Dartford", salary="\u00a345,000", source="linkedin")
    with contextlib.closing(db.connect()) as conn:
        db.save_profile(conn, {"skills": ["SQL"]})
        db.rescore_new(conn, db.get_settings(conn))
    assert scores() == {"Dartford": 90}
    stop, real_step = [], watcher._details_step

    def step():
        if stop:
            sys.exit()
        return real_step()

    watcher._details_step = step
    t = threading.Thread(target=watcher._details_loop, daemon=True)
    try:
        t.start()
        watcher.DETAILS_WAKE.set()
        assert c.put("/api/settings", json={"location": "London"}).status_code == 200  # the save wakes the worker
        deadline = time.monotonic() + 15
        while scores() != {"Dartford": 60} and time.monotonic() < deadline:
            time.sleep(0.02)
        assert scores() == {"Dartford": 60}
        assert sorted(c[1]["q"] for c in place_calls()) == ["dartford", "london"]
    finally:
        stop.append(1)
        watcher.DETAILS_WAKE.set()
        t.join(3)
        watcher._details_step = real_step
        assert not t.is_alive()


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
