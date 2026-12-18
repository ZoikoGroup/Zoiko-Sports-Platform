# D-063 — Implementation order once C01–C13 are answered

| Field | Value |
|---|---|
| Status | 📝 Proposed |
| Date | 2026-12-18 |
| Decided by | Engineering (for the project lead's approval) |
| Phase | P5–P12, P11 (order of work) |
| Company reference | C01–C13 (D-055 to D-061) |

## Context

D-051's order ran the modules ahead of the company decisions on defaults, with fixtures before the
rest of competitions. With every decision answered (D-055 to D-061), the order can follow the
dependencies instead: the directive puts roles and the contract first, fixtures need the decided
competition model, teams and reference venues, and the Action Center and Overview read what the
fixture and readiness modules produce.

## Decision

Keep D-051's method (one module at a time, frontend and backend together, browser tests, docs and
tracker in the same pull request, each step on the project lead's go-ahead). Replace its order with
the one in [STATUS.md](../STATUS.md), "Implementation order":

1. Scope clean-up and contract baseline (D-061, first slice of P11.7; Event-Day event list).
2. Roles and identity (P12.3, D-058, D-062).
3. Reference data and the competition model (P5.1, P5.2, P5.3, P5.4 edits, P5.7; D-055, D-057).
4. Participation and linking (P5.4 participation, P5.5; D-058).
5. Readiness to Doc 03 (P12.15, P12.12, P12.9; D-056).
6. Fixtures & Schedule with venue and club responses (P6.1–P6.6; D-056).
7. Notification policy (P7.5; D-059).
8. Action Center (P8.1–P8.5, P12.14; D-057).
9. Overview and search (P9.1–P9.3; D-057).
10. Event-Day Coordination (P12.2; D-057).
11. Venue and Club workspaces (P12.5).
12. Reports and Settings (P12.4, P12.7; D-061).
13. Staff console, evidence files and retention (P12.6, P12.8, P11.9; D-058, D-060).
14. Live updates and performance (P10).
15. Production readiness and the pilot (P11.1–P11.8; D-060).

## Consequences

- Supersedes D-051's order (its method stays).
- Built defaults change in steps 2, 3 and 5 (roles, lifecycles, readiness states), each with an
  upgrade migration (D-046), before later modules depend on them.
- Steps 13–15 also need owner evidence (AWS account and budget, SES domain, Legal retention
  schedule, penetration-test provider, real pilot participants); engineering builds the switches
  and keeps them off until then.
