# D-055 — Competition model, lifecycles, sports and geography (C01, C02)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO direction; Founder/Product ratification pending) |
| Date | 2026-12-18 |
| Decided by | CTO: decision response of 2026-12-15, §1–§2 |
| Phase | P5 (P5.1–P5.5, P5.7), P6.1 |
| Company reference | C01, C02 (conflicts 1–7, 19, 20 in [specifications.md](../specifications.md)) |

## Context

Docs 01 and 14 disagreed on the hierarchy, the lifecycles, the sports list and the minimum create
fields, so the code kept the provisional model of D-047. The CTO's decision response of 2026-12-15
answers C01 and C02. Engineering may build on it now; the live pilot still needs ratification.

## Decision

- **Hierarchy (C01 1.1):** Competition → Event → Fixture. No edition table. A competition is one
  bounded instance with an optional season label and dates; a recurrence is a new competition.
  Each event has exactly one competition, each fixture exactly one event.
- **Competition states (1.2):** Draft → Active or Canceled; Active → Completed or Canceled;
  Completed / Canceled → Archived (keeps the prior outcome). No hard delete of published history.
- **Event states (1.3):** Draft → Scheduled or Canceled; Scheduled → In progress or Canceled;
  In progress → Completed or Abandoned. Abandoned = started and stopped; Canceled = never started.
  Nothing changes state because time passes.
- **Reference-only venues and teams (1.4):** organizer-scoped records with no account, membership,
  inbox or acknowledgment until linked to a verified organization by consent (D-058), never by
  name or email match.
- **Competition dates (1.5):** local `start_date` and `end_date`, optional in Draft, both required
  for Active, start ≤ end. Event and fixture dates fall inside the range, in the competition's zone.
- **Sports (2.1, 2.2):** exactly the 24 stable keys of Doc 14 V1.0 (BASKETBALL, SOCCER,
  AM_FOOTBALL, BASEBALL, SOFTBALL, ICE_HOCKEY, FIELD_HOCKEY, VOLLEYBALL, TENNIS, CRICKET,
  RUGBY_UNION, RUGBY_LEAGUE, LACROSSE, GOLF, ATHLETICS, SWIMMING, NETBALL, HANDBALL, BADMINTON,
  TABLE_TENNIS, PICKLEBALL, FUTSAL, CYCLING, WRESTLING), each with an immutable ID, label, aliases,
  active/retired status and seed version. BASKETBALL and SOCCER are enabled for synthetic
  rehearsal; the live pilot uses one of them. Format and discipline are separate. No scoring.
- **Geography (2.3, 2.4):** ISO 3166-1 alpha-2, ISO 3166-2 subdivisions, UN M49 regions (leading
  zeros kept), imported as versioned reference data; the region comes from the country, never free
  text; filters never grant access. Only the United States is enabled for live creation; California
  (`US-CA`, `America/Los_Angeles`) is the proposed first live location.
- **Create competition (2.5):** draft needs display name (1–120 trimmed characters), sport, country
  and IANA time zone; optional subdivision, custom region, season label, description (≤ 1,000) and
  dates. Activation needs an enabled sport and country, valid dates and an authorized owner.
- **Migration:** additive, dry-run on a demo copy, legacy values mapped explicitly (unmatched sports
  and statuses reported, never guessed), IDs, revisions and audit kept (CTO handoff P0).

## Consequences

- Replaces the competition and event parts of D-047. The built behaviour (`planned/active/…`,
  free sport code, 6 regions) stays until P5.1–P5.3 change it, in one pull request series with an
  upgrade migration (D-046).
- New module `reference` (P5.1); `competitions` gains country, zone, dates, season label,
  description, reference venue and team records and the lifecycle table (P5.2, P5.3).
- Event start and end are recorded by the event lead (D-057), not by the schedule.
- The Competitions page's status labels follow these lifecycles (conflict 19 closes).
