import copy
import json
import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

import core

DEFAULTS = {
    "career_fields": [],
    "known_skills": [],
    "excluded_words": [],
    "min_salary": 0,
    "location": "",
    "watched_companies": [],
    "reed_api_key": "",
    "gmail_poll_minutes": 5,
    "api_poll_minutes": 60,
    "cover_letter_template": "",
    "autofill_tabs": 5,
}
AUTOFILL_TABS_MAX = 10
MAX_WATCHED = 10  # one Adzuna search each, every check
MAX_COMPANY_CHARS = 80  # a company name goes into a web address
MAX_OPTIONS = 100  # page data is untrusted: a form with more choices (or longer ones) falls back to a text box
MAX_OPTION_CHARS = 200

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY,
  url TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  company TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  salary TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '{}',
  score INTEGER NOT NULL DEFAULT 0,
  pros TEXT NOT NULL DEFAULT '[]',
  cons TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'new',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  status_changed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS answers (
  id INTEGER PRIMARY KEY,
  question TEXT NOT NULL UNIQUE,
  answer TEXT NOT NULL,
  field_type TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'learned',
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS unanswered (
  id INTEGER PRIMARY KEY,
  question TEXT NOT NULL UNIQUE,
  times_seen INTEGER NOT NULL DEFAULT 1,
  last_seen TEXT NOT NULL DEFAULT (datetime('now'))
);
-- ponytail: rows for jobs that later leave the queue are never pruned (a few rows per job; list_unanswered filters by
-- job status), prune them if the table ever matters
CREATE TABLE IF NOT EXISTS unanswered_jobs (
  question TEXT NOT NULL,
  job_id INTEGER NOT NULL,
  options TEXT,
  seen_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (question, job_id)
);
-- ponytail: no index; one person's log stays small (a few rows per job); add one on (status, at) if /api/stats gets slow
CREATE TABLE IF NOT EXISTS status_events (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL,
  status TEXT NOT NULL,
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
-- what postcodes.io said about a place (core.place_key), as JSON; [] = it does not know the place, so it is never asked again
CREATE TABLE IF NOT EXISTS places (
  name TEXT PRIMARY KEY,
  hits TEXT NOT NULL
);
"""


def db_path() -> str:
    return os.environ.get("JOBHELPER_DB") or str(Path(__file__).parent / "data" / "jobhelper.db")


def connect() -> sqlite3.Connection:
    path = Path(db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
        if "details_status" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
            with conn:  # D-17: the one definition of the column; legacy rows start 'pending' too
                conn.execute("ALTER TABLE jobs ADD COLUMN details_status TEXT NOT NULL DEFAULT 'pending'")
        if "dedupe_key" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
            with conn:  # one definition of the column, like details_status
                conn.execute("ALTER TABLE jobs ADD COLUMN dedupe_key TEXT")
        if "fill_reason" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
            with conn:  # one definition of the column, like details_status
                conn.execute("ALTER TABLE jobs ADD COLUMN fill_reason TEXT NOT NULL DEFAULT ''")
        for col in ("expires_at", "expiry_checked_at"):
            if col not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
                with conn:  # "" = not known, never checked
                    conn.execute("ALTER TABLE jobs ADD COLUMN %s TEXT NOT NULL DEFAULT ''" % col)
        with conn:
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS jobs_dedupe_key ON jobs(dedupe_key) WHERE dedupe_key IS NOT NULL")
        # ponytail: rechecks unkeyed ID-less-looking indeed/totaljobs rows every start (ID links filtered in SQL); stored duplicates from before 04.1 stay
        # as separate rows, only the oldest is keyed (id order + UPDATE OR IGNORE); never deletes, never touches status
        with conn:
            for r in conn.execute("SELECT id, source, url, title, company FROM jobs WHERE dedupe_key IS NULL"
                                  " AND source IN ('indeed', 'totaljobs') AND url NOT LIKE '%/viewjob%' AND url NOT LIKE '%jobid=%' ORDER BY id").fetchall():
                key = core.dedupe_key(r["title"], r["company"]) if core.idless_alert(r["source"], r["url"]) else None
                if key:
                    conn.execute("UPDATE OR IGNORE jobs SET dedupe_key = ? WHERE id = ?", (key, r["id"]))
        with conn:  # D-02: rows Phase 4 skipped under D-18 get their one Reed lookup; a row skipped for an excluded
            # word is re-skipped by details_plan with no network
            conn.execute("UPDATE jobs SET details_status = 'pending'"
                         " WHERE details_status = 'skipped' AND source IN ('linkedin', 'indeed')")
        if get_raw(conn, "status_events_backfilled") is None:  # 08 D-03: once ever; an emptied log (undo) must not re-fire it
            with conn:  # a job left mid-fill counts as queued because reset_fill runs later in autofill.start
                # (user-approved deviation from D-03, 2026-12-17)
                conn.execute("INSERT INTO status_events (job_id, status, at) SELECT id,"
                             " CASE WHEN status IN ('filling', 'ready', 'needs_input') THEN 'queued' ELSE status END, status_changed_at"
                             " FROM jobs WHERE status IN ('queued', 'filling', 'ready', 'needs_input', 'dismissed', 'applied', 'skipped')"
                             " AND NOT EXISTS (SELECT 1 FROM status_events)")  # a database that already has a log is marked, not filled
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('status_events_backfilled', '1')")
        seed_answers(conn)


def get_settings(conn) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for row in conn.execute("SELECT key, value FROM settings"):
        if row["key"] in DEFAULTS:
            out[row["key"]] = json.loads(row["value"])
    return out


def _clean(key, value, defaults=DEFAULTS):
    default = defaults[key]
    if isinstance(default, list):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError("%s must be a list of strings" % key)
        names = [v.strip() for v in value if v.strip()]
        if key == "watched_companies":
            names = [n for i, n in enumerate(names) if n.lower() not in [m.lower() for m in names[:i]]]  # one of each, as first typed
            if any(len(n) > MAX_COMPANY_CHARS for n in names):
                raise ValueError("Company names can be up to %d characters." % MAX_COMPANY_CHARS)
            if len(names) > MAX_WATCHED:
                raise ValueError("You can watch up to %d companies." % MAX_WATCHED)
        return names
    if isinstance(default, int):
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("%s must be a whole number" % key)
        floor = 0 if key == "min_salary" else 1 if key.endswith("_poll_minutes") or key == "autofill_tabs" else None
        if floor is not None and value < floor:
            raise ValueError("%s must be at least %d" % (key, floor))
        if key == "autofill_tabs" and value > AUTOFILL_TABS_MAX:
            raise ValueError("%s must be at most %d" % (key, AUTOFILL_TABS_MAX))
        return value
    if not isinstance(value, str):
        raise ValueError("%s must be text" % key)
    return value.strip()  # a pasted API key often carries a trailing space or newline


def save_settings(conn, changes) -> None:
    if not isinstance(changes, dict):
        raise ValueError("Settings must be a JSON object")
    for key in changes:
        if key not in DEFAULTS:
            raise ValueError("Unknown setting: %s" % key)
    changes = {k: _clean(k, v) for k, v in changes.items()}
    with conn:
        for key, value in changes.items():
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))


def get_raw(conn, key: str) -> Optional[str]:
    # raw rows (not in DEFAULTS) like the profile row: get_settings never returns them, save_settings rejects them
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_raw(conn, key: str, value: Optional[str]) -> None:
    with conn:
        if value is None:
            conn.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))


def adzuna_keys(conn) -> Optional[Tuple[str, str]]:
    """(Application ID, Application Key), or None unless both are saved. Raw rows, so GET /api/settings can never return them;
    JSON text, because the removed version wrote them that way."""
    keys = tuple(json.loads(get_raw(conn, k) or '""') for k in ("adzuna_app_id", "adzuna_app_key"))
    return keys if all(keys) else None


def adzuna_spend(conn, n: int, limit: int, poll_limit: Optional[int] = None) -> bool:
    """Add n to today's Adzuna call count only if it stays within limit. One write transaction, so two threads cannot both pass.
    poll_limit is for the automatic checks: they also keep a count of their own, so the picker's calls cannot use up the checks."""
    today = date.today().isoformat()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        got = json.loads(get_raw(conn, "adzuna_calls") or "{}")
        if got.get("day") != today:
            got = {"day": today, "n": 0, "polls": 0}
        if got["n"] + n > limit or (poll_limit is not None and got.get("polls", 0) + n > poll_limit):
            return False
        got["n"] += n
        if poll_limit is not None:
            got["polls"] = got.get("polls", 0) + n
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('adzuna_calls', ?)", (json.dumps(got),))
    return True


def save_place(conn, key: str, hits: list) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO places (name, hits) VALUES (?, ?)", (key, json.dumps(hits)))


def placer(conn, settings: dict):
    """job -> a copy of it with "miles" from the person's Location, read from the saved places (core.miles). Each place is read once.
    Only for core.score: the copy is never stored or returned."""
    seen = {}

    def hits(location):
        key = core.place_key(location)
        if key not in seen:
            row = conn.execute("SELECT hits FROM places WHERE name = ?", (key,)).fetchone() if key else None
            seen[key] = json.loads(row[0]) if row else None  # None = not looked up yet
        return seen[key]

    def place(job):
        return dict(job, miles=core.miles(hits(settings["location"]), hits(job.get("location")), job.get("location"), settings["location"]))
    return place


def missing_place(conn, location: str) -> str:
    """The next place to ask postcodes.io about: the person's own, then those of new jobs that are not remote. "" when none,
    and always "" without a Location, or when postcodes.io does not know it (no job's distance could be worked out)."""
    home = core.place_key(location)
    if not home:
        return ""
    row = conn.execute("SELECT hits FROM places WHERE name = ?", (home,)).fetchone()
    if row is None:
        return home
    if not core.exact_hits(json.loads(row[0]), location):
        return ""
    have = {r[0] for r in conn.execute("SELECT name FROM places")}
    for r in conn.execute("SELECT location, summary FROM jobs WHERE status = 'new' ORDER BY score DESC, id DESC"):
        key = core.place_key(r["location"])
        if key and key not in have and json.loads(r["summary"]).get("remote") != "Remote":
            return key
    return ""


def job_dict(row) -> dict:
    d = dict(row)
    for key in ("summary", "pros", "cons"):
        d[key] = json.loads(d[key])
    d["summary"]["partial_info"] = core.is_partial(d)  # computed on read, never stored (D-12)
    return d


def insert_jobs(conn, jobs: List[dict], settings: dict, profile: Optional[dict] = None) -> int:
    if profile is None:
        profile = get_profile(conn)
    new = 0
    place = placer(conn, settings)
    held = {}  # dedupe_key -> location words of each other-source row from the last 30 days
    if any(j["source"] == "adzuna" for j in jobs):
        for r in conn.execute("SELECT title, company, location FROM jobs WHERE source != 'adzuna' AND created_at >= datetime('now', '-30 days')"):
            key = core.dedupe_key(r["title"], r["company"])
            if key:
                held.setdefault(key, []).append(set(core.normalise(r["location"]).split()))
    with conn:
        for job in jobs:
            if job["source"] == "adzuna":
                # ponytail: one-way; an ad stored from Adzuna first and Reed later shows twice
                where = set(core.normalise(job.get("location") or "").split())
                if any(not (words and where) or words & where for words in held.get(core.dedupe_key(job.get("title"), job.get("company")), ())):
                    continue
            summary = core.summarize(job)
            total, pros, cons = core.score(place(dict(job, summary=summary)), settings, profile)
            # ponytail: ID-less alert links dedupe on title+company only, so one role at one company in two towns becomes
            # one row (add location to core.dedupe_key if that bites); an alert job and the same Reed ad are not merged
            key = core.dedupe_key(job.get("title"), job.get("company")) if core.idless_alert(job["source"], job["url"]) else None
            cur = conn.execute(
                "INSERT OR IGNORE INTO jobs (url, source, title, company, location, salary, description,"
                " summary, score, pros, cons, dedupe_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (job["url"], job["source"], job.get("title", ""), job.get("company", ""),
                 job.get("location", ""), job.get("salary", ""), job.get("description", ""),
                 json.dumps(summary), total, json.dumps(pros), json.dumps(cons), key),
            )
            if cur.rowcount == 1:
                new += 1
            if job.get("expires"):  # for a known job too: the date may have moved, and one listed again is open again
                conn.execute("UPDATE jobs SET expires_at = ?, expiry_checked_at = datetime('now') WHERE url = ?", (job["expires"], job["url"]))
                conn.execute("UPDATE jobs SET status = 'new', status_changed_at = datetime('now')"
                             " WHERE url = ? AND status = 'expired' AND expires_at >= date('now', 'localtime')", (job["url"],))
    return new


EXPIRY_RECHECK = "-3 days"  # ads are withdrawn early, so a known date is asked for again
UNCHECKABLE = ("linkedin", "indeed", "adzuna")  # never fetched (D-18), so only their age is known
UNCHECKABLE_AGE = "-30 days"
_MARKS = ", ".join("?" * len(UNCHECKABLE))


def expire_due(conn) -> int:
    """Closed jobs leave Jobs and the Waiting part of the queue. The row stays: it keeps the statistics right and stops the same ad
    coming back as new. A job with an open tab is the person's to finish or skip."""
    # ponytail: 30 days is a guess at how long those sites keep an ad up, so it only clears Jobs, never what the person queued
    with conn:
        return conn.execute(
            "UPDATE jobs SET status = 'expired', status_changed_at = datetime('now') WHERE"
            " (status IN ('new', 'queued') AND expires_at != '' AND expires_at < date('now', 'localtime'))"
            " OR (status = 'new' AND source IN (%s) AND created_at < datetime('now', ?))" % _MARKS, UNCHECKABLE + (UNCHECKABLE_AGE,)).rowcount


def next_expiry_check(conn, with_reed: bool) -> Optional[dict]:
    row = conn.execute("SELECT * FROM jobs WHERE status IN ('new', 'queued') AND source NOT IN (%s, ?)"
                       " AND (expiry_checked_at = '' OR expiry_checked_at < datetime('now', ?))"
                       " ORDER BY status = 'queued' DESC, expiry_checked_at, score DESC LIMIT 1" % _MARKS,
                       UNCHECKABLE + ("" if with_reed else "reed", EXPIRY_RECHECK)).fetchone()
    return job_dict(row) if row else None


def save_expiry(conn, job_id: int, gone: bool, expires: str) -> None:
    with conn:
        conn.execute("UPDATE jobs SET expiry_checked_at = datetime('now'), expires_at = ? WHERE id = ?", (expires, job_id))
        if gone:
            conn.execute("UPDATE jobs SET status = 'expired', status_changed_at = datetime('now') WHERE id = ? AND status IN ('new', 'queued')",
                         (job_id,))


def expired_from_queue(conn) -> List[dict]:
    """What the person had queued and lost to expiry in the last 7 days, newest first."""
    rows = conn.execute("SELECT id, title, company FROM jobs WHERE status = 'expired' AND status_changed_at >= datetime('now', '-7 days')"
                        " AND EXISTS (SELECT 1 FROM status_events e WHERE e.job_id = jobs.id AND e.status = 'queued')"
                        " ORDER BY status_changed_at DESC, id DESC")
    return [dict(r) for r in rows]


def get_job(conn, job_id: int) -> dict:
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise KeyError(job_id)
    return job_dict(row)


def list_jobs(conn, status: str = "new") -> List[dict]:
    rows = conn.execute("SELECT * FROM jobs WHERE status = ? ORDER BY score DESC, id DESC", (status,))
    return [job_dict(r) for r in rows]


STAT_STATUSES = ("queued", "dismissed", "applied")  # skipped is logged (undo needs it) but not shown
WEEK = "datetime('now', '-7 days')"
STRONG_SCORE = 90  # the Dashboard's "strong match"


def stats(conn) -> dict:
    """This week (the last 7 days) against last week (the 7 before). Found counts jobs.created_at; the rest count
    status_events, so a job queued then applied counts once in each (08 D-01, D-04). waiting is now, not a week (D-17)."""
    this = {k: {"total": 0, "by_source": {}} for k in ("found",) + STAT_STATUSES}
    last = {k: {"total": 0, "by_source": {}} for k in ("found",) + STAT_STATUSES}

    def split(key, sql, *args):
        for source, n_this, n_last in conn.execute(sql % (WEEK, WEEK), args):
            for week, n in ((this, n_this), (last, n_last)):
                if n:
                    week[key]["by_source"][source] = n
                    week[key]["total"] += n

    split("found", "SELECT source, SUM(created_at >= %s), SUM(created_at < %s) FROM jobs"
          " WHERE created_at >= datetime('now', '-14 days') GROUP BY source")
    for status in STAT_STATUSES:
        split(status, "SELECT j.source, SUM(e.at >= %s), SUM(e.at < %s) FROM status_events e JOIN jobs j ON j.id = e.job_id"
              " WHERE e.status = ? AND e.at >= datetime('now', '-14 days') GROUP BY j.source", status)
    row = conn.execute("SELECT AVG(CASE WHEN e.at >= %s THEN j.score END), AVG(CASE WHEN e.at < %s THEN j.score END)"
                       " FROM status_events e JOIN jobs j ON j.id = e.job_id"
                       " WHERE e.status = 'applied' AND e.at >= datetime('now', '-14 days')" % (WEEK, WEEK)).fetchone()
    this["avg_score"], last["avg_score"] = row[0], row[1]
    scores = dict(conn.execute("SELECT source, AVG(score) FROM jobs WHERE created_at >= %s GROUP BY source" % WEEK).fetchall())
    strong = conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'new' AND score >= ?", (STRONG_SCORE,)).fetchone()[0]
    queued, oldest = conn.execute("SELECT COUNT(*), CAST(julianday('now') - julianday(MIN(status_changed_at)) AS INTEGER)"
                                  " FROM jobs WHERE status IN (%s)" % ",".join("?" * len(QUEUE_STATUSES)), QUEUE_STATUSES).fetchone()
    return {"days": 7, "this_week": this, "last_week": last, "found_scores": scores,
            "waiting": {"strong": strong, "strong_score": STRONG_SCORE, "queue": queued, "queue_days": oldest}}


def rescore_new(conn, settings: dict, profile: Optional[dict] = None) -> None:
    if profile is None:
        profile = get_profile(conn)
    place = placer(conn, settings)
    with conn:
        for row in conn.execute("SELECT * FROM jobs WHERE status = 'new'").fetchall():
            total, pros, cons = core.score(place(job_dict(row)), settings, profile)
            conn.execute("UPDATE jobs SET score = ?, pros = ?, cons = ? WHERE id = ?",
                         (total, json.dumps(pros), json.dumps(cons), row["id"]))


# "reed": description copied from a matched Reed ad (D-05); "pasted": the person pasted it and nothing automatic
# may overwrite it (D-06, written by 04.1-03). The one representation of where a description came from.
DETAILS_STATUSES = ("pending", "ok", "blocked", "skipped", "reed", "pasted")
WORKER_STATUSES = ("ok", "blocked", "skipped")  # what save_details accepts; the others have their own writers


def next_pending(conn) -> Optional[dict]:
    row = conn.execute("SELECT * FROM jobs WHERE details_status = 'pending' AND status NOT IN ('dismissed', 'expired')"
                       " ORDER BY score DESC, id DESC LIMIT 1").fetchone()
    return job_dict(row) if row else None


def save_details(conn, job_id: int, text: str, status: str) -> None:
    if status not in WORKER_STATUSES:
        raise ValueError("Unknown details status: %s" % status)
    with conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return
        # a paste always wins (D-06): a fetch that finishes after a paste writes nothing
        if not (status == "ok" and len(text) > len(core.plain_text(row["description"]))):
            conn.execute("UPDATE jobs SET details_status = ? WHERE id = ? AND details_status != 'pasted'", (status, job_id))
            return
        _rewrite(conn, row, "description = ?, details_status = ?", (text, status), " AND details_status != 'pasted'",
                 description=text)


def paste_description(conn, job_id: int, text: str) -> dict:
    """D-06/D-07: the person's text replaces any description and re-scores the job whatever its status."""
    with conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(job_id)
        _rewrite(conn, row, "description = ?, details_status = 'pasted'", (text,), description=text,
                 details_status="pasted", any_status=True)
    return get_job(conn, job_id)


def save_reed_match(conn, job_id: int, text: str, salary: str = "", job_type: Optional[str] = None) -> None:
    with conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return
        new_salary = row["salary"] or salary  # D-05: Reed fills only what the alert left empty
        # a paste always wins; the url and Reed's link are never written
        _rewrite(conn, row, "description = ?, salary = ?, details_status = 'reed'", (text, new_salary),
                 " AND details_status != 'pasted'", description=text, details_status="reed", salary=new_salary,
                 job_type=job_type)


def _rewrite(conn, row, set_sql: str, args: tuple, guard: str = "", job_type: Optional[str] = None,
             any_status: bool = False, **changes) -> None:
    """Write new job columns, then re-summarise and re-score if that update hit the row (and the job is still new,
    unless any_status)."""
    old = json.loads(row["summary"])  # source hints (Remotive "Remote") are not columns; keep them (Pitfall 3)
    job = dict(job_dict(row), job_type=old.get("job_type") or job_type, remote=old.get("remote"), **changes)
    summary = core.summarize(job)
    settings = get_settings(conn)
    total, pros, cons = core.score(placer(conn, settings)(dict(job, summary=summary)), settings, get_profile(conn))
    cur = conn.execute("UPDATE jobs SET %s WHERE id = ?%s" % (set_sql, guard), args + (row["id"],))
    if cur.rowcount == 1:
        # same statement checks status, so a dismiss/queue racing this save never gets re-scored (D-13)
        conn.execute("UPDATE jobs SET summary = ?, score = ?, pros = ?, cons = ? WHERE id = ?"
                     + ("" if any_status else " AND status = 'new'"),
                     (json.dumps(summary), total, json.dumps(pros), json.dumps(cons), row["id"]))


FILL_STATUSES = ("filling", "ready", "needs_input")
QUEUE_STATUSES = ("queued",) + FILL_STATUSES  # the Apply queue: Waiting, or a tab was opened
STATUSES = ("new", "dismissed", "queued", "filling", "ready", "needs_input", "applied", "skipped", "expired")
TRANSITIONS = {
    "dismiss": (("new",), "dismissed"),
    "queue": (("new",), "queued"),
    "undo": (("dismissed", "queued"), "new"),
    "skip": (QUEUE_STATUSES, "skipped"),
    "applied": (QUEUE_STATUSES, "applied"),  # also from Waiting: the person may have applied elsewhere
}


def _log_status(conn, job_id: int) -> None:
    """08 D-01: copy the job's new status and time into the log; the caller holds the transaction."""
    conn.execute("INSERT INTO status_events (job_id, status, at) SELECT id, status, status_changed_at FROM jobs WHERE id = ?",
                 (job_id,))


def set_status(conn, job_id: int, action: str) -> dict:
    allowed, to = TRANSITIONS[action]
    if action == "undo":
        row = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is not None and row["status"] == "skipped":
            allowed, to = ("skipped",), "queued"  # 06 D-16: back to Waiting, its tab stays closed
    with conn:
        cur = conn.execute(
            "UPDATE jobs SET status = ?, status_changed_at = datetime('now') WHERE id = ? AND status IN (%s)"
            % ",".join("?" * len(allowed)),
            (to, job_id) + allowed,
        )
        if cur.rowcount == 1 and action == "undo":  # 08 D-02: the newest event in `allowed` is the one being undone
            conn.execute("DELETE FROM status_events WHERE id = (SELECT id FROM status_events WHERE job_id = ? AND status IN (%s)"
                         " ORDER BY id DESC LIMIT 1)" % ",".join("?" * len(allowed)), (job_id,) + allowed)
        elif cur.rowcount == 1:
            _log_status(conn, job_id)
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise KeyError(job_id)
    if cur.rowcount != 1:
        raise ValueError("Cannot %s a job that is %s" % ("mark as applied" if action == "applied" else action, row["status"]))
    return job_dict(row)


def list_queue(conn) -> List[dict]:
    """The Apply queue, oldest first; claiming keeps status_changed_at, so a job never jumps when its tab opens.
    open = a tab was opened (every status but queued)."""
    rows = conn.execute("SELECT id, title, company, location, url, source, status, fill_reason FROM jobs WHERE status IN (%s)"
                        " ORDER BY status_changed_at, id" % ",".join("?" * len(QUEUE_STATUSES)), QUEUE_STATUSES)
    return [{"id": r["id"], "title": r["title"], "company": r["company"], "location": r["location"], "url": r["url"],
             "source": r["source"], "status": r["status"], "reason": r["fill_reason"], "open": r["status"] != "queued"} for r in rows]


def claim_job(conn, job_id: int) -> Optional[dict]:
    """One guarded UPDATE to filling; None when the job left the queue meanwhile (an undo or skip won the race). It accepts
    the fill statuses too, so a needs_input job with no tab can be continued. status_changed_at is kept."""
    with conn:
        cur = conn.execute("UPDATE jobs SET status = 'filling', fill_reason = '' WHERE id = ? AND status IN (%s)"
                           % ",".join("?" * len(QUEUE_STATUSES)), (job_id,) + QUEUE_STATUSES)
    return get_job(conn, job_id) if cur.rowcount == 1 else None


def fill_set(conn, job_id: int, to: str, reason: str = "") -> bool:
    """The worker's one status write; False when the row is no longer filling, ready or needs_input."""
    if to not in ("queued", "ready", "needs_input", "applied"):
        raise ValueError("Unknown fill status: %s" % to)
    with conn:
        cur = conn.execute(
            "UPDATE jobs SET status = ?, fill_reason = ?%s WHERE id = ? AND status IN (%s)"
            % (", status_changed_at = datetime('now')" if to == "applied" else "", ",".join("?" * len(FILL_STATUSES))),
            (to, reason if to == "needs_input" else "", job_id) + FILL_STATUSES)
        if cur.rowcount == 1 and to == "applied":  # 08 D-01: only the person-visible outcome is logged, not tab moves
            _log_status(conn, job_id)
    return cur.rowcount == 1


def reset_fill(conn) -> int:
    """06 D-03: jobs left mid-fill by a closed app go back to queued (Waiting); status_changed_at is kept."""
    with conn:
        return conn.execute("UPDATE jobs SET status = 'queued', fill_reason = '' WHERE status IN (%s)"
                            % ",".join("?" * len(FILL_STATUSES)), FILL_STATUSES).rowcount


# --- saved answers ----------------------------------------------------------

_OPT_OUT = "Prefer not to say"
# Wording is a guess at common ATS phrasing so fuzzy hits are likelier (RESEARCH Pattern 9); empty = person fills in.
SEED_QUESTIONS = [
    ("Address line 1", ""),
    ("Address line 2", ""),
    ("City or town", ""),
    ("Postcode", ""),
    ("Do you have the right to work in the UK?", ""),
    ("Do you require visa sponsorship?", ""),
    ("What is your notice period?", ""),
    ("When can you start?", ""),
    ("What are your salary expectations?", ""),
    ("Are you willing to relocate?", ""),
    ("Do you have a full UK driving licence?", ""),
    ("What is your highest qualification?", ""),
    ("Portfolio or website URL", ""),
    ("How did you hear about this job?", ""),
    ("What is your gender?", _OPT_OUT),
    ("What is your ethnicity?", _OPT_OUT),
    ("Do you have a disability?", _OPT_OUT),
    ("What is your sexual orientation?", _OPT_OUT),
    ("What is your religion or belief?", _OPT_OUT),
]  # type: List[Tuple[str, str]]


def seed_answers(conn) -> None:
    with conn:  # OR IGNORE on the UNIQUE question: seeding never overwrites what the person typed
        conn.executemany("INSERT OR IGNORE INTO answers (question, answer, source) VALUES (?, ?, 'profile')",
                         [(core.normalise(q), a) for q, a in SEED_QUESTIONS])
        conn.execute("DELETE FROM answers WHERE question = 'what is your address' AND TRIM(answer) = ''")  # replaced by the four parts
        for part in core.ADDRESS_PARTS:  # rows learned under form wording ("city", "zip postal code") move into the part
            target = conn.execute("SELECT id, answer FROM answers WHERE question = ?", (part,)).fetchone()
            olds = conn.execute("SELECT id, answer FROM answers WHERE question IN (%s) ORDER BY updated_at DESC, id DESC"
                                % ",".join("?" * len(core.ANSWER_ALIASES[part])), core.ANSWER_ALIASES[part]).fetchall()
            answer = target["answer"]
            for old in olds:  # newest first; text that differs from the part stays, so nothing typed is lost
                if not answer.strip() and old["answer"].strip():
                    answer = old["answer"]
                    conn.execute("UPDATE answers SET answer = ?, updated_at = datetime('now') WHERE id = ?", (answer, target["id"]))
                if not old["answer"].strip() or old["answer"] == answer:
                    conn.execute("DELETE FROM answers WHERE id = ?", (old["id"],))


_YES_NO_SEEDS = {core.normalise(q) for q in ("Do you have the right to work in the UK?", "Do you require visa sponsorship?",
                                             "Are you willing to relocate?", "Do you have a full UK driving licence?")}
_SEEDS = {core.normalise(q) for q, _ in SEED_QUESTIONS}
_YES_NO_STARTS = ("do", "does", "did", "are", "is", "have", "has", "can", "will", "would")


def _row(row) -> dict:
    """An answers row as a dict plus yes_no (computed, never stored): true when the Profile page offers Yes/No choices."""
    out = dict(row)
    q = out["question"]
    out["yes_no"] = (q in _YES_NO_SEEDS if q in _SEEDS
                     else out["answer"].strip().lower() in ("yes", "no") and q.split(" ")[0] in _YES_NO_STARTS)
    return out


def list_answers(conn) -> List[dict]:
    return [_row(r) for r in conn.execute("SELECT * FROM answers ORDER BY id")]


def check_answer_body(body, partial: bool) -> dict:
    if not isinstance(body, dict):
        raise ValueError("Answer must be a JSON object")
    for key, value in body.items():
        if key not in ("question", "answer", "field_type", "company"):
            raise ValueError("Unknown answer field: %s" % key)
        if not isinstance(value, str):
            raise ValueError("%s must be text" % key)
    if not partial:
        for key in ("question", "answer"):
            if key not in body:
                raise ValueError("%s is required" % key)
    return body


def _check_question(question: str) -> str:
    q = core.normalise(question)
    if not q:
        raise ValueError("question is required")
    if len(q) > core.MAX_QUESTION_CHARS:
        raise ValueError("question is longer than %d characters" % core.MAX_QUESTION_CHARS)
    return q


def save_answer(conn, question: str, answer: str, field_type: str = "", source: str = "learned",
                company: str = "") -> Tuple[dict, bool]:
    asked = _check_question(question)
    q = core.canonical_question(asked)  # "City*" in a form updates the Profile's "city or town"
    if (reason := core.answer_block_reason(question, answer, company)):
        raise ValueError("Not saved: " + reason)
    with conn:
        existed = conn.execute("SELECT 1 FROM answers WHERE question = ?", (q,)).fetchone() is not None
        # one statement, so two simultaneous saves of a question cannot make two rows; last write wins
        conn.execute(
            "INSERT INTO answers (question, answer, field_type, source) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(question) DO UPDATE SET answer = excluded.answer,"
            " field_type = COALESCE(NULLIF(excluded.field_type, ''), answers.field_type),"
            " updated_at = datetime('now')",
            (q, answer.strip(), field_type, source))
        conn.execute("DELETE FROM unanswered WHERE question IN (?, ?)", (asked, q))
        row = conn.execute("SELECT * FROM answers WHERE question = ?", (q,)).fetchone()
    return _row(row), not existed


def update_answer(conn, answer_id: int, changes: dict) -> dict:
    if not any(k in changes for k in ("question", "answer", "field_type")):
        raise ValueError("Nothing to change")
    row = conn.execute("SELECT * FROM answers WHERE id = ?", (answer_id,)).fetchone()
    if row is None:
        raise KeyError(answer_id)
    question = changes.get("question", row["question"])
    answer = changes.get("answer", row["answer"])
    asked = _check_question(question)
    q = core.canonical_question(asked) if "question" in changes else asked  # editing a kept old alias row must not rename it
    if (reason := core.answer_block_reason(question, answer, changes.get("company", ""))):
        raise ValueError("Not saved: " + reason)
    with conn:  # a rename onto another row's question raises sqlite3.IntegrityError
        conn.execute("UPDATE answers SET question = ?, answer = ?, field_type = ?, updated_at = datetime('now')"
                     " WHERE id = ?", (q, answer.strip(), changes.get("field_type", row["field_type"]), answer_id))
        conn.execute("DELETE FROM unanswered WHERE question IN (?, ?)", (asked, q))
        return _row(conn.execute("SELECT * FROM answers WHERE id = ?", (answer_id,)).fetchone())


def record_unanswered(conn, question: str, options=None, job_id: Optional[int] = None) -> None:
    q = core.normalise(question)[:core.MAX_QUESTION_CHARS]
    if not q:
        return
    ok = (isinstance(options, list) and 1 <= len(options) <= MAX_OPTIONS
          and all(isinstance(o, str) and 1 <= len(o) <= MAX_OPTION_CHARS for o in options))
    opts = json.dumps(options) if ok and job_id is not None else None
    with conn:
        new = True
        if job_id is not None:
            if conn.execute("SELECT 1 FROM unanswered_jobs WHERE question = ? AND job_id = ?", (q, job_id)).fetchone():
                new = False
                conn.execute("UPDATE unanswered_jobs SET seen_at = datetime('now'), options = COALESCE(?, options)"
                             " WHERE question = ? AND job_id = ?", (opts, q, job_id))
            else:
                conn.execute("INSERT INTO unanswered_jobs (question, job_id, options) VALUES (?, ?, ?)", (q, job_id, opts))
        conn.execute("INSERT INTO unanswered (question) VALUES (?) ON CONFLICT(question) DO UPDATE SET"
                     " times_seen = times_seen + ?, last_seen = datetime('now')", (q, 1 if new else 0))


def list_unanswered(conn) -> List[dict]:
    """Unique questions asked by queued jobs. A link counts as answered when a saved answer maps onto that job's own options."""
    answers = list_answers(conn)
    by_q = {}  # type: dict
    for r in conn.execute("SELECT l.question, l.options, l.seen_at FROM unanswered_jobs l JOIN jobs j ON j.id = l.job_id"
                          " AND j.status IN (%s)" % ",".join("?" * len(QUEUE_STATUSES)), QUEUE_STATUSES):
        opts = json.loads(r["options"]) if r["options"] else None
        by_q.setdefault(r["question"], []).append((r["seen_at"], opts, core.find_answer(r["question"], answers, opts) is None))
    out = []
    for q, links in by_q.items():
        missing = [l for l in links if l[2]]
        if missing:
            latest = max(missing, key=lambda l: l[0])
            out.append((len(links), max(l[0] for l in links), q, latest[1]))
    out.sort(key=lambda t: t[2])  # stable passes: question, then last_seen descending, then count descending
    out.sort(key=lambda t: t[1], reverse=True)
    out.sort(key=lambda t: t[0], reverse=True)
    return [{"question": q, "times_seen": n, "options": o} for n, _, q, o in out]


def delete_answer(conn, answer_id: int) -> None:
    with conn:
        if conn.execute("DELETE FROM answers WHERE id = ?", (answer_id,)).rowcount == 0:
            raise KeyError(answer_id)


def find_answer(conn, label: str, options: Optional[List[str]] = None) -> Optional[dict]:
    return core.find_answer(label, list_answers(conn), options)


# --- profile and stored CV --------------------------------------------------

PROFILE_DEFAULTS = {"name": "", "email": "", "phone": "", "linkedin": "", "skills": []}


DEFAULT_COVER_LETTER = Path(__file__).parent / "cover_letter.txt"  # read-only default (D-15)


def cover_letter_text(conn, job: dict) -> str:
    """The one place the cover letter is built: the route and the autofill both call it."""
    template = get_settings(conn)["cover_letter_template"]
    if not template.strip():
        template = DEFAULT_COVER_LETTER.read_text(encoding="utf-8")  # Windows defaults to cp1252
    return core.cover_letter(get_profile(conn), job, template)


def get_profile(conn) -> dict:
    out = copy.deepcopy(PROFILE_DEFAULTS)
    row = conn.execute("SELECT value FROM settings WHERE key = 'profile'").fetchone()
    if row:
        out.update({k: v for k, v in json.loads(row["value"]).items() if k in PROFILE_DEFAULTS})
    return out


def save_profile(conn, changes) -> dict:
    if not isinstance(changes, dict):
        raise ValueError("Profile must be a JSON object")
    for key in changes:
        if key not in PROFILE_DEFAULTS:
            raise ValueError("Unknown profile field: %s" % key)
    merged = dict(get_profile(conn), **{k: _clean(k, v, PROFILE_DEFAULTS) for k, v in changes.items()})
    merged["skills"] = core.dedupe_skills(merged["skills"])
    with conn:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('profile', ?)", (json.dumps(merged),))
    return merged


def cv_dir() -> Path:
    return Path(db_path()).parent


def cv_file_name() -> str:
    return next((n for n in ("cv.pdf", "cv.docx") if (cv_dir() / n).is_file()), "")


def store_cv(data: bytes, ext: str) -> None:
    """Keep one CV under a fixed name (D-03); the name never comes from the client."""
    d = cv_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / ("cv." + ext + ".tmp")
    tmp.write_bytes(data)
    os.replace(str(tmp), str(d / ("cv." + ext)))  # atomic: an interrupted upload never leaves half a file
    for other in ("pdf", "docx"):
        if other != ext:
            (d / ("cv." + other)).unlink(missing_ok=True)
