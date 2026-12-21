# API Coverage — Adzuna (UK jobs)

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Surface taken from Adzuna's endpoint reference (https://developer.adzuna.com/activedocs) and search docs, read 2026-12-21 for 09-SPEC, plus the real-key check recorded in 09-SPEC. Not re-read when this matrix was written. Adzuna was first integrated in plan 02-02 and removed on 2026-10-21; see `02-watcher-and-more-sources/COVERAGE.md`. This is a fresh decision for each row, not a carry-over.

| capability | decision | reason |
|---|---|---|
| Job search (GET /v1/api/jobs/gb/search/1) | INTEGRATE | plan 09-01: one search per career field, newest first |
| Search params: what, where, distance, salary_min, salary_include_unknown | INTEGRATE | plan 09-01: distance=25 because the default is only 5 km; unknown salaries kept |
| Search params: results_per_page=50, sort_by=date, max_days_old=30 | INTEGRATE | plan 09-01: newest first, last 30 days |
| Search param: company (a watched company's own search) | INTEGRATE | built in plan 09-03 |
| Top companies (GET /v1/api/jobs/gb/top_companies) | INTEGRATE | built in plan 09-03: the names offered to click; `canonical_name` is the usable one, `display_name` was empty |
| Result fields: id, title, company, location, description | INTEGRATE | the job dict; id builds the stored details link |
| Result fields: salary_min, salary_max, salary_is_predicted, contract_* | INTEGRATE | salary and job type (contract_type, contract_time); a predicted salary is blanked |
| Result field: redirect_url | OPT-OUT | holds the Application ID and part of it changes on every search, so it is never stored, returned or logged |
| Result fields: created, category, latitude, longitude, adref | OPT-OUT | not used by scoring or the job dict |
| Search params: what_and, what_phrase, what_or, what_exclude, title_only | OPT-OUT | the app ranks by score and has its own excluded words instead of hiding jobs at the source |
| Search params: category, location0 to location7 | OPT-OUT | one search by job title and a free-text place is enough; category filters are out of scope (09-SPEC) |
| Search params: salary_max, full_time, part_time, contract, permanent | OPT-OUT | the app ranks by score instead of hiding jobs |
| Search params: sort_dir, content-type | OPT-OUT | the defaults are right; JSON is asked for with the Accept header |
| Search paging (page 2 and beyond, results_per_page above 50) | OPT-OUT | first page only per field each poll, like Reed (09-SPEC: not more than the first 50 results) |
| Countries other than gb | OPT-OUT | UK only (09-SPEC) |
| Categories (GET .../categories) | OPT-OUT | category filters are not used |
| Geodata (GET .../geodata) | OPT-OUT | salary by place statistics are out of scope (09-SPEC) |
| Histogram (GET .../histogram) | OPT-OUT | salary statistics are out of scope (09-SPEC) |
| Historical salary (GET .../history) | OPT-OUT | salary statistics are out of scope (09-SPEC) |
| Version (GET .../version) | OPT-OUT | not needed |
| The adzuna.co.uk job pages | OPT-OUT | never requested: the site refused a plain automated request with a 403 on 2026-12-21; the app only opens the link in the person's own browser |
