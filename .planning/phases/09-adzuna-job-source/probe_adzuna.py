"""One-off check of 09-SPEC "Still to confirm with a real key". About 6 Adzuna calls, a few seconds. Saves nothing, never prints the keys.
Run from the project folder: .venv/bin/python .planning/phases/09-adzuna-job-source/probe_adzuna.py"""
import getpass
import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlencode, urlsplit

BASE = "https://api.adzuna.com/v1/api/jobs/gb/"


def call(path, **params):
    query = urlencode(dict(params, app_id=app_id, app_key=app_key))
    req = urllib.request.Request(BASE + path + "?" + query, headers={"User-Agent": "JobHelper/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def paths(data):
    return {str(r["id"]): urlsplit(r["redirect_url"]).path for r in data["results"]}


app_id = getpass.getpass("Application ID (hidden): ").strip()
app_key = getpass.getpass("Application Key (hidden): ").strip()
field = input("A job title to search [Data Analyst]: ").strip() or "Data Analyst"
try:
    print("1. ID is 8 hex: %s, key is 32 hex: %s" % (bool(re.fullmatch("[0-9a-f]{8}", app_id)), bool(re.fullmatch("[0-9a-f]{32}", app_key))))
    first = call("search/1", what=field, results_per_page=50, sort_by="date", max_days_old=30)
    second = call("search/1", what=field, results_per_page=50, sort_by="date", max_days_old=30)
    jobs = first["results"]
    print("   %s jobs found, longest description %d characters" % (first.get("count"), max([len(j.get("description") or "") for j in jobs] or [0])))
    if jobs:
        u = urlsplit(jobs[0]["redirect_url"])
        print("2. Open this in your browser, it should show a job: %s://%s%s" % (u.scheme, u.netloc, u.path))
    a, b = paths(first), paths(second)
    both = set(a) & set(b)
    print("3. Same link for %d of %d repeated ads" % (sum(a[i] == b[i] for i in both), len(both)))
    top = call("top_companies", what=field).get("leaderboard") or []
    print("5. Top companies: %s" % json.dumps([{k: c.get(k) for k in ("display_name", "canonical_name", "count")} for c in top[:8]], ensure_ascii=False))
    for key in ("canonical_name", "display_name"):
        if top and top[0].get(key):
            print("4. company=%s (%s) gives %s jobs" % (top[0][key], key, call("search/1", company=top[0][key], results_per_page=1).get("count")))
except urllib.error.HTTPError as e:
    print("Adzuna answered %d. 401 means the ID or key is wrong." % e.code)
except (OSError, ValueError, KeyError, TypeError) as e:
    print("Failed: %s %s" % (type(e).__name__, e))
