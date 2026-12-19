# P9 — Overview analytics and search

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P9 | ⬜ Pending | B | P8 | C08 (answered: D-057) | Overview page, top-bar search |

**Objective:** a fast Overview, and search that never exposes hidden records.

**Layer:** L5. **Track:** platform (B).

**Entry criteria:** P8 merged. Under D-063 P9 is step 9; sections whose source is not built yet (event day, P12.2) show "not available".

**Specified by:**
- Doc 06, Overview & KPI Definitions:
  - desktop layout WF-06A; drill-downs WF-06B–E;
  - KPI formulas K01–K05; panel rules; worked example;
  - read contract `ReadOverview`; performance targets;
  - tests T01–T06, decisions D06-01 to D06-04.

Older sources: FSD O-00; ARCH §12 (PostgreSQL full-text search).

**Company decisions (answered 2026-12-15, recorded 2026-12-18):**
- **C08 → D-057:** Doc 06 K01–K05 exactly, one server UTC snapshot and one scope for all; window `[T, T + 7 days)` for K01 only, never hiding open actions or receipts. No denominator → N/A, source unavailable → Unknown, stale → time and warning; never a fake 100% or 0.
- Registered Teams, revenue, audience and other undefined figures are **hidden** in Phase 1, not shown as zero.
- Acceptance: the Doc 06 worked example gives K01–K05 = 2, 5, 1, 4/6, 1/2. Targets (D-060): Overview p95 ≤ 2 s end to end, search API p95 ≤ 500 ms.

## KPI definitions (Doc 06, decided by D-057)

| KPI | Counts | Source |
|---|---|---|
| K01 Upcoming fixtures | Distinct fixtures whose current published revision starts in the window; no drafts, cancelled, postponed or completed | P6 |
| K02 Open actions | Open obligations (Unassigned, Assigned, In progress, Waiting); no informational notices | P8 |
| K03 Overdue actions | K02 with a due time before now (equal to now is not overdue) | P8 |
| K04 Mandatory checks accepted | Accepted, passing, current shared mandatory checks ÷ all applicable shared mandatory checks of active event venues; private, optional and historical checks excluded | P12.1, P12.15 |
| K05 Acknowledgments | Acknowledged required obligations ÷ all current required obligations (waived, superseded and revoked excluded); counted by obligation, not by message or person | P7 |

When the denominator is zero, the card says "No mandatory checks" or "No acknowledgments
required", never 100%. When data is missing it says Unavailable, never 0.

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P9.1 | Precomputed counters and monthly aggregates, with nightly reconciliation | ⬜ Pending | B | P8, P4 | |
| P9.2 | Overview screen endpoint (each section may be "not available") | ⬜ Pending | B | P9.1 | |
| P9.3 | Global search: PostgreSQL full-text plus trigram, permission-filtered in the query | ⬜ Pending | B | P5, P6, P3.3 | |

### P9.1 Counters and aggregates
- Planned code: new module `backend/analytics/`, updated by the worker from events; a nightly job checks them against the real data.
- Time-dependent counts (overdue, window edges) are recalculated at those boundaries even when no event arrives.

### P9.2 Overview endpoint
- `GET /api/v1/organizer/overview/`; planned location `backend/workspaces/organizer/overview.py`. Connect `overview` in `endpoints.ts`. The frontend already renders missing sections as "not available".
- The response carries:
  - snapshot ID and time;
  - display zone;
  - the scope and window;
  - the KPI definitions version;
  - each panel's status and data time;
  - source watermarks;
  - the metrics;
  - preview rows (Needs Attention top 3, Upcoming fixtures first 5);
  - the drill-down filters, which open the exact records counted.

- **Frontend note (audit 2026-12-08):** the Organizer shell loads Overview on every page, for the sidebar badge and the notification bell (`frontend/src/features/organizer/layout/OrganizerLayout.tsx`). Keep this endpoint cheap, or give the shell its own small counts endpoint (with P7.4 and P8.4) so other pages do not pay for the full Overview.

### P9.3 Search
- Planned code: new module `backend/search/` (GIN indexes on search vectors). Results come only from events the user takes part in.
- **Frontend note (audit 2026-12-08):** the top-bar search promises competitions, teams, venues and organizations, but today it matches only the loaded Overview events and page names in the browser. Connecting it needs `GET /api/v1/search/?q=` and a new `endpoints.ts` entry.

## Exit criteria

- [ ] Doc 06 T01–T06 pass:
  - the worked example (K01 = 2, K02 = 5, K03 = 1, K04 = 4/6, K05 = 1/2);
  - time and state boundaries;
  - consistency;
  - isolation;
  - reliability;
  - performance.
- [ ] Counters always match the reconciliation queries.
- [ ] 95% of Overview loads in at most 2 s end to end, and 95% of searches in at most 500 ms (Docs 06 and 15; these replace the older ARCH targets of 300 ms and 800 ms, conflict 14 in [specifications.md](../specifications.md)).
- [ ] Search returns nothing from events the user isn't part of.

## Frontend unlocked

- Overview: the four KPI cards, Needs Attention, Upcoming fixtures, the readiness and acknowledgment summaries, Recent activity.
- Top-bar search.

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)
