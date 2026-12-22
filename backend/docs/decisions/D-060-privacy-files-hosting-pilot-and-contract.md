# D-060 — Privacy and retention, evidence files, hosting, pilot, API contract and repository (C04, C05, C09–C12)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO technical direction; each live gate needs its owner's evidence) |
| Date | 2026-12-18 |
| Decided by | CTO: directive of 2026-12-17 §01, §06–§09 |
| Phase | P0.9, P11, P12.8, P12.4 |
| Company reference | C04, C05, C09, C10, C11, C12 |

## Context

These decisions are mostly about release, hosting and the pilot. The directive gives the technical
direction and lists the evidence each owner must still supply.

## Decision

- **C04 API contract:** the generated OpenAPI is the only contract. Build against the reviewed
  contract; freeze only the exact artifact (version, generator, build SHA, SHA-256) signed by the
  Architect and Security. CI adds compatibility, conformance and negative-access checks.
- **C05 Repository:** protect `main` and release branches now: pull requests only, at least one
  independent reviewer, code-owner review for permissions, schema and security, required current
  checks, no force push or ordinary admin bypass. IT names a primary administrator and a backup.
- **C09 Pilot:** one organizer, one venue, two clubs, one competition, event and fixture in basketball
  or soccer, US / California, adult named users only. Synthetic rehearsal now; real parties, people
  and dates come from Leadership and Product. Doc 16 PIL-01–06 before GO, PIL-07 after.
- **C10 Hosting:** AWS: ECS Fargate API and workers in private subnets, ALB with WAF and TLS, RDS
  PostgreSQL 16 Multi-AZ; us-west-2 (Oregon) evaluated first. Separate staging and production
  accounts, infrastructure as code, immutable image digests, expand / contract migrations. Targets
  (Doc 15): 99.9% critical-journey availability, Overview p95 ≤ 2 s, search p95 ≤ 500 ms, update ≤ 10 s,
  50 users, 10 req/s sustained, 30/s bursts for 5 min, 2-hour soak, PITR RPO ≤ 5 min / RTO ≤ 2 h.
  Nothing is procured until Finance signs a monthly ceiling.
- **C11 Privacy and retention:** data-minimized, adults only; no athlete registration, minors,
  medical, biometric or advertising data; no production data outside production. Retention is
  configurable per record class, clock, tenant and version, with legal holds and an idempotent
  scheduled purge. Proposed defaults (Legal signs the real periods): tokens removed within 24 h of
  expiry or use; tenant contacts within 30 days of closure; competition, fixture and readiness history
  24 months after the competition ends; evidence files 90 days after the event; telemetry 30 days;
  access and security audit 12 months; notification bodies 90 days; backups 14 days. No hard-coded live
  deletion before Legal signs. Security target: ASVS 5.0 Level 2 and an independent penetration test.
- **C12 Evidence files:** private S3 with GuardDuty Malware Protection, behind a switch that stays
  off until end-to-end tests pass. PDF, JPEG, PNG; 10 MiB a file; 5 files a check (configurable).
  Quarantine → scan of the exact object version → only clean versions released → every download
  rechecks permission, mediated, `Content-Disposition: attachment`. Every pending, failed or unknown
  scan fails closed. Orphans cleaned after 7 days. **SSO is deferred** for Phase 1.

## Consequences

- P0.9 needs only IT's named administrator to act; nothing is left for engineering.
- New work package P11.9 (retention, legal holds, scheduled purge); P12.8 builds the file pipeline;
  P11.7 freezes the contract; P11.1–P11.6 and P11.8 follow the hosting, security and pilot gates.
- Federated sign-in stays "not connected" (sign-in providers unchanged).
