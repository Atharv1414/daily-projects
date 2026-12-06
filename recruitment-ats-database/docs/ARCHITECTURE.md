# Architecture: Recruitment ATS Database

An applicant tracking system for **Larkspur Talent**, a fictional UK recruitment agency, built as a PostgreSQL 17 database. The business rules live in the database (constraints, triggers and PL/pgSQL functions), so every client, whether an API, a script or someone in `psql`, gets the same guarantees.

```mermaid
flowchart TB
    subgraph Callers
        APP["Application / API<br/>(sets ats.user_id per request)"]
        REP["Reporting tools"]
        JOB["Scheduler<br/>expire_offers · retention_sweep · refresh"]
    end
    subgraph Functions["PL/pgSQL entry points"]
        SUB[submit_application]
        MOVE[move_application]
        SCH[schedule_interview / free_slots]
        OFF[extend_offer · accept_offer · decline_offer]
        SRCH[search_candidates · match_candidates]
        DUP[find_duplicate_candidates · merge_candidates]
    end
    subgraph Data["Tables (RLS on the ones with personal data)"]
        CAND[(candidate · candidate_skill · candidate_eo)]
        REQ[(requisition · requisition_skill)]
        APPL[(application · application_stage_history)]
        IV[(interview · scorecard · calendar_block)]
        PLC[(offer · placement · candidate_ownership)]
    end
    subgraph Views["Reporting"]
        V1[funnel · stage_durations · time_to_hire]
        V2[recruiter_fees_monthly · eo_shortlisting]
        MV[[requisition_pipeline<br/>materialised view]]
    end
    APP --> SUB & MOVE & SCH & OFF & SRCH & DUP
    JOB --> OFF & MV
    SUB --> APPL & PLC
    MOVE --> APPL
    SCH --> IV
    OFF --> PLC & APPL & REQ
    SRCH --> CAND
    REP --> V1 & V2 & MV
    V1 & V2 --> APPL & PLC & CAND
```

## Migrations

| File | What it adds |
|---|---|
| `V001__foundation` | `pg_trgm`, `btree_gist`, roles, enums, email/phone normalisation, bank holidays, working-day arithmetic |
| `V002__clients_people_skills` | Clients, teams, users, candidates (generated normalised columns and a weighted `tsvector`), the skills tree with a cycle guard and a recursive closure view |
| `V003__requisitions` | Requisitions with salary-band rules, skill requirements and JSONB knock-out screening rules |
| `V004__applications_pipeline` | Applications, the stage-transition table, stage history with an exclusion constraint, `move_application`, six-month fee ownership, `submit_application` |
| `V005__interviews` | Interviews with two exclusion constraints, UK working-hours check, calendar blocks, `free_slots`, scorecards and calibration |
| `V006__offers_placements` | Offers, placements with a generated fee, last-opening locking, offer expiry, early-leaver rebates |
| `V007__search_matching_dedupe` | GIN full-text and trigram indexes, search, scored matching, duplicate detection and merging |
| `V008__privacy_and_monitoring` | Equal-opportunities data, UK GDPR retention sweep, the shortlisting fairness view |
| `V009__reporting` | Funnel (`GROUPING SETS`), stage durations (percentiles), time to hire, fees with running totals, stalled applications, job-search episodes (gaps and islands), materialised pipeline board |
| `V010__row_level_security` | Policies for recruiters, hiring managers and reporting |

## Key decisions and trade-offs

| Decision | Chosen | Rejected, and why |
|---|---|---|
| Where the rules live | In the database: constraints first, triggers where a rule spans tables, functions for multi-step changes | In application code only: every new client (a script, an import, a second service) would have to re-implement and could bypass them. |
| Pipeline state | An enum plus a `stage_transition` table, a guard trigger and `move_application()` | A free-text status: anything goes. Hard-coding transitions in a trigger: changing the process would need a migration of code, not data. |
| Stage history | `tstzrange` per stage with `EXCLUDE USING gist (application_id WITH =, during WITH &&)` and a partial unique index for the one open row | A log of events with timestamps only: durations need window functions on every query, and nothing stops two "current" stages. |
| Double-booking | Exclusion constraints on interviewer and candidate slots, ignoring cancelled interviews | Check-then-insert in a function: two concurrent bookings can both pass the check. The constraint is safe under any concurrency. |
| Filling the last opening | `SELECT … FOR UPDATE` on the requisition, always locked before the offer | Optimistic retry: correct but needs retry logic in every caller. Serialisable isolation everywhere: more aborts for unrelated work. |
| Fee ownership | `daterange` with an exclusion constraint per client and candidate; back-dated claims stop where a later one begins | A unique key on (client, candidate): cannot express "for six months", so ownership would never expire. |
| Matching | A transparent score (60% skills, 25% salary, 15% notice) with the skills tree applied | A learned model: no labelled outcomes, and a recruiter must be able to explain why someone was suggested. |
| Duplicate detection | Same normalised phone, or similar name (trigram) **plus** same area, salary expectation and notice | Name and area alone: on an earlier 20,000-candidate seed this flagged 18,033 pairs, almost all different people with common names. |
| Fairness check | Four-fifths impact ratio against the best group, **and** a two-proportion z-test of the group against everyone else | Testing against the best group: the luckiest group becomes the yardstick, which gave six false alarms in testing. |
| Privacy | Anonymise in place (keep history and placements, drop personal data); special category data in a table nobody can read directly | Hard delete: breaks funnel and fee reporting and foreign keys. |
| Access control | Row-level security with security-definer helper functions and a per-request `ats.user_id` | Separate database roles per person: unmanageable, and views per role duplicate logic. |

## Performance (Apple M2, 20,000 candidates, 14,301 applications)

| Query | Without index | With index |
|---|---|---|
| Full-text CV search | 6.235 ms (Seq Scan) | 0.898 ms (Bitmap Index Scan on `candidate_search_idx`) |
| Fuzzy name lookup (trigram) | 18.849 ms (Seq Scan) | 2.929 ms (Bitmap Index Scan on `candidate_name_trgm_idx`) |
| Pipeline for one requisition | 0.539 ms (Index Scan on the unique key) | 0.292 ms (Index Only Scan on `application_requisition_stage_idx`) |

Best of five runs, planning plus execution, from `scripts/bench.sh`. The seed itself (20,000 candidates walked through the pipeline by the real functions) takes 35 seconds.

## Known limitations and next steps

- The phone normaliser understands UK formats; international numbers are only reduced to digits.
- `find_duplicate_candidates` is a self-join that is fine at tens of thousands of candidates; at millions it should run in blocks (by postcode area) on a schedule.
- `free_slots` checks one day at a time and does not know interviewers' own working patterns.
- Interview times in the seed are inserted directly, not through `schedule_interview`, so some are outside working hours.
- No migration tool is bundled: `scripts/test.sh` applies files in order. Flyway or Sqitch would add checksums and a history table.
- The fairness view is a screening aid, not a legal finding: it tests one stage and one characteristic at a time and makes no correction for multiple comparisons.
