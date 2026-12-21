"""One-off check of 09-SPEC "Still to confirm with a real key". About 6 Adzuna calls, a few seconds. Saves nothing, never prints the keys.
Run from the project folder: .venv/bin/python .planning/phases/09-adzuna-job-source/probe_adzuna.py"""
import getpass
import json
import re
import urllib.error
import urllib.request
import webbrowser
from urllib.parse import parse_qsl, urlencode, urlsplit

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
        url = jobs[0]["redirect_url"]
        u = urlsplit(url)
        params = parse_qsl(u.query, keep_blank_values=True)
        again = {str(r["id"]): r["redirect_url"] for r in second["results"]}.get(str(jobs[0]["id"]))
        then = dict(parse_qsl(urlsplit(again).query, keep_blank_values=True)) if again else {}
        print("2. Link path: %s" % re.sub("[0-9]+", "N", u.path))
        for k, v in params:
            print("   part %s: holds your ID or key: %s, same on the next search: %s"
                  % (k, app_id in v or app_key in v, then.get(k) == v if again else "unknown"))
        safe = [(k, v) for k, v in params if not k.startswith("utm_") and app_id not in v and app_key not in v]
        base = "%s://%s" % (u.scheme, u.netloc)
        # Opened rather than printed, because the full link can hold the Application ID.
        for name, link in (("full link", url), ("no tracking or ID", base + u.path + "?" + urlencode(safe)), ("no parts at all", base + u.path),
                           ("details page", "%s/jobs/details/%s" % (base, jobs[0]["id"]))):
            webbrowser.open(link)
            print("   %s shows a job: %s" % (name, input("   Opened the %s in your browser. Did it show a job? [y/n] " % name).strip()))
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
