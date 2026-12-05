import contextlib
import os
import sys
import tempfile

os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "boot.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import app  # noqa: E402
import browser  # noqa: E402
import db  # noqa: E402
import watcher  # noqa: E402

STORE = {}  # address -> App Password: stands in for the system credential store
alerts.gmail_password = STORE.get


def fresh():
    os.environ["JOBHELPER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init_db()
    watcher.STATUS.clear()
    STORE.clear()
    browser._signin = None


def client():
    return app.app.test_client()


def setup(c):
    return c.get("/api/setup").get_json()


def step(body, step_id):
    return next(s for s in body["steps"] if s["id"] == step_id)


def raw_set(key, value):
    with contextlib.closing(db.connect()) as conn:
        db.set_raw(conn, key, value)


def raw_get(key):
    with contextlib.closing(db.connect()) as conn:
        return db.get_raw(conn, key)


def test_setup_required_steps():
    fresh()
    c = client()
    r = c.get("/api/setup")
    body = r.get_json()
    assert r.status_code == 200 and set(body) == {"skipped", "browser_found", "gmail_address", "steps"}
    assert [s["id"] for s in body["steps"]] == ["cv", "look", "reed", "gmail", "alerts", "signin", "cover", "answers"]
    assert [s["required"] for s in body["steps"]] == [True] * 4 + [False] * 4
    assert not any(s["done"] for s in body["steps"]) and body["gmail_address"] == ""
    assert step(body, "cv")["missing"] == ["cv", "name", "email", "phone"]
    assert step(body, "look")["missing"] == ["career_fields", "location"]
    db.store_cv(b"%PDF-1.4 test", "pdf")
    c.put("/api/profile", json={"name": "Jane", "email": "jane@example.com"})
    cv = step(setup(c), "cv")
    assert cv["missing"] == ["phone"] and not cv["done"]
    c.put("/api/profile", json={"phone": "07123456789"})
    cv = step(setup(c), "cv")
    assert cv["done"] and cv["missing"] == []
    c.put("/api/settings", json={"career_fields": ["Data Analyst"]})
    look = step(setup(c), "look")
    assert look["missing"] == ["location"] and not look["done"]
    c.put("/api/settings", json={"location": "Leeds"})
    assert step(setup(c), "look")["done"]
    c.put("/api/settings", json={"reed_api_key": "abc123456789"})
    assert step(setup(c), "reed")["done"]
    raw_set("gmail_address", "me@gmail.com")
    body = setup(c)
    assert not step(body, "gmail")["done"] and body["gmail_address"] == ""
    STORE["me@gmail.com"] = "pw"
    body = setup(c)
    assert step(body, "gmail")["done"] and body["gmail_address"] == "me@gmail.com"
    real = browser._executable
    try:
        browser._executable = lambda: "/x/msedge.exe"
        assert setup(c)["browser_found"] is True
        browser._executable = lambda: None
        assert setup(c)["browser_found"] is False
    finally:
        browser._executable = real


def test_setup_skip():
    fresh()
    c = client()
    assert setup(c)["skipped"] is False
    r = c.post("/api/setup/skip")
    assert r.status_code == 200 and r.get_json()["skipped"] is True
    assert setup(c)["skipped"] is True and raw_get("setup_skipped") == "1"
    assert "setup_skipped" not in c.get("/api/settings").get_json()
    assert c.put("/api/settings", json={"setup_skipped": "1"}).status_code == 400


def test_setup_local_only():
    fresh()
    c = client()
    assert c.get("/api/setup", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/setup/skip", base_url="http://evil.example").status_code == 403
    assert raw_get("setup_skipped") is None


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    names = sys.argv[1:]  # optional: run only these tests
    for n in names:
        if n not in [f.__name__ for f in tests]:
            raise SystemExit("Unknown test: %s" % n)
    if names:
        tests = [f for f in tests if f.__name__ in names]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
