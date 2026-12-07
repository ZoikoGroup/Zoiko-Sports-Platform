# Architecture

How the backend is organised today, what each part does, and where the 16 close-out documents
([specifications.md](specifications.md)) take it next. The platform conventions are in
[conventions.md](conventions.md); exact request and response shapes are in
[`backend/openapi.yaml`](../openapi.yaml).

Checked against the code on branch `vivekkumar` at `04bbbfd` (2026-12-04): 8 modules,
21 API paths in the contract plus 2 health probes, 10 event types, 359 backend tests.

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
| `access` | ✅ | P3 | A | Roles and permissions as data, policy engine | Doc 08 (C03 pending) |
| `audit` | ✅ | P3 | A | Append-only audit trail | ARCH, Doc 12 |
| `outbox` | ✅ | P4 | B | Transactional outbox and worker | ARCH, Doc 15 |
| `activity` | ✅ | P4 | B | Permission-scoped activity feed | ARCH |
| `competitions` | 🟡 subset | P5 (started for P12.1, D-047) | A | Competitions and events; next participation, editions, transitions | Docs 01, 14 |
| `readiness` | 🟡 organizer side | P12.1 | A | Venue readiness: checklists, evidence records, reviews, update requests | Doc 03 |
| `workspaces` | 🟡 1 screen | P5–P12 | page owner | Screen endpoints, one file per page; owns no tables | Docs 01–13 |
| `reference` | ⬜ | P5.1 | A | Sports, countries (ISO 3166), regions (UN M49), time zones (IANA) | Docs 01, 14 (C02) |
| `scheduling`, `approvals` | ⬜ | P6 | A | Fixtures, immutable revisions, change requests, decisions, venue confirmation and club consultation | Docs 02, 09, 10 |
| `notifications` | ⬜ | P7 | B | Notices, delivery attempts, acknowledgments, preferences, escalation | Doc 04 |
| `workitems` | ⬜ | P8 | B | The Action Centre engine: obligations, priority, assignment | Doc 05 |
| `analytics`, `search` | ⬜ | P9 | B | KPIs K01–K05; global search | Doc 06 |
| `realtime` | ⬜ | P10 | B | Shared cache and server push | Docs 06, 15 |
| `eventday` | ⬜ | P12.2 | A | Coordination sessions, milestones, exceptions, decisions | Doc 07 |
| `reports` | ⬜ | P12.4 | B | Three fixed reports, saved filters, CSV export jobs | Doc 11 |
| `staff` | ⬜ | P12.6 | A | Separate staff realm: staff roles, access requests, cases, incidents | Doc 12 |
| `files` | ⬜ | P12.8 | A | Evidence and export files: upload, quarantine, scanning, download | Docs 03, 15, 16 (C12) |

Module names marked ⬜ are proposals: the first pull request of each phase fixes the name.
Organization settings (Doc 13) extend `organizations` rather than becoming a module (P12.7).

## API today

Every path is under `/api/v1/`. Sign-in uses a session cookie plus a CSRF token; every
response carries `X-Request-ID`.

| Area | Endpoints | Access |
|---|---|---|
| Health | `GET health/live/`, `GET health/ready/` | Public (answered before host checks, D-008) |
| Sign-in | `GET auth/config/`, `GET auth/csrf/`, `GET auth/session/`, `POST auth/login/`, `POST auth/logout/`, `POST auth/register/`, `POST auth/verify-email/`, `POST auth/verify-email/resend/`, `POST auth/password-reset/`, `POST auth/password-reset/confirm/` | Public; rate limited (`AUTH_THROTTLE_RATE`, 10/min) |
| Federated sign-in | `POST auth/providers/{provider}/start/` (Google, Microsoft, Apple, company SSO) | Public; **always answers "not connected"** until C12 picks a provider |
| My account | `GET me/`, `GET me/contexts/`, `GET/PUT me/context/` (choose the active workspace) | Signed in |
| Invitations | `POST invitations/preview/`, `POST invitations/accept/` | Token holder; rate limited (`INVITATION_THROTTLE_RATE`, 30/min); email must match (D-027) |
| Activity feed | `GET activity/` | `activity.view` in the active organization |
| Venues & Readiness | `GET organizer/venues/` (screen endpoint) | `readiness.view` |
| Update requests | `POST venue-readiness/{readiness_id}/update-requests/` | `readiness.request_update`; needs `Idempotency-Key` |
| Competitions | `GET competitions/` (list), `POST competitions/` (create) | `competition.view` / `competition.create`; create needs `Idempotency-Key` |
| Events of a competition | `GET competitions/{id}/events/` (list), `POST competitions/{id}/events/` (schedule) | `competition.view` / `event.create`; schedule needs `Idempotency-Key` |
| Development only | `GET schema/` (OpenAPI page), Django admin | Off in production (D-019, D-043) |

Not yet exposed as HTTP: editing or cancelling competitions and events (P5.3, P5.4), inviting members and
managing roles (P12.3; operators use `manage.py organizations` and `manage.py access`), and
reviewing readiness checks (P12.10).

## Database today

PostgreSQL 16 only (D-002). Each record exposed through the API has a random UUID `public_id`;
integer keys stay internal (D-018). Fixed value sets have CHECK constraints (D-046).

| Module | Tables | Key rules |
|---|---|---|
| `accounts` | `User` (email login, full name, Individual profile flag) | Email unique; Argon2id passwords (D-029) |
| `organizations` | `Organization` (kind organizer / venue / club; status pending / active / suspended), `Membership` (user, organization, role; active / suspended / revoked, validity window), `Invitation` (hashed token, role, expiry; pending / accepted / revoked) | New organizations start pending (D-025); invitations expire after 7 days (D-026) |
| `access` | `Permission`, `Role`, `RolePermission`, `ParticipationProfile`, `SharedField` | 7 seed roles and 11 permissions (D-039, `readiness/migrations/0002_permissions.py`, `competitions/migrations/0002_permissions.py`); profiles club / venue / officials are ready for P5.5 |
| `audit` | `AuditEntry` (time, action, outcome, actor, organization, role, target, versions, request ID, details) | Append-only: a database trigger refuses updates and deletes (`audit/migrations/0002_append_only.py`); identifiers only, no personal data (D-042) |
| `outbox` | `OutboxEvent` (type, version, aggregate, organization, payload, time, request ID), `Delivery` (per consumer: pending / delivered / failed, attempts, next try) | Written in the same transaction as the change; worker retries and dead-letters (D-040) |
| `activity` | `ActivityEntry` (event, organization, kind, summary, target) | One row per event and organization; replays create no duplicates |
| `competitions` | `Competition` (organizer, name, sport code, status, version), `Event` (competition, venue organization, city, country, region, IANA zone, start, status, version) | D-047 defaults; no fixtures, editions or participation yet |
| `readiness` | `VenueReadiness` (event, venue, owner organizer), `ReadinessCheck` (position, title, state, shared, critical, due, submitted, reviewed, note), `ReadinessEvidence` (record: title, by, when), `UpdateRequest` (message, requested by, organization) | 4 check states (D-047); private checks never read for the organizer |
| `platform_core` | `IdempotencyRecord` (user, action, key, request fingerprint, stored response, expiry) | 24-hour keys (D-014) |

Tables the documents add, by phase: reference data (P5.1); edition and event participation
(P5.2); fixture, revision, change request, decision, venue confirmation and consultation
(P6); notice, recipient, delivery attempt, acknowledgment obligation and preference (P7);
obligation, assignment and escalation history (P8); counters (P9); checklist template,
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
outbox → worker → consumers   activity feed today; notifications, work items, counters, caches later (P7–P10)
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
| Sign-in | Email and password; Argon2id at OWASP cost (D-029); email verification; password reset; sessions of 14 days when remembered (D-031); secure, `HttpOnly` session cookie; CSRF token for the browser app | Federated sign-in and SSO only after C12 (Doc 16 §04); MFA for staff (Doc 12) |
| Rate limits | Sign-in endpoints 10/min; invitations 30/min | Update requests 20/min (P12.9); every write endpoint (P11.1) |
| Authorization | Roles and permissions are data; deny by default; organization scope on every query; the session tells the app what the active role may do (D-045); a permission matrix tests every role against every endpoint | Event participation as a second gate (P5.5); Doc 08's 11 roles and delegation limits (P12.3); staff realm separate from customers (P12.6) |
| Audit | Append-only, enforced by a database trigger; refusals recorded too | Staff audit view (P12.6); audit exports (P12.4); separate database owner so the app cannot remove the trigger (P11.6) |
| Data | No personal data in audit entries or events; private readiness checks never leave the venue's scope | Retention and data location (C11); file scanning (P12.8) |
| Admin | Django admin off unless switched on (D-043) | Replaced by the staff console (P12.6) |
| Supply chain | `pip-audit`, `npm audit` and an image scan in CI | ASVS 5.0 Level 2 review and an independent penetration test (P11.1, Doc 16 PIL-05) |

## Integrations

| Integration | Today | Decision |
|---|---|---|
| Email | Django console backend by default; SMTP if configured. Used for verification, password reset and invitations | C07: transactional provider (Doc 16 proposes Amazon SES if AWS), sender domain, delivery webhooks |
| Federated sign-in | Four providers listed (`AUTH_PROVIDERS`); none connected | C12 |
| File storage and scanning | None: evidence is a record without a file | C12: private object storage plus malware scanning (Doc 16 proposes S3 with GuardDuty) |
| Hosting | Docker stack (nginx → gunicorn API → PostgreSQL 16 → worker) is the interim staging (D-021) | C10 (below) |
| CI | GitHub Actions: `backend`, `frontend`, `e2e`, `tracker` (D-006, D-037, D-038) | `main` protection by a repository admin (C05, P0.9) |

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

Nothing is procured until C10 closes. P11 carries the work.

## Where the frontend fits

- The React app talks only to `/api/v1/…`.
- Each Organizer page reads one **screen endpoint** (`/api/v1/organizer/<page>/`) and performs
  actions through **resource endpoints** (`/api/v1/competitions/…`).
- A page goes live only when its phase is accepted. Its entries in
  `frontend/src/features/organizer/api/endpoints.ts` are filled in then, and not before.
  Today 2 of the 13 entries are connected (`venues`, `requestReadinessUpdate`).
- The Venue, Club/Team and Internal Administration workspaces (Docs 09, 10, 12) get their own
  screen endpoints under `/api/v1/venue/…`, `/api/v1/club/…` and a separate staff path (P12.5,
  P12.6).
