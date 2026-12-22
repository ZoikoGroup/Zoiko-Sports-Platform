# P11 — Production hardening and release

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P11 | 🔄 In progress | A + B | P1–P10 | C04, C09, C10, C11, C12 (answered: D-060) | Controlled live pilot (gates G3/G4) |

**Objective:** ready for a controlled live pilot.

**Layer:** L6. **Tracks:** security half (A: P11.1, P11.7 freeze, P11.8 with B), infrastructure half (B: P11.2–P11.6, P11.9, P11.7's first slice in step 1). Preparation (infrastructure code, monitoring dashboards, restore-drill and load-test scripts, runbooks) can start earlier; the phase is accepted only after P10.

**Entry criteria:** P1–P10 merged.

**Specified by:**
- Doc 15, Hosting & Production Readiness:
  - architecture and provider options §01–02; environments and deployment §03;
  - migrations, live updates and files §04; targets §04;
  - backup and restore §05; budget §06; monitoring §07; gates INF-01 to INF-07.
- Doc 14 §07: the API contract-freeze gates A–D.
- Doc 16, Pilot Acceptance: pilot envelope §02, data handling §03, providers §04, the 8-step rehearsal §05–06, scorecard PIL-01 to PIL-07, GO / NO-GO flow §09.

Older sources: ARCH §8/§9.5; FSD T19, T20, T29, T35, T36.

**Company decisions (answered 2026-12-17, recorded 2026-12-18; D-060):**
- **C10:** AWS: ECS Fargate API and workers in private subnets, ALB with WAF and TLS, RDS PostgreSQL 16 Multi-AZ, separate staging and production accounts, infrastructure as code. **us-west-2 (Oregon) evaluated first** for the California pilot (changes Doc 15's us-east-1 assessment; not a residency guarantee). Still needed: IT and Finance's region record, measured latency, quote and signed monthly ceiling with 50/80/100% alerts.
- **C11:** adults only, data-minimized; US region for storage, backups, logs and email; retention configurable per record class with legal holds and an idempotent purge (P11.9); ASVS 5.0 Level 2 and an independent penetration test. Still needed: Legal's signed periods, notices and contracts; Security's pen-test provider.
- **C09:** one organizer, one venue, two clubs, basketball or soccer, US / California, adult named users; synthetic rehearsal now. Still needed: real parties, people, dates, scorecard owner.
- **C04:** the generated OpenAPI is the only contract; freeze the exact artifact. Still needed: Architect and Security sign it.
- **C12:** private S3 + GuardDuty for evidence files (P12.8); SSO deferred.
- Order: steps 13 and 15 of D-063. Infrastructure code, monitoring and drills can be prepared earlier on synthetic data.

## Targets (Doc 15, decided by D-060)

| Measure | Target |
|---|---|
| Availability | 99.9% a month for the agreed critical journeys (replaces ARCH's unapproved 99.95%) |
| Speed | Overview p95 ≤ 2 s end to end; search p95 ≤ 500 ms; update visible ≤ 10 s |
| Pilot load | 50 concurrent users; 10 API requests/s steady; 30/s bursts for 5 min; 2-hour soak |
| Zone failure | Service back within 15 min; no committed transaction lost |
| Corruption or disaster | RPO ≤ 5 min, RTO ≤ 2 h in-region (14-day point-in-time recovery); regional RPO ≤ 1 h, RTO ≤ 8 h only after cross-region backups and a measured drill |
| Starting size (for quotes) | 2 API tasks (1 vCPU, 2 GiB); 2 worker tasks (0.5 vCPU, 1 GiB) once concurrency is proven safe; database 2 vCPU, 8 GiB, 50 GiB |

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P11.1 | Security review: ASVS mapped to routes, threat model, penetration test, fixes | ⬜ Pending | A | P10; C11 | |
| P11.2 | Load and soak tests at pilot scale | ⬜ Pending | B | P10; C09 | |
| P11.3 | Managed PostgreSQL with point-in-time recovery; restore drill | ⬜ Pending | B | C10 | |
| P11.4 | Full monitoring: tracing, metrics, error tracking, alerts (outbox lag, dead letters) | ⬜ Pending | B | P4 | |
| P11.5 | Staging and production; zero-downtime migrations, rollback, runbooks, manual fallback | ⬜ Pending | B | C10 | |
| P11.6 | Production database roles: a migration owner and an application role that cannot drop the audit trigger or truncate tables | ⬜ Pending | B | C10 | |
| P11.7 | API contract freeze: pinned OpenAPI artifact, semantic review, compatibility check in CI | 👀 In review (first slice: pinned baseline and CI check; the freeze follows, A) | B (first slice, step 1), then A (freeze) | P5–P10; C04 | PR #15 |
| P11.8 | Pilot rehearsal and release evidence: the 8-step journey on staging; GO / NO-GO record | ⬜ Pending | A + B | P11.1–P11.7, P11.9; C09 | |
| P11.9 | Retention by record class, legal holds and scheduled purge (C11) | ⬜ Pending | B | P4, P12.8; D-060 | |

### P11.1 Security review
- OWASP ASVS 5.0 Level 2 (Doc 15 INF-05, Doc 16 PIL-05) and the API Top 10 mapped to every route; the permission matrix (P3.8) proves coverage.
- An independent penetration test, then fixes and a retest. No critical or high finding may stay open at launch.
- Data map, retention and data location approved by Legal (C11).
- **Gaps already found in the code** (audit 2026-12-08; S1–S9 in [architecture.md](../architecture.md), "Security gaps found in the code"): forged `X-Forwarded-For` bypassed the rate limits when `DJANGO_NUM_PROXIES=0` (S1, fixed 2026-12-08, with S7 and S9); per-process rate-limit counters (S2); no per-account lockout (S3); no MFA (S4); no HSTS or CSP (S5); no idle timeout (S6); development host defaults (S7); organizer gate by organization kind (S8); SMTP timeout and implicit TLS (S9). Each fix comes with a test.

### P11.2 Load tests
- At Doc 15's pilot envelope (table above), mixing reads, writes and worker load. It replaces ARCH's proposal of 25 live events, 20,000 subscriptions and 500 events/s (conflict 16 in [specifications.md](../specifications.md)).
- Includes zone failure, a worker crash, a duplicate event and connection loss (INF-03).

### P11.3 Database recovery
- 14-day point-in-time recovery plus daily isolated backup copies.
- Restore drill quarterly and before the pilot (Doc 15 §05):
  - stop the old writer;
  - restore to a new instance;
  - check integrity and permissions;
  - reconcile the outbox, acknowledgments and files;
  - only then resume sending.
- Already-sent notices are never replayed blindly.
- Meets RPO ≤ 5 min and RTO ≤ 2 h (INF-04).

### P11.4 Monitoring
- Business signals too: approvals waiting, acknowledgments outstanding, failed notifications.
- Initial alarms (Doc 15 §07):
  - a critical journey failed twice in a row;
  - API 5xx above 1% for 5 min;
  - oldest outbox event older than 60 s;
  - backup age past the RPO;
  - database storage above 80%.
- A named on-call person and a backup acknowledge urgent alerts within 15 min during the pilot.
- Logs are redacted (no tokens or personal data) and carry the request ID.

### P11.5 Environments
- Until hosting is chosen, the Docker stack is the interim staging (D-021).
- One network per environment across two zones; the database is never public; no SSH; deployments use their own role.
- Separate accounts for staging and production. Infrastructure as code (Terraform or equivalent), reviewed like application code.
- The same image digest is promoted from staging to production, never rebuilt. Rolling deployment with automatic rollback on failed health checks.
- Migrations follow expand → migrate → contract: one migration job with a lock, and a backup before risky changes. An application rollback is allowed only while the schema stays compatible.
- Feature switches stay off until their C-decision passes.
- The manual fallback for event day comes from Doc 07.

### P11.6 Database roles
- Found by the schema audit (D-046): today the application's database user owns the tables, so it could remove the audit trail's append-only trigger. Production uses a separate owner for migrations.
- Separate database credentials for migrations, the API and the worker (Doc 15 §02).

### P11.7 API contract freeze
- **Why:** Doc 14 C04 makes the generated OpenAPI the official contract only after four gates.
- `backend/openapi.yaml` is generated and checked in CI today (D-019), but it is not frozen or versioned.
- Gates (Doc 14 §07):
  - A. Export from an exact commit, recording the generator version and the file's SHA-256.
  - B. Map Docs 01–13 to the real operations. Missing ones become backlog, not invented routes.
  - C. Contract tests: schema validation, a compatibility diff against the frozen version, positive and negative authorization, stale and replayed writes.
  - D. Architect and Security sign the version; the frontend uses the same version.
- **Accepted when:** a tagged, read-only contract file exists. CI fails on any breaking change that has no new version and approval.
- **First slice delivered (2026-12-21, Developer B, D-063 step 1):** gate A and the compatibility part of gate C.
  - Baseline `docs/contracts/openapi-baseline.yaml`: `openapi.yaml` exported from `main` at `cc2b579`, re-pinned on 2026-12-22 to `f86c675` (the merge of P5.1–P5.3, whose status renames and new required fields were approved in PR #14). `openapi-baseline.json` records the commit, contract version, generator (drf-spectacular 0.30.0) and SHA-256 (LF line endings).
  - `python manage.py check_contract` (`platform_core/contract.py`) fails on a breaking change since the baseline, and on a baseline edited by hand. Breaking: an operation or success response removed; a public operation now needing sign-in; a request `old` accepted that `new` may refuse (new required parameter, body or property; parameter removed; narrower type, format, nullability, enum or limits); a response property removed or no longer always present, retyped, newly nullable, or a new enum value. Additions clients can ignore pass. CI runs it after the `openapi.yaml` check (`scripts/ci.sh`).
  - Approving a breaking change: raise `info.version`, merge after review, then `python manage.py check_contract --pin <merge commit>`.
  - Tests: `platform_core/tests/test_contract.py` (18).
  - Still for the freeze (Developer A, step 15): gate B (Docs 01–13 mapped to operations), the rest of gate C (authorization and replay contract tests), gate D (signatures), and a tag.

### P11.8 Pilot rehearsal and release evidence
- **Why:** Doc 16 defines the evidence for GO / NO-GO; no other work package produces it.
- Run the 8-step journey of [golden-event.md](../golden-event.md) on staging with synthetic data, as an automated test where possible. Record: build SHA, OpenAPI checksum, policy versions, seed, and the results per gate.
- Scorecard PIL-01 to PIL-07:
  - scope (the 21 routes reconciled, C13);
  - workflow;
  - isolation;
  - reliability (INF-01 to INF-06);
  - privacy and security;
  - accessibility (WCAG 2.2 AA; current and previous Chrome, Edge, Firefox and Safari, iOS Safari, Android Chrome);
  - post-pilot success.
- **Accepted when:** every mandatory gate is recorded as passed against the exact build. A missing gate means NO-GO. Product, CTO and Security sign GO (INF-07).

### P11.9 Retention, legal holds and purge
- **Why:** C11 (D-060) requires retention by record class with legal holds and a scheduled purge; no
  other work package builds it.
- A policy per record class (tokens, contacts, competition and readiness history, evidence files,
  telemetry, audit, notification bodies, backups), clock (event, contract or closure), tenant and
  version. Proposed defaults from D-060, all configurable; **no live deletion until Legal signs the
  periods**.
- Legal hold: named authority, reason, scope, review and expiry; a held record is never purged.
- Purge job on the worker (`platform_core/jobs.py` or `maintenance.py`): idempotent, cascades only to
  approved derivatives (files, indexes, caches), leaves a deletion receipt with no personal data.
- After a restore: reconcile deletions, holds and revoked grants before any access or sending (P11.3).
- **Accepted when:** dry-run reports per class on synthetic data; a held record survives; a purge run
  twice deletes once; restore reconciliation tested.

## Exit criteria

- [ ] Doc 15 INF-01 to INF-07 and Doc 16 PIL-01 to PIL-06 have evidence for the exact build.
- [ ] FSD T19, T20, T29, T35 and T36 pass.
- [ ] The restore drill meets the RPO and RTO targets.
- [ ] No open critical or high vulnerabilities.
- [ ] A named GO decision is recorded for the exact build.

## Frontend unlocked

The Organizer pages and workspaces are cleared for real users in the pilot.

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)
