---
quick_id: 261221-cvm
slug: cv-match-scoring
date: 2026-12-21
status: complete
---

# CV match counts for more

Points agreed with the owner on 2026-12-21.

- Each profile skill found in a job adds 4 points, up to 20 (was 2, up to 10).
- A full description that names none of them loses 15, or 2 a skill for a profile with fewer than 8, with the con "None of your skills are in the
  description". A short or cut-off description is never penalised, and a profile with no skills is not affected.
- The starting score is 40 (was 50). With the old one, 18 of the owner's 265 jobs tied at 100; now 2 do.
- Reading skills from a CV: a "Languages & Frameworks:" label is no longer glued to the first skill, and the list ends at the next heading. Labels on
  skills saved earlier are ignored when matching and in cover letters. Saved skills are never rewritten, so junk entries are deleted on Profile by hand.
- New jobs are re-scored once at every start, so an update to the rules never leaves old and new scores side by side.

Rejected: TF-IDF similarity between the CV and the ad. It ranked much like skill matching (rank correlation 0.89), needs tuning for each CV, and
could not give a reason on the card.
