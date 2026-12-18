# D-034 — Two development tracks: domain (A) and platform (B)

| Field | Value |
|---|---|
| Status | 📝 Proposed |
| Date | 2026-11-26 |
| Decided by | Engineering |
| Phase | Stage 0 |
| Company reference | — |

## Context

P3–P13 are mostly sequential; splitting consecutive phases between two people would force faked dependencies.

## Decision

Developer A owns domain modules and security (P3, P5, P6, P12.1–P12.3, P12.5, P12.6); Developer B owns platform engines and infrastructure (P4, P7–P10, P12.4). P11 and P12.7 are split.

## Consequences

Owners are shown in each phase file; names are filled in when assigned.

## Update 2026-12-18

A second developer joins. The split follows the D-063 order: Developer A keeps the domain chain (P5, P6, P12.1, P12.2, P12.5, P12.8–P12.13, P12.15) and the security half of P11 (P11.1, P11.7 freeze, P11.8); Developer B takes P12.3 (roles), P12.4, P12.6, P12.7, P12.14, P7.5, P8–P10, P11.9, P11.7's first slice and the infrastructure half of P11 (P11.2–P11.6, P11.8). P12.3 and P12.6 move from A to B so both developers can start at once. Waves, hand-offs and working rules: [STATUS.md](../STATUS.md), "Who is doing what".
