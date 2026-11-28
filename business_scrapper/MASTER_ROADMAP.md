- [ ] 0.01 Confirm scope, employee workflows, required lead fields and exclusions with manager.
- [ ] 0.02 Agree on target countries, languages, volume, export expectations and measurable acceptance criteria.
- [ ] 0.03 Review Serper API terms, quotas, permitted storage and company budget.
- [ ] 0.04 Review applicable privacy/data protection requirements, website terms, robots policies and retention with company owner or qualified counsel.
- [ ] 0.05 Define business-contact-only collection policy, deletion/correction process and prohibited data.
- [ ] 0.06 Establish threat model, data classification, roles and repository ownership/visibility.
- [ ] 0.07 Document initial architecture, decision records, roadmap and acceptance plan.

**Exit gate:** approved scope, legal/vendor review, budget and security baseline; unresolved approvals recorded as blockers.

### Phase A — Repository and engineering foundation
- [x] A.01 Create private company repository; authorize contributors and protect main branch.
- [x] A.02 Install supported Python and create isolated virtual environment; document Windows setup.
- [x] A.03 Configure package layout, dependency manifest, lock/reproducible install strategy and runtime/dev separation.
- [x] A.04 Configure `.gitignore`, `.env.example`, typed settings and secret validation; verify no tracked secrets.
- [x] A.05 Configure Ruff lint/format and pytest with explicit relevant plugin settings.
- [x] A.06 Add minimal smoke tests and GitHub Actions for clean installs, lint, format and tests.
- [x] A.07 Establish commit workflow, code review rules, documentation and baseline status file.

**Exit gate:** fresh clone installs and runs without real API credentials; CI passes; secrets remain untracked.

### Phase B — Search provider and business discovery
- [x] B.01 Define search request, business and processing failure models with clear optional fields.
- [x] B.02 Build Serper provider with injected configuration/client, timeouts and explicit resource cleanup.
- [x] B.03 Validate HTTP status and JSON response shape; classify malformed responses and provider errors.
- [x] B.04 Implement bounded retries for transient failures, exponential backoff/jitter and capped Retry-After handling.
- [x] B.05 Add configurable rate limits, credit accounting and request budget guard; avoid retries for permanent errors.
- [x] B.06 Implement Places payload, country code/language handling, pagination and documented result limits.
- [x] B.07 Resolve supported provider redirect links safely; validate resolved URLs.
- [x] B.08 Map results into business models; handle absent names, invalid records and per-item failures.
- [x] B.09 Implement search service with typed validation, early termination, bounded pagination, duplicate pages and partial results handling.
- [x] B.10 Verify official-site candidates; reject known directories and unrelated pages, label uncertain candidates instead of claiming verification.
- [x] B.11 Add tests for payloads, retries, rate limiting, malformed data, mapping, redirects and pagination.

**Exit gate:** deterministic mocked tests and small authorized live search; no unbounded requests or crashes on malformed provider data.

### Phase C — Safe website fetching and contact extraction
- [x] C.01 Define safe URL normalization, scheme/port restrictions, credential rejection and canonical URL rules.
- [x] C.02 Implement SSRF defense before any arbitrary website fetch: block private, loopback, link-local, reserved and metadata destinations for IPv4/IPv6; validate DNS and actual connection target; prevent DNS rebinding; disable uncontrolled redirects and environment proxies.
- [x] C.03 Revalidate every redirect and discovered URL; apply network egress controls as defense in depth.
- [x] C.04 Implement HTTPX client reuse, TLS verification, connect/read deadlines, redirect/page/byte limits and bounded decompression.
- [x] C.05 Apply website policy checks, identifiable user agent, polite per-domain limits and explicit skip rules; do not circumvent blocked responses.
- [x] C.06 Parse HTML safely; remove irrelevant script/style content; handle encoding and malformed documents.
- [x] C.07 Discover and prioritize official contact/about pages, relative links and multilingual keywords; enforce scope and page caps.
- [x] C.08 Extract email candidates from visible text and mailto links; normalize conservatively, validate syntax, reject placeholders and irrelevant assets.
- [x] C.09 Extract phone candidates from text and tel links; normalize to E.164 using the selected region, preserve international prefixes and reject invalid values.
- [x] C.10 Capture source URL and retrieval timestamps per contact; distinguish business contact from irrelevant third-party contacts where possible.
- [x] C.11 Build contact discovery service with deduplication, partial results, explicit extraction outcomes and redacted errors.
- [x] C.12 Test redirect attacks, DNS/IP edge cases, size limits, malformed HTML, international numbers, email false positives and blocked websites.

**Exit gate:** network safety adversarial tests pass; controlled fixtures show correct extraction and provenance; failed sites do not terminate entire jobs.

### Phase D — Lead processing and local exports
- [x] D.01 Define matching rules for website/domain, phone and name/address; avoid unsafe merges and preserve branches.
- [x] D.02 Implement deterministic merge and contact deduplication with provenance preservation.
- [x] D.03 Implement and test scoring thresholds, score bounds and quality labels.
- [x] D.04 Introduce reusable orchestration service: search → extract → merge → score → output; keep CLI thin.
- [x] D.05 Accept country, city, query and result limit; remove hardcoded geography; distinguish search location from actual business location.
- [x] D.06 Build Excel export with consistent headers, phone-as-text handling, sensible widths and explicit string cells.
- [x] D.07 Build UTF-8 CSV export with equivalent fields and correct quoting.
- [x] D.08 Prevent spreadsheet formula injection in both formats, including leading whitespace/control characters; test with common spreadsheet programs and dangerous input fixtures.
- [x] D.09 Use safe filenames, unique output paths, atomic writes and cleanup; never expose arbitrary filesystem paths.
- [x] D.10 Add structured redacted logging, processing counters and error summaries.
- [x] D.11 Run full mocked pipeline tests and small live pilot across multiple countries; record precision, completeness, runtime and credit usage.
- [x] D.12 Audit source code, dependencies, security, reliability and test gaps; resolve critical findings.
