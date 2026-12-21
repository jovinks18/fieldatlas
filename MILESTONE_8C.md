# Commercial performance and pipeline review · Milestone 8C

**GTM → Performance** turns synced CRM records into founder metrics, a weekly pipeline review and partner tracking. It reads the local 8A tables with SQL and fixed rules. It makes no CRM request, model call, score change or CRM write. No CRM is connected yet, so the workspace opens on its setup guide and shows no figures.

## Open it

Restart the local app so migration 007 runs, then open [Performance](http://127.0.0.1:3000/?page=performance).

```sh
make dev
```

Migration 007 adds two nullable opportunity fields, `amount` and `currency`, and a `performance_settings` table for local thresholds. It changes no existing rows. Back up a deployed workspace before upgrading.

## Shared rules

| Topic | Rule |
| --- | --- |
| Practice | A parent organization. Duplicate CRM organizations linked to one CMS group are one practice. A location stands alone only when it has no parent |
| Signature | An opportunity now in a stage mapped to won. The date is when its current won run began in stage history, or its close date without that history |
| One signature per practice | The earliest standing signature counts and holds all credit. Later branches and repeat opportunities appear as not counted |
| Reopened deal | Leaving won cancels the signature. Signing again uses the new date |
| Representative credit | The owner on the signature date, from ownership history. Today's owner is used only when no history exists at that level. If history starts after the signature, the owner is unknown |
| Partner credit | One partner per opportunity, the earliest dated introduction. A tie counts in the total and is credited to neither partner |
| Territory | City and state of the practice location. The linked CMS city fills a missing CRM city |
| Channel | Acquisition source of the opportunity, then of the organization |
| Days and quarters | Local days in the reporting time zone, America/Chicago by default. The end date stops at today |

An introduction without an opportunity ID is linked only when exactly one opportunity of that organization opened on or after the introduction date.

## Metric definitions

| Metric | Counts | Denominator | Dates |
| --- | --- | --- | --- |
| Weeks from start to first signature | Median weeks from start date to a representative's first credited signature | Representatives with a signature. Others show as ramping | All starts up to the end date |
| Practices signed per rep | Distinct practices first signed | Active representatives started by the end date, including ramping, plus anyone credited | Date range |
| Active partners last quarter | Partners whose introduction led to an opportunity | None | Last full quarter before the end date |
| Partner-sourced practices signed | Practices whose signed opportunity was introduced on or before signing | All practices signed, for context | Date range |
| Outreach to demo | Practices with a demo on or after first outreach | Practices whose first call, visit or meeting is in the range and were not signed | Cohort by first outreach, followed to today |
| Decision-maker contact rate | Practices with an activity involving a flagged decision-maker | Contacted practices where at least one contact has a recorded flag | Date range |
| Demo to signature | Practices signed on or after first demo | Practices whose first demo is in the range and were not signed | Cohort by first demo, followed to today |
| Median sales cycle | Median days from opened to first signature | Practices signed with an opened date | Date range |
| Qualified opportunities | Partner-credited opportunities first entering a chosen qualified stage | None | Date range |
| Attributed contract value | Contract value of counted partner-sourced signatures, by currency | None | Date range |

The ramp metric uses only the representative filter, and the page says so when another filter is on. Every number opens its records, grouped as counted, denominator only, ramping, missing data and not counted, each with a reason.

## Pipeline review

This view shows open opportunities now, so the date range does not apply. One row per opportunity lists each reason, and the first reason sets the suggested action.

| Check | Default |
| --- | --- |
| Missing owner | No owner, or an archived one |
| Overdue follow-up | Any open task past its due day, with 0 grace days |
| Upcoming demo | Within 7 days |
| Missing next action | No open task or future activity |
| Inactive | More than 14 days since the last activity, or since opening |
| Too long in stage | More than 30 days, with optional limits per stage |

**Review settings** holds these limits, the time zone, the qualified stages and optional HTTPS record addresses such as `https://crm.example/deals/{id}`. Saving them leaves the CRM connection untouched.

## Empty, zero and unavailable

- **Not available** means required fields or stage meanings are not mapped. Data setup names them. Other metrics keep working.
- **A dash with "No records synced"** means the resource is mapped but holds no rows.
- **Unconfirmed** means the count is zero but some records lack the date or link needed to rule them in or out.
- **0** means usable records exist and none qualified.

## Known limitations

- Nothing has been checked against a live CRM. Stage meanings, ownership history and control totals need review with Akomi's administrator.
- Past periods use what the CRM says today. A deal reopened later leaves the earlier period it was signed in.
- Contract value is not recognized revenue. Later contracts for an already signed practice are excluded.
- The feed has no demo attendance, so a past demo counts as completed. It has no task title either, so next actions are fixed suggestions.
- Representatives have no territory field. Territory comes from practice cities, so "St. Paul" and "Saint Paul" would be separate.
- A practice signed in one city is not counted again when it expands to another.
- Without stage history, stage age and qualified opportunities stay unavailable.
- A practice-level task or activity applies to every matching open opportunity of that practice.

## Validation

Stop the local app before the browser tests and build.

```sh
FIELDATLAS_TAVILY_LIVE=0 FIELDATLAS_ALLOW_PAID_OPENAI=0 .venv/bin/python -m pytest -q
NEXT_TELEMETRY_DISABLED=1 make test-e2e
NEXT_TELEMETRY_DISABLED=1 make build
```

Tests use temporary databases, a memory keyring and in-process responses. Their records are all named "Test" and live only in `tests/`. Browser tests write labeled screenshots to `outputs/milestone-8c/`, which git ignores.
