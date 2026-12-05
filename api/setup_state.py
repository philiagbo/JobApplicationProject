import browser
import db
import watcher


def setup_state(conn) -> dict:
    # The body never carries the Reed key or the App Password: only booleans, names and the Gmail address.
    s = db.get_settings(conn)
    p = db.get_profile(conn)
    address = watcher.gmail_account(conn)
    cv_missing = [n for n, empty in (("cv", not db.cv_file_name()), ("name", not p["name"]),
                                     ("email", not p["email"]), ("phone", not p["phone"])) if empty]
    look_missing = [n for n, empty in (("career_fields", not s["career_fields"]), ("location", not s["location"])) if empty]
    steps = [
        {"id": "cv", "required": True, "done": not cv_missing, "missing": cv_missing},
        {"id": "look", "required": True, "done": not look_missing, "missing": look_missing},
        {"id": "reed", "required": True, "done": bool(s["reed_api_key"]), "warning": False},
        {"id": "gmail", "required": True, "done": bool(address), "warning": False},
        {"id": "alerts", "required": False, "done": False},
        {"id": "signin", "required": False, "done": False},
        {"id": "cover", "required": False, "done": False},
        {"id": "answers", "required": False, "done": False},
    ]
    return {"skipped": db.get_raw(conn, "setup_skipped") == "1", "browser_found": browser._executable() is not None,
            "gmail_address": address, "steps": steps}
