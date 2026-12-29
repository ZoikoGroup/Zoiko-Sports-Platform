# Architecture

How the backend is organised today, what each part does, and where the 16 close-out documents
([specifications.md](specifications.md)) take it next. The platform conventions are in
[conventions.md](conventions.md); exact request and response shapes are in
[`backend/openapi.yaml`](../openapi.yaml).

Checked against the code on 2026-12-21 (`main` `cc2b579` plus P5.1–P5.3 on branch `vivekkumar`): 13 modules
(`platform_core`, `accounts`, `organizations`, `access`, `audit`, `outbox`, `activity`,
`reference`, `competitions`, `readiness`, `notifications`, `workitems`, `workspaces`), 69 API paths in the contract plus
2 health probes, 18 permissions, 50 tables; test counts are in the latest acceptance evidence
([STATUS.md](STATUS.md)).

## One app, modules inside it

The backend is one Django 5.2 project (`backend/config/`) on Python 3.12, Django REST Framework
and PostgreSQL 16 (D-001 to D-005). It is made of **modules**: Django apps with the same internal
layout, created from `platform_core/app_template/`.

```
<module>/
  README.md      what the module does and where everything is (required; CI checks)
  models.py      this module's tables only
  services.py    write operations (one transaction each) — public to other modules
  selectors.py   read operations (permission-scoped) — public to other modules
  policies.py    this module's own permission helpers (decisions come from access)
  events.py      the events this module publishes (versioned) — public: the contract with consumers
  api/           HTTP only: serializers, views, urls
  tests/
```

**Boundary rule (enforced by `manage.py check`, so CI):** another module may import only a
module's `services`, `selectors` and `events` (D-041). Never its models, API or anything else.
`platform_core` may be imported by everyone and imports no module. Tests and migrations are exempt.

## Modules: built and planned

| Module | Status | Phase | Track | Purpose | Specified by |
|---|---|---|---|---|---|
| `platform_core` | ✅ | P0–P1 (+P3/P4 hooks) | shared | Kernel: errors, IDs, versions, idempotency, paging, time, OpenAPI, boundaries, workspace context, authorization hooks, event types, housekeeping, tracker check | ARCH, HO |
| `accounts` | ✅ | P2 | shared | Users, sign-in, sessions, the active workspace context, demo seed | FSD, Doc 08 |
| `organizations` | ✅ | P2 | A | Organizations, memberships, invitations, context resolution | FSD, Doc 08 |
| `access` | ✅ | P3 | A | Roles and permissions as data, policy engine | Doc 08 (C03 decided: D-058, D-062; 11 roles in step 2) |
| `audit` | ✅ | P3 | A | Append-only audit trail | ARCH, Doc 12 |
| `outbox` | ✅ | P4 | B | Transactional outbox and worker | ARCH, Doc 15 |
| `activity` | ✅ | P4 | B | Permission-scoped activity feed | ARCH |
| `reference` | 🟡 built (P5.1, in review) | P5.1 | A | Sports (24 keys), countries (ISO 3166-1), US subdivisions (ISO 3166-2), regions (UN M49), time zones (IANA); versioned imports, read-only API | Docs 01, 14 (D-055) |
| `competitions` | 🟡 subset + API | P5 (started for P12.1, D-047; HTTP in P5.6, P5.8) | A | Competitions and events: list, filter, details and create over HTTP; events by local date; venue choices; sport and country are reference keys (P5.1). Next participation, transitions, edits | Docs 01, 14 |
| `readiness` | 🟡 organizer and venue sides | P12.1, P12.10–P12.13 | A | Venue readiness: checklist set-up, evidence records submitted by the venue, reviews, update requests | Doc 03 |
| `workspaces` | 🟡 3 screens (Organizer Venues, Team & Access; Venue Readiness) | P5–P12 | page owner | Screen endpoints, one file per page; owns no tables | Docs 01–13 |
| `scheduling`, `approvals` | ⬜ | P6 | A | Fixtures, immutable revisions, change requests, decisions, venue confirmation and club consultation | Docs 02, 09, 10 |
| `notifications` | 🟡 P7.1–P7.4 | P7 | B | Notices from events, inbox and read state, acknowledgments with receipts, the bell's counts, email copies (off); next preferences and escalation (P7.5) | Doc 04 (D-054; policy D-059) |
| `workitems` | 🟡 store and overdue job | P8.1, P12.14 | B | The Action Centre engine: obligations with a stable source identity, states and the D-057 order; announces overdue readiness checks (`readiness.check_overdue`). Next sources, totals, endpoint, priority rules (P8.2–P8.5) | Doc 05 (D-057) |
| `analytics`, `search` | ⬜ | P9 | B | KPIs K01–K05; global search | Doc 06 |
| `realtime` | ⬜ | P10 | B | Shared cache and server push | Docs 06, 15 |
| `eventday` | ⬜ | P12.2 | A | Coordination sessions, milestones, exceptions, decisions | Doc 07 |
| `reports` | ⬜ | P12.4 | B | Three fixed reports, saved filters, CSV export jobs | Doc 11 |
| `staff` | ⬜ | P12.6 | A | Separate staff realm: staff roles, access requests, cases, incidents | Doc 12 |
| `files` | ⬜ | P12.8 | A | Evidence and export files: upload, quarantine, scanning, download | Docs 03, 15, 16 (D-060: S3 + GuardDuty) |

Module names marked ⬜ are proposals: the first pull request of each phase fixes the name.
Organization settings (Doc 13) extend `organizations` rather than becoming a module (P12.7).

## API today

Every path is under `/api/v1/`. Sign-in uses a session cookie plus a CSRF token; every
response carries `X-Request-ID`.

| Area | Endpoints | Access |
|---|---|---|
| Health | `GET health/live/`, `GET health/ready/` | Public (answered before host checks, D-008) |
| Sign-in | `GET auth/config/`, `GET auth/csrf/`, `GET auth/session/`, `POST auth/login/`, `POST auth/logout/`, `POST auth/register/`, `POST auth/verify-email/`, `POST auth/verify-email/resend/`, `POST auth/password-reset/`, `POST auth/password-reset/confirm/` | Public; rate limited (`AUTH_THROTTLE_RATE`, 10/min) |
| Federated sign-in | `POST auth/providers/{provider}/start/` (Google, Microsoft, Apple, company SSO) | Public; **always answers "not connected"**: customer SSO is deferred (D-060) |
| My account | `GET me/`, `GET me/contexts/`, `GET/PUT me/context/` (choose the active workspace) | Signed in |
| Invitations | `POST invitations/preview/`, `POST invitations/accept/` | Token holder; rate limited (`INVITATION_THROTTLE_RATE`, 30/min); email must match (D-027) |
| Activity feed | `GET activity/` | `activity.view` in the active organization |
| Venues & Readiness | `GET organizer/venues/` (screen endpoint; filters `competition`, `region`, `status`, `limit` ≤ 200), `GET venue-readiness/{readiness_id}/` (details with shared checks) | `readiness.view` |
| Readiness set-up | `GET venue-readiness/setup-options/` (upcoming events without readiness, suggested checks), `POST venue-readiness/` (open readiness for an event's venue) | `readiness.setup`; create needs `Idempotency-Key` |
| Venue workspace | `GET venue/readiness/` (screen endpoint: own events, counts, update requests), `GET venue/readiness/{readiness_id}/` (checklist, private checks too) | `readiness.venue_view` |
| Evidence | `POST readiness-checks/{check_id}/evidence/` (venue records evidence and submits the check) | `readiness.submit`; needs `Idempotency-Key` |
| Update requests | `POST venue-readiness/{readiness_id}/update-requests/` | `readiness.request_update`; needs `Idempotency-Key` |
| Readiness review | `POST readiness-checks/{check_id}/review/` (accept, or send back with a reason) | `readiness.review`; needs `Idempotency-Key` |
| Reference data | `GET reference/sports/`, `GET reference/countries/`, `GET reference/countries/{code}/` (with subdivisions), `GET reference/time-zones/` (`country`) | Signed in, in any workspace; `Cache-Control: private, max-age=300` |
| Competitions | `GET competitions/` (list; filters `q`, `sport`, `status`, `region`), `POST competitions/` (create a Draft: name, sport, country, IANA zone; optional subdivision, season, description, local dates), `GET competitions/{id}/` (details) | `competition.view` / `competition.create`; create needs `Idempotency-Key` |
| Events of a competition | `GET competitions/{id}/events/` (list), `POST competitions/{id}/events/` (schedule at `venue_id` or `venue_record_id`, within the competition's dates) | `competition.view` / `event.create`; schedule needs `Idempotency-Key` |
| Events by date | `GET events/?from=&to=` (the organization's events by their own local start date; filters `competition`, `region`, `status`) | `competition.view` |
| Venue choices | `GET events/venue-options/` (active venue organizations; `q`) | `event.create` |
| Competition status moves | `POST competitions/{id}/activate/`, `…/complete/`, `…/cancel/` (reason and the preview's `open_events`), `…/archive/`; `GET competitions/{id}/cancel-preview/` (events canceled with it, events in progress that block it) | `competition.manage_status`; moves take `version` and need `Idempotency-Key` (P5.3) |
| Event status moves | `POST events/{id}/schedule/` (Draft → Scheduled), `POST events/{id}/cancel/` (before the start: reason, effective time); the event lead's `POST events/{id}/start/`, `…/complete/`, `…/abandon/` (reason), `…/correct-times/` (a second lead, with a reason) | `event.manage_status` / `event.run`; take `version` and need `Idempotency-Key` (P5.3, D-057) |
| Venue and team records | `GET venue-records/`, `POST venue-records/` (venues not on the platform, D-055 1.4); `GET team-records/` (`q`, `sport`), `POST team-records/` (reference teams, D-062) | `competition.view`; adding a venue record `event.create`, a team `competition.create`; creates need `Idempotency-Key` |
| Team & Access | `GET organizer/team-access/` (screen endpoint), `POST invitations/` (invite, one or more roles), `POST invitations/{id}/revoke/`, `POST invitations/{id}/resend/`, `PATCH memberships/{id}/` (roles, with `version`), `POST memberships/{id}/remove/`, `POST memberships/{id}/transfer-ownership/`, `POST access-requests/` and `…/{id}/approve/`, `decline/`, `cancel/`, `accept/`, `POST me/step-up/` | `membership.view`; invite, withdraw and resend `invitation.manage`, roles, removal and transfer `membership.manage`; access requests any member (the service decides who may decide); writes need `Idempotency-Key`; delegation by D-058 (`organizations/policies.py`): privileged grants need step-up and a second owner (P12.3) |
| Notifications | `GET me/notifications/` (`view` all / unread / acknowledgment), `GET me/notifications/{id}/`, `POST me/notifications/{id}/read/`, `…/unread/`, `POST me/notifications/read-all/` (watermark `as_of`), `POST me/notifications/{id}/acknowledge/` (`revision`), `GET me/badges/` (ETag, 304) | Signed in, in a workspace; only your own, in that workspace, while your role still grants what each is about (404 otherwise); acknowledge needs `Idempotency-Key` (D-054) |
| Development only | `GET schema/` (OpenAPI page), Django admin | Off in production (D-019, D-043) |

Not yet exposed as HTTP: editing competitions and events (P5.4), access requests
and reviews (P12.3, D-058), and organization settings (P12.7; operators use `manage.py organizations`
and `manage.py access`).

## Database today

PostgreSQL 16 only (D-002). Each record exposed through the API has a random UUID `public_id`;
integer keys stay internal (D-018). Fixed value sets have CHECK constraints (D-046).

| Module | Tables | Key rules |
|---|---|---|
| `accounts` | `User` (email login, full name, Individual profile flag) | Email unique; Argon2id passwords (D-029) |
| `organizations` | `Organization` (kind organizer / venue / club; status pending / active / suspended), `Membership` (user, organization, primary role; active / suspended / revoked, validity window, version), `MembershipRole` (membership, role: every role held, D-058), `Invitation` (invitee name, hashed token, primary role, expiry; pending / accepted / revoked), `InvitationRole` (every role an invitation gives), `AccessRequest` (role change, invitation, access request or ownership transfer awaiting a decision; 72 hours), `AccessRequestRole` | New organizations start pending (D-025); invitations expire after 72 hours (D-058; earlier ones keep their 7 days); one pending invitation per email and organization; one open request per member or address and kind |
| `access` | `Permission`, `Role`, `RolePermission`, `ParticipationProfile`, `SharedField` | Doc 08's 11 roles (D-058, `access/migrations/0004_doc08_roles.py`; the 7 seed roles of D-039 kept unassignable) and 18 permissions (`readiness/migrations/0002_permissions.py` to `0005_venue_permissions.py`, `competitions/migrations/0002_permissions.py` and `0009_lifecycle_permissions.py`; `access/migrations/0006_lifecycle_permissions.py` gives the lifecycle ones to COMP_MANAGER and EVENT_LEAD); profiles club / venue / officials are ready for P5.5 |
| `audit` | `AuditEntry` (time, action, outcome, actor, organization, role, target, versions, request ID, details) | Append-only: a database trigger refuses updates and deletes (`audit/migrations/0002_append_only.py`); identifiers only, no personal data (D-042) |
| `outbox` | `OutboxEvent` (type, version, aggregate, organization, payload, time, request ID), `Delivery` (per consumer: pending / done / dead, attempts, next try, last error) | Written in the same transaction as the change; worker retries and dead-letters (D-040) |
| `activity` | `ActivityEntry` (event, organization, kind, summary, target) | One row per event; replays create no duplicates; kind is an event name and a target is type plus identifier or nothing (D-046) |
| `reference` | `Sport` (key, label, aliases, participant model, enabled), `Region` (M49 code, level, parent), `Country` (alpha-2, alpha-3, numeric, M49 regions, operating region, enabled), `Subdivision` (ISO 3166-2, US only), `ReferenceImport` (dataset, version, checksum, counts) | Codes are primary keys and never reused: a code missing from a new file is retired, not deleted; every import is recorded with its checksum (P5.1) |
| `competitions` | `Competition` (organizer, name, sport key, country, subdivision, IANA zone, season label, description, local dates, status, archived outcome, cancel reason and time, version), `Event` (competition, venue organization or venue record, city, country key, derived region, IANA zone, start, actual start and end with recorder, source and input zone, abandon reason, cancel reason and effective time, status, version), `VenueRecord`, `Team` (club or reference), `EventParticipation`, `LinkRequest` | D-055 states and rules as CHECK constraints (P5.2): Active needs dates, an event has a venue, actual times match the state (D-057); one participation per event and organization; one pending link request per record, approver not the proposer (D-058); the allowed moves are data in `competitions/lifecycle.py` and reasons match the state (P5.3) |
| `readiness` | `VenueReadiness` (event, venue, owner organizer), `ReadinessCheck` (position, title, state, shared, critical, due, submitted, reviewed, note), `ReadinessEvidence` (record: title, by, when), `UpdateRequest` (message, requested by, organization) | 4 check states (D-047; Doc 03's states from step 5, D-056); private checks never read for the organizer; a venue reads only its own readiness, private checks too (D-050) |
| `notifications` | `Notice` (event, rule, policy version, priority, state, organization, source and revision, target, title, body), `Recipient` (user or none, permission, read time), `Acknowledgment` (state, revision, policy version, role, time, reason), `EmailDelivery` (state, attempts, next try, error class) | One notice per event and rule; one recipient per person and notice, at most one "no eligible recipient" row; states and priority are CHECK constraints (D-046, D-054) |
| `platform_core` | `IdempotencyRecord` (user, action, key, request fingerprint, stored response, expiry) | 24-hour keys (D-014) |

Django's own tables: `auth_permission`, `auth_group` and the two link tables serve only the staff
admin (D-046); `django_content_type`, `django_migrations`, `django_session` (server-side sessions,
D-031) and `django_admin_log`.

### Table inventory (schema audit, 2026-12-15)

30 tables, all in schema `public`, each with a primary key: 20 product tables, 3 link tables and
7 Django tables. Product records reach each other through foreign keys. On the database side these are
`NO ACTION DEFERRABLE`, and Django applies the cascade, protect or set-null rules listed here.
Modules never join each other's tables in code (`platform_core/boundaries.py`). A table's
organization scope is a foreign key inside a module, and a public UUID across modules
(`activity`, `audit`, `outbox`).

| Table | Module | Purpose | Points to (on delete) |
|---|---|---|---|
| `accounts_user` | accounts | People who sign in | — |
| `accounts_user_groups`, `accounts_user_user_permissions` | accounts | Django admin links (unused by the product) | user, group / permission (cascade) |
| `organizations_organization` | organizations | Organizers, venues and clubs | — |
| `organizations_membership` | organizations | A person's role in an organization | user, organization (cascade); role code (protect) |
| `organizations_invitation` | organizations | Emailed invitations to join | organization (cascade); role code (protect); inviter, acceptor (set null) |
| `access_permission` | access | Permission catalogue (15) | — |
| `access_role` | access | Role catalogue (7) | — |
| `access_rolepermission` | access | What each role may do (43 grants) | role, permission (cascade) |
| `access_participationprofile` (+ `_permissions` link) | access | Club / venue / officials profiles for P5.5 | permission (link) |
| `access_sharedfield` | access | Fields a profile may see (P5.5; empty) | profile (cascade) |
| `competitions_competition` | competitions | Competitions an organizer runs | organizer (protect) |
| `competitions_event` | competitions | Scheduled events of a competition | competition (cascade); venue organization (protect) |
| `readiness_venuereadiness` | readiness | One venue's readiness for one event | event (cascade); venue (protect) |
| `readiness_readinesscheck` | readiness | Ordered checks of a readiness | readiness (cascade) |
| `readiness_readinessevidence` | readiness | Evidence submitted for a check | check (cascade); submitter (set null) |
| `readiness_updaterequest` | readiness | Organizer's requests for an update | readiness (cascade); requesting organization (protect); requester (set null) |
| `activity_activityentry` | activity | Feed lines built from events | organization and target by public UUID |
| `audit_auditentry` | audit | Append-only compliance record | identifiers only |
| `outbox_outboxevent` | outbox | Events written with each change | — |
| `outbox_delivery` | outbox | One delivery per event and consumer | event (cascade) |
| `platform_core_idempotencyrecord` | platform_core | Stored answers to retried writes | user (cascade) |

Rules in force: 41 CHECK constraints, 37 unique constraints or indexes (2 of them partial or
case-insensitive), 34 foreign keys, and 1 trigger (audit append-only). Every foreign key has an
index that starts with it, except the role codes on memberships and invitations: nothing looks
those up by role, and the role catalogue is never deleted (D-046).

Added since the audit (2026-12-16, P7): `notifications_notice`, `notifications_recipient` (notice
cascade; user cascade, null for "no eligible recipient"), `notifications_acknowledgment` and
`notifications_emaildelivery` (recipient cascade, one each). That is 8 more CHECK constraints, 8 more
unique constraints (1 partial) and 4 more foreign keys, each indexed. The totals are now 34 tables,
49 CHECK constraints, 45 unique constraints or indexes and 38 foreign keys.

Added in step 2 (P12.3, D-058): `organizations_membershiprole` (membership cascade, role protect),
1 unique constraint and 2 foreign keys. Totals: 35 tables, 46 unique constraints or indexes and
40 foreign keys.

Added in P5.1 (2026-12-19): `reference_sport`, `reference_region` (parent protect),
`reference_country` (its three M49 regions protect), `reference_subdivision` (country protect) and
`reference_referenceimport`. That is 19 more CHECK constraints, 1 more unique constraint (alpha-3) and
5 more foreign keys, each indexed. `competitions_competition.sport` and `competitions_event.country`
became foreign keys to the catalogue (protect) and lost their 2 format CHECK constraints; like the role
codes, they have no index of their own: the catalogue is never deleted (codes retire) and lookups start
from the organization or competition. The totals are now 39 tables, 66 CHECK constraints, 46 unique
constraints or indexes and 45 foreign keys.

Added in P5.2 (2026-12-21): `competitions_venuerecord` (organizer protect, linked organization set
null), `competitions_team` (organization protect, sport protect), `competitions_eventparticipation`
(event cascade, organization protect) and `competitions_linkrequest` (organization protect, venue
record or team cascade, candidate protect); `competitions_competition` gained country and
subdivision (protect) and `competitions_event` a venue record (protect) and the two actual-time
recorders (set null). That is 26 more CHECK constraints (4 of them Django's non-negative version
checks), 7 more unique constraints or indexes (2 partial) and 24 more foreign keys, each with an
index that starts with it except the catalogue codes. Read from the database (`pg_constraint`), the
totals are now 43 tables, 99 CHECK constraints (22 of them Django's non-negative checks on version
and counter fields, not all counted in the earlier totals above), 53 unique constraints or indexes
and 69 foreign keys.

Added in P5.3 (2026-12-21): `competitions_competition` gained the cancel reason, time and actor and
`competitions_event` the input zones, the abandon reason and the cancel reason, time and actor; the two
`canceled_by` columns are foreign keys to the user (set null), each indexed. That is 5 more CHECK
constraints (cancel recorded, twice; abandon reason; two input zones) and 2 more foreign keys. Read from
the database, the totals are now 43 tables, 104 CHECK constraints, 53 unique constraints or indexes and
71 foreign keys.

With step 2's table merged in, the totals are 44 tables, 104 CHECK constraints, 54 unique constraints or indexes and 73 foreign keys.

Added in P12.3 part 2 (2026-12-22, D-058): `organizations_invitationrole` (invitation cascade, role
protect), `organizations_accessrequest` (organization and membership cascade; requester and decider
set null) and `organizations_accessrequestrole` (request cascade, role protect). That is 8 more CHECK
constraints (kind, status, nominee only for transfers, invitation has an email, others name a member,
lower-case email, decided has a time, non-negative version), 5 more unique constraints or indexes
(2 partial: one open request per member and kind, one open invitation request per address) and 8 more
foreign keys, each indexed. Read from the database, the totals are now 47 tables, 112 CHECK
constraints, 59 unique constraints or indexes and 81 foreign keys.

Added in P7.5 part 2 (2026-12-28, D-059): `notifications_notificationpreference` (user cascade): 2 more CHECK
constraints (channel, category set), 1 more unique constraint (person, category, channel; also its
index) and 1 more foreign key.

Added in P8.1 and P12.14 (2026-12-29, D-057): `workitems_workitem` (assignee set null) and
`workitems_overdueannouncement` (no foreign keys). That is 8 more CHECK constraints (kind, priority,
status, title set, permission set, revision and generation ≥ 1, closed exactly with a closing time,
assigned has an assignee) plus Django's 2 non-negative checks; 3 more unique constraints (public ID,
the source identity, one announcement per check and due time); 3 more indexes ((assignee, status,
due), (organization, kind), announcement due time); and 1 more foreign key, indexed. Total: 50 tables.

Tables the documents add, by phase: fixture, revision, change request, decision, venue confirmation and consultation
(P6); assignment and escalation history (P8.5); counters (P9); checklist template,
submission and request lifecycle (P12.12, P12.15); coordination session, milestone and exception
(P12.2); report definition, saved filter, snapshot and export job (P12.4); staff membership,
access request and grant, case and incident (P12.6); file object and scan state (P12.8).

## Business rules in the code today

- **Workspace context:** each request acts for one verified membership, or the Individual
  workspace, re-checked on every request. A removed or suspended member is refused on the next
  request (P2).
- **Permissions:** deny by default. Records you may not see answer 404; actions you may not take
  answer 403. Lists start from `access.selectors.scope_to_context()` (P3).
- **Readiness:** the organizer sees only shared checks of its own events. A venue needs
  attention when a check has changes requested or is open past its due time; it is ready when
  every check is accepted, otherwise pending review. A critical check makes its problems high
  severity. "Today" is today in the event's time zone (`readiness/selectors.py`).
- **Writes:** every write records an audit entry and an outbox event in one transaction.
  Creates are idempotent; edits are version-checked (D-014, D-015).
- **Time:** stored in UTC; time zones are IANA names; local times that don't exist or happen
  twice are rejected (D-017).

## How a write flows

```
HTTP request
  → accounts.middleware        who is this, and which workspace are they acting for? (P2)
  → <module>.api view          shape and types (serializer)
  → <module>.services.<cmd>    business rules; access.selectors.can decides (P3)
       one transaction:  change rows  +  audit entry (P3)  +  outbox event (P4)
  → response
outbox → worker → consumers   activity feed and notifications today; work items, counters, caches later (P8–P10)
```

A module never calls another module to "tell" it something. It publishes an event, and the
other module consumes it. That is why the domain track (A, which publishes) and the platform
track (B, which consumes) can work in parallel: the contract between them is each module's
`events.py`, listed in [contracts/events.md](contracts/events.md).

The documents build on this flow without changing it. A published fixture revision (P6)
becomes notices and acknowledgment obligations (P7), then Action Centre items (P8), then KPI
counters (P9), then live updates (P10). Each step is a consumer that tolerates duplicates.

## Security

| Area | Today | Next (document) |
|---|---|---|
| Sign-in | Email and password; Argon2id at OWASP cost (D-029); email verification; password reset; sessions of 14 days when remembered (D-031); secure, `HttpOnly` session cookie; CSRF token for the browser app | Customer SSO deferred (D-060); MFA for staff (Doc 12) |
| Rate limits | Sign-in endpoints 10/min; invitations 30/min | Update requests 20/min (P12.9); every write endpoint (P11.1) |
| Authorization | Roles and permissions are data; deny by default; organization scope on every query; the session tells the app what the active role may do (D-045); a permission matrix tests every role against every endpoint | Event participation as a second gate (P5.5); Doc 08's 11 roles and delegation limits (P12.3); staff realm separate from customers (P12.6) |
| Audit | Append-only, enforced by a database trigger; refusals recorded too | Staff audit view (P12.6); audit exports (P12.4); separate database owner so the app cannot remove the trigger (P11.6) |
| Data | No personal data in audit entries or events; private readiness checks never leave the venue's scope | Retention by record class (P11.9, D-060); US data location; file scanning (P12.8) |
| Admin | Django admin off unless switched on (D-043) | Replaced by the staff console (P12.6) |
| Supply chain | `pip-audit`, `npm audit` and an image scan in CI | ASVS 5.0 Level 2 review and an independent penetration test (P11.1, Doc 16 PIL-05) |

### Security gaps found in the code (2026-12-08 audit)

Verified against the code. Owner work package in brackets. S1, S7 and S9 are fixed (2026-12-08,
with tests in `platform_core/tests/test_foundation.py` and `accounts/tests.py`); the rest are open.

| # | Gap | Evidence | Effect | Fix |
|---|---|---|---|---|
| S1 ✅ | `DJANGO_NUM_PROXIES=0` became `None` (fixed: now read with `env_int`, 0–5, never `None`) | was `config/settings.py` line 215 (`int(...) or None`) | With `None`, Django REST framework keys rate limits on the client-supplied `X-Forwarded-For` header, so a caller can change it on every request and avoid the sign-in and invitation limits | Keep 0 as 0; test that a forged header does not reset the counter (P11.1, can be done now) |
| S2 | Rate-limit counters are per process unless `DJANGO_CACHE_DIR` is set | `config/settings.py` lines 193–199 | Several workers each count separately; the effective limit multiplies | Shared cache (database or Redis) in every deployed environment (P10.3 / P11.5) |
| S3 | No per-account lockout or back-off | `accounts` sign-in views: throttling is per client address only | Password guessing spread over many addresses is not slowed | Per-account failure counter with back-off and an audit entry (P11.1) |
| S4 | No MFA | — | Doc 12 requires MFA for staff; Doc 08 a fresh sign-in for privileged grants | P12.6 (D-058), P12.3 (step-up, D-062) |
| S5 | No HSTS or Content-Security-Policy headers | `config/settings.py` has no `SECURE_HSTS_*`; `frontend/nginx.conf` sets nosniff, frame, referrer and permissions headers but no CSP or HSTS | Weaker protection against downgrade and script injection | Set in production settings and nginx (P11.5) |
| S6 | No idle session timeout | `SESSION_COOKIE_AGE` only (D-031) | A remembered session lasts 14 days regardless of activity | P11.1 (Security sets the idle timeout) |
| S7 ✅ | Development defaults for `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` (fixed: with `DEBUG` off both are required, `env_list_required_in_production` in `config/settings.py`; the Docker worker and image build now pass them) | `config/settings.py` lines 64, 185 | Safe locally; a production start without the variables would refuse all traffic or trust localhost | Fail fast when `DEBUG` is off and they are unset (P11.5) |
| S8 | The frontend opens the Organizer workspace by organization kind, not by permission | `frontend/src/auth/roles.ts` (`isOrganizer`) | Not a data leak (every endpoint checks permissions), but a member with no organizer permissions sees an empty workspace | Gate on the session's permissions (D-045) when P12.3 adds the 11 roles |
| S9 ✅ | SMTP had no timeout and no implicit-TLS option (fixed: `DJANGO_EMAIL_TIMEOUT`, default 10 s; `DJANGO_EMAIL_USE_SSL` for port 465; both TLS and SSL refused) | `config/settings.py` line 292 (`EMAIL_USE_TLS` only) | A slow mail server can hold a request; port 465 providers cannot be used | Done 2026-12-08 |

## Integrations

| Integration | Today | Decision |
|---|---|---|
| Email | Django console backend by default; SMTP if configured. Used for verification, password reset and invitations | D-059: Amazon SES, sending off until IT verifies the domain (SPF, DKIM, DMARC); delivery webhooks with P7.5 |
| Federated sign-in | Four providers listed (`AUTH_PROVIDERS`); none connected | Deferred (D-060); removed from the sign-in page in step 1 |
| File storage and scanning | None: evidence is a record without a file | D-060: private S3 + GuardDuty, fail-closed (P12.8, step 13) |
| Hosting | Docker stack (nginx → gunicorn API → PostgreSQL 16 → worker) is the interim staging (D-021) | D-060: AWS us-west-2 (below) |
| CI | GitHub Actions: `backend`, `frontend`, `e2e`, `tracker` (D-006, D-037, D-038) | `main` protection: decided (C05, D-060); IT applies it (P0.9) |

## Target deployment (Document 15, proposed)

Managed containers and managed PostgreSQL 16 in one approved region across two availability
zones, with separate staging and production accounts. The default proposal is AWS: ECS Fargate,
an application load balancer with a web application firewall, RDS Multi-AZ, Secrets Manager
and KMS, and Terraform. Google Cloud and Azure are alternatives.

- At least two API tasks; the existing worker; a private database and private file storage; no
  public database.
- Migrations follow expand → migrate → contract. The application can roll back only while the
  schema stays compatible.
- Live updates with reconnect and polling fallback; no second event bus.
- 14-day point-in-time recovery; restore drills quarterly and before the pilot.
- Proposed targets: availability 99.9%; RPO ≤ 5 min and RTO ≤ 2 h in-region.
- Proposed alarms: outbox oldest event > 60 s; API 5xx > 1% for 5 min; database storage > 80%.

C10 is decided (D-060): AWS, us-west-2 evaluated first. Nothing is procured until IT and Finance sign the region, quote and monthly ceiling. P11 carries the work.

## Where the frontend fits

- The React app talks only to `/api/v1/…`.
- Each Organizer page reads one **screen endpoint** (`/api/v1/organizer/<page>/`) and performs
  actions through **resource endpoints** (`/api/v1/competitions/…`).
- Pages are built module by module (D-051 method, D-063 order): design → page → backend → connected, in one pull
  request series. Sample data exists only in browser-test mocks; a merged page shows live data
  or "not available". Its entries in `frontend/src/features/organizer/api/endpoints.ts` are
  filled in when its backend is merged, and not before.
  Today 17 of the 34 entries are connected: `venues`, `requestReadinessUpdate` (P12.1),
  `reviewReadinessCheck` (P12.10), `readinessDetail` (P12.13), `readinessSetupOptions`,
  `setUpReadiness` (P12.12), `createCompetition`, `createEvent` (P5.6), `competitionOptions`,
  `venueOptions`, `eventsByDate` (P5.8; the Event-Day page), `activityFeed` (P4.4, filtered
  by kind since P4.6), and `teamAccess`, `inviteTeamMember`, `revokeInvitation`,
  `changeMemberRole`, `removeMember` (P12.16). The other 17 are `null`,
  and their pages show an empty or "not available" state, never sample data.
- The Venue workspace (`/venue/readiness`, P12.11) has its own calls in
  `frontend/src/features/venue/api.ts`, all connected.
- Several pages that are only partly connected also read the Venues & Readiness response:
  Event-Day and Participating Organizations.

### What the built pages need from the backend (2026-12-08 audit)

Each row compares a built page with the API today. The contract pass (D-051 method; step 1 of D-063)
adds a row for every remaining page design: each field and action marked as existing data,
missing data, or waiting on a company decision. The frontend view-model shapes are in
`frontend/src/features/organizer/api/types.ts`; the mapping is in `organizerApi.ts`. A ✅ means
nothing is missing for what the page shows today.

| Page | Connected today | Backend changes the page needs | Work package |
|---|---|---|---|
| Sign-in, workspace chooser, invitations | ✅ all 14 calls (`frontend/src/api/auth.ts`) | None for Phase 1 as built. Organizer invitations are self-service on Team & Access (P12.16); venue and club organizations still get their first member from an operator (`manage.py organizations invite`) | P12.3 (P2.7) |
| Shell (sidebar badge, notification bell, top-bar search) | 🟡 Bell ✅ (`frontend/src/features/notifications/`: `me/badges/` polled every 60 s, inbox, read, read all, acknowledge; Organizer and Venue top bars, P7.4); sidebar badge and search read `overview` (null) | The Action Centre open count (P8.4); **server search** over competitions, teams, venues and organizations: the top bar searches only loaded Overview events and page names today (P9.2) | P8, P9 |
| Overview | ✗ `overview` | One screen endpoint: header KPIs with % change, upcoming events with start/end/time zone, 12 monthly competition counts, participation totals, alerts, tasks by module, recent updates. **Note:** competitions have local start and end dates and events actual end times since P5.2 (D-055, D-057); the counts are P9.1 | P9.1 |
| Action Center | ✗ `actionCenter` | Screen endpoint with totals, the action queue (priority, due, module), approval groups, alerts and deadlines; **server paging** ("View all" expands only loaded rows) | P8.4 |
| Competitions & Events | 🟡 `createCompetition`, `createEvent` (with `competitionOptions`, `venueOptions`, `venueRecords`, `createVenueRecord`, `country`) | **Done in P5.2:** country, subdivision, zone, season, description and dates saved; D-055 states; events at venue records, added from the Create Event form. **Done in P5.8:** items (3) and (5) on the server side: venue choices, the Create Event form, server filters, details, event count and span. **Still needed:** (1) **Directory read model:** the list returns the competition's own fields (country, zone, dates since P5.2), event count and first and last event start; the page also needs region, city, organization count, events and history: the P5.7 screen endpoint. (2) **Status values:** the backend has D-055's states since P5.2 (`draft/active/completed/canceled/archived`; events `draft/scheduled/in_progress/completed/abandoned/canceled`); the page's own labels (`draft/scheduled/preparing/active/completed`, `confirmed/planning/draft`) are mapped when the list connects (P5.7). **Done in P5.3:** each competition and event lists its next `actions`, and every status move has an endpoint (activate, complete, cancel with a preview, archive; schedule, cancel, start, complete, abandon, correct times); the drawer's buttons come with P5.7. (3) ✅ Create Event (P5.8, venue records P5.2). (4) ✅ Create Competition saves every D-055 2.5 field (P5.1, P5.2). (5) Server filters exist (P5.8); the page's counts (upcoming, awaiting review) come with the screen endpoint. (6) **Per-competition history:** the activity feed filters by record and returns the target (P4.6), but does not yet subscribe to competition and event events (P5.3 added the lifecycle events to subscribe to) | P5.7 |
| Fixtures & Schedule | ✗ all 6 entries | Fixtures with published revisions, a pending change with base and expected versions (409/412 on stale), conflict list, recipients, and **the actions this user may take per fixture** (the page expects the server to say). Import Schedule and Sync Calendar are removed (D-061) | P6.1–P6.6 |
| Venues & Readiness | ✅ `venues`, `readinessDetail`, `requestReadinessUpdate`, `reviewReadinessCheck`, `readinessSetupOptions`, `setUpReadiness` | Every field the page reads is returned. Checks can be reviewed (P12.10), filters and totals come from the server with a capped queue (P12.13), and a checklist can be set up for an upcoming event (P12.12). Still open: checklist templates (D-056), finished events leaving the queue (P12.9), the full Doc 03 model (P12.15) | P12.9, P12.15 |
| Venue Readiness (Venue workspace) | ✅ `features/venue/api.ts`: readiness, checklist, evidence | Every field the page reads is returned (P12.11). Still open: evidence files (P12.8), allocation responses (P6.6), the rest of the Venue workspace (P12.5) | P12.5, P12.8 |
| Event-Day Coordination | 🟡 via `venues` | Coordination sessions, run of show, exceptions and on-schedule status (`eventDay`, shape `EventDayData`); "Log exception" needs a write endpoint. The event list comes from readiness today, so events without readiness set-up are missing: the organizer's events by local date range now exist (`GET events/`, P5.8); connecting the page to them is the next step, before P12.2. "Team Chat" is removed (D-061) | P5.8 follow-up, P12.2 (D-057) |
| Participating Organizations | 🟡 via `venues` | Clubs, federations and partners with participation status, contacts, reviews and activity (`participants`); "Add Organization" (venue and team records exist since P5.2: `POST venue-records/`, `POST team-records/`) and "Send Invite" (P12.3 with email, P7.2); "Export Directory", contacts and reviews are removed (D-061). **Frontend follow-up when connected:** the page's refresh re-reads only the venues data (`ParticipantsPage.tsx`, `refresh={venues.refresh}`), so it must also refresh `participants` | P5.4 participation, P12.3 (D-058) |
| Reports & Analytics | 🟡 competition filter via `competitionOptions` | Built 2026-12-14 from Dashboard 08. One screen endpoint for competition, region and period (`reports`, shape `ReportsData`): four headline figures with change against the prior period of the same length (events delivered, participant check-ins, on-time starts, participating organizations), a monthly trend (events, check-ins), participation share by region, insights and saved reports; "Create Report" (`createReport`) and "Export Report" (`exportReport`, PDF or CSV). Check-ins and on-time starts need event-day data (P12.2), organizations need participation (P5.2), monthly figures need event end dates (P5.2); KPI definitions decided (D-057), export retention P11.9 | P12.4, P9.1 (D-057, D-060) |
| Team & Access | 🟡 **Connected (P12.16, D-053):** `teamAccess` (`GET organizer/team-access/`: counts, members and open invitations, roles as permission groups with member counts, the roles the signed-in member may give, `manageable` per row), `inviteTeamMember`, `revokeInvitation`, `changeMemberRole` and `removeMember` (membership `version`, D-046); recent access activity via `activityFeed`; competition filter via `competitionOptions` | Built 2026-12-14 from Dashboard 09. **Still needed:** access requests and reviews (`decideAccessRequest`, "Access Reviews Due"), grants scoped to competitions, events or regions with expiry, job titles, and the 11 Doc 08 roles: decided (D-058), built in step 2. Until then (D-053) roles that manage access are given only by Zoiko, nobody changes their own access, and every grant covers the whole organization. Demo: `access@zoikosports.test` | P12.3 (D-058) |
| Settings and 10 other sidebar entries | Placeholder page (`ModulePage.tsx`) | Not built in the frontend yet; backend specified in P12.7; Content, Communications, Sponsorships, Documents and Help are removed (D-061) | P12 |

### Remaining Organizer page designs: contract pass (step 1, 2026-12-11)

The project lead shared the designs of the six Organizer pages that were not built: Reports &
Analytics (Dashboard 08), Team & Access (09), Settings (10), Help & Support (11), Sports Hub (12)
and Media & Content (13). With Dashboards 01–07 already built, the Organizer estate (01–13) is
complete. Still to share: Venue (14, beyond Venue Readiness), Club & Team (15) and Internal
Administration (16). Reports & Analytics and Team & Access were built on 2026-12-14: what they
need from the backend is in their rows of the table above.

Each design was compared with the code and with Docs 08, 11, 13 and 14 and the CTO navigation
guide of 2026-11-14 ("Final Navigation Engineering Quick Guide"). ✅ data exists · ❌ missing,
specified · ❓ not specified or waiting on a company decision. The numbers in the designs are
illustrative; a page shows server counts only.

**Shell (every design):** top-bar search (P9.3), region selector (exists, conventions), bell with
an unread count ✅ (P7.4, 2026-12-16), Action Center badge (P8.4), user name and role label ✅ (session). The
**sidebar** in all six designs is the CTO guide's order: Core Workspace (Overview, Action Center),
Competition Operations (4), Management & Oversight (Participating Organizations, Reports &
Analytics, Team & Access), Content & Resources (Sports Hub, Media & Content), Account & Support
(Settings, Help & Support). The built sidebar has Account & Support since 2026-12-14. It still
has Engagement & Services (Content & Resources, Communications, Sponsorships & Partners) where
the designs have Content & Resources (Sports Hub, Media & Content): a frontend change
(conflict 21).

**Open points from the two built designs:**
- Conflict 22 (Reports & Analytics): no document defines participant check-ins, and Doc 11
  excludes a custom report builder. "Create Report" can only save filter presets on Doc 11's
  three fixed reports (R01 fixture publications, P6; R02 open obligations, P8; R03 event
  close-out, P12.2).
- Conflict 23 (Team & Access): Doc 08 defines no permission groups, job titles or per-member
  regions. It scopes each grant instead (`scope_type`, `scope_id`, `grantor`, `expires_at`,
  `authorization_version`), and access reviews are grants nearing expiry or orphaned (WF-08C).

**Settings (Dashboard 10; Doc 13; P12.7, step 9)**

| Design shows | Backend today | Needs |
|---|---|---|
| Organization profile: name, verified, organization ID, created on | ✅ `Organization` (`name`, `verified_at`, `public_id`, `created_at`) | Read and edit with expected version (Doc 13) |
| Organization type, country / region | ✅ `kind`, `jurisdiction` | Read-only (Doc 13) |
| Operational contact email | ❌ | New optional field (Doc 13) |
| Default time zone, date and time format, language | ❌ | Org display time zone and date/time format (Doc 13); language ❓ (English only) |
| My Preferences (language, time display, notifications) | ❌ | Personal display override (Doc 13); notification preferences (P7.5) |
| Access & Users summary (active users, counts by role) | ✅ memberships | Counts; links to Team & Access |
| Notifications toggles | ❌ | P7.5 (D-059) |
| Security: 2FA, password policy, session control | ❌ | Staff MFA (S4, P12.6); session policy (S6, P11.1). Doc 13 excludes security thresholds |
| Data & Privacy: retention, export organization data | ❌ | Removed from Settings (D-061); retention is P11.9 |
| Competition defaults, Integrations, Branding, settings health | ❌ | ❓ not specified; Doc 13 excludes provider credentials and policy editors (conflict 24) |

**Sports Hub (Dashboard 12; P5.1, step 11)**

| Design shows | Backend today | Needs |
|---|---|---|
| Sport tabs and directory (sport, category) | 🟡 `Competition.sport` is a key of the 24-sport catalogue (P5.1, D-055); no category yet | Families and disciplines with formats (P6) |
| Format per sport (League, Cup, Qualifier…), Configured / Review needed, configurations to review, format setup steps | ❌ | ❓ Doc 14 keeps sport separate from format and disables unsupported formats; no format catalogue is specified |
| Upcoming highlights (event, local time and zone) | ✅ `GET events/` | Sport per event via its competition |
| Resources & Tools (rules, guides, forms, accreditation, brand assets) | ❌ | Removed (D-061) |

**Media & Content (Dashboard 13): no specification**

Media assets, published content, review queue, scheduled releases with venue-local times, usage
rights and statuses, upload and publishing. No document specifies them; the CTO guide says to
enable only backend-supported, rights-cleared, approved features. It needs file storage and
scanning (P12.8) and a review flow. **Deferred to a later phase (D-061):** no backend in
Phase 1 (P13.5).

**Help & Support (Dashboard 11): no specification**

Help articles, guides and checklists, topics and search can be static frontend content (no
backend). "My Support Requests" and "Create a support request" are not specified for customers;
Doc 12 defines support cases on the staff side only (P12.6). **Decided (D-061):** the in-app Help
centre is removed; a "Contact support" link stays.

**What the six designs add to the backend:**
1. Grant scope and expiry, grant requests and approvals, access review (P12.3).
2. Organization settings fields: operational contact, display time zone, date/time format;
   personal display preferences (P12.7).
3. Saved report presets, report snapshots and export jobs on Doc 11's three reports (P12.4).
4. Sport catalogue (P5.1).
5. Undefined, so no backend yet: check-ins, a format catalogue, a resource library, media
   assets, support requests, integrations and branding (removed or deferred, D-061).

Cross-cutting needs the pages show:

- **Live data:** pages poll every 60 seconds while visible (`frontend/src/features/organizer/venues/useAutoRefresh.ts`). That is the stand-in until server push (P10.2); the backend must keep screen endpoints cheap enough for that rate (P10.1, P12.13).
- **Idempotency:** every create the frontend sends carries an `Idempotency-Key`. Two pending entries (`createFixture`, `createEvent`) must add one when connected.
- **Permissions in the session:** buttons are hidden by the session's permission list (D-045), so every new write needs its permission code in that list and in the permission matrix test.
- **Activity feed:** `GET activity/` is read by Team & Access (its invitation and membership entries). The other Recent Updates panels should read it too instead of waiting for each screen endpoint. Since P4.6 it filters by `kind` (family or full type) and by record (`target_type` + `target_id`), and each entry returns its `target`.
- The Venue, Club/Team and Internal Administration workspaces (Docs 09, 10, 12) get their own
  screen endpoints under `/api/v1/venue/…`, `/api/v1/club/…` and a separate staff path (P12.5,
  P12.6). The first venue screen, `venue/readiness/`, exists (P12.11).
