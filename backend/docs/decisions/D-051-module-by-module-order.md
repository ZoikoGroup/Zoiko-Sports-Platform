# D-051 — Build module by module from the page designs; backend starts per module on a go-ahead

| Field | Value |
|---|---|
| Status | ✅ Confirmed |
| Date | 2026-12-10 |
| Decided by | Project lead |
| Phase | P5–P12 (order of work) |
| Company reference | — |

## Context

The frontend was built up to Participating Organizations ahead of the backend, and complete
designs exist for every remaining page. Pages built on guessed data needed rework (status names,
conflict 19; missing dates, conflict 20; Event-Day and Participants borrowing readiness data).
The 2026-12-08 order grouped work by company decision, so most pages waited on C01–C13. Backend
development was paused on 2026-12-10, apart from the screens the project lead asked for (P12.11,
P12.12).

## Decision

- Build one module at a time, frontend and backend together, in the order of
  [STATUS.md](../STATUS.md) ("Implementation order").
- First, a contract pass (step 1, docs only): every remaining design's fields and actions, each
  marked as existing data, missing data, or waiting on a company decision, in
  [architecture.md](../architecture.md).
- Each module then goes: page from the design (sample data only in browser-test mocks) →
  backend (tables, services, permissions, screen endpoint shaped like the page, writes) →
  connect → browser tests → docs and tracker → merge.
- Modules that create data (invitations, notices, fixture approvals) come before the pages that
  collect it (Action Center, Overview).
- Where a company decision is open, the module uses the documented default and records it as a
  🟡 decision; built behaviour changes when the decision closes (D-048). Pages with no
  specification (C13) get no backend.
- Backend work on each step starts only on the project lead's explicit go-ahead.

## Consequences

- Supersedes D-035 (P7 during P6; P12.1 and P12.2 before P9). Entry criteria in the P06–P09 and
  P12 phase files follow this order.
- Steps 3–10 run ahead of C01, C03, C06, C07 and C08 on defaults. Highest rework risk: P6
  (step 5) if C01 changes the fixture model; P8 and P9 (steps 6, 7) if C08 changes priority
  rules or KPI formulas.
- A merged page shows live data or "not available", never sample data.

**Update (2026-12-18):** the order is replaced by D-063 now that C01–C13 are answered; the method above stays.
