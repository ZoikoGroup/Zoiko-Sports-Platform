# P10 — Live updates and performance

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P10 | ⬜ Pending | B | P9 | Which events update live | Live page updates |

**Objective:** match-day changes reach the right people within seconds, and pages stay fast as data grows.

**Layer:** L5. **Track:** platform (B). Adds infrastructure (Redis, an ASGI server), so it never shares a release with new business logic.

**Entry criteria:** P9 merged.

**Company decision:** the target is decided (D-060, Doc 15): an eligible update is visible within 10 seconds, Overview p95 ≤ 2 s, search p95 ≤ 500 ms. Still open: which events are "eligible" for the pilot (K8 / GA4); default until Product says otherwise: published fixture revisions, readiness check changes, new notices and Action Center items. Step 14 of D-063.

Doc 15 §04 settles the technique:
- an authorized live connection with reconnect and an authoritative re-read;
- a revision watermark and a lag indicator;
- polling as the fallback;
- no second event bus unless measurements justify it.

**Specified by:** Doc 06 (caching keyed by organization, user scope, filters and KPI version; update visible ≤ 10 s); Doc 15 §04 (live updates, load-balancer idle timeout, draining, revocation). Older source: ARCH §11.

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P10.1 | Shared cache (Redis) keyed by user, organization and permission version | ⬜ Pending | B | P9 | |
| P10.2 | Conditional requests (ETag / 304) on the screen endpoints | ⬜ Pending | B | P9 | |
| P10.3 | Server push over WebSocket, permission-checked per message; polling stays as fallback | ⬜ Pending | B | P10.1 | |
| P10.4 | Performance pass: query-count limits on every list, index review, pool tuning | ⬜ Pending | B | P9 | |

### P10.1 Cache
- Events clear stale entries ("fixture published" clears that organization's Overview). Nothing is ever shared across organizations.

### P10.2 Conditional requests
- Unchanged screen data is not resent.

### P10.3 Server push
- Planned code: new module `backend/realtime/` (Django Channels). Revoking access closes the connection.
- The frontend needs a small refresh hook in its data layer (`frontend/src/api/`).

### P10.4 Performance pass
- Query-count tests for every list endpoint; results written to the acceptance evidence.

## Exit criteria

- [ ] An eligible change is visible within 10 seconds (Docs 06 and 15; replaces the older ARCH target of 3 seconds, conflict 14 in [specifications.md](../specifications.md)).
- [ ] Loss of the live connection falls back to polling, and the page shows how stale it is.
- [ ] No cache hit or pushed message ever crosses organizations.
- [ ] A revoked user's connection closes within 10 seconds (assumed threshold).

## Frontend unlocked

All four Organizer pages update live.

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)
