import datetime
import difflib
import html
import ipaddress
import math
import re
import socket
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlsplit

BASE_SCORE = 40  # low enough that few jobs reach the 100 cap, where good ones would tie
TITLE_POINTS = 15
WATCHED_POINTS = 10  # the same as fully remote


def normalise(text: str) -> str:
    return re.sub(r"[\W_]+", " ", (text or "").lower()).strip()


# --- text helpers -----------------------------------------------------------
# Every tag regex is bounded ([^<>]{0,1000}) so untrusted 200 KB descriptions stay linear (T-01-07).

_LI = re.compile(r"<li(?![A-Za-z])[^<>]{0,1000}>", re.I)
_BLOCK = re.compile(r"</?(?:p|div|br|h[1-6]|ul|ol|tr|section)(?![A-Za-z0-9])[^<>]{0,1000}>", re.I)
_TAG = re.compile(r"<[^<>]{0,1000}>")


def _text_lines(html_or_text: str) -> List[str]:
    t = _LI.sub("\n• ", html_or_text or "")
    t = _BLOCK.sub("\n", t)
    t = html.unescape(_TAG.sub("", t))
    lines = []
    for ln in t.split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if ln[0] in "-*·•":
            ln = "• " + ln[1:].strip()
        lines.append(ln)
    return lines


def plain_text(html_or_text: str) -> str:
    return "\n".join(_text_lines(html_or_text))


# ponytail: tests flip this to reach a loopback fixture server
ALLOW_PRIVATE_HOSTS = False


def _public_ip(ip) -> bool:
    # is_global also excludes shared space 100.64.0.0/10 (Tailscale, carrier NAT), which is_private misses
    return ip.is_global and not ip.is_multicast


def http_url(url) -> bool:
    """True for an http(s) link to a public host; mail links must never point the app at local files or the LAN.
    No DNS here (alert parsing calls it); fetchable() adds the resolving check before any request."""
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return False
    if parts.scheme.lower() not in ("http", "https") or not host:
        return False
    if ALLOW_PRIVATE_HOSTS:
        return True
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        return _public_ip(ipaddress.ip_address(host))
    except ValueError:
        # inet_aton shorthand (127.1, 2130706433, 0x7f000001, 017700000001) resolves to an IP; a real TLD is never a number
        return not re.fullmatch(r"\d+|0x[0-9a-f]*", host.rsplit(".", 1)[-1])


def never_fetch(url) -> bool:
    """D-18: LinkedIn, Indeed and Adzuna are never fetched, on any hop."""
    try:
        host = (urlsplit(url or "").hostname or "").rstrip(".")
    except ValueError:
        return False
    return any(host == d or host.endswith("." + d) for d in NEVER_FETCH_DOMAINS)


def fetchable(url) -> bool:
    """http_url, not LinkedIn/Indeed/Adzuna, and every address the host resolves to is public. Checked before every request."""
    if not http_url(url) or never_fetch(url):
        return False
    if ALLOW_PRIVATE_HOSTS:
        return True
    try:
        infos = socket.getaddrinfo(urlsplit(url).hostname.rstrip("."), None)
    except (OSError, UnicodeError, ValueError):
        return False
    # ponytail: resolved here and again by the fetcher, so DNS rebinding between the two is not caught; a pinned-IP opener fixes it
    return all(_public_ip(ipaddress.ip_address(i[4][0].split("%")[0])) for i in infos)


# --- salary -----------------------------------------------------------------

_SYMBOLS = {"£": "GBP", "$": "USD", "€": "EUR", "GBP": "GBP", "USD": "USD", "EUR": "EUR"}
_MARK = r"(?:£|\$|€|GBP|USD|EUR)"
_NUM = r"\d(?:[\d.,]{0,11}\d)?"
_SALARY_RE = re.compile(
    r"(?P<m1>%s)?\s?(?P<n1>%s)(?P<k1>[kK](?![A-Za-z]))?"
    r"(?:\s{0,3}(?:[-–—]|to)\s{0,3}(?P<m2>%s)?\s?(?P<n2>%s)(?P<k2>[kK](?![A-Za-z]))?)?" % (_MARK, _NUM, _MARK, _NUM)
)
_ANY_MARK_RE = re.compile(r"£|\$|€|\b(?:GBP|USD|EUR)\b")
_PERIOD_RE = re.compile(r"\b(hour|hourly|hr|ph|day|daily|pd|month|monthly|pcm)\b", re.I)
_PERIOD_X = {"hour": 2000, "hourly": 2000, "hr": 2000, "ph": 2000,
             "day": 230, "daily": 230, "pd": 230, "month": 12, "monthly": 12, "pcm": 12}


def _num(s: str) -> float:
    # "," or "." followed by exactly three digits is a thousands mark; any other is a decimal mark.
    s = re.sub(r"[.,](?=\d{3}(?!\d))", "", s)
    return float(s.replace(",", "."))


def _parse_salary(text: str, require_symbol: bool) -> Optional[Tuple[str, int, Optional[str]]]:
    # ponytail: 1,000..1,000,000 annual window is how "$20 million" and "5 years" are skipped; widen if needed.
    for m in _SALARY_RE.finditer(text):
        if require_symbol and not m.group("m1"):
            continue
        try:
            a = _num(m.group("n1"))
            b = _num(m.group("n2")) if m.group("n2") else a
        except ValueError:
            continue
        if m.group("k2") and not m.group("k1") and m.group("n2"):
            a *= 1000  # "35-45k": the k carries to the first number
        if m.group("k1"):
            a *= 1000
        if m.group("k2"):
            b *= 1000
        window = text if not require_symbol else text[m.end():m.end() + 40]
        pm = _PERIOD_RE.search(window)
        annual = int(round((a + b) / 2 * (_PERIOD_X[pm.group(1).lower()] if pm else 1)))
        if not 1000 <= annual <= 1000000:
            continue
        mark = m.group("m1") or m.group("m2")
        if not mark and not require_symbol:
            am = _ANY_MARK_RE.search(text)
            mark = am.group(0) if am else None
        return m.group(0).strip(), annual, _SYMBOLS[mark] if mark else None
    return None


NEVER_FETCH_SOURCES = ("linkedin", "indeed", "adzuna")  # D-18: never automate these sites (Adzuna refused a plain request with a 403)
NEVER_FETCH_DOMAINS = ("linkedin.com", "indeed.com", "adzuna.co.uk")
# D-18: these boards are opened in a tab and never filled (the person copies answers from the panel)
BOARD_DOMAINS = ("linkedin.com", "indeed.com", "adzuna.co.uk", "reed.co.uk", "cv-library.co.uk", "totaljobs.com")
BOARD_SOURCES = ("linkedin", "indeed", "adzuna", "reed", "cv-library", "totaljobs")
# these sites block Job Helper's window (its debugging port marks it automated): a job tab that reaches one is opened once in the person's own browser
OWN_BROWSER_DOMAINS = ("cv-library.co.uk",)
# the person signs in here themselves: never scanned, filled or clicked, and a popup on one never takes the job over
SIGNIN_DOMAINS = ("accounts.google.com", "login.microsoftonline.com", "login.live.com", "appleid.apple.com")
SHORT_DESCRIPTION_CHARS = 500


def is_short(job: dict) -> bool:
    """Too little text to score fully. Always true for Adzuna: it cuts every ad at 500 characters, so a full-length one is still a cut one."""
    return job.get("source") == "adzuna" or len(plain_text(job.get("description") or "")) < SHORT_DESCRIPTION_CHARS


def is_board(url, source="") -> bool:
    """A job on a board the app never operates: by job source, or by link host (exact or subdomain, never a lookalike)."""
    return source in BOARD_SOURCES or _on_host(url, BOARD_DOMAINS)


def board_of(url) -> str:
    """The job-board domain url is on ("totaljobs.com" for secure.totaljobs.com), or "" when it is not on one."""
    return next((d for d in BOARD_DOMAINS if _on_host(url, (d,))), "")


def is_signin(url) -> bool:
    """A Google, Microsoft or Apple sign-in page, by link host (exact or subdomain, never a lookalike)."""
    return _on_host(url, SIGNIN_DOMAINS)


def own_browser(url) -> bool:
    """A page on a site that blocks Job Helper's window (http or https only), by link host (exact or subdomain, never a lookalike)."""
    return http_url(url) and _on_host(url, OWN_BROWSER_DOMAINS)


def _on_host(url, domains) -> bool:
    try:
        host = (urlsplit(url or "").hostname or "").rstrip(".")
    except ValueError:
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


def details_plan(job: dict, settings: dict) -> str:
    """No-network decision for the details worker: "skipped" (excluded word), "ok" (already long enough),
    "lookup" (LinkedIn/Indeed/Adzuna: ask only the Reed API, never the site, D-18) or "fetch"."""
    title = " %s " % normalise(job.get("title") or "")
    if any(normalise(w) and " %s " % normalise(w) in title for w in settings.get("excluded_words", [])):
        return "skipped"
    if not is_short(job):
        return "ok"
    if job.get("source") in NEVER_FETCH_SOURCES or never_fetch(job.get("url")):
        return "lookup"
    return "fetch"


# --- type / remote / years / bullets ---------------------------------------

# ponytail: keyword guesses, first hit wins; "not a remote job" still reads as Remote. Source fields beat these.
_TYPES = [
    ("Full-time", ["full time", "permanent"]),
    ("Part-time", ["part time"]),
    ("Contract", ["contract", "contractor", "fixed term"]),
    ("Freelance", ["freelance"]),
    ("Internship", ["internship", "intern"]),
    ("Temporary", ["temporary", "temp"]),
]
_REMOTES = [
    ("Hybrid", ["hybrid"]),
    ("Remote", ["remote", "work from home", "wfh"]),
    ("On-site", ["on site", "onsite", "in office", "office based"]),
]
_YEARS_RE = re.compile(r"\b\d{1,2}\+?(?:\s?(?:-|–|to)\s?\d{1,2})?\s?(?:years?|yrs?)\b.{0,40}?experience", re.I)
_DUTY_HEAD = ["responsibilities", "what you ll do", "what you will do", "the role", "your role", "duties", "day to day"]
_WANT_HEAD = ["requirements", "qualifications", "what we re looking for", "what we are looking for", "about you",
              "who you are", "you have", "skills", "must have", "what you ll bring"]
_DUTY_KW = ["you will", "you ll"]
_WANT_KW = ["experience with", "experience in", "you have", "knowledge of", "degree", "proficien"]


def _first_label(norm: str, table: list) -> Optional[str]:
    padded = " %s " % norm
    for label, words in table:
        if any(" %s " % w in padded for w in words):
            return label
    return None


def _heading_kind(line: str) -> Optional[str]:
    if line.startswith("• ") or len(line) > 60:
        return None
    padded = " %s " % normalise(line)
    if any(" %s " % p in padded for p in _DUTY_HEAD):
        return "duty"
    if any(" %s " % p in padded for p in _WANT_HEAD):
        return "want"
    return None


def _bullets(lines: List[str]) -> Tuple[List[str], List[str]]:
    out = {"duty": [], "want": []}  # type: Dict[str, List[str]]
    for i, ln in enumerate(lines):
        kind = _heading_kind(ln)
        if not kind or out[kind]:
            continue
        for nxt in lines[i + 1:]:
            if nxt.startswith("• "):
                out[kind].append(nxt[2:])
                if len(out[kind]) == 3:
                    break
            elif out[kind] or _heading_kind(nxt):
                break
    # keyword fallback over sentences, kept with their end punctuation
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", "\n".join(lines)) if s.strip()]
    for kind, kws in (("duty", _DUTY_KW), ("want", _WANT_KW)):
        if not out[kind]:
            out[kind] = [s.lstrip("• ") for s in sentences if any(k in normalise(s) for k in kws)][:3]
    return out["duty"], out["want"]


def summarize(job: dict) -> dict:
    field = (job.get("salary") or "").strip()
    lines = _text_lines(job.get("description") or "")
    desc = " ".join(lines)
    parsed = _parse_salary(field, False) if field else _parse_salary(desc, True)
    title = normalise(job.get("title") or "")
    desc_norm = normalise(desc)
    duties, wants = _bullets(lines)
    ym = _YEARS_RE.search(desc)
    where = normalise("%s %s" % (job.get("title") or "", job.get("location") or ""))
    return {
        "salary_text": field or (parsed[0] if parsed else ""),
        "salary_annual": parsed[1] if parsed else None,
        "currency": parsed[2] if parsed else None,
        "job_type": job.get("job_type") or _first_label(title, _TYPES) or _first_label(desc_norm, _TYPES),
        "remote": job.get("remote") or _first_label(where, _REMOTES) or _first_label(desc_norm, _REMOTES),
        "years_experience": int(re.match(r"\d+", ym.group(0)).group(0)) if ym else None,
        "what_youd_do": duties,
        "what_they_want": wants,
    }


SALARY_ABOVE_POINTS = 30
# (up to this many miles, points): the distance from the Location setting, straight line
DISTANCE_BANDS = ((5, 10), (10, -5), (15, -15), (float("inf"), -30))
CITY_UNKNOWN_MILES = 15  # a whole city this near says nothing about where in it the job is
REMOTE_POINTS = 10
HYBRID_POINTS = 5
EXCLUDED_POINTS = 25
SKILL_POINTS_EACH = 4
SKILL_POINTS_CAP = 20  # below salary and distance, which stay the heaviest rules
SKILL_NEUTRAL = 5  # D-10: a short description gets at least this
SKILL_PENALTY = 15  # no skill in a full description; 2 a skill for a profile of fewer than 8, as few skills prove little
NO_MATCH_CON = "None of your skills are in the description"
MAX_DESCRIPTION_CHARS = 20000  # longest paste the API accepts (D-08)
PARTIAL_CON = "Only a short snippet — paste the description for a full score"


def is_partial(job: dict) -> bool:
    """D-09: short description that was not filled from Reed or pasted, for any source."""
    if job.get("details_status") in ("reed", "pasted"):
        return False
    return is_short(job)


# --- distance ---------------------------------------------------------------
# Places come from postcodes.io (sources.lookup_place); everything here works on the saved hits and does no network.
# A hit is {"name_1", "name_2", "local_type", "region", "latitude", "longitude"}; a postcode's one hit is named by its key.

MAX_PLACE_CHARS = 60  # a place name goes into a URL; a longer "place" is not one
_OUTWARD = r"[A-Z]{1,2}\d[A-Z\d]?"
_POSTCODE = re.compile(r"(?<![A-Z0-9])(%s)(?:\s?(\d[A-Z]{2}))?(?![A-Z0-9])" % _OUTWARD, re.I)
_FULL_KEY = re.compile(_OUTWARD + r"\d[A-Z]{2}", re.I)
_OUT_KEY = re.compile(_OUTWARD, re.I)


def place_key(location: Optional[str]) -> str:
    """What to look up for a location text: a postcode (full or outward, spaced or not) found anywhere in it, else its first
    comma part with any brackets dropped. "" when there is nothing to look up."""
    text = location or ""
    m = _POSTCODE.search(text)
    if m:
        return (m.group(1) + (m.group(2) or "")).lower()
    parts = (normalise(re.sub(r"\([^)]*\)", " ", p)) for p in text.split(","))
    key = next((p for p in parts if p), "")
    return key if len(key) <= MAX_PLACE_CHARS else ""


def place_kind(key: str) -> str:
    return "postcode" if _FULL_KEY.fullmatch(key) else "outcode" if _OUT_KEY.fullmatch(key) else "place"


def exact_hits(hits, location: str):
    """The hits that are the place the text names: an exact name, and for a name, in London when the text says London."""
    key = place_key(location)
    if not key:
        return []
    named = [h for h in hits or [] if key in (normalise(h.get("name_1")), normalise(h.get("name_2")))]
    if place_kind(key) == "place" and "london" in normalise(location).split():
        named = [h for h in named if h.get("region") == "London"]
    return named


def _distance(a: dict, b: dict) -> float:
    la1, la2 = math.radians(float(a["latitude"])), math.radians(float(b["latitude"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(math.radians(float(b["longitude"]) - float(a["longitude"])) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def miles(home_hits, job_hits, job_location: str, home_location: str) -> Optional[float]:
    """Straight-line miles from the person's place to the job's, or None when not known: no place on either side, a place
    postcodes.io does not have, not looked up yet (hits None), or a whole city within CITY_UNKNOWN_MILES of the person."""
    home = exact_hits(home_hits, home_location)
    if not home:
        return None
    # ponytail: the person's own place is the first City, else the first Town, else the first hit; a job place takes the hit nearest them
    here = next((h for t in ("City", "Town") for h in home if h.get("local_type") == t), home[0])
    near = min(((_distance(here, h), h) for h in exact_hits(job_hits, job_location)), key=lambda p: p[0], default=None)
    if near is None or (near[1].get("local_type") == "City" and near[0] <= CITY_UNKNOWN_MILES):
        return None
    return near[0]


def title_field(job: dict, fields: List[str]) -> Optional[str]:
    """The first career field whose every word is in the job's title, or None."""
    title = set(normalise(job.get("title") or "").split())
    for field in fields:
        tokens = normalise(field).split()
        if tokens and all(t in title for t in tokens):
            return field
    return None


def k(n: float) -> str:
    return "£" + format(n / 1000, ".3g") + "k"


def score(job: dict, settings: dict, profile: Optional[dict] = None) -> Tuple[int, List[str], List[str]]:
    # D-08: no experience-gap or missing-requirements rules; only the skills rule below reads the profile.
    pros = []  # type: List[str]
    cons = []  # type: List[str]
    total = BASE_SCORE
    summary = job.get("summary") or summarize(job)

    # Salary and distance are the heaviest rules (D-02); only GBP is comparable (D-10).
    annual, floor = summary.get("salary_annual"), settings.get("min_salary") or 0
    if annual is None:
        cons.append("Salary not listed")
    elif floor > 0:
        if summary.get("currency") != "GBP":
            cons.append("Pays %s, can't compare with your %s minimum (not in £)" % (summary.get("salary_text"), k(floor)))
        elif annual >= floor:
            total += SALARY_ABOVE_POINTS
            pros.append("Pays %s, %s your %s minimum" % (k(annual), "meets" if annual == floor else "above", k(floor)))
        else:
            total -= 15 + round(30 * min((floor - annual) / floor / 0.5, 1))
            cons.append("Pays %s, below your %s minimum" % (k(annual), k(floor)))

    field = title_field(job, settings.get("career_fields", []))
    if field:
        total += TITLE_POINTS
        pros.append("Title matches your field '%s'" % field)

    key = company_key(job.get("company"))
    if key and key in {company_key(c) for c in settings.get("watched_companies", [])}:
        total += WATCHED_POINTS
        pros.append("One of the companies you watch")

    if summary.get("remote") == "Remote":
        total += REMOTE_POINTS
        pros.append("Fully remote")
    elif summary.get("remote") == "Hybrid":
        total += HYBRID_POINTS
        pros.append("Hybrid working")

    dist = None if summary.get("remote") == "Remote" else job.get("miles")  # job["miles"]: db.placer, None = not known
    if dist is not None:
        total += next(p for upto, p in DISTANCE_BANDS if dist <= upto)
        n = "under 1 mile" if dist < 1 else "%d mile%s" % (round(dist), "" if round(dist) == 1 else "s")  # the band came from the exact distance
        if dist <= DISTANCE_BANDS[0][0]:
            pros.append("Close to you: " + n)
        else:
            cons.append(n + " away")

    partial = is_partial(job)
    profile_skills = (profile or {}).get("skills") or []
    hits = matched_skills(profile_skills, job)
    pts = min(SKILL_POINTS_EACH * len(hits), SKILL_POINTS_CAP)
    if partial and profile_skills:  # D-10 neutral credit; only when the profile has a skill (D-10a)
        pts = max(pts, SKILL_NEUTRAL)
    elif profile_skills and not hits:  # a full description that names none of them
        pts = -min(SKILL_PENALTY, 2 * len(profile_skills))
        cons.append(NO_MATCH_CON)
    total += pts
    if hits:
        pros.append("Matches %d of your skills: %s%s" % (len(hits), ", ".join(hits[:3]), "…" if len(hits) > 3 else ""))

    # Excluded words cost points but never hide the job (D-04); one penalty however many hit.
    haystack = " %s %s " % (normalise(job.get("title", "")), normalise(" ".join(_text_lines(job.get("description") or ""))))
    hits = [w for w in settings.get("excluded_words", []) if normalise(w) and " %s " % normalise(w) in haystack]
    for w in hits:
        cons.append("Mentions excluded word '%s'" % w)
    if hits:
        total -= EXCLUDED_POINTS

    # derived from the stored status: rescore_new rebuilds pros from scratch
    pros.extend({"reed": ["Description from Reed"], "pasted": ["Description pasted by you"]}.get(job.get("details_status"), []))
    if partial:
        cons.append(PARTIAL_CON)

    return max(0, min(100, int(total))), pros, cons


# --- saved answers ----------------------------------------------------------

FUZZY_MIN = 0.85
MAX_ANSWER_CHARS = 300
MAX_QUESTION_CHARS = 500
_LEGAL = {"ltd", "limited", "plc", "inc", "llc", "llp", "corp", "corporation", "co", "uk"}


def answer_block_reason(question: str, answer: str, company: Optional[str] = "") -> Optional[str]:
    """Why an answer must not be saved for reuse (D-12), or None. Whole-word match, like excluded words in score."""
    if not (answer or "").strip():
        return None
    if len(answer.strip()) > MAX_ANSWER_CHARS:
        return "longer than %d characters" % MAX_ANSWER_CHARS
    words = normalise(company or "").split()
    name = " ".join([w for w in words if w not in _LEGAL] or words)
    if len(name) >= 2 and any(" %s " % name in " %s " % normalise(t) for t in (question, answer)):
        return "mentions the company"
    return None


def _ratio(a: str, b: str) -> float:
    # autojunk=False: the default junk heuristic distorts ratios on strings of 200+ characters
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


REED_TITLE_MIN = 0.9
_COMPANY_NOISE = _LEGAL | {"group", "the", "and"}  # "and": normalise turns "&" into a space


def company_key(name: Optional[str]) -> str:
    words = normalise(name or "").split()
    return " ".join([w for w in words if w not in _COMPANY_NOISE] or words)


def idless_alert(source: str, url: str) -> bool:
    """Alert links with no job ID (Indeed job-match and sponsored links, Totaljobs invites): URL dedupe cannot see
    repeats, so they dedupe on title+company."""
    try:
        u = urlsplit(url or "")
    except ValueError:
        return False
    if not u.hostname:
        return False
    ids = {k.lower() for k, _ in parse_qsl(u.query)}
    return (source == "indeed" and not u.path.startswith("/viewjob") and "jk" not in ids) or (source == "totaljobs" and "jobid" not in ids)


def dedupe_key(title: Optional[str], company: Optional[str]) -> Optional[str]:
    """None when title or company is empty: a one-sided key would merge unrelated jobs."""
    t, c = normalise(title or ""), company_key(company)
    return t + "|" + c if t and c else None


# ponytail: fixed level-word list; a level word on one side only means a different job (Software Engineer vs
# Software Engineer II scores 0.919); extend the set if a wrong match shows up
_LEVEL = {"junior", "senior", "lead", "principal", "head", "graduate", "trainee", "intern", "assistant", "associate",
          "i", "ii", "iii", "iv", "1", "2", "3", "4"}


def reed_match(job: dict, results: List[dict]) -> Optional[dict]:
    """The Reed search result that is this alert job (D-04): same company, near-identical title, same level.
    Location only breaks ties between several matches; it is never required."""
    ck, nt = company_key(job.get("company")), normalise(job.get("title") or "")
    if not ck or not nt:
        return None
    where = set(normalise(job.get("location") or "").split())
    hits = []
    for r in results:
        if company_key(r.get("employerName")) != ck:
            continue
        title = normalise(r.get("jobTitle") or "")
        ratio = _ratio(nt, title)
        if ratio < REED_TITLE_MIN or (set(nt.split()) ^ set(title.split())) & _LEVEL:
            continue
        hits.append(((len(where & set(normalise(r.get("locationName") or "").split())), ratio), r))
    return max(hits, key=lambda h: h[0])[1] if hits else None


def _polarity(norm_text: str) -> Optional[str]:
    first = norm_text.split(" ")[0]
    return first if first in ("yes", "no") else None


def map_option(answer: str, options: List[str]) -> Optional[str]:
    """Pick the option a saved answer means (D-11); None when unclear, never a guess."""
    na = normalise(answer)
    if not na:
        return None
    norm = [(o, normalise(o)) for o in options]
    exact = next((o for o, n in norm if n == na), None)
    if exact:
        return exact
    pol = _polarity(na)
    same = [o for o, n in norm if pol and _polarity(n) == pol]
    if len(same) == 1:
        return same[0]
    best = max(norm, key=lambda p: _ratio(na, p[1]), default=None)
    return best[0] if best and _ratio(na, best[1]) >= FUZZY_MIN else None


# Form wording that means one saved field -> that field's stored question (normalised).
ADDRESS_PARTS = ("address line 1", "address line 2", "city or town", "postcode")
ANSWER_ALIASES = {
    "address line 1": ("address 1", "address line one", "street address line 1"),
    "address line 2": ("address 2", "address line two", "street address line 2"),
    "city or town": ("city", "town", "city town", "town city", "town or city"),
    "postcode": ("post code", "postal code", "zip", "zip code", "zip postal code", "postal zip code", "zip postcode"),
    "what is your address": ("your address", "full address", "home address", "current address", "what is your full address",
                             "what is your home address", "what is your current address"),
}
CANONICAL = {a: c for c, aliases in ANSWER_ALIASES.items() for a in aliases}


def canonical_question(norm: str) -> str:
    return CANONICAL.get(norm, norm)


def find_answer(label: str, answers: List[dict], options: Optional[List[str]] = None) -> Optional[dict]:
    """Best saved answer for a form label: exact first, then fuzzy >= FUZZY_MIN (D-10). answers hold normalised questions."""
    q = canonical_question(normalise(label)[:MAX_QUESTION_CHARS])
    rows = [a for a in answers if (a["answer"] or "").strip()]
    if not q or not rows:
        return None
    # a fuzzy hit must carry the same numbers as the label, or "address line 2" would get line 1's text; filtered before
    # choosing, so a valid weaker candidate is not lost
    nums = set(re.findall(r"\d+", q))
    same = [a for a in rows if set(re.findall(r"\d+", a["question"])) == nums]
    # an exact match scores 1.0, so one max covers exact-then-fuzzy; ties go to newest updated_at, then highest id
    hit = max(same, key=lambda a: (_ratio(q, a["question"]), a["updated_at"], a["id"]), default=None)
    ratio = _ratio(q, hit["question"]) if hit else 0
    if ratio < FUZZY_MIN:
        # ponytail: a bare "Address" label is not joined: on a form with separate city and postcode fields it means line 1 only
        parts = {a["question"]: a for a in rows}
        line1 = parts.get(ADDRESS_PARTS[0])
        if q != "what is your address" or options or not line1:
            return None
        text = ", ".join(parts[p]["answer"].strip() for p in ADDRESS_PARTS if p in parts)
        return {"id": line1["id"], "question": q, "answer": text, "ratio": FUZZY_MIN, "option": None}
    option = map_option(hit["answer"], options) if options else None
    if options and option is None:
        return None
    return {"id": hit["id"], "question": hit["question"], "answer": hit["answer"],
            "ratio": round(ratio, 3), "option": option}


# --- CV extraction ----------------------------------------------------------

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,5}")
_LINKEDIN = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/[\w%-]+", re.I)
_PHONE = re.compile(r"(?<![\w+])\+?\(?\d[\d \t().-]{7,18}\d(?!\w)")  # no \s: a number must not span lines
_NOT_NAME = {"cv", "resume", "curriculum vitae", "profile", "personal details", "contact"}
_YEAR = re.compile(r"^(?:19|20)\d\d$")
_NAME_WORD = re.compile(r"^[^\W\d_](?:[^\W\d_]|['.\-])*$")
_SKILL_HEADS = {"skills", "key skills", "core skills", "technical skills", "skills and tools", "skills summary"}
_SKILL_STOPS = {"experience", "work experience", "employment", "work history", "education", "projects",
                "certifications", "references", "interests", "summary", "profile", "languages", "professional experience",
                "employment history", "career history", "relevant experience", "project highlights", "achievements",
                "awards", "qualifications", "training", "volunteering", "publications", "accomplishments", "hobbies",
                "hobbies and interests", "hobbies interests", "activities", "extracurricular activities", "my projects",
                "personal projects", "volunteer experience", "contact", "contact details", "personal details",
                "additional information", "key achievements", "professional summary", "career summary", "objective",
                "career objective", "courses", "licenses and certifications"}
_SKILL_SPLIT = re.compile(r"[,;•·|]")
# leading bullet run: NUL and private-use (Word Symbol/Wingdings), bullet glyphs, ASCII/dash bullets, whitespace
_BULLET = re.compile(r"^[\x00\ue000-\uf8ff•·●▪■◦○➢➤►▶✓✔❖◆♦→\-–—*>\s]+")
_SPACED = re.compile(r"^(?:\S ){2,}\S$")  # letter-spaced heading: "S K I L L S"
_PAREN_TAIL = re.compile(r"\s*\([^()]{0,60}\)\s*$")
_LABEL = re.compile(r"^[^:]{1,40}:\s*")  # "Languages & Frameworks: Python" -> "Python"


def _clean(ln: str) -> str:
    ln = _BULLET.sub("", ln)
    return ln.replace(" ", "") if _SPACED.match(ln) else ln


def _ends_skills(ln: str, bulleted: bool) -> bool:
    # ponytail: a 2+ word ALL CAPS line is taken as the next heading, so a skill written "SQL SERVER" alone on a line ends the list;
    # a single-word ALL CAPS heading is caught only through _SKILL_STOPS, because a lone "SQL" line is a skill
    return not bulleted and (normalise(ln) in _SKILL_STOPS or (ln.isupper() and len(ln.split()) > 1 and len(ln) <= 40 and not _SKILL_SPLIT.search(ln)))


def has_term(text: str, term: str) -> bool:
    # not padded-normalise matching: that turns C++ and C# into the same token
    return re.search(r"(?<![A-Za-z0-9+#])%s(?![A-Za-z0-9+#])" % re.escape(term), text or "", re.I) is not None


def dedupe_skills(skills: List[str]) -> List[str]:
    seen, out = set(), []
    for s in skills:
        s = s.strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def merge_profile(current: dict, extracted: dict) -> dict:
    """Fill only empty fields; skills are merged with the existing spelling first (D-02)."""
    out = {}
    for key in ("name", "email", "phone", "linkedin"):
        out[key] = current.get(key, "") if (current.get(key) or "").strip() else extracted.get(key, "")
    out["skills"] = dedupe_skills(list(current.get("skills") or []) + list(extracted.get("skills") or []))
    return out


def _extract_name(lines: List[str]) -> str:
    # ponytail: a one-word name followed by a job-title line yields the job title; the profile is editable
    # and an upload never overwrites a filled field.
    for line in lines[:8]:
        words = line.split()
        if (2 <= len(words) <= 4 and len(line) <= 40 and normalise(line) not in _NOT_NAME
                and all(_NAME_WORD.match(w) for w in words)):
            return line.title() if line.isupper() else line
    return ""


def _extract_phone(text: str) -> str:
    for m in _PHONE.finditer(text):
        s = m.group().strip()
        digits = re.findall(r"\d+", s)
        if 10 <= sum(len(d) for d in digits) <= 13 and not all(_YEAR.match(d) for d in digits):
            return s
    return ""


def _extract_skills(text: str, lines: List[str], known_skills: List[str]) -> List[str]:
    found = [s for s in known_skills if has_term(text, s)]
    width = max(map(len, lines), default=0)  # stand-in for the page width
    rows = []  # type: List[list]
    for i, line in enumerate(lines):
        if len(line) <= 40 and not _BULLET.match(line) and normalise(_clean(line)) in _SKILL_HEADS:
            for ln in lines[i + 1:i + 13]:
                bulleted, t = _BULLET.match(ln) is not None, _clean(ln)
                if not t:
                    continue
                if _ends_skills(t, bulleted):
                    break
                # ponytail: joins a wrapped PDF line only when the previous line reaches 80% of the longest CV line and
                # this one is itself a list line; a wrapped tail with no separator, or a wrap in a narrow side column of a
                # two-column PDF, stays split. Upgrade path: read pdf word positions.
                if (rows and not bulleted and not _LABEL.match(t) and _SKILL_SPLIT.search(t)
                        and _SKILL_SPLIT.search(rows[-1][1]) and not _SKILL_SPLIT.search(rows[-1][1][-1])
                        and rows[-1][0] >= 0.8 * width):
                    rows[-1] = [len(ln), rows[-1][1] + " " + t]
                else:
                    rows.append([len(ln), t])
            break
    section = []  # type: List[str]
    for _, t in rows:
        # ponytail: a skills table comes out space-joined ("Python SQL Excel") because pypdf cannot tell cell gaps
        # from word gaps; the known_skills setting covers it.
        for item in _SKILL_SPLIT.split(t):
            item = _PAREN_TAIL.sub("", _LABEL.sub("", item.strip(" \t-*")))
            if item and len(item) <= 40 and len(item.split()) <= 4:
                section.append(item)
    return dedupe_skills(found + section)


def extract_profile(text: str, known_skills: Optional[List[str]] = None) -> dict:
    # known_skills is the user's known_skills setting, matched across the whole CV (empty by default)
    # ponytail: a LinkedIn URL behind link text (PDF annotations, DOCX relationships) is not seen;
    # scan the PDF /Annots URIs for linkedin.com/in if that matters.
    text = text or ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    email = _EMAIL.search(text)
    li = _LINKEDIN.search(text)
    linkedin = li.group() if li else ""
    if linkedin and not linkedin.lower().startswith("http"):
        linkedin = "https://" + linkedin
    return {"name": _extract_name(lines), "email": email.group() if email else "",
            "phone": _extract_phone(text), "linkedin": linkedin, "skills": _extract_skills(text, lines, known_skills or [])}


# --- skills match and cover letter ------------------------------------------

def skill_names(skills: List[str]) -> List[str]:
    # skills saved before the extraction fix still carry a "Label: " prefix; read them without it (nothing is rewritten)
    return [_LABEL.sub("", s) or s for s in skills]


def matched_skills(profile_skills: List[str], job: dict) -> List[str]:
    text = "%s %s" % (job.get("title") or "", " ".join(_text_lines(job.get("description") or "")))
    return [s for s in skill_names(profile_skills) if has_term(text, s)]


_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
# not strftime("%B"): month names follow the Windows locale
_MONTHS = ["January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December"]


def _join_and(items: List[str]) -> str:
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else "".join(items)


def cover_letter(profile, job, template, today=None):
    """Fill the template from the profile and job (D-16). Only {known} names change; one regex pass, never str.format."""
    d = today or datetime.date.today()
    skills = profile.get("skills") or []
    values = {"name": profile.get("name") or "", "email": profile.get("email") or "",
              "phone": profile.get("phone") or "",
              "company": (job.get("company") or "").strip(), "job_title": (job.get("title") or "").strip(),
              "top_skills": _join_and((matched_skills(skills, job) or skill_names(skills))[:3]),
              "date": "%d %s %d" % (d.day, _MONTHS[d.month - 1], d.year)}
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)
