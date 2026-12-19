# D-061 — Phase 1 page scope: what is removed, deferred and kept (C13)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO direction; Founder/Product ratification pending) |
| Date | 2026-12-18 |
| Decided by | CTO: decision response of 2026-12-15 §5; directive of 2026-12-17 §09 |
| Phase | P12.7, frontend navigation |
| Company reference | C13 (was K2) |

## Context

Several built or designed pages and buttons had no specification (Content & Resources,
Communications, Sponsorships, Documents, Help, Import Schedule, Sync Calendar, Team Chat and others).

## Decision

- **Removed from Phase 1:** Import Schedule, Sync Calendar, Team Chat, Export Directory, standalone
  contacts and reviews, generic Upload Documents, generic Send Communication, Content & Resources,
  Communications (the bell and notification center stay), Sponsorships & Partners, Documents
  (evidence and report downloads stay), standalone Help (a minimal "Contact support" link stays).
- **Deferred:** Results & Standings, a standalone Compliance module, Media, Sports Hub.
- **Kept:** essential Settings (Doc 13: organization identity, display, contact and account utilities,
  links to Team & Access and notification preferences); Individual as account level only (D-058).
- Removed and deferred features are hidden from navigation, mobile menu, search and deep links, and
  blocked on the server too. No new dashboards.

## Consequences

- Frontend: hide the removed entries and buttons; send direct links to a "not available" state.
- No backend for the removed features. P12.7 covers Settings only; Help is a link.
