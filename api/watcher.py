import logging
import threading
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional

import keyring.errors

import alerts
import core
import db
import sources

log = logging.getLogger("jobhelper.watcher")

# ponytail: one process-wide lock, fine for one process
FETCH_LOCK = threading.Lock()
WAKE = threading.Event()
GMAIL_WAKE = threading.Event()  # Gmail has its own tick, so connecting Gmail must not trigger an API poll
ADZUNA_WAKE = threading.Event()  # so does Adzuna: its free plan is small, and it keeps its own timer in the database
API_SOURCES = ("reed", "remotive")
ALL_SOURCES = API_SOURCES + ("adzuna", "gmail")  # Check now asks Adzuna; the 60-minute poll does not
ADZUNA_MIN_HOURS = 12
ADZUNA_HOURS_PER_SEARCH = 2
ADZUNA_POLL_LIMIT = 20  # searches a day for automatic checks and Check now
ADZUNA_DAY_LIMIT = 30  # all Adzuna calls a day, so a month stays under 930
ADZUNA_RETRY_MINUTES = 60
ADZUNA_COMPANY_MINUTES = 2  # after watched companies change: several picks in a row share one check
FIRST_POLL_DAYS = 7  # D-03: a new connection looks back this far
STATUS = {}  # type: Dict[str, dict]
TICK_SECONDS = 30
SECONDS_PER_MINUTE = 60
RETRY_SECONDS = 300  # a poll with errors is retried this soon, not after a full api_poll_minutes
_thread = None  # type: Optional[threading.Thread]
DETAILS_WAKE = threading.Event()  # set when new jobs arrive so the details worker does not wait out its idle sleep
DETAILS_GAP_SECONDS = 5  # D-11: fixed, one real fetch every 5 seconds
DETAILS_IDLE_SECONDS = 30
EXPIRY_GAP_SECONDS = 1  # a few hundred jobs on the first run; later only those not asked about for 3 days
EXPIRY_BACKOFF_SECONDS = 600  # after a failed answer: offline, a rejected key or a rate limit
_expiry_after = 0.0  # monotonic time before which no source is asked
PLACES_GAP_SECONDS = 0.5  # postcodes.io is free and keyless, so be gentle
PLACES_BACKOFF_SECONDS = 1800  # after a failed answer: offline or a rate limit
_places_after = 0.0  # monotonic time before which postcodes.io is not asked
# the new jobs need re-scoring: a place was saved, or the app has just started (an update may have changed the scoring rules)
_places_dirty = True
_details_thread = None  # type: Optional[threading.Thread]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gmail_account(conn) -> str:
    """The connected address, else "". keyring is only touched once an address row exists."""
    address = db.get_raw(conn, "gmail_address") or ""
    if not address:
        return ""
    try:
        return address if alerts.gmail_password(address) is not None else ""
    except keyring.errors.KeyringError as e:
        log.warning("Credential store unavailable: %s", type(e).__name__)
        return ""


def _gmail_since(conn, today: date) -> date:
    try:
        return date.fromisoformat(db.get_raw(conn, "gmail_last_poll") or "")
    except ValueError:
        return today - timedelta(days=FIRST_POLL_DAYS)


def _gmail_polled(conn, address, today):
    """Called only once the polled jobs are stored. Skipped if the account was changed or disconnected meanwhile,
    so that account keeps its 7-day lookback (D-03)."""
    # ponytail: check-then-write, not one transaction; a reconnect in the microseconds between is not caught
    if db.get_raw(conn, "gmail_address") == address:
        # SINCE is date-granular and the server's timezone may differ: step back a day, URL dedupe absorbs the overlap
        db.set_raw(conn, "gmail_last_poll", (today - timedelta(days=1)).isoformat())


def adzuna_poll_in(conn, wait: timedelta) -> None:
    db.set_raw(conn, "adzuna_next_poll", (datetime.now(timezone.utc) + wait).strftime("%Y-%m-%dT%H:%M:%SZ"))


def _adzuna_fetch(conn, settings, keys, warn):
    companies = settings["watched_companies"][:db.MAX_WATCHED]
    room = ADZUNA_POLL_LIMIT - len(companies)  # companies come first: one search covers every career field, and the person chose them
    fields = settings["career_fields"]
    if len(fields) > room:
        warn("Adzuna searched only the first %d career fields." % room)
        fields = fields[:room]
    searches = len(fields) + len(companies)
    normal = timedelta(hours=max(ADZUNA_MIN_HOURS, ADZUNA_HOURS_PER_SEARCH * searches))
    wait = timedelta(minutes=ADZUNA_RETRY_MINUTES)  # until a search works
    try:
        if not db.adzuna_spend(conn, searches, ADZUNA_DAY_LIMIT, ADZUNA_POLL_LIMIT):
            warn("Today's Adzuna searches are used up. Checking again tomorrow.")
            return []
        jobs = sources.fetch_adzuna(fields, keys, settings["location"], settings["min_salary"], companies)
        wait = normal
        return jobs
    except sources.SourceAuthError:
        wait = normal  # the same key would fail the same way, so no hourly retries
        raise
    finally:  # the timer lives in the database, so a restart does not poll early
        if db.get_settings(conn)["watched_companies"] != settings["watched_companies"]:  # picked while this ran: not searched yet
            wait = min(wait, timedelta(minutes=ADZUNA_COMPANY_MINUTES))
        adzuna_poll_in(conn, wait)


def _sources(conn, settings, names):
    fields = settings["career_fields"]
    if "reed" in names and fields and settings["reed_api_key"]:
        yield "reed", lambda warn: sources.fetch_reed(fields, settings["reed_api_key"], settings["location"], settings["min_salary"]), None
    keys = db.adzuna_keys(conn) if "adzuna" in names else None
    if keys and fields:
        yield "adzuna", lambda warn: _adzuna_fetch(conn, settings, keys, warn), None
    if "remotive" in names and fields:
        yield "remotive", lambda warn: sources.fetch_remotive(fields), None
    if "gmail" in names:  # only then: the API tick never touches keyring
        address = gmail_account(conn)
        if address:
            today = date.today()
            yield ("gmail", lambda warn: alerts.fetch_gmail_alerts(address, _gmail_since(conn, today), warn),
                   lambda: _gmail_polled(conn, address, today))


def run_fetch(conn, settings, names=ALL_SOURCES):
    counts, errors = {}, {}
    for name, call, stored in _sources(conn, settings, names):
        started = _now()
        prev = STATUS.get(name, {})
        warnings = []
        auth = False
        try:
            jobs = call(warnings.append)  # can take minutes; settings may be saved meanwhile
            counts[name] = db.insert_jobs(conn, jobs, db.get_settings(conn))  # so score with the latest
            if stored:
                stored()  # after the insert: a failed insert must not move the Gmail poll window
            if counts[name]:
                DETAILS_WAKE.set()
            error = None
        except sources.SourceError as e:
            error = str(e)
            auth = isinstance(e, sources.SourceAuthError)
            log.warning("%s", error)
        except Exception:
            error = "%s fetch failed unexpectedly (see console)" % name
            log.exception(error)
        if error:
            errors[name] = error
        STATUS[name] = {
            "last_poll": started,
            "ok": error is None,
            "last_ok_at": started if error is None else prev.get("last_ok_at"),
            "error": error or "; ".join(warnings) or None,  # warnings (D-08) never reach errors: that drives the 502 and retry
            "new": counts.get(name, 0),
            "auth": auth,
        }
    return {"new": sum(counts.values()), "by_source": counts, "errors": errors}


def _tick_sources(last, names, minutes_key, wake, needs_fields):
    conn = db.connect()  # own connection: sqlite3 connections belong to their thread
    try:
        settings = db.get_settings(conn)
        interval = settings[minutes_key] * SECONDS_PER_MINUTE
        due = last is None or wake.is_set() or time.monotonic() - last >= interval
        if not due:
            return last
        wake.clear()  # before the fetch, so a save/connect during it triggers another poll
        if needs_fields and not settings["career_fields"]:
            return last
        if not FETCH_LOCK.acquire(blocking=False):
            return None  # manual fetch running: stay due, poll when it ends
        started = time.monotonic()
        try:
            result = run_fetch(conn, settings, names)  # Gmail: quiet no-op when not connected (D-05)
        finally:
            FETCH_LOCK.release()
        if result["errors"]:
            return started - interval + min(RETRY_SECONDS, interval)  # due again in RETRY_SECONDS
        return started
    finally:
        conn.close()


def _tick(last: Optional[float]) -> Optional[float]:
    return _tick_sources(last, API_SOURCES, "api_poll_minutes", WAKE, True)


def _tick_gmail(last: Optional[float]) -> Optional[float]:
    return _tick_sources(last, ("gmail",), "gmail_poll_minutes", GMAIL_WAKE, False)


def _tick_adzuna() -> None:
    with closing(db.connect()) as conn:
        if not ADZUNA_WAKE.is_set() and (db.get_raw(conn, "adzuna_next_poll") or "") > _now():
            return
        ADZUNA_WAKE.clear()  # before the fetch, so a save/connect during it triggers another poll
        if not FETCH_LOCK.acquire(blocking=False):
            ADZUNA_WAKE.set()  # a fetch is running: stay due, poll when it ends
            return
        try:
            run_fetch(conn, db.get_settings(conn), ("adzuna",))  # a quiet no-op until keys and career fields exist
        finally:
            FETCH_LOCK.release()


def _loop():
    last = last_gmail = None
    while True:
        failed = False
        try:
            last = _tick(last)
        except Exception:
            log.exception("Watcher tick failed")
            failed = True
        try:
            last_gmail = _tick_gmail(last_gmail)
        except Exception:
            log.exception("Gmail tick failed")
            failed = True
        try:
            _tick_adzuna()
        except Exception:
            log.exception("Adzuna tick failed")
            failed = True
        if failed:
            time.sleep(TICK_SECONDS)  # not WAKE.wait: a set WAKE would make a persistent failure a busy loop
        else:
            WAKE.wait(TICK_SECONDS)  # ponytail: GMAIL_WAKE and ADZUNA_WAKE are noticed on the next 30-second pass


def _details_step() -> Optional[bool]:
    """None = nothing pending, False = decided with no network, True = fetched (or failed trying)."""
    conn = db.connect()
    try:
        job = db.next_pending(conn)
        if job is None:
            return None
        try:
            settings = db.get_settings(conn)
            plan = core.details_plan(job, settings)
            if plan == "lookup":  # LinkedIn/Indeed: only the Reed API is asked, once (D-01, D-02, D-03)
                key = settings["reed_api_key"]
                if not key:
                    db.save_details(conn, job["id"], "", "blocked")
                    return False
                found = sources.reed_lookup(job, key)
                if found:
                    db.save_reed_match(conn, job["id"], found["text"], found["salary"], found["job_type"])
                else:
                    db.save_details(conn, job["id"], "", "blocked")
                return True
            if plan != "fetch":
                db.save_details(conn, job["id"], "", plan)
                return False
            text, status = sources.fetch_details(job["url"])
            db.save_details(conn, job["id"], text, status)
        except sources.SourceError as e:  # a failed Reed lookup is final (D-03); message only, it never holds the key
            log.warning("%s (job %s)", e, job["id"])
            db.save_details(conn, job["id"], "", "blocked")
        except Exception:  # a bad row is marked blocked so the loop can never spin on it; SystemExit leaves it pending
            log.exception("Details fetch failed for job %s", job["id"])
            db.save_details(conn, job["id"], "", "blocked")
        return True
    finally:
        conn.close()


def _expiry_step() -> bool:
    """Remove jobs known to have closed, then ask about one more; True when a source was asked."""
    global _expiry_after
    with closing(db.connect()) as conn:
        n = db.expire_due(conn)
        if n:
            log.info("Removed %d expired job(s)", n)
        if time.monotonic() < _expiry_after:
            return False
        key = db.get_settings(conn)["reed_api_key"]
        job = db.next_expiry_check(conn, bool(key))
        if job is None:
            return False
        try:
            gone, expires = sources.closing(job, key)
        except sources.SourceError as e:  # message only, it never holds the key
            log.warning("%s (job %s)", e, job["id"])
            _expiry_after = time.monotonic() + EXPIRY_BACKOFF_SECONDS
            gone, expires = False, job["expires_at"]  # counts as checked, so one bad row cannot block the rest
        db.save_expiry(conn, job["id"], gone, expires)
        return True


def _places_step() -> bool:
    """Ask postcodes.io about one place not yet saved (db.missing_place); True when it was asked. Once none is missing, or one
    failed, the new jobs are re-scored with the places saved since. A failure waits PLACES_BACKOFF_SECONDS."""
    global _places_after, _places_dirty
    if time.monotonic() < _places_after:
        return False
    with closing(db.connect()) as conn:
        settings = db.get_settings(conn)
        key = db.missing_place(conn, settings["location"])
        try:
            hits = sources.lookup_place(key) if key else None
        except sources.SourceError as e:  # message only: it holds no key, and never a job
            log.warning("%s", e)
            _places_after = time.monotonic() + PLACES_BACKOFF_SECONDS
            key = ""
        if key:
            db.save_place(conn, key, hits)
            _places_dirty = True
            return True
        if _places_dirty:
            _places_dirty = False
            db.rescore_new(conn, settings)
        return False


def _details_loop():
    while True:
        DETAILS_WAKE.clear()
        try:
            asked = _places_step()  # first: each is a quick answer, and a place changes the scores of many jobs
            worked = None if asked else _details_step()
        except Exception:
            log.exception("Details step failed")
            time.sleep(DETAILS_IDLE_SECONDS)
            continue
        if asked:
            time.sleep(PLACES_GAP_SECONDS)
        elif worked is None:
            try:
                asked = _expiry_step()  # only once no description is waiting
            except Exception:
                log.exception("Expiry step failed")
                asked = False
            if asked:
                time.sleep(EXPIRY_GAP_SECONDS)
            else:
                DETAILS_WAKE.wait(DETAILS_IDLE_SECONDS)
        elif worked:
            time.sleep(DETAILS_GAP_SECONDS)  # only after a real fetch


def start() -> None:
    global _thread, _details_thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, name="watcher", daemon=True)
        _thread.start()
    if _details_thread is None or not _details_thread.is_alive():
        _details_thread = threading.Thread(target=_details_loop, name="details", daemon=True)
        _details_thread.start()


def status() -> dict:
    return {"running": _thread is not None and _thread.is_alive(),
            "fetching": FETCH_LOCK.locked(),
            "sources": dict(STATUS)}
