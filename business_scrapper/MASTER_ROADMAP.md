# Business Lead Intelligence Platform — Master Development Roadmap

> Baseline: greenfield project, before implementation. All checklist items are pending by design. This document defines the intended production system, not the status of any existing repository.

## 1. Project charter

Build a secure, internal, multi-user platform for discovering trekking, adventure, expedition and travel businesses worldwide; extracting publicly available business contact information from official websites; validating, deduplicating, scoring and storing leads; and exporting qualified records by country and city.

Initial audience: 3–4 authorized company employees. Prioritize accuracy, reliability, maintainability, security and predictable costs over scale or feature count.

### Functional requirements

- Country selector using ISO 3166-1 alpha-2 codes, city text input, search query and maximum results (initial proposed range 1–100).
- Serper Places discovery, pagination, official website verification and contact/about page discovery.
- Extract business names, addresses, publicly listed business emails and phone numbers, website, categories, geographic fields, source URLs, contact page URLs, extraction status, score and quality.
- Store leads by country and city; append or merge unique results across searches without losing provenance.
- Detect repeated normalized country/city/query signatures; offer existing results or explicit re-fetch. Track requested result limits separately so a larger request is not mistaken for a fully satisfied smaller one.
- Submit durable background jobs, display progress and failure summaries, and allow authorized users to cancel or retry jobs.
- Separate export page with country/city filters and Excel/CSV downloads. Results persist in the database rather than relying on the extraction page.
- Employee login, administrative account management, audit logs and access control.

### Non-goals for initial release

No automated outreach, personal profile harvesting, CAPTCHA bypass, proxy evasion, email deliverability guarantees, ML scoring, public signup, or distributed microservice architecture. Do not bypass site restrictions. Browser automation is optional and deferred until the synchronous backend is stable.

## 2. Engineering rules

- Work one task at a time; explain the problem, design, implementation, tests and acceptance criteria before moving on.
- Critically evaluate decisions; prefer simple, explicit solutions over premature abstraction.
- Never mark a task complete without evidence. Status vocabulary: `[ ]` pending; `[x]` verified complete; `IN PROGRESS` or `BLOCKED` written beside a pending item.
- Keep office repository, credentials, datasets and deployment entirely separate from home experiments.
- Stabilize the synchronous Python Places-to-export pipeline before React, multithreading or Playwright.
- Use mocked external calls in unit tests; live tests must be explicitly opted in with budget limits.
- Never commit secrets, collected contact datasets, production database dumps or sensitive logs.
- Every session ends with completed task IDs, verification evidence, commit hash, unresolved risks and exact next task.
- Record decisions and deviations; obtain company approval for privacy, vendor terms, expenditure, hosting and access policies.

## 3. Target stack and architecture

Python 3.13 (proposed supported baseline), Serper Places API, HTTPX, BeautifulSoup, phonenumbers, OpenPyXL, Python csv, FastAPI, PostgreSQL, SQLAlchemy, Alembic, React, TypeScript, Tailwind CSS, pytest, Ruff, GitHub Actions. A synchronous HTTP client may also be used for the provider if justified; avoid redundant networking dependencies. Docker and a reverse proxy or managed TLS are proposed for production. Pin compatible dependencies and verify versions when implementing.

```mermaid
flowchart TD
    U[Authorized employee] --> UI[React UI]
    UI --> API[FastAPI: auth, jobs, exports]
    API --> DB[(PostgreSQL)]
    W[Durable job worker] --> DB
    W --> P[Lead processing pipeline]
    P --> S[Serper Places API]
    P --> F[Safe website fetcher]
    F --> C[Contact extraction]
    C --> P
    API --> E[Excel and CSV export service]
    E --> DB
```

Start as a modular monolith with a separate worker process. PostgreSQL-backed durable jobs are a candidate for the small initial workload; select the actual queue mechanism after evaluating locking, retries, recovery and operations. Avoid treating FastAPI in-process background tasks as durable jobs.

### Proposed repository layout

```text
business-lead-intelligence/
  AGENTS.md
  README.md
  docs/
    MASTER_ROADMAP.md
    PROJECT_STATUS.md
    ARCHITECTURE.md
    DEVELOPMENT_LOG.md
    DECISIONS.md
    RUNBOOK.md
  src/lead_intelligence/
    config/
    models/
    search/
    scraping/
    extractors/
    services/
    exporters/
    persistence/
    api/
    workers/
  tests/unit/
  tests/integration/
  tests/e2e/
  frontend/
  migrations/
  .github/workflows/
  .env.example
  .gitignore
  pyproject.toml
  main.py
```

Create directories only as needed. The exact package layout and dependency manager are design decisions, not mandatory scaffolding.

## 4. Data and API contracts

| Entity | Intended fields / constraints |
|---|---|
| Country | ISO code, display name; unique code |
| Location | country FK, city, optional district/state, normalized location key; distinguish same-named cities |
| Business | ID, display/normalized name, website, category, address, timestamps, lead score and quality |
| Business location | business/location relationship; preserve actual address separately from search target |
| Contact | business FK, type, normalized value, original value if needed, source, first/last seen; unique per business/type/value |
| Source | business/contact linkage, URL, retrieval time, source type, verification status |
| Search request | normalized country/city/query, requested limit, initiating user, timestamps |
| Search job | request FK, status, attempts, progress counters, error summary, heartbeat, cancellation flag, budget usage |
| Job result | job/business linkage, outcome, extraction status, timestamps |
| User | login identifier, password hash or external identity, role, active status |
| Audit event | actor, action, target, timestamp, redacted metadata |

Deduplicate with conservative domain, phone and normalized name/address signals; shared domains and switchboards must not automatically merge separate branches. Preserve source evidence and use transactions and uniqueness constraints to prevent concurrent duplicates. Keep raw provider payloads only if necessary, authorized and subject to retention controls.

Proposed extraction states: not attempted, complete, partial, no contacts found, blocked, failed. Job states: queued, running, succeeded, partially succeeded, failed, cancelled. Define legal transitions and distinguish extraction failure from a verified absence of contacts.

Proposed scoring v1 (configurable later): email +30, phone +20, website +15, address +10, category +10, at least two distinct contact methods +15; cap 100. High ≥80, medium ≥50, low otherwise. Score measures completeness, not verified business quality or deliverability.

Proposed endpoints under `/api/v1`: login/logout/me, admin users, countries, cities, search duplicate check, job submission/list/detail/cancel/retry, export filters and downloads. Use typed schemas, pagination, stable error envelopes, authorization checks and OpenAPI documentation. Final routes and auth strategy require design review.

## 5. Phased implementation checklist

### Phase 0 — Discovery and governance

- [ ] 0.01 Confirm scope, employee workflows, required lead fields and exclusions with manager.
- [ ] 0.02 Agree on target countries, languages, volume, export expectations and measurable acceptance criteria.
- [ ] 0.03 Review Serper API terms, quotas, permitted storage and company budget.
- [ ] 0.04 Review applicable privacy/data protection requirements, website terms, robots policies and retention with company owner or qualified counsel.
- [ ] 0.05 Define business-contact-only collection policy, deletion/correction process and prohibited data.
- [ ] 0.06 Establish threat model, data classification, roles and repository ownership/visibility.
- [ ] 0.07 Document initial architecture, decision records, roadmap and acceptance plan.

**Exit gate:** approved scope, legal/vendor review, budget and security baseline; unresolved approvals recorded as blockers.

### Phase A — Repository and engineering foundation

- [ ] A.01 Create private company repository; authorize contributors and protect main branch.
- [ ] A.02 Install supported Python and create isolated virtual environment; document Windows setup.
- [ ] A.03 Configure package layout, dependency manifest, lock/reproducible install strategy and runtime/dev separation.
- [ ] A.04 Configure `.gitignore`, `.env.example`, typed settings and secret validation; verify no tracked secrets.
- [ ] A.05 Configure Ruff lint/format and pytest with explicit relevant plugin settings.
- [ ] A.06 Add minimal smoke tests and GitHub Actions for clean installs, lint, format and tests.
- [ ] A.07 Establish commit workflow, code review rules, documentation and baseline status file.

**Exit gate:** fresh clone installs and runs without real API credentials; CI passes; secrets remain untracked.

### Phase B — Search provider and business discovery

- [ ] B.01 Define search request, business and processing failure models with clear optional fields.
- [ ] B.02 Build Serper provider with injected configuration/client, timeouts and explicit resource cleanup.
- [ ] B.03 Validate HTTP status and JSON response shape; classify malformed responses and provider errors.
- [ ] B.04 Implement bounded retries for transient failures, exponential backoff/jitter and capped Retry-After handling.
- [ ] B.05 Add configurable rate limits, credit accounting and request budget guard; avoid retries for permanent errors.
- [ ] B.06 Implement Places payload, country code/language handling, pagination and documented result limits.
- [ ] B.07 Resolve supported provider redirect links safely; validate resolved URLs.
- [ ] B.08 Map results into business models; handle absent names, invalid records and per-item failures.
- [ ] B.09 Implement search service with typed validation, early termination, bounded pagination, duplicate pages and partial results handling.
- [ ] B.10 Verify official-site candidates; reject known directories and unrelated pages, label uncertain candidates instead of claiming verification.
- [ ] B.11 Add tests for payloads, retries, rate limiting, malformed data, mapping, redirects and pagination.

**Exit gate:** deterministic mocked tests and small authorized live search; no unbounded requests or crashes on malformed provider data.

### Phase C — Safe website fetching and contact extraction

- [ ] C.01 Define safe URL normalization, scheme/port restrictions, credential rejection and canonical URL rules.
- [ ] C.02 Implement SSRF defense before any arbitrary website fetch: block private, loopback, link-local, reserved and metadata destinations for IPv4/IPv6; validate DNS and actual connection target; prevent DNS rebinding; disable uncontrolled redirects and environment proxies.
- [ ] C.03 Revalidate every redirect and discovered URL; apply network egress controls as defense in depth.
- [ ] C.04 Implement HTTPX client reuse, TLS verification, connect/read deadlines, redirect/page/byte limits and bounded decompression.
- [ ] C.05 Apply website policy checks, identifiable user agent, polite per-domain limits and explicit skip rules; do not circumvent blocked responses.
- [ ] C.06 Parse HTML safely; remove irrelevant script/style content; handle encoding and malformed documents.
- [ ] C.07 Discover and prioritize official contact/about pages, relative links and multilingual keywords; enforce scope and page caps.
- [ ] C.08 Extract email candidates from visible text and mailto links; normalize conservatively, validate syntax, reject placeholders and irrelevant assets.
- [ ] C.09 Extract phone candidates from text and tel links; normalize to E.164 using the selected region, preserve international prefixes and reject invalid values.
- [ ] C.10 Capture source URL and retrieval timestamps per contact; distinguish business contact from irrelevant third-party contacts where possible.
- [ ] C.11 Build contact discovery service with deduplication, partial results, explicit extraction outcomes and redacted errors.
- [ ] C.12 Test redirect attacks, DNS/IP edge cases, size limits, malformed HTML, international numbers, email false positives and blocked websites.

**Exit gate:** network safety adversarial tests pass; controlled fixtures show correct extraction and provenance; failed sites do not terminate entire jobs.

### Phase D — Lead processing and local exports

- [ ] D.01 Define matching rules for website/domain, phone and name/address; avoid unsafe merges and preserve branches.
- [ ] D.02 Implement deterministic merge and contact deduplication with provenance preservation.
- [ ] D.03 Implement and test scoring thresholds, score bounds and quality labels.
- [ ] D.04 Introduce reusable orchestration service: search → extract → merge → score → output; keep CLI thin.
- [ ] D.05 Accept country, city, query and result limit; remove hardcoded geography; distinguish search location from actual business location.
- [ ] D.06 Build Excel export with consistent headers, phone-as-text handling, sensible widths and explicit string cells.
- [ ] D.07 Build UTF-8 CSV export with equivalent fields and correct quoting.
- [ ] D.08 Prevent spreadsheet formula injection in both formats, including leading whitespace/control characters; test with common spreadsheet programs and dangerous input fixtures.
- [ ] D.09 Use safe filenames, unique output paths, atomic writes and cleanup; never expose arbitrary filesystem paths.
- [ ] D.10 Add structured redacted logging, processing counters and error summaries.
- [ ] D.11 Run full mocked pipeline tests and small live pilot across multiple countries; record precision, completeness, runtime and credit usage.
- [ ] D.12 Audit source code, dependencies, security, reliability and test gaps; resolve critical findings.

**Exit gate — backend stabilization:** synchronous pipeline passes lint, format, unit/integration tests and representative live smoke tests; geography, deduplication, export safety and SSRF checks verified. No React, multithreading or Playwright before this gate.

### Phase E — PostgreSQL and persistence

- [ ] E.01 Design ER diagram, keys, normalization, indexes and retention policy; review location ambiguity and branch identity.
- [ ] E.02 Set up isolated local/test PostgreSQL and least-privilege database roles.
- [ ] E.03 Configure SQLAlchemy engine/session lifecycle and transaction boundaries.
- [ ] E.04 Define ORM models and Alembic migration workflow; verify fresh upgrade and rollback strategy.
- [ ] E.05 Implement repositories for businesses, locations, contacts, provenance and jobs.
- [ ] E.06 Implement transactional upserts and conservative cross-query deduplication with unique constraints.
- [ ] E.07 Normalize query signatures; implement duplicate detection, result-limit coverage and explicit re-fetch behavior.
- [ ] E.08 Persist job results, contact history, extraction statuses and score version.
- [ ] E.09 Implement country/city filtering, counts, stable pagination and database-backed exports.
- [ ] E.10 Test migrations, constraints, rollback, concurrent inserts, repeated queries and persistence across restart.
- [ ] E.11 Verify backup/restore in development; document retention and deletion operations.

**Exit gate:** repeat searches merge correctly without data loss; database integration tests pass against real PostgreSQL.

### Phase F — FastAPI, identity and durable jobs

- [ ] F.01 Design API contract and application lifecycle; inject services and database sessions.
- [ ] F.02 Implement validated request/response schemas, error handling and versioned routes.
- [ ] F.03 Select authentication strategy (company SSO if available, otherwise secure local accounts); document threat model.
- [ ] F.04 Implement admin-managed users, secure password hashing if applicable, session expiry/revocation and login throttling.
- [ ] F.05 Implement authorization for jobs, exports, admin operations and data access; enforce server-side checks.
- [ ] F.06 Configure secure cookies or token lifecycle as appropriate, CSRF protection for cookie auth, restrictive CORS and trusted hosts.
- [ ] F.07 Implement duplicate-check and job submission endpoints with idempotency and request limits.
- [ ] F.08 Implement durable queue/worker with atomic claims, leases/heartbeats, bounded retry and crash recovery.
- [ ] F.09 Persist progress and partial outcomes; implement cooperative cancellation and authorized retry.
- [ ] F.10 Enforce global provider quotas across workers and user/job budgets; prevent duplicate cost on retries where feasible.
- [ ] F.11 Implement country/city/job history endpoints and authenticated export downloads with safe response headers and size limits.
- [ ] F.12 Add health/readiness endpoints, audit events and redacted correlation IDs.
- [ ] F.13 Test authorization, session expiry, CSRF/CORS, job state transitions, idempotency, restart recovery and API contracts.

**Exit gate:** authorized users can submit jobs, restart the service without losing jobs, inspect status and export persistent results; unauthorized access tests pass.

### Phase G — Performance and optional browser support

- [ ] G.01 Benchmark synchronous workflow and identify bottlenecks using approved test data.
- [ ] G.02 Define performance targets and concurrency limits based on budget and site politeness.
- [ ] G.03 If justified, add bounded threads or async I/O; isolate shared state and preserve deterministic results.
- [ ] G.04 Enforce shared rate limits, per-domain concurrency, connection pools and cancellation/timeouts.
- [ ] G.05 Evaluate JavaScript-only websites; add Playwright only if measurable extraction benefit justifies cost and security risk.
- [ ] G.06 If browser support is enabled, isolate browser process/network, block unsafe subrequests/downloads, apply resource/time limits and honor website restrictions.
- [ ] G.07 Run load, race-condition, resource-leak and failure-recovery tests; compare quality and cost against baseline.

**Exit gate:** optional optimizations demonstrably improve approved metrics without weakening safety; deferred features have documented reasons.

### Phase H — React frontend

- [ ] H.01 Scaffold React/TypeScript/Tailwind with reproducible dependencies, linting and environment configuration.
- [ ] H.02 Design accessible responsive layout, navigation, login and protected pages.
- [ ] H.03 Implement typed API client, auth state, logout and expired-session handling.
- [ ] H.04 Build extractor form with country selector, city, query and maximum results; show validation errors.
- [ ] H.05 Implement duplicate search dialog with existing results or explicit re-fetch; prevent accidental double submissions.
- [ ] H.06 Build job progress/history views with polling/backoff, partial outcomes, cancel and retry.
- [ ] H.07 Build export page with country/city filters, counts and Excel/CSV downloads.
- [ ] H.08 Build minimal admin user management for authorized roles.
- [ ] H.09 Handle loading, empty, offline, permission and API failure states; avoid exposing secrets or raw errors.
- [ ] H.10 Test forms, navigation, accessibility, auth, downloads and full user flows.

**Exit gate:** employees can complete login → search → job progress → export without CLI; frontend and backend E2E tests pass.

### Phase I — Security, QA and release readiness

- [ ] I.01 Review threat model and remediate critical/high findings or obtain documented risk acceptance where appropriate.
- [ ] I.02 Audit SSRF, redirects, DNS rebinding, browser network access, injection, XSS, SQL injection and authorization/IDOR.
- [ ] I.03 Audit credentials, secret history, dependencies, container images and CI permissions; rotate exposed keys immediately.
- [ ] I.04 Verify privacy policy, data retention/deletion, provenance, export permissions and logging redaction.
- [ ] I.05 Run representative worldwide extraction fixtures and authorized live samples; manually check official-site and contact accuracy.
- [ ] I.06 Test 3–4 simultaneous users, provider outages, database interruptions, worker crashes and storage exhaustion.
- [ ] I.07 Test Excel/CSV compatibility, formula injection and international characters.
- [ ] I.08 Define measurable release thresholds for accuracy, success rate, latency, cost, recovery time and data loss; validate with company.
- [ ] I.09 Complete user acceptance testing and document residual limitations; approve release candidate.

**Exit gate:** no unresolved release-blocking findings; signed-off UAT, reproducible release candidate and tested recovery plan.

### Phase J — Infrastructure and production deployment

- [ ] J.01 Select hosting region/provider, budget, domain and managed vs self-hosted database; document decision.
- [ ] J.02 Create Docker images for API/worker/frontend as appropriate; use non-root users, minimal images and health checks.
- [ ] J.03 Configure separate staging and production environments with isolated secrets and databases.
- [ ] J.04 Provision PostgreSQL, encrypted connections, private networking, least-privilege roles and storage limits.
- [ ] J.05 Configure HTTPS, reverse proxy, security headers, firewall/egress rules and request limits.
- [ ] J.06 Configure deployment secrets, API key rotation, provider credit caps and environment validation.
- [ ] J.07 Establish CI/CD with protected releases, pinned artifacts, migration procedure, approvals and rollback plan.
- [ ] J.08 Set up encrypted backups, retention, restore drills and agreed RPO/RTO targets.
- [ ] J.09 Set up monitoring for availability, job failures/age, worker heartbeat, provider credits, latency, disk and database health; configure alerts.
- [ ] J.10 Deploy staging; run smoke, integration, security and recovery checks.
- [ ] J.11 Deploy production after approval; migrate database, provision employee accounts and run production smoke checks with small budget.
- [ ] J.12 Verify rollback procedure and monitor initial pilot; record release tag, commit, migration version and deployment evidence.

**Exit gate:** production accessible only to authorized users over HTTPS; backup restore, monitoring, worker recovery and smoke tests verified; company accepts release.

### Phase K — Handover and ongoing operations

- [ ] K.01 Write employee guide: login, search, duplicate handling, progress, exports and common errors.
- [ ] K.02 Write admin/runbook: onboarding/offboarding, secrets, deployment, rollback, backup, incident response and provider outages.
- [ ] K.03 Train employees and assign operational/security owners; record support process.
- [ ] K.04 Review early usage, extraction quality and cost against targets; prioritize fixes.
- [ ] K.05 Establish dependency/security updates, backup drills, access reviews and data retention jobs on agreed cadences.
- [ ] K.06 Maintain regression suite, release notes and decision records; evaluate optional scoring/filter/provider improvements only with evidence.

**Exit gate:** named owners, operational documentation, training and handover accepted. Maintenance continues after initial release.

## 6. Verification strategy

| Layer | Required evidence |
|---|---|
| Unit | Models, parsing, normalization, scoring, matching, retry classification and safety rules; no network |
| Integration | HTTP fixtures, actual PostgreSQL, migrations, API/worker lifecycle, exports |
| Security | Malicious URLs, redirect/DNS attacks, formula injection, unauthorized access, secret/dependency checks |
| End-to-end | Login, submit, duplicate/re-fetch, worker progress, persistence, export, logout |
| Live smoke | Explicit approval, limited provider credits, known sample websites, provenance review |
| Operations | Crash recovery, backup restore, deployment rollback, alert verification |

Baseline commands (after project setup):

```powershell
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

Frontend checks and database integration commands must be added when their tooling exists. CI must not require production credentials. Coverage is a diagnostic, not a substitute for meaningful assertions; agree thresholds based on risk and baseline.

## 7. Acceptance and definition of done

A task is complete only when its acceptance criteria are met, relevant tests pass, review findings are resolved, documentation is updated, and the commit/CI evidence is recorded. A phase is complete only after its exit gate is verified. Production is complete only after Phase J and company handover are accepted.

Initial acceptance scenarios: an employee searches a selected city/country; jobs persist across service restarts; duplicate query produces an explicit choice; re-fetch merges contacts without corrupting existing records; exports contain requested records and safe text values; unauthorized users cannot access protected resources; blocked sites generate honest partial/failure outcomes; provider budget and rate controls work; restore and rollback procedures are demonstrated.

## 8. Risks and decisions to track

| Risk | Mitigation |
|---|---|
| Incorrect business/contact association | Official-site checks, provenance, conservative matching, manual sampling |
| International ambiguity | Country codes, regional normalization, actual vs requested location distinction |
| SSRF and malicious HTML | Safe connection enforcement, redirect checks, egress restrictions, parser/resource bounds |
| Provider cost or outage | Quotas, bounded retry, budgets, durable partial outcomes |
| Concurrent duplicate writes | Transactions, uniqueness constraints, conservative merge policies |
| Spreadsheet injection | Explicit text cells, CSV sanitization and regression fixtures |
| Personal data exposure | Minimize collection, permissions, retention, redacted logs, deletion workflow |
| Deployment failure | Staging, backups, tested rollback, monitoring |

Open decisions: exact vendor limits/terms; queue implementation; auth method; location reference data; hosting provider/region; budget; retention policy; quality and performance targets; backup RPO/RTO; legal obligations by jurisdiction. Do not invent approvals or lock in infrastructure without reviewing requirements.

## 9. Session checkpoint template

```markdown
Date:
Environment: office / separate learning environment
Current phase:
Task ID and objective:
Changes made:
Files changed:
Verification commands and results:
Commit hash / CI link:
Completed tasks:
In-progress tasks:
Blockers and risks:
Decisions made:
Exact next task:
```

## 10. Initial checkpoint (greenfield)

- Current phase: Phase 0 — Discovery and governance.
- Completed tasks: none assumed.
- Verification: not yet performed.
- Next task: **0.01 — Confirm scope, employee workflows, required lead fields and exclusions with manager.**
- First deliverable: written requirements and acceptance criteria, followed by approval of project constraints.

When applying this roadmap to an existing repository, audit implementation and tests first, then mark verified tasks complete with evidence. Never restart or delete working code merely because this document uses a greenfield baseline.
