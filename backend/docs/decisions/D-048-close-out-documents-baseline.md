# D-048 — The 16 close-out documents are the Phase 1 specification baseline

| Field | Value |
|---|---|
| Status | 🟡 Assumed |
| Date | 2026-12-04 |
| Decided by | Project lead (Engineering default) |
| Phase | P5–P12 |
| Company reference | C01–C13 (Document 14) |

## Context

On 2026-11-30 the project management team issued 16 close-out documents covering every
remaining Phase 1 page, the company decisions, hosting and the pilot. All 16 are "proposed for
approval". Some differ from each other and from what is already built: lifecycles, readiness
states, roles, sports keys and performance targets ([specifications.md](../specifications.md),
"Conflicts to resolve").

## Decision

- The 16 documents are the specification baseline for the remaining Phase 1 work. Each work
  package cites the document sections it implements, and its acceptance criteria include the
  document's test IDs.
- Precedence: closed company decisions (C01–C13) > Documents 14–16 > Documents 01–13 > the older
  documents (FSD, HO, ARCH, GAP).
- Code built on an earlier default (D-024, D-026, D-039, D-047) keeps that default until the
  matching C-decision closes. It is never changed silently to follow a proposal.
- New work the documents add gets its own work package: P6.6, P7.5, P8.5, P11.7, P11.8 and P12.15.
- The company decision IDs C01–C13 replace the older gap IDs (GD3, K3, GI5…) in the tracker.
  The mapping is in [specifications.md](../specifications.md).

## Consequences

- The Phase 1 denominator grows from 85 to 91 work packages, so the completion percentage
  drops without any loss of work.
- Pages with no specification (Content & Resources, Communications, Sponsorships & Partners,
  Documents, Help) stay disabled until C13 closes.
- When a C-decision closes, write a decision file naming it, then change the code and this
  documentation in the same pull request.

**Update (2026-12-18):** the CTO answered C01–C13 (decision response of 2026-12-15, directive of 2026-12-17), recorded in D-055 to D-061. Engineering builds on them now; Founder/Product ratification and each owner's evidence are still needed before the live pilot.
