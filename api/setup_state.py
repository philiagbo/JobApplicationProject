import browser
import core
import db
import watcher

# the jobs.source values alerts.alert_job writes
BOARDS = ("linkedin", "indeed", "cv-library", "totaljobs")


def rejected(source, present) -> bool:
    # STATUS is replaced wholesale by the next poll, so a fixed key or a reconnect clears the warning on its own
    return bool(present and (watcher.STATUS.get(source) or {}).get("auth"))


def setup_state(conn) -> dict:
    # The body never carries the Reed key, the Adzuna keys or the App Password: only booleans, names and the Gmail address.
    s = db.get_settings(conn)
    p = db.get_profile(conn)
    address = watcher.gmail_account(conn)
    adzuna = db.adzuna_keys(conn)
    cv_missing = [n for n, empty in (("cv", not db.cv_file_name()), ("name", not p["name"]), ("email", not p["email"])) if empty]
    look_missing = [n for n, empty in (("career_fields", not s["career_fields"]), ("location", not s["location"])) if empty]
    found = {r[0] for r in conn.execute("SELECT DISTINCT source FROM jobs WHERE source IN (?, ?, ?, ?)", BOARDS)}
    boards = {b: b in found for b in BOARDS}
    # ponytail: the sign-in flag is written by the next setup read after the window closes, so closing it and quitting
    # the app before any read loses it; upgrade: a close hook on the browser thread (no wait-thread: FakeProc only has poll()).
    if browser._signin is not None and not browser._plain and not browser.signin_open():
        db.set_raw(conn, "google_signin_done", "1")
    seeded = {core.normalise(q): a for q, a in db.SEED_QUESTIONS}
    steps = [
        {"id": "cv", "required": True, "done": not cv_missing, "missing": cv_missing},
        {"id": "look", "required": True, "done": not look_missing, "missing": look_missing},
        # ponytail: Reed is optional until everyone has a key; set required back to True to make it a must again
        {"id": "reed", "required": False, "done": bool(s["reed_api_key"]), "warning": rejected("reed", s["reed_api_key"])},
        {"id": "adzuna", "required": False, "done": bool(adzuna), "warning": rejected("adzuna", adzuna)},
        {"id": "gmail", "required": True, "done": bool(address), "warning": rejected("gmail", address)},
        {"id": "alerts", "required": False, "done": any(boards.values()), "boards": boards},
        {"id": "signin", "required": False, "done": db.get_raw(conn, "google_signin_done") == "1"},
        {"id": "cover", "required": False, "done": bool(s["cover_letter_template"].strip())},
        {"id": "answers", "required": False,
         "done": any(r["answer"] and r["answer"] != seeded.get(r["question"]) for r in db.list_answers(conn))},
    ]
    return {"skipped": db.get_raw(conn, "setup_skipped") == "1", "browser_found": browser._executable() is not None,
            "gmail_address": address, "steps": steps}
