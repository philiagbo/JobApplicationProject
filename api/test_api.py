import contextlib
import io
import json
import logging
import os
import sqlite3
import sys
import tempfile
import time
import urllib.error
from datetime import date, datetime, timezone

import docx
from flask.testing import FlaskClient

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app  # noqa: E402
import core  # noqa: E402
import db  # noqa: E402
import sources  # noqa: E402
import watcher  # noqa: E402

sources.REMOTIVE_GAP_SECONDS = 0


class CheckedClient(FlaskClient):
    """Every test checks that failing /api responses carry a JSON error."""

    def open(self, *args, **kwargs):
        resp = super().open(*args, **kwargs)
        if resp.request.path.startswith("/api/") and resp.status_code >= 400:
            body = resp.get_json(silent=True)
            assert isinstance(body, dict) and "error" in body, (resp.request.path, resp.status_code)
        return resp


app.app.test_client_class = CheckedClient

SUMMARY_KEYS = {"salary_text", "salary_annual", "currency", "job_type", "remote",
                "years_experience", "what_youd_do", "what_they_want", "partial_info"}


def item(slug, title, description="", job_type="full_time", salary=""):
    return {"id": slug, "url": "https://remotive.com/remote-jobs/" + slug, "title": title,
            "company_name": "Acme ", "category": "x", "tags": [], "job_type": job_type,
            "publication_date": "2026-10-15", "candidate_required_location": "Worldwide",
            "salary": salary, "description": description}


SHARED = item("shared-1", "Python Developer")
CANNED = {
    "data analyst": [item("da-1", "Data Analyst"), item("om-1", "Office Manager", "we use python daily"), SHARED],
    "python": [SHARED, item("py-2", "Backend Engineer", job_type="contract")],
}

REED_CANNED = {
    "data analyst": [
        {"jobId": 1, "jobUrl": "https://www.reed.co.uk/jobs/data-analyst/1", "jobTitle": "Data Analyst",
         "employerName": "Reed Co ", "locationName": "London", "minimumSalary": 50000, "maximumSalary": 60000,
         "jobDescription": "analyse data"},
        {"jobId": 2, "jobUrl": "https://www.reed.co.uk/jobs/analyst-2/2", "jobTitle": "Analyst",
         "employerName": "Other Co", "locationName": "Leeds", "jobDescription": "no salary shown"},
    ],
}

ADZ_KEYS = ("TESTID1", "TESTKEY1")  # made-up values, not real credentials
ADZUNA_CANNED = [{"id": "5001", "title": "Data Analyst", "company": {"display_name": "Adz Co"}, "location": {"display_name": "Leeds"},
                  "description": "analyse data", "salary_min": 50000, "salary_max": 60000, "salary_is_predicted": "0",
                  "redirect_url": "https://www.adzuna.co.uk/jobs/land/ad/5001?se=SE&utm_source=TESTID1&v=V"}]
# top_companies as Adzuna answers it: canonical_name is what the company filter accepts, display_name comes back empty
ADZUNA_TOP = {"data analyst": [("NHS", 300), ("Capgemini", 80), ("Lloyds Banking Group", 61), ("", 5), ("Odd Co", "many")],
              "python": [("Capgemini", 20), ("Monzo", 15)], "sql": [("NHS", 12), ("Tesco", 9)], "excel": [("Never Asked Ltd", 999)]}
ADZUNA_KNOWN = {"NHS": 312, "Tesco": 40, "Coventry City Council": 7}  # company names that have jobs
ADZUNA_ANSWER = [None]  # an HTTP status the fake Adzuna answers with instead of results

calls = []
adzuna_searches = []  # params of every Adzuna search
FAIL = set()  # URL substrings that raise OSError


def fake_get_json(url, params, headers=None):
    if "adzuna.com" in url:
        adzuna_searches.append(params)
        if ADZUNA_ANSWER[0]:
            raise urllib.error.HTTPError(url + "?app_id=%s&app_key=%s" % (params["app_id"], params["app_key"]), ADZUNA_ANSWER[0], "no", None, None)
    if any(f in url for f in FAIL):
        raise OSError("down")
    if url.endswith("/top_companies"):
        return {"leaderboard": [{"canonical_name": n, "count": c, "display_name": None} for n, c in ADZUNA_TOP.get(params["what"], [])]}
    if "adzuna.com" in url and "company" in params:
        return {"count": ADZUNA_KNOWN.get(params["company"], 0), "results": []}
    if "adzuna.com" in url:
        return {"count": 1204, "results": ADZUNA_CANNED}
    if "remotive.com" in url:
        calls.append(params["search"])
        return {"jobs": CANNED[params["search"]]}
    if "reed.co.uk" in url:
        calls.append("reed:" + params["keywords"])
        return {"results": REED_CANNED[params["keywords"]]}
    raise AssertionError(url)


sources.get_json = fake_get_json


def fresh_client():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    sources.get_json = fake_get_json  # re-install: another test module may have swapped it
    del calls[:], adzuna_searches[:]
    FAIL.clear()
    ADZUNA_ANSWER[0] = None
    app._suggestions.clear()  # the day's suggestions are kept in memory, and every test has its own database
    watcher.STATUS.clear()
    watcher.WAKE.clear()
    watcher.ADZUNA_WAKE.clear()
    return app.app.test_client()


def count_jobs():
    with contextlib.closing(db.connect()) as conn:
        return conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]


def test_schema_created():
    fresh_client()
    with contextlib.closing(db.connect()) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"jobs", "answers", "unanswered", "settings"} <= names


def test_settings_defaults():
    c = fresh_client()
    assert c.get("/api/settings").get_json() == db.DEFAULTS
    assert c.get("/api/settings").get_json()["reed_api_key"] == ""


def test_settings_merge():
    c = fresh_client()
    assert c.put("/api/settings", json={"career_fields": [" data analyst ", ""]}).status_code == 200
    r = c.put("/api/settings", json={"min_salary": 40000})
    want = dict(db.DEFAULTS, career_fields=["data analyst"], min_salary=40000)
    assert r.get_json() == want
    assert c.get("/api/settings").get_json() == want


def stored_key():
    with contextlib.closing(db.connect()) as conn:
        return db.get_settings(conn)["reed_api_key"]


def test_settings_key_masked_and_echo_keeps_real_key():
    c = fresh_client()
    r = c.put("/api/settings", json={"reed_api_key": "abc123456789"})
    assert r.get_json()["reed_api_key"] == "\u2022" * 4 + "6789"
    got = c.get("/api/settings").get_json()
    assert got["reed_api_key"].endswith("6789") and "abc123" not in got["reed_api_key"]
    assert b"abc123456789" not in r.data and b"abc123456789" not in c.get("/api/settings").data
    assert c.put("/api/settings", json=dict(got, min_salary=5)).status_code == 200  # form echoes the mask
    assert stored_key() == "abc123456789"
    assert c.put("/api/settings", json={"reed_api_key": "short"}).get_json()["reed_api_key"] == "\u2022" * 8
    assert c.put("/api/settings", json={"reed_api_key": ""}).get_json()["reed_api_key"] == ""
    assert stored_key() == ""


def test_text_settings_are_stripped():
    c = fresh_client()
    c.put("/api/settings", json={"reed_api_key": "  abc123456789\n", "location": " Leeds "})
    assert stored_key() == "abc123456789"
    assert c.get("/api/settings").get_json()["location"] == "Leeds"


def test_settings_rejects_bad_input():
    c = fresh_client()
    bad = [{"nope": 1}, {"min_salary": "40k"}, {"min_salary": True}, {"career_fields": "data"},
           {"career_fields": [1]}, {"api_poll_minutes": 0}, {"min_salary": -1}, {"location": 5},
           [1, 2], {"career_fields": ["ok"], "nope": 1}]
    for body in bad:
        r = c.put("/api/settings", json=body)
        assert r.status_code == 400 and "error" in r.get_json(), body
    assert c.get("/api/settings").get_json() == db.DEFAULTS


def test_fetch_requires_fields():
    c = fresh_client()
    r = c.post("/api/fetch")
    assert r.status_code == 400
    assert r.get_json() == {"error": "Choose at least one career field in settings"}
    assert calls == []


def test_fetch_dedupes():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst", "python"]})
    r = c.post("/api/fetch")
    assert r.status_code == 200
    assert len(calls) == 2
    assert r.get_json() == {"new": 4, "by_source": {"remotive": 4}, "errors": {}}
    r = c.post("/api/fetch")
    assert r.get_json()["new"] == 0
    assert count_jobs() == 4


def test_jobs_listing():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst", "python"]})
    c.post("/api/fetch")
    jobs = c.get("/api/jobs").get_json()
    scores = [j["score"] for j in jobs]
    assert scores == sorted(scores, reverse=True)
    for j in jobs:
        assert isinstance(j["pros"], list) and isinstance(j["cons"], list)
        assert isinstance(j["summary"], dict) and set(j["summary"]) == SUMMARY_KEYS
    titles = [j["title"] for j in jobs]
    assert titles.index("Data Analyst") < titles.index("Office Manager")


def test_fetch_source_failure_is_502():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    real = sources.get_json

    def boom(url, params, headers=None):
        raise OSError("down")

    try:
        sources.get_json = boom
        r = c.post("/api/fetch")
        assert r.status_code == 502 and "Remotive" in r.get_json()["error"]
        sources.get_json = lambda url, params, headers=None: {"oops": []}
        r = c.post("/api/fetch")
        assert r.status_code == 502 and "Remotive" in r.get_json()["error"]
    finally:
        sources.get_json = real
    assert count_jobs() == 0


def test_remotive_spacing():
    sources.REMOTIVE_GAP_SECONDS = 0.2
    try:
        start = time.monotonic()
        sources.fetch_remotive(["data analyst", "python"])
        assert time.monotonic() - start >= 0.2
    finally:
        sources.REMOTIVE_GAP_SECONDS = 0


def seeded():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst", "python"]})
    c.post("/api/fetch")
    return c, {j["title"]: j["id"] for j in c.get("/api/jobs").get_json()}


def sql(query, *args):
    with contextlib.closing(db.connect()) as conn, conn:
        conn.execute(query, args)


def status_changed(job_id):
    with contextlib.closing(db.connect()) as conn:
        return conn.execute("SELECT status_changed_at FROM jobs WHERE id = ?", (job_id,)).fetchone()[0]


def test_dismiss_and_undo():
    c, ids = seeded()
    i = ids["Data Analyst"]
    sql("UPDATE jobs SET status_changed_at = datetime('now', '-1 day') WHERE id = ?", i)
    old = status_changed(i)
    r = c.post("/api/jobs/%d/dismiss" % i)
    assert r.status_code == 200 and r.get_json()["status"] == "dismissed"
    assert status_changed(i) > old
    assert i not in [j["id"] for j in c.get("/api/jobs").get_json()]
    assert i in [j["id"] for j in c.get("/api/jobs?status=dismissed").get_json()]
    sql("UPDATE jobs SET status_changed_at = datetime('now', '-1 day') WHERE id = ?", i)
    old = status_changed(i)
    r = c.post("/api/jobs/%d/undo" % i)
    assert r.get_json()["status"] == "new" and status_changed(i) > old


def test_queue_and_undo():
    c, ids = seeded()
    i = ids["Data Analyst"]
    assert c.post("/api/jobs/%d/queue" % i).get_json()["status"] == "queued"
    assert c.post("/api/jobs/%d/undo" % i).get_json()["status"] == "new"


def test_invalid_transitions_409():
    c, ids = seeded()
    i, k = ids["Data Analyst"], ids["Office Manager"]
    c.post("/api/jobs/%d/queue" % i)
    r = c.post("/api/jobs/%d/dismiss" % i)
    assert r.status_code == 409 and "error" in r.get_json()
    sql("UPDATE jobs SET status = 'applied' WHERE id = ?", k)
    for action in ("dismiss", "queue", "undo"):
        assert c.post("/api/jobs/%d/%s" % (k, action)).status_code == 409


def test_skip_applied_undo():
    c, ids = seeded()
    i = ids["Data Analyst"]

    def queue_ids():
        return [j["id"] for j in c.get("/api/queue").get_json()]

    for status in ("queued", "filling", "ready", "needs_input"):
        for action, to in (("skip", "skipped"), ("applied", "applied")):
            sql("UPDATE jobs SET status = ?, status_changed_at = datetime('now', '-1 day') WHERE id = ?", status, i)
            old = status_changed(i)
            r = c.post("/api/jobs/%d/%s" % (i, action))
            assert r.status_code == 200 and r.get_json()["status"] == to, (status, action, r.get_json())
            assert status_changed(i) > old and i not in queue_ids()
    # each of the 4 API applied calls logs one event; the raw SQL resets between them never delete one
    assert c.get("/api/stats").get_json()["this_week"]["applied"]["total"] == 4
    for status in ("new", "dismissed", "applied", "skipped"):
        sql("UPDATE jobs SET status = ? WHERE id = ?", status, i)
        r = c.post("/api/jobs/%d/skip" % i)
        assert r.status_code == 409 and r.get_json()["error"] == "Cannot skip a job that is %s" % status, r.get_json()
    for status in ("new", "dismissed", "skipped"):
        sql("UPDATE jobs SET status = ? WHERE id = ?", status, i)
        r = c.post("/api/jobs/%d/applied" % i)
        assert r.status_code == 409 and r.get_json()["error"] == "Cannot mark as applied a job that is %s" % status, r.get_json()
    r = c.post("/api/jobs/%d/undo" % i)  # skipped -> Waiting, no tab
    assert r.status_code == 200 and r.get_json()["status"] == "queued"
    assert [(q["id"], q["open"]) for q in c.get("/api/queue").get_json()] == [(i, False)]
    sql("UPDATE jobs SET status = 'applied' WHERE id = ?", i)
    assert c.post("/api/jobs/%d/undo" % i).status_code == 409


def test_unknown_job_404():
    c = fresh_client()
    for action in ("dismiss", "queue", "undo", "skip", "applied"):
        r = c.post("/api/jobs/999999/" + action)
        assert r.status_code == 404 and r.get_json() == {"error": "Job not found"}


def test_status_filter():
    c, ids = seeded()
    assert c.get("/api/jobs?status=bogus").status_code == 400
    for t in ("Data Analyst", "Office Manager", "Backend Engineer"):
        c.post("/api/jobs/%d/queue" % ids[t])
    scores = [j["score"] for j in c.get("/api/jobs?status=queued").get_json()]
    assert len(scores) == 3 and scores == sorted(scores, reverse=True)


def empty_metric():
    return {"total": 0, "by_source": {}}


def events(job_id):
    with contextlib.closing(db.connect()) as conn:
        return [tuple(r) for r in conn.execute("SELECT status, at FROM status_events WHERE job_id = ? ORDER BY id", (job_id,))]


def test_status_events_logged():
    c, ids = seeded()
    o = ids["Office Manager"]
    assert c.post("/api/jobs/%d/dismiss" % o).status_code == 200
    assert events(o) == [("dismissed", status_changed(o))]
    assert c.post("/api/jobs/%d/dismiss" % o).status_code == 409 and len(events(o)) == 1
    d = ids["Data Analyst"]
    c.post("/api/jobs/%d/queue" % d)
    q = events(d)[0]
    assert q == ("queued", status_changed(d))
    c.post("/api/jobs/%d/skip" % d)
    assert events(d) == [q, ("skipped", status_changed(d))]
    b = ids["Backend Engineer"]
    c.post("/api/jobs/%d/queue" % b)
    c.post("/api/jobs/%d/applied" % b)
    assert [e[0] for e in events(b)] == ["queued", "applied"] and events(b)[1][1] == status_changed(b)


def test_status_events_undo():
    c, ids = seeded()
    o, d, p, b = ids["Office Manager"], ids["Data Analyst"], ids["Python Developer"], ids["Backend Engineer"]
    c.post("/api/jobs/%d/dismiss" % o)
    c.post("/api/jobs/%d/undo" % o)
    assert events(o) == [] and c.get("/api/stats").get_json()["this_week"]["dismissed"] == empty_metric()
    c.post("/api/jobs/%d/queue" % d)
    c.post("/api/jobs/%d/undo" % d)
    assert events(d) == []
    c.post("/api/jobs/%d/queue" % p)
    c.post("/api/jobs/%d/skip" % p)
    r = c.post("/api/jobs/%d/undo" % p)  # skipped -> queued: removes the skipped event only
    assert r.get_json()["status"] == "queued" and [e[0] for e in events(p)] == ["queued"]
    assert c.post("/api/jobs/%d/undo" % p).get_json()["status"] == "new" and events(p) == []
    c.post("/api/jobs/%d/queue" % b)
    c.post("/api/jobs/%d/applied" % b)
    assert c.post("/api/jobs/%d/undo" % b).status_code == 409 and [e[0] for e in events(b)] == ["queued", "applied"]


def test_status_events_backfill():
    fresh_client()
    at = "2026-12-01 10:00:00"
    ids = [add_job("bf-%s" % s, s) for s in db.STATUSES]
    for s, i in zip(db.STATUSES, ids):
        sql("UPDATE jobs SET status = ?, status_changed_at = ? WHERE id = ?", s, at, i)
    sql("DROP TABLE status_events")  # an old database
    sql("DELETE FROM settings WHERE key = 'status_events_backfilled'")
    db.init_db()

    def rows():
        with contextlib.closing(db.connect()) as conn:
            return [tuple(r) for r in conn.execute("SELECT job_id, status, at FROM status_events ORDER BY job_id")]

    want = {"new": None, "dismissed": "dismissed", "queued": "queued", "filling": "queued", "ready": "queued",
            "needs_input": "queued", "applied": "applied", "skipped": "skipped", "expired": None}
    expect = [(i, want[s], at) for s, i in zip(db.STATUSES, ids) if want[s]]
    assert len(expect) == 7 and rows() == expect
    db.init_db()
    assert rows() == expect
    sql("UPDATE jobs SET status = 'dismissed' WHERE id = ?", ids[0])
    db.init_db()
    assert rows() == expect  # a non-empty log is never backfilled again


def test_status_events_backfill_once():
    c = fresh_client()
    j = add_job("bo-1", "Backfill Once")
    sql("UPDATE jobs SET status = 'skipped' WHERE id = ?", j)
    db.init_db()
    assert events(j) == []  # a database that has been through init_db is never backfilled later
    sql("DELETE FROM settings WHERE key = 'status_events_backfilled'")  # an old database, first start
    db.init_db()
    assert [e[0] for e in events(j)] == ["skipped"]
    assert c.post("/api/jobs/%d/undo" % j).get_json()["status"] == "queued" and events(j) == []
    db.init_db()
    assert events(j) == []  # an emptied log is not a reason to backfill again
    assert "status_events_backfilled" not in c.get("/api/settings").get_json()


def test_stats_found_window():
    c, ids = seeded()
    s = c.get("/api/stats").get_json()
    assert s["days"] == 7
    assert s["this_week"]["found"] == {"total": 4, "by_source": {"remotive": 4}} and s["last_week"]["found"] == empty_metric()
    sql("UPDATE jobs SET created_at = datetime('now', '-8 days') WHERE id = ?", ids["Data Analyst"])
    s = c.get("/api/stats").get_json()
    assert s["this_week"]["found"] == {"total": 3, "by_source": {"remotive": 3}}
    assert s["last_week"]["found"] == {"total": 1, "by_source": {"remotive": 1}}
    sql("UPDATE jobs SET created_at = datetime('now', '-15 days') WHERE id = ?", ids["Data Analyst"])
    s = c.get("/api/stats").get_json()
    assert s["this_week"]["found"]["total"] == 3 and s["last_week"]["found"] == empty_metric()
    for week in ("this_week", "last_week"):
        for k in ("queued", "dismissed", "applied"):
            assert s[week][k] == empty_metric()
        assert s[week]["avg_score"] is None


def test_stats_status_counts():
    c, ids = seeded()
    c.post("/api/jobs/%d/queue" % ids["Data Analyst"])
    c.post("/api/jobs/%d/dismiss" % ids["Office Manager"])
    c.post("/api/jobs/%d/queue" % ids["Backend Engineer"])
    c.post("/api/jobs/%d/applied" % ids["Backend Engineer"])
    one = {"total": 1, "by_source": {"remotive": 1}}
    w = c.get("/api/stats").get_json()["this_week"]
    assert w["queued"] == {"total": 2, "by_source": {"remotive": 2}} and w["dismissed"] == one and w["applied"] == one
    sql("UPDATE jobs SET status = 'applied' WHERE id = ?", ids["Data Analyst"])  # raw writes log nothing
    assert c.get("/api/stats").get_json()["this_week"]["applied"] == one
    sql("UPDATE status_events SET at = datetime('now', '-8 days') WHERE job_id = ?", ids["Office Manager"])
    s = c.get("/api/stats").get_json()
    assert s["this_week"]["dismissed"] == empty_metric() and s["last_week"]["dismissed"] == one


def test_stats_two_weeks():
    c, ids = seeded()
    be, py = ids["Backend Engineer"], ids["Python Developer"]
    sql("UPDATE jobs SET score = 80 WHERE id = ?", be)
    sql("UPDATE jobs SET score = 65 WHERE id = ?", py)
    for i in (be, py):
        c.post("/api/jobs/%d/queue" % i)
        c.post("/api/jobs/%d/applied" % i)
    s = c.get("/api/stats").get_json()
    assert s["this_week"]["avg_score"] == 72.5 and s["last_week"]["avg_score"] is None
    sql("UPDATE status_events SET at = datetime('now', '-8 days') WHERE job_id = ?", py)
    s = c.get("/api/stats").get_json()
    assert s["this_week"]["avg_score"] == 80.0 and s["last_week"]["avg_score"] == 65.0
    assert s["last_week"]["applied"] == {"total": 1, "by_source": {"remotive": 1}}
    sql("UPDATE status_events SET at = datetime('now', '-15 days') WHERE job_id = ?", py)
    s = c.get("/api/stats").get_json()
    assert s["this_week"]["avg_score"] == 80.0 and s["last_week"]["avg_score"] is None
    assert s["last_week"]["applied"] == empty_metric()
    assert c.get("/api/stats", headers={"Origin": "https://evil.example"}).status_code == 403


def test_stats_waiting_and_found_scores():
    c, ids = seeded()
    da, om, be, py = (ids[t] for t in ("Data Analyst", "Office Manager", "Backend Engineer", "Python Developer"))
    for i, score in ((da, 90), (om, 89), (be, 100), (py, 100)):
        sql("UPDATE jobs SET score = ? WHERE id = ?", score, i)
    s = c.get("/api/stats").get_json()
    assert s["waiting"] == {"strong": 3, "strong_score": 90, "queue": 0, "queue_days": None}
    assert s["found_scores"] == {"remotive": 94.75}
    c.post("/api/jobs/%d/queue" % be)
    c.post("/api/jobs/%d/queue" % py)
    sql("UPDATE jobs SET status = 'needs_input', status_changed_at = datetime('now', '-60 hours') WHERE id = ?", py)
    sql("UPDATE jobs SET created_at = datetime('now', '-8 days') WHERE id = ?", be)
    s = c.get("/api/stats").get_json()
    assert s["waiting"] == {"strong": 1, "strong_score": 90, "queue": 2, "queue_days": 2}  # an open tab is still in the queue
    assert s["found_scores"] == {"remotive": 93.0}  # last week's job left out
    c.post("/api/jobs/%d/dismiss" % da)
    assert c.get("/api/stats").get_json()["waiting"]["strong"] == 0


def test_settings_save_rescores_new_only():
    c, ids = seeded()
    c.post("/api/jobs/%d/queue" % ids["Data Analyst"])

    def scores():
        return {j["title"]: j["score"] for s in ("new", "queued") for j in c.get("/api/jobs?status=" + s).get_json()}

    before = scores()
    c.put("/api/settings", json={"career_fields": ["office manager"]})
    after = scores()
    assert after["Office Manager"] > before["Office Manager"]
    assert after["Data Analyst"] == before["Data Analyst"]


def test_excluded_words_never_hide():
    c, _ = seeded()
    c.put("/api/settings", json={"excluded_words": ["analyst"]})
    assert "Data Analyst" in [j["title"] for j in c.get("/api/jobs").get_json()]


def test_unknown_routes_json():
    c = fresh_client()
    assert c.get("/api/nope").status_code == 404
    assert c.post("/api/nope").status_code == 405


def test_non_json_settings_body_400():
    c = fresh_client()
    r = c.put("/api/settings", data="x", content_type="text/plain")
    assert r.status_code == 400 and "error" in r.get_json()


def test_crash_is_500_without_details():
    c = fresh_client()
    real = db.list_jobs

    def boom(conn, status="new"):
        raise RuntimeError("boom")

    app.app.logger.disabled = True  # keep the expected traceback out of test output
    try:
        db.list_jobs = boom
        r = c.get("/api/jobs")
    finally:
        db.list_jobs = real
        app.app.logger.disabled = False
    assert r.status_code == 500 and r.get_json() == {"error": "Internal server error"}
    assert b"boom" not in r.data and b"Traceback" not in r.data


def test_local_only_guard():
    c = fresh_client()
    assert c.get("/api/settings", base_url="http://evil.example").status_code == 403
    assert c.get("/api/settings", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/settings", headers={"Origin": "http://localhost:5173"}).status_code == 200
    assert c.get("/api/settings").status_code == 200
    for path in ("open", "skip"):
        assert c.post("/api/jobs/1/" + path, headers={"Origin": "https://evil.example"}).status_code == 403


def test_settings_save_wakes_watcher():
    c = fresh_client()
    for body in ({"api_poll_minutes": 5}, {"gmail_poll_minutes": 10}, {"excluded_words": ["x"]}):
        assert c.put("/api/settings", json=body).status_code == 200, body
        assert not watcher.WAKE.is_set(), body
    for body in ({"reed_api_key": "x"}, {"career_fields": ["python"]}, {"min_salary": 1},
                 {"location": "Leeds"}, {"min_salary": 2, "career_fields": ["sql"]}):
        watcher.WAKE.clear()
        assert c.put("/api/settings", json=body).status_code == 200, body
        assert watcher.WAKE.is_set(), body


def test_rejected_settings_save_does_not_wake():
    c = fresh_client()
    assert c.put("/api/settings", json={"career_fields": "data"}).status_code == 400
    assert not watcher.WAKE.is_set()
    assert c.put("/api/settings", data="x", content_type="text/plain").status_code == 400
    assert not watcher.WAKE.is_set()


def test_watcher_status_endpoint_empty():
    c = fresh_client()
    r = c.get("/api/watcher")
    assert r.status_code == 200
    assert r.get_json() == {"running": False, "fetching": False, "sources": {}}
    assert c.get("/api/watcher", headers={"Origin": "https://evil.example"}).status_code == 403


def test_fetch_reed_jobs_scored_and_deduped():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"], "reed_api_key": "k"})
    r = c.post("/api/fetch")
    assert r.status_code == 200
    assert r.get_json() == {"new": 5, "by_source": {"reed": 2, "remotive": 3}, "errors": {}}
    reed = [j for j in c.get("/api/jobs").get_json() if j["source"] == "reed"]
    assert len(reed) == 2
    for j in reed:
        assert isinstance(j["pros"], list) and isinstance(j["summary"], dict)
    assert sorted(j["summary"]["salary_annual"] or 0 for j in reed) == [0, 55000]
    r = c.post("/api/fetch")
    assert r.get_json()["by_source"] == {"reed": 0, "remotive": 0}


def test_fetch_partial_failure_is_200():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"], "reed_api_key": "SECRET-REED-KEY"})
    FAIL.add("reed.co.uk")
    r = c.post("/api/fetch")
    body = r.get_json()
    assert r.status_code == 200 and body["new"] == 3 and body["by_source"] == {"remotive": 3}
    assert body["errors"]["reed"].startswith("Reed fetch failed")
    w = c.get("/api/watcher")
    srcs = w.get_json()["sources"]
    assert srcs["reed"]["ok"] is False and srcs["reed"]["error"].startswith("Reed fetch failed")
    assert srcs["remotive"]["ok"] is True and srcs["remotive"]["new"] == 3
    assert b"SECRET-REED-KEY" not in r.data and b"SECRET-REED-KEY" not in w.data


def test_fetch_all_sources_failed_is_502():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"], "reed_api_key": "k"})
    FAIL.update({"reed.co.uk", "remotive.com"})
    r = c.post("/api/fetch")
    body = r.get_json()
    assert r.status_code == 502 and body["error"].startswith("Reed fetch failed")
    assert set(body["errors"]) == {"reed", "remotive"}
    assert count_jobs() == 0


def test_fetch_busy_is_409():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"], "reed_api_key": "k"})
    watcher.FETCH_LOCK.acquire()
    try:
        r = c.post("/api/fetch")
        assert r.status_code == 409 and r.get_json() == {"error": "Fetch already running"}
        assert calls == []
    finally:
        watcher.FETCH_LOCK.release()
    assert c.post("/api/fetch").status_code == 200


def test_fetch_skips_reed_without_key():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"]})
    r = c.post("/api/fetch")
    body = r.get_json()
    assert r.status_code == 200 and set(body["by_source"]) == {"remotive"} and body["errors"] == {}
    assert not [x for x in calls if x.startswith("reed:")]
    assert set(c.get("/api/watcher").get_json()["sources"]) == {"remotive"}


# --- Adzuna -------------------------------------------------------------------

def adzuna_row(key):
    with contextlib.closing(db.connect()) as conn:
        return db.get_raw(conn, key)


def adzuna_used():
    got = json.loads(adzuna_row("adzuna_calls") or "null")
    return got["n"] if got and got["day"] == date.today().isoformat() else 0


def put_adzuna(c, app_id=ADZ_KEYS[0], app_key=ADZ_KEYS[1]):
    return c.put("/api/adzuna", json={"app_id": app_id, "app_key": app_key})


def test_adzuna_connect_checks_then_stores():
    c = fresh_client()
    assert c.get("/api/adzuna").get_json() == {"connected": False}
    c.put("/api/settings", json={"career_fields": ["data analyst", "python"], "location": "Leeds", "min_salary": 40000})
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, "adzuna_next_poll", "2999-01-01T00:00:00Z")
    watcher.ADZUNA_WAKE.clear()
    watcher.WAKE.clear()
    r = put_adzuna(c)
    assert r.status_code == 200 and r.get_json() == {"connected": True, "jobs": 1204, "field": "data analyst", "location": "Leeds"}
    assert adzuna_searches == [{"what": "data analyst", "where": "Leeds", "distance": 25, "results_per_page": 1,
                                "app_id": "TESTID1", "app_key": "TESTKEY1"}]
    assert c.get("/api/adzuna").get_json() == {"connected": True}
    assert adzuna_row("adzuna_app_id") == '"TESTID1"' and adzuna_row("adzuna_app_key") == '"TESTKEY1"'  # JSON, like the removed version
    assert adzuna_row("adzuna_next_poll") is None and watcher.ADZUNA_WAKE.is_set() and adzuna_used() == 1
    assert not watcher.WAKE.is_set()  # the hourly sources are not asked
    for path in ("/api/settings", "/api/setup", "/api/watcher", "/api/adzuna"):
        assert not any(k.encode() in c.get(path).data for k in ADZ_KEYS), path
    assert not any(k.encode() in r.data for k in ADZ_KEYS)


def test_adzuna_connect_without_a_location():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    assert put_adzuna(c).get_json() == {"connected": True, "jobs": 1204, "field": "python", "location": ""}
    assert set(adzuna_searches[0]) == {"what", "results_per_page", "app_id", "app_key"}


def test_adzuna_rejected_keys_are_not_stored():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    watcher.ADZUNA_WAKE.clear()  # the save above woke it
    for code in (401, 403):
        ADZUNA_ANSWER[0] = code
        r = put_adzuna(c)
        assert r.status_code == 400 and r.get_json() == {"error": "Adzuna did not accept those. Check you copied all of both."}
        assert adzuna_row("adzuna_app_id") is None and adzuna_row("adzuna_app_key") is None and not watcher.ADZUNA_WAKE.is_set()
        assert c.get("/api/adzuna").get_json() == {"connected": False}
        assert not any(k.encode() in r.data for k in ADZ_KEYS)
    for code in (500, 429):  # not a rejection: another message, and still nothing stored
        ADZUNA_ANSWER[0] = code
        r = put_adzuna(c)
        assert r.status_code == 502 and r.get_json()["error"].startswith("Adzuna ") and "did not accept" not in r.get_json()["error"]
        assert not any(k.encode() in r.data for k in ADZ_KEYS) and adzuna_row("adzuna_app_key") is None
    ADZUNA_ANSWER[0] = None
    FAIL.add("adzuna.com")  # offline
    r = put_adzuna(c)
    assert r.status_code == 502 and r.get_json() == {"error": "Adzuna fetch failed: down"} and adzuna_row("adzuna_app_key") is None


def test_adzuna_connect_rejects_bad_bodies_without_a_search():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    for body in ({}, {"app_id": "TESTID1"}, {"app_key": "TESTKEY1"}, {"app_id": "A", "app_key": "B", "x": "C"}, {"app_id": 1, "app_key": "B"},
                 {"app_id": "A", "app_key": None}, {"app_id": "", "app_key": "B"}, {"app_id": "A", "app_key": "   "},
                 {"app_id": "A B", "app_key": "B"}, {"app_id": "A", "app_key": "B" * 65}, {"app_id": "A-1", "app_key": "B"},
                 {"app_id": "\u00e9", "app_key": "B"}, {"app_id": "A", "app_key": "B&app_id=x"}, ["A", "B"], "AB"):
        assert c.put("/api/adzuna", json=body).status_code == 400, body
    assert c.put("/api/adzuna", data="x", content_type="text/plain").status_code == 400
    assert adzuna_searches == [] and adzuna_used() == 0 and adzuna_row("adzuna_app_id") is None
    assert put_adzuna(c, "  TESTID1\n", "\tTESTKEY1 ").status_code == 200 and adzuna_row("adzuna_app_id") == '"TESTID1"'  # a paste carries spaces
    assert put_adzuna(c, "A" * 64, "B" * 64).status_code == 200
    assert put_adzuna(c, "A", "B").status_code == 200


def test_adzuna_connect_before_a_career_field():
    c = fresh_client()
    assert put_adzuna(c).get_json() == {"connected": True, "jobs": 1204, "field": "", "location": ""}
    assert set(adzuna_searches[0]) == {"results_per_page", "app_id", "app_key"} and c.get("/api/adzuna").get_json() == {"connected": True}


def test_adzuna_connect_counts_against_the_day_limit_of_30():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    with contextlib.closing(db.connect()) as conn:
        assert db.adzuna_spend(conn, 20, 20)  # a full day of polls
        for _ in range(9):
            assert db.adzuna_spend(conn, 1, watcher.ADZUNA_DAY_LIMIT)
    assert put_adzuna(c).status_code == 200 and adzuna_used() == 30  # the 30th call
    r = put_adzuna(c)
    assert r.status_code == 429 and "used up" in r.get_json()["error"] and len(adzuna_searches) == 1 and adzuna_used() == 30
    assert watcher.ADZUNA_DAY_LIMIT == 30 and watcher.ADZUNA_POLL_LIMIT == 20


def test_adzuna_disconnect_keeps_jobs_and_count():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    assert c.delete("/api/adzuna").get_json() == {"connected": False}  # nothing to remove is fine
    put_adzuna(c)
    watcher._tick_adzuna()
    assert count_jobs() == 1 and adzuna_row("adzuna_next_poll")
    r = c.delete("/api/adzuna")
    assert r.status_code == 200 and r.get_json() == {"connected": False} and c.get("/api/adzuna").get_json() == {"connected": False}
    assert adzuna_row("adzuna_app_id") is None and adzuna_row("adzuna_app_key") is None and adzuna_row("adzuna_next_poll") is None
    assert count_jobs() == 1 and adzuna_used() == 2  # the jobs and today's count stay
    n = len(adzuna_searches)
    watcher._tick_adzuna()
    assert len(adzuna_searches) == n


def test_adzuna_routes_local_only():
    c = fresh_client()
    evil = {"Origin": "https://evil.example"}
    assert c.get("/api/adzuna", headers=evil).status_code == 403
    assert c.put("/api/adzuna", json={"app_id": "A", "app_key": "B"}, headers=evil).status_code == 403
    assert c.delete("/api/adzuna", headers=evil).status_code == 403
    assert adzuna_searches == []


def test_adzuna_jobs_arrive_ranked_and_never_twice():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"], "min_salary": 40000})
    put_adzuna(c)
    watcher._tick_adzuna()  # what the watcher thread does within 30 seconds of connecting
    jobs = [j for j in c.get("/api/jobs").get_json() if j["source"] == "adzuna"]
    assert len(jobs) == 1 and jobs[0]["url"] == "https://www.adzuna.co.uk/jobs/details/5001" and jobs[0]["score"] > 0
    assert jobs[0]["summary"]["salary_annual"] == 55000 and "Adz Co" == jobs[0]["company"]
    assert set(adzuna_searches[-1]) == {"what", "results_per_page", "sort_by", "max_days_old", "salary_min", "salary_include_unknown",
                                        "app_id", "app_key"}
    assert not any(k in json.dumps(jobs) for k in ADZ_KEYS + ("utm_",))
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, "adzuna_next_poll", None)
    watcher._tick_adzuna()
    assert len([j for j in c.get("/api/jobs").get_json() if j["source"] == "adzuna"]) == 1 and count_jobs() == 1
    r = c.post("/api/fetch")  # Check now includes Adzuna
    assert r.status_code == 200 and r.get_json()["by_source"]["adzuna"] == 0
    assert c.get("/api/watcher").get_json()["sources"]["adzuna"]["ok"] is True


def test_adzuna_wakes_only_when_the_search_changed():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"], "location": "Leeds", "min_salary": 40000})

    def save_form(**changes):  # the Settings form sends every field on every save
        return c.put("/api/settings", json=dict(c.get("/api/settings").get_json(), **changes))

    watcher.ADZUNA_WAKE.clear()
    for changes in ({}, {"api_poll_minutes": 5}, {"excluded_words": ["x"]}, {"career_fields": [" python "]}, {"location": " Leeds "},
                    {"min_salary": 40000}, {"reed_api_key": "x"}):
        assert save_form(**changes).status_code == 200
        assert not watcher.ADZUNA_WAKE.is_set(), changes
    for changes in ({"career_fields": ["python", "sql"]}, {"location": "Bath"}, {"min_salary": 1}, {"location": ""}):
        watcher.ADZUNA_WAKE.clear()
        assert save_form(**changes).status_code == 200
        assert watcher.ADZUNA_WAKE.is_set(), changes
    watcher.ADZUNA_WAKE.clear()
    assert save_form(career_fields="data").status_code == 400
    assert not watcher.ADZUNA_WAKE.is_set()


def test_adzuna_keys_never_in_any_response_or_log():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["python"]})
    seen = []

    class Collect(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage() + (logging.Formatter().formatException(record.exc_info) if record.exc_info else ""))

    handler, root = Collect(), logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    bodies = []
    try:
        for code in (None, 401, 403, 429, 500):
            ADZUNA_ANSWER[0] = code
            bodies.append(put_adzuna(c).data)
        ADZUNA_ANSWER[0] = None
        FAIL.add("adzuna.com")
        bodies.append(put_adzuna(c).data)
        FAIL.clear()
        for path in ("/api/adzuna", "/api/settings", "/api/setup", "/api/watcher", "/api/jobs", "/api/queue", "/api/stats"):
            bodies.append(c.get(path).data)
        ADZUNA_ANSWER[0] = 500
        bodies.append(c.post("/api/fetch").data)
        bodies.append(c.get("/api/watcher").data)
        bodies.append(c.delete("/api/adzuna").data)
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    assert len(bodies) == 16 and seen
    assert not any(k.encode() in b for b in bodies for k in ADZ_KEYS) and not any(k in t for t in seen for k in ADZ_KEYS)


# --- Adzuna: watched companies --------------------------------------------------

def connect(c, *fields, **settings):
    """Connected, with these career fields, and the wake and timer from connecting cleared (a poll has just run)."""
    c.put("/api/settings", json=dict(settings, career_fields=list(fields)))
    assert put_adzuna(c).status_code == 200
    del adzuna_searches[:]
    watcher.ADZUNA_WAKE.clear()
    watcher.WAKE.clear()
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, "adzuna_next_poll", "2999-01-01T00:00:00Z")


def watch(c, names):
    r = c.put("/api/settings", json={"watched_companies": names})
    assert r.status_code == 200, r.get_json()
    return r


def minutes_to_poll():
    due = datetime.strptime(adzuna_row("adzuna_next_poll"), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (due - datetime.now(timezone.utc)).total_seconds() / 60


def test_watched_companies_setting():
    c = fresh_client()
    assert db.DEFAULTS["watched_companies"] == [] and c.get("/api/settings").get_json()["watched_companies"] == []
    r = c.put("/api/settings", json={"watched_companies": ["  NHS ", "", "Tesco", "nhs", " TESCO"]})
    assert r.status_code == 200 and r.get_json()["watched_companies"] == ["NHS", "Tesco"]  # trimmed; blanks and repeats dropped
    assert c.put("/api/settings", json={"min_salary": 1}).get_json()["watched_companies"] == ["NHS", "Tesco"]  # another save leaves it
    ten = ["Company %d" % i for i in range(10)]
    assert c.put("/api/settings", json={"watched_companies": ten}).get_json()["watched_companies"] == ten
    r = c.put("/api/settings", json={"watched_companies": ten + ["Company 10"]})
    assert r.status_code == 400 and r.get_json() == {"error": "You can watch up to 10 companies."}
    assert c.get("/api/settings").get_json()["watched_companies"] == ten  # the 11th is refused and nothing changes
    assert c.put("/api/settings", json={"watched_companies": ten[:9] + [ten[0].upper()]}).get_json()["watched_companies"] == ten[:9]  # a repeat is not a 10th
    r = c.put("/api/settings", json={"watched_companies": ["x" * 81]})
    assert r.status_code == 400 and r.get_json() == {"error": "Company names can be up to 80 characters."}
    assert c.put("/api/settings", json={"watched_companies": ["x" * 80]}).status_code == 200  # a company name goes into a web address
    for bad in ("NHS", [1], None, {"a": "b"}, [["NHS"]], ["NHS", None]):
        assert c.put("/api/settings", json={"watched_companies": bad}).status_code == 400, bad
    assert c.get("/api/settings").get_json()["watched_companies"] == ["x" * 80]


def test_watched_companies_rescore_jobs():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"]})
    with contextlib.closing(db.connect()) as conn:
        db.insert_jobs(conn, [{"url": "https://www.reed.co.uk/jobs/a/9", "source": "reed", "title": "Analyst", "company": "NHS Ltd", "location": "",
                               "salary": "", "description": "x"}], db.get_settings(conn))
    before = c.get("/api/jobs").get_json()[0]
    assert "One of the companies you watch" not in before["pros"]
    watch(c, ["NHS"])
    after = c.get("/api/jobs").get_json()[0]
    assert after["score"] == before["score"] + 10 and "One of the companies you watch" in after["pros"]  # from any source, "NHS Ltd" is NHS
    watch(c, [])
    assert c.get("/api/jobs").get_json()[0]["score"] == before["score"]


def test_watched_change_waits_two_minutes_for_one_check():
    c = fresh_client()
    connect(c, "data analyst")
    for names in (["NHS"], ["NHS", "Tesco"], ["NHS", "Tesco", "Monzo"], ["NHS", "Monzo"], ["Monzo"]):  # five quick picks, adds and a remove
        watch(c, names)
        assert not watcher.ADZUNA_WAKE.is_set() and not watcher.WAKE.is_set()  # no check at once
        assert 1.9 < minutes_to_poll() <= 2, minutes_to_poll()
    watcher._tick_adzuna()
    assert adzuna_searches == []  # not due yet: nothing sent
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, "adzuna_next_poll", "2000-01-01T00:00:00Z")  # the two minutes have passed
    watcher._tick_adzuna()
    assert [p.get("what") or p.get("company") for p in adzuna_searches] == ["data analyst", "Monzo"]  # one check covers every pick
    watcher._tick_adzuna()
    assert len(adzuna_searches) == 2  # and the next one is hours away
    assert minutes_to_poll() > 11 * 60


def test_watched_unchanged_save_does_nothing():
    c = fresh_client()
    connect(c, "data analyst")
    watch(c, ["NHS"])
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, "adzuna_next_poll", "2999-01-01T00:00:00Z")
    for body in ({"watched_companies": ["NHS"]}, {"watched_companies": [" NHS ", "NHS"]}, {"excluded_words": ["x"]}, {"api_poll_minutes": 5},
                 {"career_fields": ["data analyst"], "watched_companies": ["NHS"]}):
        assert c.put("/api/settings", json=body).status_code == 200
        assert adzuna_row("adzuna_next_poll") == "2999-01-01T00:00:00Z" and not watcher.ADZUNA_WAKE.is_set(), body  # nothing moved
    c.put("/api/settings", json={"watched_companies": ["NHS", "Tesco"]})
    assert minutes_to_poll() <= 2  # any real change does, an added name and a removed one alike


def test_watched_change_with_the_timer_already_due_or_a_wake_set():
    c = fresh_client()
    connect(c, "data analyst")
    for due in (None, "2000-01-01T00:00:00Z"):  # a check was already due: it waits the two minutes too, so the picks share it
        with contextlib.closing(db.connect()) as conn:
            db.set_raw(conn, "adzuna_next_poll", due)
        watch(c, ["NHS"] if due else ["Tesco"])
        assert 1.9 < minutes_to_poll() <= 2 and not watcher.ADZUNA_WAKE.is_set(), due
    watcher.ADZUNA_WAKE.set()  # a check is already on its way (connecting, a career field): a pick neither cancels nor repeats it
    watch(c, ["Monzo"])
    assert watcher.ADZUNA_WAKE.is_set()
    watcher._tick_adzuna()
    assert [p.get("what") or p.get("company") for p in adzuna_searches] == ["data analyst", "Monzo"]  # and it already includes the pick


def test_watched_change_with_a_career_field_or_location_wakes_at_once():
    c = fresh_client()
    connect(c, "data analyst", location="Leeds")
    for changes in ({"career_fields": ["data analyst", "sql"]}, {"location": "Bath"}):
        watcher.ADZUNA_WAKE.clear()
        with contextlib.closing(db.connect()) as conn:
            db.set_raw(conn, "adzuna_next_poll", "2999-01-01T00:00:00Z")
        names = ["NHS"] if "location" in changes else ["Tesco"]
        assert c.put("/api/settings", json=dict(changes, watched_companies=names)).status_code == 200
        assert watcher.ADZUNA_WAKE.is_set() and adzuna_row("adzuna_next_poll") == "2999-01-01T00:00:00Z", changes  # now, not in two minutes


def test_watched_change_when_adzuna_is_not_connected():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"]})
    watcher.ADZUNA_WAKE.clear()
    watch(c, ["NHS"])
    assert adzuna_row("adzuna_next_poll") is None and not watcher.ADZUNA_WAKE.is_set()  # nothing to wake, and no stale timer left behind
    put_adzuna(c)  # connecting later checks at once, with the companies already watched
    assert adzuna_row("adzuna_next_poll") is None and watcher.ADZUNA_WAKE.is_set()
    watcher._tick_adzuna()
    assert [p.get("what") or p.get("company") for p in adzuna_searches[1:]] == ["data analyst", "NHS"]
    c.delete("/api/adzuna")
    watch(c, ["NHS", "Tesco"])  # disconnected again: the list stays but nothing is timed
    assert adzuna_row("adzuna_next_poll") is None
    assert c.get("/api/settings").get_json()["watched_companies"] == ["NHS", "Tesco"]


def companies_of(r):
    return [(x["name"], x["count"]) for x in r.get_json()["companies"]]


def test_adzuna_company_suggestions_merged_and_remembered():
    c = fresh_client()
    connect(c, "data analyst", "python", "sql", "excel")
    r = c.get("/api/adzuna/companies")
    assert r.status_code == 200
    assert companies_of(r) == [("NHS", 312), ("Capgemini", 100), ("Lloyds Banking Group", 61), ("Monzo", 15), ("Tesco", 9)]  # added up, largest first
    assert [p["what"] for p in adzuna_searches] == ["data analyst", "python", "sql"]  # only the first three career fields
    assert all(set(p) == {"what", "app_id", "app_key"} for p in adzuna_searches)
    assert adzuna_used() == 1 + 3  # the connection check and these three, all counted
    assert not any(k.encode() in r.data for k in ADZ_KEYS)
    for _ in range(3):  # reopening the page costs nothing
        assert companies_of(c.get("/api/adzuna/companies")) == companies_of(r)
    assert len(adzuna_searches) == 3 and adzuna_used() == 4
    c.put("/api/settings", json={"career_fields": ["python", "data analyst", "sql"]})  # another set of fields: asked again
    c.get("/api/adzuna/companies")
    assert len(adzuna_searches) == 6 and adzuna_used() == 7
    c.put("/api/settings", json={"career_fields": ["data analyst", "python", "sql", "excel"], "location": "Leeds"})
    assert len(adzuna_searches) == 6
    c.get("/api/adzuna/companies")
    assert len(adzuna_searches) == 6  # the same first three: the fourth field and the location do not matter
    for key in list(app._suggestions):  # a new day asks again
        day, got = app._suggestions[key]
        app._suggestions[key] = ("2000-01-01", got)
    c.get("/api/adzuna/companies")
    assert len(adzuna_searches) == 9


def test_adzuna_company_suggestions_at_most_12_and_names_that_can_be_saved():
    c = fresh_client()
    connect(c, "a", "b", "c")
    ADZUNA_TOP.update({"a": [("Co %02d" % i, 100 - i) for i in range(10)], "b": [("Co %02d" % i, 1) for i in range(5, 15)], "c": [("x" * 81, 500), ("Same", 5), ("same", 5)]})
    try:
        r = c.get("/api/adzuna/companies")
    finally:
        for k in "abc":
            del ADZUNA_TOP[k]
    got = companies_of(r)
    # counts add up across fields ("Co 05" is 95 + 1), the same name in another case is one company, a name too long to save is not offered,
    # and of the 16 left the 12 largest stay, ties in name order
    assert got == [("Co 0%d" % i, n) for i, n in enumerate((100, 99, 98, 97, 96, 96, 95, 94, 93, 92))] + [("Same", 10), ("Co 10", 1)]


def test_adzuna_company_routes_need_a_connection_and_the_day_limit():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"]})
    for path in ("/api/adzuna/companies", "/api/adzuna/companies?name=NHS"):
        r = c.get(path)
        assert r.status_code == 400 and r.get_json() == {"error": "Connect Adzuna first."}, path
    assert adzuna_searches == [] and adzuna_used() == 0
    put_adzuna(c)
    del adzuna_searches[:]
    with contextlib.closing(db.connect()) as conn:  # 28 calls today: three suggestions do not fit, one name check does
        assert db.adzuna_spend(conn, 27, watcher.ADZUNA_DAY_LIMIT)
    c.put("/api/settings", json={"career_fields": ["data analyst", "python", "sql"]})
    r = c.get("/api/adzuna/companies")
    assert r.status_code == 429 and r.get_json() == {"error": "Today's free Adzuna searches are used up. Try again tomorrow."}
    assert adzuna_searches == [] and adzuna_used() == 28 and not app._suggestions  # nothing sent, nothing counted, nothing remembered
    assert c.get("/api/adzuna/companies?name=NHS").status_code == 200 and adzuna_used() == 29
    assert c.get("/api/adzuna/companies?name=Tesco").status_code == 200 and adzuna_used() == 30
    r = c.get("/api/adzuna/companies?name=Monzo")
    assert r.status_code == 429 and adzuna_used() == 30 and len(adzuna_searches) == 2


def test_adzuna_company_suggestions_without_fields_or_on_failure():
    c = fresh_client()
    put_adzuna(c)
    del adzuna_searches[:]
    assert c.get("/api/adzuna/companies").get_json() == {"companies": []} and adzuna_searches == [] and adzuna_used() == 1  # nothing to ask about
    c.put("/api/settings", json={"career_fields": ["data analyst"]})
    for code, status in ((401, 502), (429, 502), (500, 502)):
        ADZUNA_ANSWER[0] = code
        r = c.get("/api/adzuna/companies")
        assert r.status_code == status and r.get_json()["error"].startswith("Adzuna ") and not any(k.encode() in r.data for k in ADZ_KEYS)
    ADZUNA_ANSWER[0] = None
    FAIL.add("adzuna.com")
    assert c.get("/api/adzuna/companies").get_json() == {"error": "Adzuna fetch failed: down"}
    FAIL.clear()
    assert not app._suggestions  # a failure is not remembered: the next try asks again
    assert companies_of(c.get("/api/adzuna/companies"))[0] == ("NHS", 300)


def test_adzuna_company_name_check():
    c = fresh_client()
    connect(c, "data analyst")
    r = c.get("/api/adzuna/companies?name=%20NHS%20")
    assert r.status_code == 200 and r.get_json() == {"name": "NHS", "count": 312}  # trimmed, and the count Adzuna gave
    assert adzuna_searches == [{"company": "NHS", "results_per_page": 1, "app_id": "TESTID1", "app_key": "TESTKEY1"}]
    assert adzuna_used() == 1 + 1
    r = c.get("/api/adzuna/companies?name=Nosuch%20Co")
    assert r.status_code == 404 and r.get_json() == {"error": "Adzuna has no jobs from that name right now. Check the spelling or pick one above."}
    assert c.get("/api/settings").get_json()["watched_companies"] == [] and adzuna_used() == 3  # not added, though the search was counted
    n = len(adzuna_searches)
    for path in ("/api/adzuna/companies?name=", "/api/adzuna/companies?name=%20%20", "/api/adzuna/companies?name=" + "x" * 81):
        r = c.get(path)
        assert r.status_code == 400 and r.get_json()["error"] in ("Type the name of a company.", "Company names can be up to 80 characters."), path
    assert len(adzuna_searches) == n and adzuna_used() == 3  # a bad name never reaches Adzuna
    assert c.get("/api/adzuna/companies?name=" + "x" * 80).status_code == 404  # 80 is the longest
    # a name is one value in the request: it cannot add parameters or replace the keys
    r = c.get("/api/adzuna/companies?name=A%26B%20%26app_id%3Dother%26what%3Dx")
    assert adzuna_searches[-1] == {"company": "A&B &app_id=other&what=x", "results_per_page": 1, "app_id": "TESTID1", "app_key": "TESTKEY1"}
    ADZUNA_ANSWER[0] = 401
    assert c.get("/api/adzuna/companies?name=NHS").status_code == 502
    ADZUNA_ANSWER[0] = None
    for bad in ({"count": "many"}, {"count": None}, {}):
        real = sources.get_json
        sources.get_json = lambda url, params, headers=None, bad=bad: bad
        try:
            r = c.get("/api/adzuna/companies?name=NHS")
        finally:
            sources.get_json = real
        assert r.status_code == 502 and r.get_json() == {"error": "Adzuna gave an answer this app could not read"}, bad


def test_adzuna_company_routes_local_only_and_keys_never_shown():
    c = fresh_client()
    connect(c, "data analyst")
    evil = {"Origin": "https://evil.example"}
    assert c.get("/api/adzuna/companies", headers=evil).status_code == 403 and c.get("/api/adzuna/companies?name=NHS", headers=evil).status_code == 403
    assert adzuna_searches == []
    seen = []

    class Collect(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage() + (logging.Formatter().formatException(record.exc_info) if record.exc_info else ""))

    handler, root = Collect(), logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    bodies = []
    try:
        for code in (None, 401, 403, 429, 500):
            ADZUNA_ANSWER[0] = code
            app._suggestions.clear()
            bodies += [c.get("/api/adzuna/companies").data, c.get("/api/adzuna/companies?name=NHS").data, c.get("/api/adzuna/companies?name=Nosuch").data]
        ADZUNA_ANSWER[0] = None
        FAIL.add("adzuna.com")
        bodies += [c.get("/api/adzuna/companies").data, c.get("/api/adzuna/companies?name=NHS").data]
        FAIL.clear()
        bodies += [watch(c, ["NHS"]).data, c.get("/api/settings").data, c.get("/api/watcher").data]
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    assert len(bodies) == 20  # these routes log nothing; if one ever does, the keys must not be in it
    assert not any(k.encode() in b for b in bodies for k in ADZ_KEYS) and not any(k in t for t in seen for k in ADZ_KEYS)
    assert not any("redirect" in b.decode() for b in bodies)


# --- saved answers ----------------------------------------------------------

def select(query, *args):
    with contextlib.closing(db.connect()) as conn:
        return conn.execute(query, args).fetchall()


def find(label, options=None):
    with contextlib.closing(db.connect()) as conn:
        return db.find_answer(conn, label, options)


def test_answer_saved_and_matched_end_to_end():
    c = fresh_client()
    r = c.post("/api/answers", json={"question": "Do you require visa sponsorship?", "answer": "No"})
    assert r.status_code in (200, 201)
    assert r.get_json()["question"] == "do you require visa sponsorship" and r.get_json()["answer"] == "No"
    assert {"question": "do you require visa sponsorship", "answer": "No"}.items() <= [
        a for a in c.get("/api/answers").get_json() if a["question"] == "do you require visa sponsorship"][0].items()
    hit = find("Will you require visa sponsorship?", ["Yes", "No"])
    assert hit["option"] == "No" and hit["answer"] == "No" and hit["ratio"] >= 0.85
    r = c.post("/api/answers", json={"question": "Why do you want to work here?",
                                     "answer": "I love Acme's products", "company": "Acme Ltd"})
    assert r.status_code == 400 and r.get_json() == {"error": "Not saved: mentions the company"}
    assert "why do you want to work here" not in [a["question"] for a in c.get("/api/answers").get_json()]


def test_answers_seeded_on_startup():
    c = fresh_client()
    rows = c.get("/api/answers").get_json()
    assert len(rows) == 19 and [r["id"] for r in rows] == sorted(r["id"] for r in rows)
    assert {r["source"] for r in rows} == {"profile"}
    by_q = {r["question"]: r["answer"] for r in rows}
    assert by_q["do you require visa sponsorship"] == ""
    for q in ("what is your gender", "what is your ethnicity", "do you have a disability",
              "what is your sexual orientation", "what is your religion or belief"):
        assert by_q[q] == "Prefer not to say", q
    assert sum(1 for a in by_q.values() if a) == 5
    assert find("Do you require visa sponsorship?") is None
    assert find("What is your gender?", ["Male", "Female", "Prefer not to say"])["option"] == "Prefer not to say"


def test_seed_never_overwrites():
    c = fresh_client()
    seeded = [a for a in c.get("/api/answers").get_json() if a["question"] == "do you require visa sponsorship"][0]
    r = c.post("/api/answers", json={"question": "Do you require visa sponsorship?", "answer": "No"})
    assert r.status_code == 200 and r.get_json()["id"] == seeded["id"]
    db.init_db()
    rows = c.get("/api/answers").get_json()
    assert len(rows) == 19 and [a for a in rows if a["id"] == seeded["id"]][0]["answer"] == "No"


def put_rows(*rows, old=False):  # (question, answer, updated_at): stand-ins for rows an older version learned
    with contextlib.closing(db.connect()) as conn, conn:
        if old:  # a database from before the four address seeds existed
            conn.execute("DELETE FROM answers WHERE question IN ('address line 1', 'address line 2', 'city or town', 'postcode')")
        conn.executemany("INSERT INTO answers (question, answer, source, updated_at) VALUES (?, ?, 'learned', ?)", rows)


def answers_now():
    return {a["question"]: a["answer"] for a in db.list_answers(db.connect())}


def test_old_address_rows_fold_into_the_new_fields():
    fresh_client()
    put_rows(("address line 1", "1 High St", "2026-01-01 10:00:00"), ("address line 2", "Flat 2", "2026-01-01 10:00:00"),
             ("city", "Leeds", "2026-01-01 10:00:00"), ("zip postal code", "LS1 4AB", "2026-01-01 10:00:00"),
             ("town", "Leeds", "2026-01-02 10:00:00"), ("post code", "M1 1AA", "2026-01-03 10:00:00"),
             ("what is your address", "", "2026-01-01 10:00:00"), old=True)
    db.init_db()
    got = answers_now()
    assert got["address line 1"] == "1 High St" and got["address line 2"] == "Flat 2" and got["city or town"] == "Leeds"
    assert got["postcode"] == "M1 1AA"  # newest alias wins the blank field
    assert "LS1 4AB" in got.values()  # the older, different text is kept, not lost
    assert "city" not in got and "town" not in got and "address line 2" in got and "what is your address" not in got
    assert got["zip postal code"] == "LS1 4AB" and "post code" not in got
    before = answers_now()
    db.init_db()
    assert answers_now() == before and len(before) == 20


def test_old_address_conflict_and_filled_full_address_are_kept():
    fresh_client()
    c = app.app.test_client()
    c.post("/api/answers", json={"question": "Postcode", "answer": "AB1 2CD"})
    put_rows(("zip", "ZZ9 9ZZ", "2026-01-01 10:00:00"), ("what is your address", "1 High St, Leeds", "2026-01-01 10:00:00"))
    db.init_db()
    got = answers_now()
    assert got["postcode"] == "AB1 2CD" and got["zip"] == "ZZ9 9ZZ" and got["what is your address"] == "1 High St, Leeds"
    zip_id = [a["id"] for a in c.get("/api/answers").get_json() if a["question"] == "zip"][0]
    r = c.put("/api/answers/%d" % zip_id, json={"answer": ""})  # a kept old row can still be edited or cleared
    assert r.status_code == 200 and r.get_json()["question"] == "zip"


def test_learned_city_updates_the_profile_field_and_clears_unanswered():
    c = fresh_client()
    with contextlib.closing(db.connect()) as conn:
        db.record_unanswered(conn, "City*")
        db.record_unanswered(conn, "City or town")
        row, created = db.save_answer(conn, "City*", "Leeds")
        assert row["question"] == "city or town" and row["answer"] == "Leeds" and not created
        assert conn.execute("SELECT COUNT(*) FROM unanswered").fetchone()[0] == 0
    assert len([a for a in c.get("/api/answers").get_json() if a["answer"] == "Leeds"]) == 1
    assert find("Town/City")["answer"] == "Leeds"
    rows = c.get("/api/answers").get_json()
    line2 = [a for a in rows if a["question"] == "address line 2"][0]
    r = c.put("/api/answers/%d" % line2["id"], json={"answer": "Flat 2"})
    assert r.status_code == 200 and r.get_json()["answer"] == "Flat 2"
    new = c.post("/api/answers", json={"question": "Address 2", "answer": "Flat 3"})
    assert new.status_code == 200 and new.get_json()["id"] == line2["id"]


def test_answers_carry_a_yes_no_flag():
    c = fresh_client()
    rows = {a["question"]: a for a in c.get("/api/answers").get_json()}
    yes_no = {q for q, a in rows.items() if a["yes_no"]}
    assert yes_no == {"do you have the right to work in the uk", "do you require visa sponsorship",
                      "are you willing to relocate", "do you have a full uk driving licence"}
    assert rows["do you have a disability"]["yes_no"] is False  # seed with a "Prefer not to say" text box
    made = c.post("/api/answers", json={"question": "Do you hold a clean licence?", "answer": "yes"})
    assert made.get_json()["yes_no"] is True
    assert c.post("/api/answers", json={"question": "Do you hold a clean licence?", "answer": "Yes, full licence"}).get_json()["yes_no"] is False
    assert c.post("/api/answers", json={"question": "Tell us about yourself", "answer": "No"}).get_json()["yes_no"] is False
    assert c.post("/api/answers", json={"question": "Can you work weekends?", "answer": ""}).get_json()["yes_no"] is False
    visa = rows["do you require visa sponsorship"]
    r = c.put("/api/answers/%d" % visa["id"], json={"answer": "Needs a visa from 2027"})
    assert r.status_code == 200 and r.get_json()["yes_no"] is True  # a seed flag does not depend on the text
    r = c.put("/api/answers/%d" % made.get_json()["id"], json={"answer": "No"})
    assert r.get_json()["yes_no"] is True
    assert all("yes_no" in a for a in c.get("/api/answers").get_json())


def test_answers_create_then_upsert():
    c = fresh_client()
    r1 = c.post("/api/answers", json={"question": "Do you hold a clean licence?", "answer": "Yes"})
    assert r1.status_code == 201 and r1.get_json()["id"]
    r2 = c.post("/api/answers", json={"question": "do you HOLD a clean licence", "answer": "No"})
    assert r2.status_code == 200 and r2.get_json()["id"] == r1.get_json()["id"] and r2.get_json()["answer"] == "No"
    assert len(select("SELECT id FROM answers WHERE question = 'do you hold a clean licence'")) == 1
    r3 = c.post("/api/answers", json={"question": "do you HOLD a clean licence", "answer": "No"})
    assert r3.status_code == 200 and r3.get_json()["id"] == r1.get_json()["id"]


def test_answers_ordered_by_id():
    c = fresh_client()
    seed = [a["question"] for a in c.get("/api/answers").get_json()]
    assert seed[:4] == ["address line 1", "address line 2", "city or town", "postcode"] and len(seed) == 19
    c.post("/api/answers", json={"question": "First new?", "answer": "a"})
    c.post("/api/answers", json={"question": "Second new?", "answer": "b"})
    got = [a["question"] for a in c.get("/api/answers").get_json()]
    assert got == seed + ["first new", "second new"]
    assert [a["question"] for a in c.get("/api/answers").get_json()] == got


def test_answers_edit():
    c = fresh_client()
    a = c.post("/api/answers", json={"question": "Visa?", "answer": "No"}).get_json()
    b = c.post("/api/answers", json={"question": "What is your notice period?", "answer": "1 month"}).get_json()
    r = c.put("/api/answers/%d" % a["id"], json={"answer": "Yes"})
    assert r.status_code == 200 and r.get_json()["answer"] == "Yes" and r.get_json()["question"] == "visa"
    r = c.put("/api/answers/%d" % a["id"], json={"question": "What is your notice period?"})
    assert r.status_code == 409 and r.get_json() == {"error": "An answer for that question already exists"}
    rows = {x["id"]: x for x in c.get("/api/answers").get_json()}
    assert rows[a["id"]]["question"] == "visa" and rows[a["id"]]["answer"] == "Yes"
    assert rows[b["id"]]["question"] == "what is your notice period" and rows[b["id"]]["answer"] == "1 month"
    r = c.put("/api/answers/999999", json={"answer": "x"})
    assert r.status_code == 404 and r.get_json() == {"error": "Answer not found"}
    r = c.put("/api/answers/%d" % a["id"], json={})
    assert r.status_code == 400 and r.get_json() == {"error": "Nothing to change"}


def test_answers_delete():
    c = fresh_client()
    a = c.post("/api/answers", json={"question": "Visa?", "answer": "No"}).get_json()
    r = c.delete("/api/answers/%d" % a["id"])
    assert r.status_code == 200 and r.get_json() == {"ok": True}
    assert a["id"] not in [x["id"] for x in c.get("/api/answers").get_json()]
    r = c.delete("/api/answers/%d" % a["id"])
    assert r.status_code == 404 and r.get_json() == {"error": "Answer not found"}


def test_answers_bad_input():
    c = fresh_client()
    before = len(c.get("/api/answers").get_json())
    bad = [(None, "JSON object"), ([1], "JSON object"), ({"question": "x"}, "answer is required"),
           ({"answer": "a"}, "question is required"), ({"question": "  ", "answer": "a"}, "question is required"),
           ({"question": "???", "answer": "a"}, "question is required"),
           ({"question": "q", "answer": "a", "nope": 1}, "Unknown answer field: nope"),
           ({"question": "q", "answer": 5}, "answer must be text"),
           ({"question": "a" * 501, "answer": "a"}, "question is longer than 500 characters")]
    for body, text in bad:
        r = c.post("/api/answers", data="not json") if body is None else c.post("/api/answers", json=body)
        assert r.status_code == 400 and text in r.get_json()["error"], (body, r.get_json())
    assert len(c.get("/api/answers").get_json()) == before
    r = c.post("/api/answers", json={"question": "Portfolio link?", "answer": ""})
    assert r.status_code == 201 and r.get_json()["answer"] == ""
    assert find("Portfolio link?") is None  # an empty answer never matches


def test_answers_blocked_writes_nothing():
    c = fresh_client()
    n = len(c.get("/api/answers").get_json())
    r = c.post("/api/answers", json={"question": "Tell us more", "answer": "a" * 301})
    assert r.status_code == 400 and r.get_json() == {"error": "Not saved: longer than 300 characters"}
    assert c.post("/api/answers", json={"question": "Tell us more", "answer": "a" * 300}).status_code == 201
    r = c.post("/api/answers", json={"question": "Why do you want to work at Acme?", "answer": "money", "company": "Acme Ltd"})
    assert r.status_code == 400 and r.get_json() == {"error": "Not saved: mentions the company"}
    assert len(c.get("/api/answers").get_json()) == n + 1
    a = c.post("/api/answers", json={"question": "Why us?", "answer": "growth"}).get_json()
    r = c.put("/api/answers/%d" % a["id"], json={"answer": "I admire Acme", "company": "Acme"})
    assert r.status_code == 400 and r.get_json() == {"error": "Not saved: mentions the company"}
    assert select("SELECT answer FROM answers WHERE id = ?", a["id"])[0][0] == "growth"
    assert c.post("/api/answers", json={"question": "Why us?", "answer": "I admire Acme"}).status_code == 200


def test_answer_save_clears_unanswered():
    c = fresh_client()
    sql("INSERT INTO unanswered (question) VALUES ('do you have a full uk driving licence')")
    sql("INSERT INTO unanswered (question) VALUES ('what is your notice period')")
    c.post("/api/answers", json={"question": "Do you have a full UK driving licence?", "answer": "Yes"})
    assert [r[0] for r in select("SELECT question FROM unanswered")] == ["what is your notice period"]


# --- profile and CV upload --------------------------------------------------

def make_pdf(lines):
    esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")  # noqa: E731
    stream = "BT /F1 12 Tf 14 TL 72 720 Td " + " ".join("(%s) Tj T*" % esc(ln) for ln in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
            " /Resources << /Font << /F1 5 0 R >> >> >>",
            "<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += ("%d 0 obj\n%s\nendobj\n" % (i, o)).encode("latin-1")
    x = len(out)
    out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode()
    for o in offs:
        out += ("%010d 00000 n \n" % o).encode()
    return out + ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, x)).encode()


def make_docx(*blocks):
    """A str block is a paragraph; a list of 2-tuples is a 2-column table. Built in the order given."""
    d = docx.Document()
    for block in blocks:
        if isinstance(block, str):
            d.add_paragraph(block)
        else:
            table = d.add_table(rows=len(block), cols=2)
            for row, pair in zip(table.rows, block):
                row.cells[0].text, row.cells[1].text = pair
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


CV_LINES = ["Jane Doe", "jane@example.com | 07700 900123", "Skills", "Excel, SQL (advanced), Python"]


def upload(c, data, filename):
    return c.post("/api/profile/cv", data={"cv": (io.BytesIO(data), filename)}, content_type="multipart/form-data")


def cv_files():
    return sorted(p.name for p in db.cv_dir().iterdir() if p.name.startswith("cv"))


def test_cv_upload_end_to_end():
    c = fresh_client()
    pdf = make_pdf(CV_LINES)
    r = upload(c, pdf, "me.pdf")
    body = r.get_json()
    assert r.status_code == 200 and body["name"] == "Jane Doe" and body["email"] == "jane@example.com"
    assert body["cover_letter"] == "" and body["cover_letter_default"]
    assert body["cv_file"] == "cv.pdf"
    got = c.get("/api/profile").get_json()
    assert got["name"] == "Jane Doe" and got["email"] == "jane@example.com"
    assert (db.cv_dir() / "cv.pdf").read_bytes() == pdf


def test_profile_defaults():
    c = fresh_client()
    default = db.DEFAULT_COVER_LETTER.read_text(encoding="utf-8")
    assert c.get("/api/profile").get_json() == {"name": "", "email": "", "phone": "", "linkedin": "",
                                                "skills": [], "cv_file": "",
                                                "cover_letter": "", "cover_letter_default": default}
    c.put("/api/profile", json={"name": "Jane"})
    assert "profile" not in c.get("/api/settings").get_json()


def test_profile_put_merge():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Jane Doe"})
    r = c.put("/api/profile", json={"skills": [" SQL ", "sql", "Excel", ""]})
    assert r.status_code == 200 and r.get_json()["name"] == "Jane Doe" and r.get_json()["skills"] == ["SQL", "Excel"]
    assert c.get("/api/profile").get_json()["skills"] == ["SQL", "Excel"]


def test_profile_put_rejects_bad_input():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Jane Doe"})
    before = c.get("/api/profile").get_json()
    assert c.put("/api/profile", data="not json", content_type="text/plain").status_code == 400
    for body in ([1], {"nope": 1}, {"cv_file": "x.pdf"}, {"name": 5}, {"skills": "sql"}, {"skills": [1]}):
        r = c.put("/api/profile", json=body)
        assert r.status_code == 400 and "error" in r.get_json(), body
    assert c.get("/api/profile").get_json() == before


def test_cv_upload_pdf_all_fields():
    c = fresh_client()
    lines = ["Jane Doe", "jane@example.com | 07700 900123", "linkedin.com/in/jane-doe", "Skills",
             "Excel, SQL (advanced), Python"]
    body = upload(c, make_pdf(lines), "cv.pdf").get_json()
    assert (body["name"], body["email"], body["phone"]) == ("Jane Doe", "jane@example.com", "07700 900123")
    assert body["linkedin"] == "https://linkedin.com/in/jane-doe"
    assert body["skills"] == ["Excel", "SQL", "Python"]


def test_cv_upload_docx_with_table():
    c = fresh_client()
    data = make_docx("Sam Patel", [("Phone", "+44 7700 900 123"), ("LinkedIn", "linkedin.com/in/sam-patel")],
                     "Skills", "Excel; Stakeholder management")
    body = upload(c, data, "sam.docx").get_json()
    assert body["name"] == "Sam Patel" and body["phone"] == "+44 7700 900 123"
    assert body["linkedin"] == "https://linkedin.com/in/sam-patel"
    assert body["skills"] == ["Excel", "Stakeholder management"]
    assert body["cv_file"] == "cv.docx"


def test_cv_upload_uses_known_skills_setting():
    c = fresh_client()
    lines = ["Jane Doe", "Skills", "First aid", "Experience", "Safeguarding training for care staff"]
    assert upload(c, make_pdf(lines), "cv.pdf").get_json()["skills"] == ["First aid"]
    c.put("/api/settings", json={"known_skills": ["Safeguarding"]})
    assert upload(c, make_pdf(lines), "cv.pdf").get_json()["skills"] == ["First aid", "Safeguarding"]


def test_cv_upload_keeps_hand_edits():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Janet D", "skills": ["sql"]})
    body = upload(c, make_pdf(CV_LINES), "cv.pdf").get_json()
    assert body["name"] == "Janet D" and body["email"] == "jane@example.com"
    assert body["skills"] == ["sql", "Excel", "Python"]


def test_cv_upload_rejects():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Keep Me"})
    upload(c, make_pdf(CV_LINES), "cv.pdf")
    before = (c.get("/api/profile").get_json(), cv_files(), (db.cv_dir() / "cv.pdf").read_bytes())
    logging.disable(logging.WARNING)  # keep the expected "unreadable CV" warnings out of test output
    try:
        cases = [
            (c.post("/api/profile/cv", data={}, content_type="multipart/form-data"), "No file uploaded"),
            (upload(c, b"hello", "cv.txt"), "Upload a PDF or DOCX file"),
            (upload(c, b"not a pdf", "cv.pdf"), "Couldn't read text from this CV"),
            (upload(c, b"%PDF-" + b"0" * app.MAX_CV_BYTES, "cv.pdf"), "CV is larger than 10 MB"),
            (upload(c, make_pdf([]), "cv.pdf"), "Couldn't read text from this CV"),
            (upload(c, b"PK\x03\x04junk", "cv.docx"), "Couldn't read text from this CV"),
        ]
        # exactly 10 MB passes the size check (it then fails as unreadable, not as too large)
        edge = upload(c, b"%PDF-" + b"0" * (app.MAX_CV_BYTES - 5), "cv.pdf").get_json()
    finally:
        logging.disable(logging.NOTSET)
    for r, error in cases:
        assert r.status_code == 400 and r.get_json() == {"error": error}, (r.status_code, r.get_json(), error)
    assert edge == {"error": "Couldn't read text from this CV"}
    assert (c.get("/api/profile").get_json(), cv_files(), (db.cv_dir() / "cv.pdf").read_bytes()) == before


def test_cv_upload_replaces_file():
    c = fresh_client()
    upload(c, make_pdf(CV_LINES), "a.pdf")
    body = upload(c, make_docx("Sam Patel", "Skills", "Excel"), "b.docx").get_json()
    assert cv_files() == ["cv.docx"] and body["cv_file"] == "cv.docx"
    assert not list(db.cv_dir().glob("*.tmp"))


def test_cv_upload_ignores_client_filename():
    c = fresh_client()
    assert upload(c, make_pdf(CV_LINES), "../../evil.pdf").status_code == 200
    assert cv_files() == ["cv.pdf"]
    assert not list(db.cv_dir().glob("evil*")) and not list(db.cv_dir().parent.glob("evil*"))


def add_job(slug, title, description="", company="Acme "):
    job = {"url": "https://example.com/jobs/" + slug, "source": "test", "title": title,
           "company": company, "description": description}
    with contextlib.closing(db.connect()) as conn:
        db.insert_jobs(conn, [job], db.get_settings(conn))
        return conn.execute("SELECT id FROM jobs WHERE url = ?", (job["url"],)).fetchone()[0]


def job_by_id(c, job_id, status="new"):
    return next(j for j in c.get("/api/jobs?status=" + status).get_json() if j["id"] == job_id)


def test_cover_letter_end_to_end():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Jane Doe", "email": "jane@example.com", "phone": "07700 900123",
                                "skills": ["SQL", "Excel", "Python", "Tableau"]})
    r = c.get("/api/jobs/%d/cover-letter" % add_job("cl-1", "Data Analyst", "<p>We use SQL and Python every day.</p>"))
    text = r.get_json()["text"]
    assert r.status_code == 200
    for want in ("Dear Hiring Manager,", "Data Analyst role at Acme.", "SQL and Python", "Jane Doe",
                 "jane@example.com", "07700 900123"):
        assert want in text, want
    assert not any("{%s}" % n in text for n in
                   ("name", "email", "phone", "company", "job_title", "top_skills", "date"))


def test_cover_letter_template_setting():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Jane Doe"})
    path = os.path.join(os.path.dirname(app.__file__), "cover_letter.txt")
    before = open(path, "rb").read()
    url = "/api/jobs/%d/cover-letter" % add_job("cl-2", "Analyst")
    c.put("/api/settings", json={"cover_letter_template": "Hi {company}, {foo} from {name}"})
    assert c.get(url).get_json()["text"] == "Hi Acme, {foo} from Jane Doe"
    c.put("/api/settings", json={"cover_letter_template": "   "})
    assert c.get(url).get_json()["text"].startswith("Dear Hiring Manager,")
    assert open(path, "rb").read() == before


def test_cover_letter_unknown_job_404():
    c = fresh_client()
    r = c.get("/api/jobs/999999/cover-letter")
    assert r.status_code == 404 and r.get_json() == {"error": "Job not found"}


def test_cover_letter_nothing_stored():
    c = fresh_client()
    c.put("/api/profile", json={"name": "Jane Doe", "skills": ["SQL"]})
    job_id = add_job("cl-3", "Analyst", "SQL")

    def state():
        with contextlib.closing(db.connect()) as conn:
            return (tuple(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()),
                    conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0])

    before = state()
    first = c.get("/api/jobs/%d/cover-letter" % job_id).get_json()
    assert c.get("/api/jobs/%d/cover-letter" % job_id).get_json() == first
    assert state() == before


def test_profile_change_rescores_new_only():
    c = fresh_client()
    full = "We use SQL. " + "Reporting work every day. " * 25
    fresh, queued = add_job("rs-1", "Analyst", full), add_job("rs-2", "Analyst", full)
    c.post("/api/jobs/%d/queue" % queued)
    old_new, old_queued = job_by_id(c, fresh), job_by_id(c, queued, "queued")
    c.put("/api/profile", json={"skills": ["SQL"]})
    new_new, new_queued = job_by_id(c, fresh), job_by_id(c, queued, "queued")
    assert new_new["score"] == old_new["score"] + 4
    assert new_new["pros"] == old_new["pros"] + ["Matches 1 of your skills: SQL"]
    assert (new_queued["score"], new_queued["pros"]) == (old_queued["score"], old_queued["pros"])


def test_partial_info_end_to_end():
    c = fresh_client()
    a = add_job("pi-1", "Analyst", "Short alert snippet")
    j = job_by_id(c, a)
    assert j["summary"]["partial_info"] is True and core.PARTIAL_CON in j["cons"] and "Salary not listed" in j["cons"]
    text = "Reporting work every day. " * 24
    with contextlib.closing(db.connect()) as conn:
        db.save_reed_match(conn, a, text, "", None)
    j = job_by_id(c, a)
    assert j["summary"]["partial_info"] is False and core.PARTIAL_CON not in j["cons"] and "Description from Reed" in j["pros"]
    b = add_job("pi-2", "Analyst", "Short alert snippet")
    c.post("/api/jobs/%d/queue" % b)
    with contextlib.closing(db.connect()) as conn:
        db.save_reed_match(conn, b, text, "", None)
    j = job_by_id(c, b, "queued")  # D-13 freeze: stored cons stay, the flag is computed on read
    assert j["summary"]["partial_info"] is False and core.PARTIAL_CON in j["cons"]


def test_paste_description_end_to_end():
    c = fresh_client()
    a = add_job("pd-1", "Analyst", "Short alert snippet")
    before = job_by_id(c, a)
    text = "<p>Full ad.</p><ul><li>Remote role</li></ul><p>" + "You will build weekly reports for the team. " * 20 + "</p>"
    r = c.put("/api/jobs/%d/description" % a, json={"description": text})
    got = r.get_json()
    assert r.status_code == 200 and got["details_status"] == "pasted" and got["status"] == "new"
    assert got["description"].startswith("Full ad.") and "<" not in got["description"]
    assert got["summary"]["partial_info"] is False and core.PARTIAL_CON not in got["cons"]
    assert "Description pasted by you" in got["pros"] and "Fully remote" in got["pros"] and got["score"] > before["score"]
    assert job_by_id(c, a) == got


def test_paste_rejects_bad_input():
    c = fresh_client()
    a = add_job("pd-2", "Analyst", "Short alert snippet")

    def row():
        with contextlib.closing(db.connect()) as conn:
            return tuple(conn.execute("SELECT * FROM jobs WHERE id = ?", (a,)).fetchone())

    before, url = row(), "/api/jobs/%d/description" % a
    for body in ({"description": ""}, {"description": "  \n "}, {"description": 123}, {"text": "hello"},
                 {"description": "<b></b><br>"}):
        r = c.put(url, json=body)
        assert r.status_code == 400 and r.get_json() == {"error": "Paste the job description first"}, body
    r = c.put(url, data="x", content_type="text/plain")
    assert r.status_code == 400 and r.get_json() == {"error": "Paste the job description first"}
    r = c.put(url, json={"description": "a" * 20001})
    assert r.status_code == 400
    assert r.get_json() == {"error": "That description is too long. Keep it under 20000 characters."}
    assert row() == before
    assert c.put(url, json={"description": "a" * 20000}).status_code == 200
    assert len(job_by_id(c, a)["description"]) == 20000
    r = c.put("/api/jobs/999999/description", json={"description": "text"})
    assert r.status_code == 404 and r.get_json() == {"error": "Job not found. It may have been removed from the list."}


def test_paste_local_only():
    c = fresh_client()
    a = add_job("pd-3", "Analyst", "Short alert snippet")
    before = job_by_id(c, a)
    url, body = "/api/jobs/%d/description" % a, {"description": "pasted text"}
    assert c.put(url, json=body, base_url="http://evil.example").status_code == 403
    assert c.put(url, json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert job_by_id(c, a) == before


def test_cv_upload_rescores():
    c = fresh_client()
    job_id = add_job("rs-3", "Analyst", "Excel and SQL")
    assert upload(c, make_pdf(CV_LINES), "me.pdf").status_code == 200
    assert "Matches 2 of your skills: Excel, SQL" in job_by_id(c, job_id)["pros"]


def test_new_jobs_scored_with_profile():
    c = fresh_client()
    c.put("/api/profile", json={"skills": ["SQL"]})
    assert "Matches 1 of your skills: SQL" in job_by_id(c, add_job("rs-4", "Analyst", "SQL needed"))["pros"]


def test_queue_list():
    c = fresh_client()
    assert c.get("/api/queue").status_code == 200 and c.get("/api/queue").get_json() == []
    ids = {st: add_job("q-" + st, "Job " + st) for st in db.STATUSES}
    for st, i in ids.items():
        sql("UPDATE jobs SET status = ?, fill_reason = ?, status_changed_at = ? WHERE id = ?",
            st, "x" if st == "needs_input" else "", "2026-01-02 00:00:00" if st in ("ready", "needs_input") else "2026-01-01 00:00:00", i)
    got = c.get("/api/queue").get_json()
    assert [r["status"] for r in got] == ["queued", "filling", "ready", "needs_input"], got  # ready and needs_input share a time: id order
    assert sorted(ids[s] for s in db.QUEUE_STATUSES) == sorted(r["id"] for r in got)
    for r in got:
        assert set(r) == {"id", "title", "company", "location", "url", "source", "status", "reason", "open"}, r
        assert r["open"] is (r["status"] != "queued")
    assert [r["reason"] for r in got] == ["", "", "", "x"]
    assert c.get("/api/queue").get_json() == got


def test_queue_survives_restart():
    c = fresh_client()
    ids = [add_job("rs-q%d" % n, "Job %d" % n) for n in range(3)]
    for i, st in zip(ids, db.FILL_STATUSES):
        sql("UPDATE jobs SET status = ?, fill_reason = 'x' WHERE id = ?", st, i)
    assert all(r["open"] for r in c.get("/api/queue").get_json())
    with contextlib.closing(db.connect()) as conn:
        assert db.reset_fill(conn) == 3  # what autofill.start runs
    got = c.get("/api/queue").get_json()
    assert sorted(r["id"] for r in got) == sorted(ids) and all(r["status"] == "queued" and not r["open"] and r["reason"] == "" for r in got)


def link(question, options, job_id):
    with contextlib.closing(db.connect()) as conn:
        db.record_unanswered(conn, question, options, job_id)


def queued_jobs(n, tag):
    ids = [add_job("%s-%d" % (tag, i), "Job %d" % i) for i in range(n)]
    for i in ids:
        sql("UPDATE jobs SET status = 'queued' WHERE id = ?", i)
    return ids


def link_rows():
    with contextlib.closing(db.connect()) as conn:
        return {(r[0], r[1]): r[2] for r in conn.execute("SELECT question, job_id, options FROM unanswered_jobs")}


def seen_col(q):
    with contextlib.closing(db.connect()) as conn:
        r = conn.execute("SELECT times_seen FROM unanswered WHERE question = ?", (q,)).fetchone()
    return r[0] if r else None


def test_record_unanswered_options():
    fresh_client()
    q = "do you require visa sponsorship"
    link("Do you require visa sponsorship? *", ["Yes", "No"], 1)
    assert link_rows() == {(q, 1): '["Yes", "No"]'}
    link("Do you require  visa-sponsorship?", None, 1)  # same question, same job: options kept, count unchanged
    assert link_rows() == {(q, 1): '["Yes", "No"]'} and seen_col(q) == 1
    link(q, ["Tier 2"], 1)
    assert link_rows()[(q, 1)] == '["Tier 2"]' and seen_col(q) == 1
    link(q, ["Yes", "No", "Maybe"], 2)
    assert link_rows()[(q, 2)] == '["Yes", "No", "Maybe"]' and link_rows()[(q, 1)] == '["Tier 2"]' and seen_col(q) == 2
    for n, bad in enumerate([None, [], "Yes", ["x"] * 101, ["x" * 201], ["ok", 5], [""]]):
        link("bad options %d" % n, bad, 1)
        assert link_rows()[("bad options %d" % n, 1)] is None, bad
    link("fine options", ["x"] * 100, 1)
    link("fine options 2", ["x" * 200], 1)
    assert link_rows()[("fine options", 1)] is not None and link_rows()[("fine options 2", 1)] is not None
    link("no job", ["Yes"], None)  # counts like Phase 5, links nothing
    link("no job", ["Yes"], None)
    assert ("no job", None) not in link_rows() and seen_col("no job") == 2
    n = len(link_rows())
    link("  ", ["Yes"], 1)
    link("???", ["Yes"], 1)
    assert len(link_rows()) == n and seen_col("") is None


def test_unanswered_options_column():
    path = os.path.join(tempfile.mkdtemp(), "old.db")
    with contextlib.closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE unanswered (id INTEGER PRIMARY KEY, question TEXT NOT NULL UNIQUE,"
                     " times_seen INTEGER NOT NULL DEFAULT 1, last_seen TEXT NOT NULL DEFAULT (datetime('now')))")
        conn.execute("INSERT INTO unanswered (question, times_seen) VALUES ('legacy question', 4)")
    os.environ["JOBHELPER_DB"] = path
    db.init_db()
    db.init_db()
    with contextlib.closing(db.connect()) as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(unanswered_jobs)")]
        assert cols == ["question", "job_id", "options", "seen_at"], cols
        assert [r[1] for r in conn.execute("PRAGMA table_info(unanswered)")] == ["id", "question", "times_seen", "last_seen"]
        assert conn.execute("SELECT times_seen FROM unanswered WHERE question = 'legacy question'").fetchone()[0] == 4
    assert app.app.test_client().get("/api/questions").get_json() == []


def test_questions_list():
    c = fresh_client()
    assert c.get("/api/questions").status_code == 200 and c.get("/api/questions").get_json() == []
    j1, j2, j3 = queued_jobs(3, "ql")
    link("Favourite spreadsheet tool?", None, j1)
    link("Favourite spreadsheet tool?", None, j2)
    link("Alpha question", None, j1)
    link("Beta question", None, j3)
    sql("UPDATE unanswered_jobs SET seen_at = '2026-01-01 10:00:00'")
    sql("UPDATE unanswered_jobs SET seen_at = '2026-01-02 10:00:00' WHERE question = 'beta question'")
    got = c.get("/api/questions").get_json()
    assert got == [{"question": "favourite spreadsheet tool", "times_seen": 2, "options": None},
                   {"question": "beta question", "times_seen": 1, "options": None},
                   {"question": "alpha question", "times_seen": 1, "options": None}], got
    sql("UPDATE unanswered_jobs SET seen_at = '2026-01-02 10:00:00'")  # equal last_seen: question text decides
    assert [q["question"] for q in c.get("/api/questions").get_json()][1:] == ["alpha question", "beta question"]
    assert c.post("/api/jobs/%d/skip" % j2).status_code == 200
    assert c.get("/api/questions").get_json()[0]["times_seen"] == 1
    sql("UPDATE jobs SET status = 'applied' WHERE id = ?", j1)
    sql("UPDATE jobs SET status = 'new' WHERE id = ?", j3)
    assert c.get("/api/questions").get_json() == []

    # a saved answer hides a question only when it maps onto every linked job's own options
    c = fresh_client()
    j1, j2 = queued_jobs(2, "qv")
    visa = "do you require visa sponsorship"
    link(visa, ["Yes", "No"], j1)
    link(visa, ["Yes", "No"], j2)
    assert [q["question"] for q in c.get("/api/questions").get_json()] == [visa]  # seeded blank answer never matches
    assert c.post("/api/answers", json={"question": "Do you need visa sponsorship?", "answer": "No"}).status_code == 201
    assert c.get("/api/questions").get_json() == []
    c = fresh_client()
    j1, j2 = queued_jobs(2, "qw")
    link(visa, ["Yes", "No"], j1)
    link(visa, ["Tier 2 visa", "Skilled Worker visa"], j2)
    r = c.post("/api/questions", json={"question": visa, "answer": "No"})
    assert r.status_code in (200, 201)
    assert c.get("/api/questions").get_json() == [
        {"question": visa, "times_seen": 2, "options": ["Tier 2 visa", "Skilled Worker visa"]}]
    assert c.post("/api/jobs/%d/skip" % j2).status_code == 200
    assert c.get("/api/questions").get_json() == []


def test_questions_post_rules():
    c = fresh_client()
    j1, = queued_jobs(1, "qp")
    q = "favourite spreadsheet tool"
    link(q, None, j1)
    n = len(c.get("/api/answers").get_json())
    for ans in ("", "   "):
        r = c.post("/api/questions", json={"question": q, "answer": ans})
        assert r.status_code == 400 and r.get_json() == {"error": "Type or choose an answer first"}
    r = c.post("/api/questions", json={"question": q})
    assert r.status_code == 400 and "answer is required" in r.get_json()["error"]
    assert c.post("/api/questions", data="not json").status_code == 400
    r = c.post("/api/questions", json={"question": q, "answer": "a" * 301})
    assert r.status_code == 400 and r.get_json()["error"] == "Not saved: longer than 300 characters"
    assert len(c.get("/api/answers").get_json()) == n and seen_col(q) == 1
    assert [x["question"] for x in c.get("/api/questions").get_json()] == [q]
    r = c.post("/api/questions", json={"question": q, "answer": "Excel"})  # no open tabs: still saved
    assert r.status_code == 201
    assert c.get("/api/questions").get_json() == []
    saved = [a for a in c.get("/api/answers").get_json() if a["question"] == q]
    assert len(saved) == 1 and saved[0]["source"] == "profile" and saved[0]["answer"] == "Excel"
    assert c.post("/api/questions", json={"question": q, "answer": "Sheets"}).status_code == 200
    assert c.post("/api/questions", json={"question": q, "answer": "x"},
                  headers={"Origin": "https://evil.example"}).status_code == 403

    # replan runs once per successful save, after the commit, never on a 400
    seen = []

    def recorder():
        with contextlib.closing(db.connect()) as conn:
            seen.append(db.find_answer(conn, "Replan probe"))
    real = app.autofill.replan
    app.autofill.replan = recorder
    try:
        assert c.post("/api/questions", json={"question": "Replan probe", "answer": "Yes"}).status_code == 201
        assert len(seen) == 1 and seen[0] and seen[0]["answer"] == "Yes"
        assert c.post("/api/questions", json={"question": "Replan probe", "answer": " "}).status_code == 400
        assert c.post("/api/answers", json={"question": "x" * 600, "answer": "a"}).status_code == 400
        assert len(seen) == 1
        r = c.post("/api/answers", json={"question": "Replan probe two", "answer": "Maybe"})
        assert r.status_code == 201 and len(seen) == 2
        aid = r.get_json()["id"]
        assert c.put("/api/answers/%d" % aid, json={"answer": "Never"}).status_code == 200 and len(seen) == 3
        assert c.put("/api/answers/%d" % aid, json={}).status_code == 400
        assert c.put("/api/answers/99999", json={"answer": "x"}).status_code == 404 and len(seen) == 3
    finally:
        app.autofill.replan = real


# --- distance scoring (jobs scored against the saved places; nothing here reaches postcodes.io) ---

LONDON_HIT = {"name_1": "London", "name_2": None, "local_type": "City", "region": "London", "latitude": 51.5074, "longitude": -0.1278}
DARTFORD_HIT = {"name_1": "Dartford", "name_2": None, "local_type": "Town", "region": "South East", "latitude": 51.4462, "longitude": 0.2170}  # 15 miles out
HARROW_HIT = {"name_1": "Harrow", "name_2": None, "local_type": "Other Settlement", "region": "London", "latitude": 51.5708, "longitude": -0.3395}  # 10 miles


def save_places(**places):
    with contextlib.closing(db.connect()) as conn:
        for key, hits in places.items():
            db.save_place(conn, key, hits)


def distance_job(slug, where, **extra):
    job = {"url": "https://example.com/jobs/" + slug, "source": "test", "title": "Data Analyst", "company": "Acme", "location": where,
           "salary": "\u00a345,000", "description": "short"}
    job.update(extra)
    with contextlib.closing(db.connect()) as conn:
        db.insert_jobs(conn, [job], db.get_settings(conn))
        return conn.execute("SELECT id FROM jobs WHERE url = ?", (job["url"],)).fetchone()[0]


def distance_client():
    c = fresh_client()
    c.put("/api/settings", json={"career_fields": ["data analyst"], "min_salary": 40000})
    assert c.put("/api/profile", json={"skills": ["SQL"]}).status_code == 200  # a short ad earns the 5 neutral points: 50 + 30 + 15 + 5 = 100
    return c


def test_places_table_exists_and_old_database_gets_it():
    c = fresh_client()
    save_places(dartford=[DARTFORD_HIT])
    sql("DROP TABLE places")  # a database made before this change
    db.init_db()
    save_places(dartford=[DARTFORD_HIT], nowhere=[])
    with contextlib.closing(db.connect()) as conn:
        assert [(r["name"], json.loads(r["hits"])) for r in conn.execute("SELECT * FROM places ORDER BY name")] == [("dartford", [DARTFORD_HIT]), ("nowhere", [])]
        db.save_place(conn, "dartford", [])  # asking again replaces, never duplicates
        assert conn.execute("SELECT COUNT(*) FROM places").fetchone()[0] == 2
    assert c.get("/api/jobs").status_code == 200


def rescore():
    with contextlib.closing(db.connect()) as conn:
        db.rescore_new(conn, db.get_settings(conn))


def test_dartford_job_loses_30_points():
    c = distance_client()
    a = distance_job("d-1", "Dartford, Kent")
    assert job_by_id(c, a)["score"] == 90  # no Location set
    c.put("/api/settings", json={"location": "London"})
    assert job_by_id(c, a)["score"] == 90  # Location set but nothing looked up yet: not known
    save_places(london=[LONDON_HIT], dartford=[DARTFORD_HIT])
    b = distance_job("d-2", "Dartford, Kent")  # a new ad is scored as it arrives
    assert job_by_id(c, b)["score"] == 60 and "15 miles away" in job_by_id(c, b)["cons"]
    assert job_by_id(c, a)["score"] == 90  # an old one waits for the re-score
    rescore()
    assert job_by_id(c, a)["score"] == 60


def test_distance_is_never_stored_or_returned():
    c = distance_client()
    c.put("/api/settings", json={"location": "London"})
    save_places(london=[LONDON_HIT], harrow=[HARROW_HIT])
    a = distance_job("d-3", "Harrow, London")
    got = job_by_id(c, a)
    assert got["score"] == 75 and "10 miles away" in got["cons"] and "miles" not in got and "miles" not in got["summary"]
    with contextlib.closing(db.connect()) as conn:
        assert "miles" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]
        assert "miles" not in conn.execute("SELECT summary FROM jobs WHERE id = ?", (a,)).fetchone()[0]
    assert '"miles"' not in c.get("/api/jobs").get_data(as_text=True)


def test_distance_kept_when_details_are_saved_or_pasted():
    c = distance_client()
    c.put("/api/settings", json={"location": "London"})
    save_places(london=[LONDON_HIT], dartford=[DARTFORD_HIT])
    a = distance_job("d-4", "Dartford")
    assert "15 miles away" in job_by_id(c, a)["cons"]
    with contextlib.closing(db.connect()) as conn:
        db.save_details(conn, a, "Reporting work every day. " * 24, "ok")
    got = job_by_id(c, a)
    assert got["summary"]["partial_info"] is False and "15 miles away" in got["cons"]
    assert c.put("/api/jobs/%d/description" % a, json={"description": "SQL " * 30}).status_code == 200
    assert "15 miles away" in job_by_id(c, a)["cons"]


def test_changing_location_rescores_and_wakes_the_worker():
    c = distance_client()
    leeds = {"name_1": "Leeds", "name_2": None, "local_type": "City", "region": "Yorkshire and The Humber", "latitude": 53.7997, "longitude": -1.5492}
    save_places(london=[LONDON_HIT], leeds=[leeds], dartford=[DARTFORD_HIT])
    a = distance_job("d-5", "Dartford")
    watcher.DETAILS_WAKE.clear()
    for same in ({}, {"location": ""}, {"min_salary": 40000}):  # the form sends every field on every save
        assert c.put("/api/settings", json=same).status_code == 200
        assert not watcher.DETAILS_WAKE.is_set(), same
    assert job_by_id(c, a)["score"] == 90
    assert c.put("/api/settings", json={"location": " London "}).status_code == 200
    assert watcher.DETAILS_WAKE.is_set() and job_by_id(c, a)["score"] == 60
    watcher.DETAILS_WAKE.clear()
    assert c.put("/api/settings", json={"location": "London"}).status_code == 200 and not watcher.DETAILS_WAKE.is_set()
    assert c.put("/api/settings", json={"location": "Leeds"}).status_code == 200 and watcher.DETAILS_WAKE.is_set()
    assert job_by_id(c, a)["score"] == 60 and any("miles away" in x for x in job_by_id(c, a)["cons"])  # about 190 miles from Leeds: still -30
    assert "15 miles away" not in job_by_id(c, a)["cons"]
    assert c.put("/api/settings", json={"location": ""}).status_code == 200 and job_by_id(c, a)["score"] == 90  # no Location: nothing counts
    assert c.put("/api/settings", json={"location": "Nowhere"}).status_code == 200 and job_by_id(c, a)["score"] == 90  # not looked up yet


def test_a_queued_job_keeps_its_score_when_location_changes():
    c = distance_client()
    save_places(london=[LONDON_HIT], dartford=[DARTFORD_HIT])
    a = distance_job("d-6", "Dartford")
    c.post("/api/jobs/%d/queue" % a)
    c.put("/api/settings", json={"location": "London"})
    assert job_by_id(c, a, "queued")["score"] == 90


def test_rescore_reads_each_place_once():
    c = distance_client()
    c.put("/api/settings", json={"location": "London"})
    save_places(london=[LONDON_HIT], dartford=[DARTFORD_HIT], harrow=[HARROW_HIT])
    for n in range(12):
        distance_job("d-r%d" % n, ("Dartford", "Harrow, London", "Dartford, Kent")[n % 3])
    seen = []
    with contextlib.closing(db.connect()) as conn:
        conn.set_trace_callback(seen.append)
        db.rescore_new(conn, db.get_settings(conn))
        asked = [q for q in seen if "FROM places" in q]
    assert len(asked) == 3, asked  # London, Dartford, Harrow: one read each, not one per job


def test_missing_place_order_and_rules():
    c = fresh_client()
    with contextlib.closing(db.connect()) as conn:
        assert db.missing_place(conn, "") == ""  # no Location: nothing is looked up
    distance_job("m-1", "Dartford, Kent")
    distance_job("m-2", "Remote", description="Fully remote role")
    distance_job("m-3", "Harrow")
    distance_job("m-4", "Dartford")  # the same place as m-1
    distance_job("m-5", "")
    gone = distance_job("m-6", "Bath")
    sql("UPDATE jobs SET status = 'dismissed' WHERE id = ?", gone)
    leeds = {"name_1": "Leeds", "name_2": None, "local_type": "City", "region": "Yorkshire and The Humber", "latitude": 53.7997, "longitude": -1.5492}
    with contextlib.closing(db.connect()) as conn:
        asked = []
        while True:
            key = db.missing_place(conn, " Leeds, UK ")
            if not key:
                break
            asked.append(key)
            db.save_place(conn, key, [leeds] if key == "leeds" else [])
        assert asked[0] == "leeds" and sorted(asked[1:]) == ["dartford", "harrow"] and len(asked) == 3  # own place first; no remote, empty, repeat or dismissed
        assert db.missing_place(conn, "Leeds") == ""
        db.save_place(conn, "nowhere", [])  # postcodes.io does not know the person's place: no job's distance can be worked out
        assert db.missing_place(conn, "Nowhere") == "" and db.missing_place(conn, "Nowhere, Kent") == ""
        sql("DELETE FROM places WHERE name = 'harrow'")
        assert db.missing_place(conn, "Leeds") == "harrow" and db.missing_place(conn, "Nowhere") == ""
    assert c.get("/api/jobs").status_code == 200


def test_open_own_opens_a_help_link_in_the_persons_browser():
    c = app.app.test_client()
    opened = []
    real = app.browser.open_own
    app.browser.open_own = opened.append  # a real browser never opens in tests
    try:
        good = "https://myaccount.google.com/signinoptions/twosv"
        r = c.post("/api/open-own", json={"url": good})
        assert r.status_code == 200 and r.get_json() == {"ok": True} and opened == [good]
        for body in ({"url": "javascript:alert(1)"}, {"url": "file:///etc/passwd"}, {"url": 5}, {}):
            r = c.post("/api/open-own", json=body)
            assert r.status_code == 400 and "error" in r.get_json(), body
        r = c.post("/api/open-own", data="not json", content_type="text/plain")
        assert r.status_code == 400 and "error" in r.get_json()
        assert opened == [good]
        assert c.post("/api/open-own", json={"url": good}, headers={"Origin": "https://evil.example"}).status_code == 403
        assert opened == [good]
    finally:
        app.browser.open_own = real


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
