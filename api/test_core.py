"""Plain-assert tests for core.py. Run: python api/test_core.py (no pytest)."""
import datetime
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402


def summ(salary="", description="", **extra):
    job = {"title": "", "description": description, "salary": salary}
    job.update(extra)
    return core.summarize(job)


def test_normalise():
    assert core.normalise("  What is your First Name?* ") == "what is your first name"
    assert core.normalise("first-name") == core.normalise("First  name")


def test_summary_keys():
    s = core.summarize({"title": "", "description": "", "salary": ""})
    assert set(s) == {"salary_text", "salary_annual", "currency", "job_type", "remote",
                      "years_experience", "what_youd_do", "what_they_want"}
    assert s["what_youd_do"] == [] and s["what_they_want"] == [] and s["years_experience"] is None


def test_salary_plain_gbp():
    s = summ("£45,000")
    assert (s["salary_annual"], s["currency"], s["salary_text"]) == (45000, "GBP", "£45,000")


def test_salary_ranges():
    for text in ("£35k - £45k", "£35-45k"):
        s = summ(text)
        assert (s["salary_annual"], s["currency"]) == (40000, "GBP"), text
    s = summ("USD 80,000 - 100,000")
    assert (s["salary_annual"], s["currency"]) == (90000, "USD")
    s = summ("80k-100k USD")
    assert (s["salary_annual"], s["currency"]) == (90000, "USD")


def test_salary_real_remotive_value():
    s = summ("$35,3k- $52k")  # real Remotive value: 43650
    assert (s["salary_annual"], s["currency"]) == (43650, "USD")


def test_salary_periods():
    assert summ("£15 per hour")["salary_annual"] == 30000
    assert summ("£300/day")["salary_annual"] == 69000
    s = summ("€4.000 per month")
    assert (s["salary_annual"], s["currency"]) == (48000, "EUR")


def test_salary_unparseable_keeps_text():
    s = summ("Competitive")
    assert (s["salary_annual"], s["currency"], s["salary_text"]) == (None, None, "Competitive")


def test_salary_from_description():
    s = summ("", "<p>We pay £50,000 - £60,000 a year</p>")
    assert (s["salary_annual"], s["currency"], s["salary_text"]) == (55000, "GBP", "£50,000 - £60,000")


def test_salary_description_skips_out_of_range():
    s = summ("", "We raised $20 million. Salary £50,000.")
    assert (s["salary_annual"], s["currency"], s["salary_text"]) == (50000, "GBP", "£50,000")


def test_bullets_from_headings():
    d = ("<h3>Responsibilities</h3><ul><li>Build dashboards</li><li>Write SQL</li>"
         "<li>Present findings</li><li>Fourth</li></ul>"
         "<h3>Requirements</h3><ul><li>3+ years of experience with SQL</li><li>Python</li></ul>")
    s = summ("", d)
    assert s["what_youd_do"] == ["Build dashboards", "Write SQL", "Present findings"]
    assert s["what_they_want"] == ["3+ years of experience with SQL", "Python"]
    assert s["years_experience"] == 3


def test_bullets_curly_apostrophe_heading():
    d = "<p><strong>What you’ll do:</strong></p><ul><li>Ship things</li></ul>"
    assert summ("", d)["what_youd_do"] == ["Ship things"]


def test_bullets_keyword_fallback():
    s = summ("", "You will build reports. You have experience with Excel.")
    assert s["what_youd_do"] == ["You will build reports."]
    assert s["what_they_want"] == ["You have experience with Excel."]


def test_years_experience():
    assert summ("", "2-4 years' experience in sales")["years_experience"] == 2
    assert summ("", "Company founded 10 years ago")["years_experience"] is None


def test_job_type():
    assert summ("", "This is a full-time role", job_type="Contract")["job_type"] == "Contract"
    s = core.summarize({"title": "Part-time Data Analyst", "description": "", "salary": ""})
    assert s["job_type"] == "Part-time"
    assert summ("", "Fixed term for 6 months")["job_type"] == "Contract"
    assert summ("", "nothing relevant")["job_type"] is None


def test_remote_status():
    assert summ("", "fully on-site", remote="Remote")["remote"] == "Remote"
    s = core.summarize({"title": "Analyst", "location": "London (hybrid)", "description": "", "salary": ""})
    assert s["remote"] == "Hybrid"
    assert summ("", "fully on-site")["remote"] == "On-site"
    assert summ("", "work from home friendly")["remote"] == "Remote"
    assert summ("", "")["remote"] is None


def test_adversarial_description_is_fast():
    nasty = ("£1,1,1," * 14000)[:100000] + ("9 years " * 12500) + ("<a " * 3000)
    assert len(nasty) >= 200000
    t0 = time.time()
    s = core.summarize({"title": "x", "description": nasty, "salary": ""})
    assert time.time() - t0 < 2, "summarize too slow on adversarial input"
    assert s["salary_annual"] is None and s["years_experience"] is None


# --- score -----------------------------------------------------------------

SETTINGS = {"career_fields": ["Data Analyst"], "excluded_words": [], "min_salary": 40000}


def job(title="Analyst", salary="", description="", **extra):
    j = {"title": title, "salary": salary, "description": description, "location": ""}
    j.update(extra)
    j["summary"] = core.summarize(j)
    return j


def sc(j, **overrides):
    s = dict(SETTINGS)
    s.update(overrides)
    return core.score(j, s)


def test_score_salary_above_min():
    n, pros, cons = sc(job(salary="£45,000"))
    assert n == 70
    assert pros == ["Pays £45k, above your £40k minimum"] and cons == [core.PARTIAL_CON]


def test_score_salary_meets_min():
    n, pros, _ = sc(job(salary="£40,000"))
    assert n == 70 and pros == ["Pays £40k, meets your £40k minimum"]
    assert core.k(42500) == "£42.5k"


def test_score_title_match_and_salary_not_listed():
    n, pros, cons = sc(job(title="Senior Data Analyst"))
    assert n == 55
    assert pros == ["Title matches your field 'Data Analyst'"] and cons == ["Salary not listed", core.PARTIAL_CON]


def test_score_neutral_is_base():
    n, pros, cons = sc(job())
    assert n == 40 and pros == [] and cons == ["Salary not listed", core.PARTIAL_CON]


def test_score_ordering():
    above = sc(job(salary="£45,000"))[0]
    title_only = sc(job(title="Data Analyst"))[0]
    neutral = sc(job())[0]
    assert above > title_only > neutral
    excl = sc(job(title="Senior Analyst", salary="£45,000"), excluded_words=["senior"])[0]
    assert excl == 45 and excl > neutral


def test_score_below_min_is_scaled():
    n38, _, cons38 = sc(job(salary="£38,000"))
    n15, _, cons15 = sc(job(salary="£15,000"))
    assert n15 < n38 < 50
    assert cons38 == ["Pays £38k, below your £40k minimum", core.PARTIAL_CON]
    assert cons15 == ["Pays £15k, below your £40k minimum", core.PARTIAL_CON]


def test_score_other_currency_not_compared():
    n, pros, cons = sc(job(salary="USD 80000"))
    assert n == 40 and pros == []
    assert cons == ["Pays USD 80000, can't compare with your £40k minimum (not in £)", core.PARTIAL_CON]


def test_score_min_salary_zero_ignores_salary():
    n, pros, cons = sc(job(salary="£45,000"), min_salary=0)
    assert n == 40 and pros == [] and cons == [core.PARTIAL_CON]


def test_score_remote_points():
    n, pros, _ = sc(job(remote="Remote"))
    assert n == 50 and "Fully remote" in pros
    n, pros, _ = sc(job(remote="Hybrid"))
    assert n == 45 and "Hybrid working" in pros
    n, pros, _ = sc(job(remote="On-site"))
    assert n == 40 and pros == []


def test_score_excluded_word_penalty_keeps_job():
    base = sc(job(title="Analyst"))[0]
    res = sc(job(title="Senior Analyst"), excluded_words=["senior"])
    assert isinstance(res, tuple) and res[0] == 15 == base - 25
    assert "Mentions excluded word 'senior'" in res[2]


def test_score_excluded_word_boundaries():
    assert sc(job(description="a seniority ladder"), excluded_words=["senior"])[0] == 40
    n, _, cons = sc(job(description="needs security clearance"), excluded_words=["security clearance"])
    assert n == 15 and "Mentions excluded word 'security clearance'" in cons


def test_score_two_excluded_words_one_penalty():
    n, _, cons = sc(job(title="Senior Lead Analyst"), excluded_words=["senior", "lead"])
    assert n == 15
    assert [c for c in cons if c.startswith("Mentions")] == [
        "Mentions excluded word 'senior'", "Mentions excluded word 'lead'"]


def test_score_clamped():
    assert sc(job(title="Data Analyst", salary="£100,000", remote="Remote"))[0] == 95
    full = job(title="Data Analyst", salary="£100,000", remote="Hybrid", miles=2, description="SQL")
    assert core.score(full, SETTINGS, {"skills": ["SQL"]})[0] == 100  # 40 + 30 + 15 + 5 + 10 + 5 is 105
    assert sc(job(salary="£10,000", title="Senior Analyst"), excluded_words=["senior"])[0] == 0


# --- distance ---------------------------------------------------------------

MILE = 180 / math.pi / 3958.8  # degrees of latitude in a mile


def hit(name, lat, lon, kind="Town", region="East of England", name_2=None):
    return {"name_1": name, "name_2": name_2, "local_type": kind, "region": region, "latitude": lat, "longitude": lon}


LONDON = hit("London", 51.5074, -0.1278, "City", "London")
LEEDS = hit("Leeds", 53.7997, -1.5492, "City", "Yorkshire and The Humber")
LEEDS_KENT = hit("Leeds", 51.2605, 0.6274, "Village", "South East")


def away(miles, name="Dartford", kind="Town", home=LONDON):
    """A hit this many miles due north of home."""
    return hit(name, home["latitude"] + miles * MILE, home["longitude"], kind)


def mi(job_hits, job_location, home_hits=(LONDON,), home="London"):
    return core.miles(list(home_hits), job_hits, job_location, home)


def test_place_key():
    for text, key in [("Dartford, Kent", "dartford"), ("  Leeds ", "leeds"), ("Stoke-on-Trent", "stoke on trent"),
                      ("London (hybrid)", "london"), (", Leeds", "leeds"), ("", ""), (None, ""), (" , ", ""), ("United Kingdom", "united kingdom"),
                      ("EC3R 8EE", "ec3r8ee"), ("ec3r8ee", "ec3r8ee"), ("Fenchurch St, London EC3R 8EE, UK", "ec3r8ee"),
                      ("London EC3R", "ec3r"), ("Trafford Park, Manchester (M17)", "m17"), ("Leeds LS1 4AB", "ls14ab"),
                      ("Python3 developer", "python3 developer"), ("x" * 61, ""), ("x" * 60, "x" * 60), ("a, " + "x" * 100, "a")]:
        assert core.place_key(text) == key, (text, core.place_key(text), key)


def test_place_kind():
    assert [core.place_kind(k) for k in ("ec3r8ee", "m11aa", "ec3r", "e1", "leeds", "stoke on trent", "m17")] == \
        ["postcode", "postcode", "outcode", "outcode", "place", "place", "outcode"]


def test_miles_every_band_edge():
    cases = [(0.2, 10, "Close to you: under 1 mile", "pro"), (0.6, 10, "Close to you: under 1 mile", "pro"), (1.0, 10, "Close to you: 1 mile", "pro"),
             (1.4, 10, "Close to you: 1 mile", "pro"), (3.2, 10, "Close to you: 3 miles", "pro"), (4.9, 10, "Close to you: 5 miles", "pro"),
             (5.1, -5, "5 miles away", "con"), (5.4, -5, "5 miles away", "con"), (9.9, -5, "10 miles away", "con"),
             (10.1, -15, "10 miles away", "con"), (14.9, -15, "15 miles away", "con"),
             (15.1, -30, "15 miles away", "con"), (15.6, -30, "16 miles away", "con"), (120, -30, "120 miles away", "con")]
    for miles, points, text, where in cases:
        got = sc(job(miles=miles))
        assert got[0] == core.BASE_SCORE + points, (miles, got)
        assert (text in got[1] if where == "pro" else text in got[2]), (miles, text, got)
        assert not any("away" in x or "Close to you" in x for x in (got[2] if where == "pro" else got[1])), (miles, got)


def test_miles_from_hits():
    assert abs(mi([away(3)], "Dartford") - 3) < 0.01
    assert abs(mi([away(16)], "Dartford, Kent") - 16) < 0.01
    assert core.miles([LONDON], [away(3)], "Dartford", "London") == mi([away(3)], "Dartford")


def test_miles_unknown():
    assert mi([away(3)], "") is None and mi([], "Dartford") is None and mi(None, "Dartford") is None  # no job place / not found / not looked up
    assert core.miles([], [away(3)], "Dartford", "London") is None and core.miles(None, [away(3)], "Dartford", "London") is None  # no home place
    assert core.miles([LONDON], [away(3)], "Dartford", "") is None  # no Location set
    assert mi([away(3, name="Dartford Heath")], "Dartford") is None  # a partial match is not the place


def test_miles_exact_names_only():
    near = away(30, name="Little Leeds")
    both = hit("Hamlet", LONDON["latitude"] + 20 * MILE, LONDON["longitude"], name_2="Dartford")  # the second name counts too
    assert abs(mi([near, both], "Dartford") - 20) < 0.01
    assert mi([near], "Little London") is None and mi([near], "Leeds") is None


def test_miles_whole_city_near_is_unknown_far_counts():
    assert mi([away(10, name="Bradford", kind="City")], "Bradford") is None
    assert mi([away(14.99, name="Bradford", kind="City")], "Bradford") is None
    assert abs(mi([away(15.01, name="Bradford", kind="City")], "Bradford") - 15.01) < 0.01
    assert mi([LONDON], "London") is None  # "London" alone does not say where in London
    assert abs(mi([away(10, name="Bradford", kind="Town")], "Bradford") - 10) < 0.01


def test_miles_manchester_seen_from_leeds():
    manchester = hit("Manchester", 53.4794, -2.2453, "City", "North West")
    m = core.miles([LEEDS], [manchester], "Manchester", "Leeds")
    assert 33 < m < 39
    assert "%d miles away" % round(m) in sc(job(miles=m))[2]


def test_miles_own_place_prefers_city_then_town():
    otley = hit("Otley", 53.9060, -1.6910)  # about 9 miles from Leeds the city, hundreds from the village in Kent
    for hits in ([LEEDS_KENT, LEEDS], [LEEDS, LEEDS_KENT]):
        assert 8 < core.miles(hits, [otley], "Otley", "Leeds") < 11
    town = hit("Leeds", 50.0, -1.0, "Town")
    nearby = hit("Nearby", 50.0 + 4 * MILE, -1.0)
    assert abs(core.miles([LEEDS_KENT, town], [nearby], "Nearby", "Leeds") - 4) < 0.01  # a town beats the first hit
    hamlet = hit("Leeds", 50.0, -1.0, "Hamlet")
    assert abs(core.miles([hamlet, LEEDS_KENT], [nearby], "Nearby", "Leeds") - 4) < 0.01  # else the first


def test_miles_ambiguous_job_place_takes_the_nearest():
    wales = hit("Newport", 51.5842, -2.9977, "City", "Wales")
    wight = hit("Newport", 50.7, -1.29, "Town", "South East")
    essex = hit("Newport", 51.97, 0.22, "Village", "East of England")
    m = mi([wales, wight, essex], "Newport")
    assert 33 < m < 38, m
    assert sc(job(miles=m))[0] == 10


def test_miles_the_city_in_london_is_not_buckinghamshire():
    bucks = hit("The City", 51.65, -0.9, "Village", "South East")
    city = hit("The City", 51.5155, -0.0922, "Suburban Area", "London")
    assert mi([bucks], "The City, Central London") is None  # the word London drops every hit outside London
    assert 1 < mi([bucks, city], "The City, Central London") < 2
    assert mi([bucks], "The City") > 30  # without it the only place there is counts


def test_miles_postcode_hits():
    pc = hit("ec3r8ee", 51.5105, -0.0834, "", "London")
    out = hit("ec3r", 51.5105, -0.0834, "", None)  # an outcode has no region
    assert 1.5 < mi([pc], "Fenchurch St, London EC3R 8EE") < 2.5
    assert 1.5 < mi([out], "London EC3R") < 2.5
    assert 3.5 < core.miles([pc], [away(4, name="Dartford")], "Dartford", "EC3R 8EE") < 5


def test_score_distance_rules():
    far = sc(job(miles=40))
    assert far[0] == 10 and "40 miles away" in far[2]
    assert sc(job(miles=40, remote="Remote"))[0] == 50 and not any("away" in c for c in sc(job(miles=40, remote="Remote"))[2])  # Remote: nothing
    assert sc(job(miles=40, remote="Hybrid"))[0] == 15 and "40 miles away" in sc(job(miles=40, remote="Hybrid"))[2]  # Hybrid counts in full
    assert sc(job(miles=None))[0] == sc(job())[0] == 40 and sc(job(miles=None))[2] == sc(job())[2]
    assert core.score(job(), SETTINGS)[0] == 40  # a job without the key at all


def test_title_field():
    assert core.title_field({"title": "Senior Data Analyst (Leeds)"}, ["Python", "data analyst", "Analyst"]) == "data analyst"  # the first that fits
    assert core.title_field({"title": "Data Engineer"}, ["Data Analyst"]) is None  # every word of the field must be there
    assert core.title_field({"title": "Data Analyst"}, []) is None and core.title_field({"title": "Data Analyst"}, ["  "]) is None
    assert core.title_field({"title": None}, ["Data Analyst"]) is None and core.title_field({}, ["Data Analyst"]) is None


def test_score_watched_company():
    assert core.WATCHED_POINTS == 10
    j = job(company="NHS")
    base = sc(j)[0]
    n, pros, _ = sc(j, watched_companies=["NHS"])
    assert n == base + 10 and pros == ["One of the companies you watch"]
    assert sc(job(company="NHS Ltd"), watched_companies=["NHS"])[0] == base + 10  # a legal ending is not part of the name
    assert sc(job(company="Lloyds Banking Group plc"), watched_companies=["Lloyds Banking"])[0] == base + 10  # "group" and "plc" are not part of it
    assert sc(job(company="nhs"), watched_companies=["NHS"])[1] == ["One of the companies you watch"]  # case does not matter
    assert sc(job(company="Tesco"), watched_companies=["NHS"])[0] == base and sc(job(company="Tesco"), watched_companies=["NHS"])[1] == []
    assert sc(job(company="NHS Scotland"), watched_companies=["NHS"])[0] == base  # not a match on a first word
    assert sc(job(company=""), watched_companies=["NHS", ""])[0] == base  # no company, nothing to match, even with an empty name
    assert sc(job(), watched_companies=["NHS"])[0] == base  # a job with no company key at all
    assert sc(j)[0] == base and core.score(j, {"career_fields": [], "excluded_words": []})[0] == 40  # settings without the key
    # from any source, and it adds to the title points
    d = job(title="Data Analyst", company="NHS", source="reed", description="x" * 600)
    assert sc(d, watched_companies=["NHS"])[0] == sc(d)[0] + 10
    assert sc(d, watched_companies=["NHS"])[1] == ["Title matches your field 'Data Analyst'", "One of the companies you watch"]
    assert sc(job(company="NHS", salary="£90,000"), watched_companies=["NHS"])[0] <= 100  # still capped


def test_score_dartford_loses_30_points():
    j = job(title="Data Analyst", salary="£45,000", location="Dartford")
    assert core.score(j, SETTINGS, {"skills": ["SQL"]})[0] == 90
    assert core.score(dict(j, miles=16.4), SETTINGS, {"skills": ["SQL"]})[0] == 60
    assert core.score(dict(j, miles=3), SETTINGS, {"skills": ["SQL"]})[0] == 100


def test_matched_skills_title_and_description():
    j = {"title": "Python Developer", "description": "<li>Excel</li><li><b>sql</b></li>"}
    assert core.matched_skills(["Python", "Excel", "SQL"], j) == ["Python", "Excel", "SQL"]
    assert core.matched_skills(["Rust"], j) == [] and core.matched_skills(["SQL"], {"title": "x"}) == []


def skills_pros(j, skills):
    return [p for p in core.score(j, SETTINGS, {"skills": skills})[1] if p.startswith("Matches")]


def test_score_skills_pro_and_boost():
    j = job(description="Excel, SQL, Python and Tableau daily")
    four = ["Excel", "SQL", "Python", "Tableau"]
    assert core.score(j, SETTINGS, {"skills": four})[0] == core.score(j, SETTINGS)[0] + 16
    assert skills_pros(j, four) == ["Matches 4 of your skills: Excel, SQL, Python…"]
    assert skills_pros(j, four[:3]) == ["Matches 3 of your skills: Excel, SQL, Python"]
    assert skills_pros(j, ["SQL"]) == ["Matches 1 of your skills: SQL"]


def test_score_skills_capped():
    names = ["Excel", "SQL", "Python", "Tableau", "Java", "Rust"]
    j = job(description=", ".join(names))
    assert core.score(j, SETTINGS, {"skills": names})[0] == core.score(j, SETTINGS)[0] + core.SKILL_POINTS_CAP == core.score(j, SETTINGS)[0] + 20


def test_score_salary_dominates_skills():
    names = ["Excel", "SQL", "Python", "Tableau", "Java", "Rust"]
    skilled = core.score(job(description=", ".join(names)), SETTINGS, {"skills": names})[0]
    assert sc(job(salary="£45,000"))[0] > skilled
    assert core.SKILL_POINTS_CAP < core.SALARY_ABOVE_POINTS


def test_score_no_skills_no_effect():
    j = job(title="Data Analyst", salary="£45,000", description="Reporting work every day. " * 25)
    want = core.score(j, SETTINGS, None)
    for profile in ({}, {"skills": []}):
        assert core.score(j, SETTINGS, profile) == want


def test_score_no_match_on_full_description_costs_points():
    j = job(title="Data Analyst", salary="£45,000", description="Reporting work every day. " * 25)
    base, pros, cons = core.score(j, SETTINGS, None)
    five = ["Rust", "Go", "Java", "Ruby", "Perl"]
    n, p, c = core.score(j, SETTINGS, {"skills": five + ["Scala", "Swift", "Kotlin"]})
    assert n == base - 15 == base - core.SKILL_PENALTY and p == pros and c == cons + [core.NO_MATCH_CON]
    assert core.score(j, SETTINGS, {"skills": five[:3]})[0] == base - 6  # fewer skills say less: 2 points a skill
    assert core.score(j, SETTINGS, {"skills": five[:1]})[0] == base - 2
    assert core.score(j, SETTINGS, {"skills": ["Reporting"] + five})[0] > base  # one match: no penalty, a pro instead
    assert core.NO_MATCH_CON not in core.score(j, SETTINGS, {"skills": ["Reporting"] + five})[2]


def test_score_no_match_penalty_not_for_short_description():
    j = job(description="Reporting work")  # D-10: a snippet is not judged on few matches
    assert core.score(j, SETTINGS, {"skills": ["Rust", "Go", "Java"]})[0] == core.score(j, SETTINGS)[0] + 5
    assert core.NO_MATCH_CON not in core.score(j, SETTINGS, {"skills": ["Rust"]})[2]
    for st in ("reed", "pasted"):
        assert core.NO_MATCH_CON in core.score(dict(job(description="Reporting work"), details_status=st), SETTINGS, {"skills": ["Rust"]})[2]


def test_score_no_match_penalty_on_label_skills_reads_name():
    j = job(description="We use TypeScript every day. " * 25)
    assert core.NO_MATCH_CON not in core.score(j, SETTINGS, {"skills": ["Languages: TypeScript"]})[2]


def test_is_partial_rules():
    p = core.is_partial
    assert p(job(description="a" * 499)) and not p(job(description="a" * 500))
    assert p(job(description="<p>" + "a" * 499 + "</p>"))
    for st in ("reed", "pasted"):
        assert not p(job(description="short", details_status=st))
    for st in ("blocked", "pending", "ok"):
        assert p(job(description="short", details_status=st))
    assert p(job(description="short", source="remotive"))


def test_partial_skills_credit():
    snippet = "Excel, SQL, Python and Tableau daily"
    def delta(j, skills):
        return core.score(j, SETTINGS, {"skills": skills})[0] - core.score(j, SETTINGS, None)[0]
    j = job(description=snippet)
    assert delta(j, ["Rust"]) == 5 and not any("Matches" in p for p in core.score(j, SETTINGS, {"skills": ["Rust"]})[1])
    assert delta(j, ["Excel", "SQL", "Python", "Tableau"]) == 16
    assert delta(j, ["Excel"]) == 5 and delta(j, ["Excel", "SQL"]) == 8  # never below the neutral 5
    assert delta(job(description="Excel SQL Python Tableau Go R"), ["Excel", "SQL", "Python", "Tableau", "Go", "R"]) == 20
    assert delta(job(description="x" * 600), ["Rust"]) == -2
    for st in ("reed", "pasted"):
        done = job(description=snippet, details_status=st)
        assert delta(done, ["Rust"]) == -2 and core.PARTIAL_CON not in core.score(done, SETTINGS)[2]
    assert core.score(j, SETTINGS, {}) == core.score(j, SETTINGS, {"skills": []}) == core.score(j, SETTINGS)
    n, _, cons = core.score(j, SETTINGS)
    assert cons == ["Salary not listed", core.PARTIAL_CON] and n == 40  # D-11: no salary penalty


def test_score_skill_terms_exact():
    skills = ["C++", ".NET", "SQL"]
    assert skills_pros(job(description="We use C# and ASP.NET with MySQL"), skills) == []
    assert skills_pros(job(description="Modern C++ and .NET services"), skills) == ["Matches 2 of your skills: C++, .NET"]


def test_score_no_experience_gap_rule():
    j = job(description="5+ years of experience with SQL required")
    assert core.score(j, SETTINGS, {"skills": ["SQL"], "years": 1})[2] == core.score(j, SETTINGS)[2]


# --- saved answers ----------------------------------------------------------

def row(i, question, answer, updated="2026-10-19 10:00:00"):
    return {"id": i, "question": question, "answer": answer, "updated_at": updated}


VISA = row(1, "do you require visa sponsorship", "No")


def test_normalise_label_equivalence():
    assert core.normalise("Do you require visa-sponsorship?*") == "do you require visa sponsorship"


def test_find_answer_exact_beats_fuzzy():
    rows = [row(1, "do you require a visa sponsorship", "Yes"), VISA]
    hit = core.find_answer("Do you require visa sponsorship?", rows)
    assert hit["answer"] == "No" and hit["ratio"] == 1.0


def test_find_answer_fuzzy_hits():
    for label in ("Do you require sponsorship?", "Will you require visa sponsorship?", "Do you need visa sponsorship?"):
        hit = core.find_answer(label, [VISA])
        assert hit["answer"] == "No" and 0.85 <= hit["ratio"] < 1.0, label


def test_find_answer_wordy_variant_misses():
    assert core.find_answer("Do you now or in the future require visa sponsorship?", [VISA]) is None


def test_find_answer_highest_ratio_wins():
    rows = [row(1, "do you need visa sponsorship", "close", "2026-10-01 00:00:00"),
            row(2, "do you require visa sponsorship", "closer", "2026-10-20 00:00:00")]
    assert core.find_answer("do you require visa sponsorships", rows)["answer"] == "closer"
    rows[1]["updated_at"] = "2026-09-01 00:00:00"  # the later date must not beat the better ratio
    assert core.find_answer("do you require visa sponsorships", rows)["answer"] == "closer"


def test_find_answer_tie_most_recent():
    a = row(1, "do you need visa sponsorship a", "A", "2026-10-01 00:00:00")
    b = row(2, "do you need visa sponsorship b", "B", "2026-10-02 00:00:00")
    assert core._ratio("do you need visa sponsorship", a["question"]) == core._ratio("do you need visa sponsorship", b["question"])
    assert core.find_answer("do you need visa sponsorship", [a, b])["answer"] == "B"
    assert core.find_answer("do you need visa sponsorship", [b, a])["answer"] == "B"
    a["updated_at"] = b["updated_at"]
    assert core.find_answer("do you need visa sponsorship", [a, b])["answer"] == "B"  # higher id


def test_find_answer_skips_empty_answers():
    assert core.find_answer("do you require visa sponsorship", [row(1, "do you require visa sponsorship", "")]) is None
    assert core.find_answer("do you require visa sponsorship", [row(1, "do you require visa sponsorship", "   ")]) is None
    rows = [row(1, "do you require visa sponsorship", ""), row(2, "do you require a visa sponsorship", "Yes")]
    assert core.find_answer("do you require visa sponsorship", rows)["answer"] == "Yes"


def addr(**parts):
    names = {"l1": "address line 1", "l2": "address line 2", "city": "city or town", "post": "postcode"}
    return [row(i, names[k], v) for i, (k, v) in enumerate(parts.items(), 10)]


def test_address_aliases_map_to_the_four_fields():
    rows = addr(l1="1 High St", l2="Flat 2", city="Leeds", post="LS1 4AB")
    for labels, want in ((["Address line 1", "Address 1*", "Street address line 1", "Address line one"], "1 High St"),
                         (["Address line 2", "Address 2", "Street Address Line 2", "Address line two"], "Flat 2"),
                         (["City", "Town", "City/Town", "Town or city", "Town/City*"], "Leeds"),
                         (["Postcode", "Post code", "Postal code", "ZIP", "Zip/Postal code", "Zip code"], "LS1 4AB")):
        for label in labels:
            hit = core.find_answer(label, rows)
            assert hit and hit["answer"] == want and hit["ratio"] == 1.0, label


def test_blank_line_2_is_not_filled_with_line_1():
    rows = addr(l1="1 High St", l2="", city="Leeds")
    assert core.find_answer("Address line 2", rows) is None
    assert core.find_answer("Address Line 2 (optional)", rows) is None
    assert core.find_answer("Address line 1", rows)["answer"] == "1 High St"
    # a number mismatch only blocks fuzzy hits: a weaker candidate with the same numbers still wins
    rows = [row(1, "address line 2", "Flat 2"), row(2, "address line 1", "1 High St")]
    assert core.find_answer("Address line 2", rows)["answer"] == "Flat 2"


def test_full_address_joins_the_parts():
    rows = addr(l1="1 High St", l2="Flat 2", city="Leeds", post="LS1 4AB")
    for label in ("What is your address?", "Your address", "Full address", "Home address", "Current address"):
        hit = core.find_answer(label, rows)
        assert hit["answer"] == "1 High St, Flat 2, Leeds, LS1 4AB" and hit["ratio"] < 1.0 and hit["option"] is None, label
    assert core.find_answer("Full address", addr(l1="1 High St", l2="", city="Leeds", post=" "))["answer"] == "1 High St, Leeds"
    assert core.find_answer("Full address", rows, ["Home", "Work"]) is None
    assert core.find_answer("Full address", addr(l1="", l2="Flat 2", city="Leeds")) is None
    own = rows + [row(99, "what is your address", "Old typed address")]
    assert core.find_answer("What is your address?", own)["answer"] == "Old typed address"
    assert core.find_answer("Address", rows) is None  # bare Address is line 1 only on forms with separate fields


def test_find_answer_numbers_must_agree_for_fuzzy_hits():
    assert core.find_answer("Reference 2 name", [row(1, "reference 1 name", "Sam")]) is None
    assert core.find_answer("Reference 1 name", [row(1, "reference 1 name", "Sam")])["answer"] == "Sam"


def test_find_answer_empty_inputs():
    assert core.find_answer("", [VISA]) is None
    assert core.find_answer("???", [VISA]) is None
    assert core.find_answer("do you require visa sponsorship", []) is None


def test_find_answer_free_text():
    for options in (None, []):
        hit = core.find_answer("do you require visa sponsorship", [VISA], options)
        assert hit["option"] is None and hit["answer"] == "No"


def test_map_option_exact_case_insensitive():
    assert core.map_option("no", ["Yes", "No"]) == "No"


def test_map_option_yes_no_prefix():
    assert core.map_option("Yes", ["Yes, I have the right to work", "No, I do not"]) == "Yes, I have the right to work"
    assert core.map_option("Yes, I do", ["Yes", "No"]) == "Yes"


def test_map_option_ambiguous_never_guesses():
    opts = ["Yes - UK citizen", "Yes - with visa", "No"]
    assert core.map_option("Yes", opts) is None
    assert core.find_answer("do you require visa sponsorship", [row(1, "do you require visa sponsorship", "Yes")], opts) is None


def test_map_option_fuzzy():
    assert core.map_option("Prefer not to say", ["Male", "Female", "I prefer not to say"]) == "I prefer not to say"


def test_find_answer_unmappable_returns_none():
    assert core.find_answer("do you require visa sponsorship", [row(1, "do you require visa sponsorship", "Maybe")],
                            ["Yes", "No"]) is None


def test_find_answer_long_label_fast():
    rows = [row(i, "question number %d about something %s" % (i, "x" * (i % 40)), "a") for i in range(200)]
    t0 = time.time()
    core.find_answer("do you require visa sponsorship " * 3000, rows)
    assert time.time() - t0 < 1


def test_block_length_boundary():
    assert core.answer_block_reason("q", "a" * 300) is None
    assert core.answer_block_reason("q", "a" * 301) == "longer than 300 characters"
    assert core.answer_block_reason("q", " " + "a" * 300 + " ") is None


def test_block_company_in_question_or_answer():
    for company in ("Acme Ltd", "  Acme  "):
        assert core.answer_block_reason("q", "I like ACME a lot", company) == "mentions the company"
        assert core.answer_block_reason("Why Acme?", "my reasons", company) == "mentions the company"


def test_block_company_whole_words():
    assert core.answer_block_reason("q", "I am paying off debt", "BT") is None
    assert core.answer_block_reason("q", "I worked at BT for 3 years", "BT") == "mentions the company"


def test_block_without_company():
    for company in ("", None, "X"):
        assert core.answer_block_reason("Why Acme?", "I like Acme", company) is None
    assert core.answer_block_reason("Why Acme?", "", "Acme") is None


EMPTY_PROFILE = {"name": "", "email": "", "phone": "", "linkedin": "", "skills": []}


def test_extract_profile_empty():
    assert core.extract_profile("") == EMPTY_PROFILE


def test_extract_email():
    assert core.extract_profile("Contact: jane.doe+cv@example.co.uk | 07700 900123")["email"] == "jane.doe+cv@example.co.uk"


def test_extract_phone_formats():
    for phone in ("07700 900123", "+44 (0)20 7946 0958", "+44 7700 900 123", "(555) 123-4567"):
        assert core.extract_profile("Jane Doe\nCall " + phone + "\n")["phone"] == phone, phone


def test_extract_phone_rejects_years_and_refs():
    assert core.extract_profile("Data Analyst 2019 - 2023")["phone"] == ""
    assert core.extract_profile("Ref 12345678901234")["phone"] == ""


def test_extract_linkedin():
    for text, want in (("linkedin.com/in/jane-doe-123", "https://linkedin.com/in/jane-doe-123"),
                       ("https://www.linkedin.com/in/jsmith/", "https://www.linkedin.com/in/jsmith"),
                       ("uk.linkedin.com/in/mjw", "https://uk.linkedin.com/in/mjw")):
        assert core.extract_profile(text)["linkedin"] == want, text


def test_extract_name():
    name = lambda text: core.extract_profile(text)["name"]  # noqa: E731
    assert name("Jane Doe\njane@example.com") == "Jane Doe"
    assert name("Curriculum Vitae\nJOHN O'NEILL-SMITH") == "John O'Neill-Smith"
    assert name("Mary-Jane Watson") == "Mary-Jane Watson"
    assert name("Dr. Ana Maria Lopez") == "Dr. Ana Maria Lopez"
    assert name("jane@example.com\nJane Doe") == "Jane Doe"


def test_extract_skills_section_and_known():
    text = "\n".join(["Jane Doe", "Key Skills", "Excel, SQL (advanced); Stakeholder management | CI/CD",
                       "Experience", "Built dashboards in Tableau and Python"])
    skills = core.extract_profile(text, ["Excel", "SQL", "Python", "Tableau", "R"])["skills"]
    assert skills[:4] == ["Excel", "SQL", "Python", "Tableau"], skills
    assert skills[4:] == ["Stakeholder management", "CI/CD"], skills
    assert not any("dashboards" in s for s in skills)


def test_extract_skills_drops_sentences():
    text = "Skills\nCommunicating clearly with executives across the business, Excel"
    assert core.extract_profile(text)["skills"] == ["Excel"]


def test_extract_skills_label_prefix_and_stops_at_next_section():
    text = "\n".join(["Jane Doe", "SKILLS", "Languages & Frameworks: TypeScript, React", "Tools & Technologies: Git, VS Code",
                       "Concepts: Frontend Architecture, Code Review", "PROJECT HIGHLIGHTS", "built a model to score the next team",
                       "PROFESSIONAL EXPERIENCE", "Acme Ltd", "Software Developer"])
    assert core.extract_profile(text)["skills"] == ["TypeScript", "React", "Git", "VS Code", "Frontend Architecture", "Code Review"]


def test_extract_skills_non_software_cv():
    text = "\n".join(["Sam Care", "Key Skills", "Care plans: Medication administration, First aid", "Safeguarding",
                       "Professional Experience", "Senior Carer at Oak House", "Education", "NVQ Level 3"])
    assert core.extract_profile(text)["skills"] == ["Medication administration", "First aid", "Safeguarding"]
    text = "\n".join(["Skills", "Customer experience, Lesson planning", "Career History", "Teacher, Elm School"])
    assert core.extract_profile(text)["skills"] == ["Customer experience", "Lesson planning"]


def test_extract_skills_pdf_bullets():
    sk = lambda t: core.extract_profile(t)["skills"]
    assert sk("Jane Doe\njane@example.com\nSKILLS\n\x00 Python\n\x00 Excel\n\x00 Data Analysis\nEXPERIENCE\nDid things") == ["Python", "Excel", "Data Analysis"]
    assert sk("Jane Doe\njane@example.com\nKey Skills\n● Python\n▪ SQL\n➢  Tableau\n✓  Power BI\n◦ Stakeholder management\nEducation\nBSc") == [
        "Python", "SQL", "Tableau", "Power BI", "Stakeholder management"]
    assert sk("Jane Doe\nSkills\n- C#, .NET, C++\n- Node.js\n* R\nEducation") == ["C#", ".NET", "C++", "Node.js", "R"]
    assert sk("Jane Doe\nSKILLS\n● DATA ANALYSIS\n● SQL\nEDUCATION\nBSc") == ["DATA ANALYSIS", "SQL"]


def test_extract_skills_pdf_stops():
    sk = lambda t: core.extract_profile(t)["skills"]
    assert sk("Jane Doe\njane@example.com\nSKILLS\n• Python\n• SQL\nACCOMPLISHMENTS\n• Won a prize\nHOBBIES\n• Rugby") == ["Python", "SQL"]
    assert sk("Jane Doe\njane@example.com\nSKILLS\nPython\nSQL\nExcel\nHOBBIES\nRugby\nEXPERIENCE\nx") == ["Python", "SQL", "Excel"]
    assert sk("Jane Doe\nSkills\nPython, SQL\nHobbies & Interests\nRugby") == ["Python", "SQL"]
    assert sk("Jane Doe\nSkills\nPython\nLeadership\nExcel\nEducation\nBSc") == ["Python", "Leadership", "Excel"]


def test_extract_skills_pdf_spaced_heading():
    text = "Jane Doe\njane@example.com\nS K I L L S\nPython, SQL, Excel\nEDUCATION\nBSc"
    assert core.extract_profile(text)["skills"] == ["Python", "SQL", "Excel"]


def test_extract_skills_pdf_wrapped_lines():
    text = ("Jane Doe\njane@example.com\nSkills\nPython, SQL, Microsoft Excel,\nJupyter Notebook, Stakeholder\n"
            "Management, Tableau, Power\nBI, Data Visualisation\nEducation\nBSc")
    assert core.extract_profile(text)["skills"] == ["Python", "SQL", "Microsoft Excel", "Jupyter Notebook",
                                                    "Stakeholder Management", "Tableau", "Power BI", "Data Visualisation"]
    text = ("Jane Doe\nData analyst with five years of experience building dashboards and reports for finance teams in large retail\n"
            "Skills\nPython, SQL, Excel\nProject management, Stakeholder engagement\nExperience\nx")
    assert core.extract_profile(text)["skills"] == ["Python", "SQL", "Excel", "Project management", "Stakeholder engagement"]


def test_saved_label_prefix_still_matches_and_reads_in_cover_letter():
    j = {"title": "Dev", "description": "We use TypeScript and Git every day"}
    saved = ["Languages & Frameworks: TypeScript", "Tools & Technologies: Git", "Rust"]
    assert core.matched_skills(saved, j) == ["TypeScript", "Git"]
    assert core.cover_letter({"skills": saved}, {"title": "x"}, "{top_skills}") == "TypeScript, Git and Rust"


def test_has_term_symbols():
    assert core.has_term("We use C++ and Node.js daily", "C++")
    assert core.has_term("a .NET dev", ".NET")
    assert core.has_term("Experience with SQL.", "SQL")
    assert not core.has_term("We use C# and .NET", "C")
    assert not core.has_term("MySQL database", "SQL")
    assert not core.has_term("ASP.NET", ".NET")


def test_known_skills_default_empty():
    text = "Care Assistant\nSkills\nFirst aid, Safeguarding\nExperience\nMedication administration and Excel"
    assert core.extract_profile(text)["skills"] == ["First aid", "Safeguarding"]
    skills = core.extract_profile(text, ["Medication administration"])["skills"]
    assert skills == ["Medication administration", "First aid", "Safeguarding"], skills


def test_dedupe_skills():
    assert core.dedupe_skills(["SQL", "sql", " Excel ", "", "excel"]) == ["SQL", "Excel"]


def test_merge_profile_fills_only_empty():
    current = {"name": "Janet D", "email": "", "phone": " ", "linkedin": "", "skills": ["sql"]}
    extracted = {"name": "Jane Doe", "email": "jane@example.com", "phone": "07700 900123",
                 "linkedin": "", "skills": ["SQL", "Excel"]}
    before = (dict(current, skills=list(current["skills"])), dict(extracted, skills=list(extracted["skills"])))
    out = core.merge_profile(current, extracted)
    assert out == {"name": "Janet D", "email": "jane@example.com", "phone": "07700 900123",
                   "linkedin": "", "skills": ["sql", "Excel"]}
    assert (current, extracted) == before


def test_extract_profile_adversarial_fast():
    start = time.time()
    core.extract_profile("+44 (0) 1-2.3 @a.b linkedin.com/in/ " * (200000 // 37))
    assert time.time() - start < 2

# --- cover letter -----------------------------------------------------------

ALL = "{name}|{email}|{phone}|{company}|{job_title}|{top_skills}|{date}"
DAY = datetime.date(2026, 10, 19)
JANE = {"name": "Jane Doe", "email": "jane@example.com", "phone": "07700 900123", "skills": ["Excel", "SQL", "Python"]}


def test_cover_letter_fills_placeholders():
    j = {"title": "Data Analyst", "company": " Acme ", "description": "SQL and Excel"}
    assert core.cover_letter(JANE, j, ALL, DAY) == \
        "Jane Doe|jane@example.com|07700 900123|Acme|Data Analyst|Excel and SQL|19 October 2026"


def test_cover_letter_unknown_and_missing():
    assert core.cover_letter({"name": "J"}, {}, "{foo} {Name} [{phone}]", DAY) == "{foo} {Name} []"
    assert core.cover_letter({}, {}, ALL, DAY) == "||||||19 October 2026"


def test_cover_letter_top_skills():
    def top(skills, text):
        return core.cover_letter({"skills": skills}, {"description": text}, "{top_skills}", DAY)
    assert top(["A", "B", "C", "D"], "") == "A, B and C"
    assert top(["A", "B", "C", "D"], "A B C D") == "A, B and C"
    assert top(["A", "B", "C"], "B and C") == "B and C"
    assert top(["A", "B", "C"], "C") == "C"
    assert top([], "A") == ""


def test_cover_letter_never_invents_skills():
    j = {"description": "Python, Java and SQL required"}
    assert core.cover_letter({"skills": ["Excel"]}, j, "{top_skills}", DAY) == "Excel"


def test_cover_letter_braces_literal():
    t = "{name.__class__} {0} {} and a stray { or }"
    assert core.cover_letter(JANE, {}, t, DAY) == t


def test_cover_letter_english_months():
    assert core.cover_letter({}, {}, "{date}", datetime.date(2027, 1, 1)) == "1 January 2027"
    assert core.cover_letter({}, {}, "{date}", datetime.date(2026, 12, 31)) == "31 December 2026"


def test_cover_letter_pure():
    profile, j = dict(JANE, skills=list(JANE["skills"])), {"title": "T", "company": " C ", "description": "SQL"}
    before = (dict(profile), dict(j))
    assert core.cover_letter(profile, j, ALL, DAY) == core.cover_letter(profile, j, ALL, DAY)
    assert (profile, j) == before


def test_private_host_shorthands_refused():
    assert not core.ALLOW_PRIVATE_HOSTS
    for host in ("127.1", "2130706433", "0x7f000001", "017700000001", "localhost.", "0", "10.1", "[::1]",
                 "[::ffff:127.0.0.1]", "127.0.0.1.", ".", "100.64.0.1", "100.127.255.254", "224.0.1.1"):
        url = "http://%s/x" % host
        assert not core.http_url(url) and not core.fetchable(url), url
    assert core.http_url("https://www.reed.co.uk./jobs/1") and core.http_url("https://8.8.8.8/")


def test_fetchable_resolves_every_address():
    real = core.socket.getaddrinfo
    answers = {"lan.example": ["93.184.216.34", "192.168.1.1"], "pub.example": ["93.184.216.34", "2606:2800:220:1::"]}

    def fake(host, port):
        if host not in answers:
            raise core.socket.gaierror("no such host")
        return [(0, 0, 0, "", (ip, 0)) for ip in answers[host]]

    core.socket.getaddrinfo = fake
    try:
        assert core.http_url("http://lan.example/") and not core.fetchable("http://lan.example/")
        assert core.fetchable("https://pub.example/a") and core.fetchable("https://pub.example./a")
        assert not core.fetchable("https://missing.example/")
        assert not core.fetchable("https://uk.indeed.com/viewjob") and not core.fetchable("https://www.linkedin.com./jobs")
    finally:
        core.socket.getaddrinfo = real


def test_company_key():
    for n in ("Acme Ltd", "ACME Limited", "acme plc", "Acme Group", "Acme LLP"):
        assert core.company_key(n) == "acme", n
    assert core.company_key("Marks & Spencer plc") == core.company_key("Marks and Spencer") == "marks spencer"
    assert core.company_key("") == "" and core.company_key(None) == ""
    assert core.company_key("The Group") == "the group"


def test_reed_match_rules():
    def r(title, company="Acme Limited", loc="London"):
        return {"jobId": 1, "jobTitle": title, "employerName": company, "locationName": loc}

    def match(title, results, company="Acme Ltd", loc="Leeds"):
        return core.reed_match({"title": title, "company": company, "location": loc}, results)

    a = r("Data Analysts")
    assert match("Data Analyst", [a]) is a  # ratio >= 0.9, location never required
    assert match("Data Analyst", [r("Data Analyst", "Other Co")]) is None
    assert match("Software Engineer", [r("Software Engineer II")]) is None  # ratio 0.919 but a level word on one side
    assert match("Data Analyst", [r("Senior Data Analyst")]) is None
    assert match("Data Analyst", [r("Data Analyst")], company="") is None
    assert match("Senior Data Analyst", [r("Senior Data Analyst")]) is not None  # level on both sides is fine
    far, near = r("Data Analyst", loc="Leeds, West Yorkshire"), r("Data Analysts", loc="Leeds")
    assert match("Data Analyst", [near, far], loc="Leeds, West Yorkshire") is far  # location beats a higher ratio
    assert match("Data Analyst", [near, r("Data Analyst", loc="Bath")], loc="Manchester")["locationName"] == "Bath"  # ratio wins


def test_is_board():
    for url, source in [("https://www.linkedin.com/jobs/view/1", ""), ("https://linkedin.com/x", ""), ("https://uk.indeed.com/viewjob?jk=1", ""),
                        ("https://www.reed.co.uk/jobs/1", ""), ("https://www.cv-library.co.uk/job/1", ""), ("https://www.totaljobs.com/job/1", ""),
                        ("https://www.adzuna.co.uk/jobs/details/1", ""), ("https://adzuna.co.uk/x", ""), ("https://example.com", "adzuna"),
                        ("https://boards.greenhouse.io/acme/jobs/1", "cv-library"), ("https://example.com", "reed")]:
        assert core.is_board(url, source), (url, source)
    for url, source in [("https://linkedin.com.evil.io/x", ""), ("https://notreed.co.uk/x", ""), ("https://boards.greenhouse.io/acme/jobs/1", ""),
                        ("https://jobs.lever.co/acme/1", ""), ("https://example.com", ""), ("http://[", ""), (None, ""),
                        ("https://boards.greenhouse.io/acme/jobs/1", "remotive"), ("https://notadzuna.co.uk/x", ""), ("https://adzuna.co.uk.evil.io/x", "")]:
        assert not core.is_board(url, source), (url, source)
    assert core.board_of("https://secure.totaljobs.com/apply") == core.board_of("https://www.totaljobs.com/job/1") == "totaljobs.com"
    assert core.board_of("https://totaljobs.com.evil.io/x") == core.board_of("https://example.com") == core.board_of(None) == ""
    assert core.never_fetch("https://www.reed.co.uk/jobs/1") is False
    assert core.NEVER_FETCH_DOMAINS == ("linkedin.com", "indeed.com", "adzuna.co.uk") and core.NEVER_FETCH_SOURCES == ("linkedin", "indeed", "adzuna")


def test_is_signin():
    for url in ["https://accounts.google.com/o/oauth2/v2/auth?x=1", "https://login.microsoftonline.com/common/oauth2", "https://login.live.com/",
                "https://appleid.apple.com/auth/authorize", "https://ACCOUNTS.GOOGLE.COM./x", "https://eu.login.microsoftonline.com/x"]:
        assert core.is_signin(url), url
    for url in ["https://accounts.google.com.evil.io/x", "https://notaccounts.google.com/x", "https://google.com/", "https://mail.google.com/",
                "https://login.live.com.evil.io/", "https://evil.io/?u=https://accounts.google.com/", "http://[", None, ""]:
        assert not core.is_signin(url), url
    assert not core.is_board("https://accounts.google.com/") and not core.is_signin("https://www.linkedin.com/jobs/view/1")


def test_own_browser():
    for url in ["https://www.cv-library.co.uk/job/225939425/net-software-developer?utm_source=adz", "https://cv-library.co.uk/login?jobId=1",
                "https://WWW.CV-LIBRARY.CO.UK./x"]:
        assert core.own_browser(url), url
    for url in ["https://cv-library.co.uk.evil.io/x", "https://notcv-library.co.uk/x", "file://cv-library.co.uk/etc/passwd", "javascript:alert(1)",
                "https://www.adzuna.co.uk/jobs/land/ad/1", "https://www.reed.co.uk/jobs/1", "http://[", None, ""]:
        assert not core.own_browser(url), url
    assert core.OWN_BROWSER_DOMAINS == ("cv-library.co.uk",) and set(core.OWN_BROWSER_DOMAINS) <= set(core.BOARD_DOMAINS)


def test_adzuna_never_fetched():
    assert core.never_fetch("https://www.adzuna.co.uk/jobs/details/1") and core.never_fetch("https://adzuna.co.uk/x")
    assert not core.never_fetch("https://notadzuna.co.uk/x") and not core.never_fetch("https://adzuna.co.uk.evil.io/x")
    assert not core.fetchable("https://www.adzuna.co.uk/jobs/details/1")  # no request, and no hop of a redirect either
    s = {"excluded_words": []}
    short = {"url": "https://www.adzuna.co.uk/jobs/details/1", "source": "adzuna", "title": "Nurse", "description": "short"}
    assert core.details_plan(short, s) == "lookup"  # only the Reed lookup, like LinkedIn and Indeed
    assert core.details_plan(dict(short, source="remotive"), s) == "lookup"  # by link host alone
    cut = dict(short, description="a" * 500)  # every Adzuna ad is cut there, so a full-length one is still not the whole ad
    assert core.details_plan(cut, s) == "lookup" and core.is_partial(cut) and core.is_partial(dict(cut, details_status="blocked"))
    assert not core.is_partial(dict(cut, details_status="reed")) and not core.is_partial(dict(cut, details_status="pasted"))
    assert "short snippet" in core.PARTIAL_CON and "alert" not in core.PARTIAL_CON  # Adzuna is not an alert


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
    print("ok: %d tests" % len(tests))
