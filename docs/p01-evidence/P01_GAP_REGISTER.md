# P01 Database Foundation — Product Lead Gap Register

**Review status:** Implementation substantially complete; mandatory validation evidence updated on 2026-12-20. Product Lead acceptance remains pending.
**Evidence environment:** Docker Compose, PostgreSQL 17, Linux backend container, Windows PowerShell host.

## Mandatory Product Lead findings

| ID | Finding | Latest evidence | Status |
|---|---|---|---|
| F-01 | Synthetic local identity and unscoped demo routes must not be available in shared mode. | Local mode: `GET /leads` returned 200. Shared mode: `GET /leads` and `GET /audit/f01-probe` returned 404; `/workflow/run` has the local-mode guard. Synthetic token acceptance/rejection is covered by identity tests. Docker Compose service ports bind to 127.0.0.1. See `F01_ROUTE_VERIFICATION_20261220.md`. | Implementation and route verification passed; Product Lead acceptance pending. |
| F-02 | Complete frontend Oxlint validation. | 5 files checked, 116 rules, 0 errors, 3 non-blocking React effect warnings in `P01Access.tsx`. | Validation passed; warnings remain non-blocking. |
| F-03 | Validate PostgreSQL-backed protected API authorization and scope boundaries. | PostgreSQL integration tests cover authentication failures, role-specific access, organization/scope isolation, cross-scope and cross-organization denial, grant revocation and persisted audit attribution. Latest PostgreSQL constraints test file: 8 passed. Latest F-05 targeted PostgreSQL test: 1 passed. | Tests passed; Product Lead acceptance pending. |
| F-04 | Verify clean migration, supported schema upgrade and restart persistence. | Isolated database migrated from `d6047f961f2d` to `c91e7a2b4d60`; restart persistence was verified. Application database was preserved. | Evidence recorded; Product Lead acceptance pending. |
| F-05 | Verify revocation against an existing authenticated browser session and persisted audit attribution. | Browser evidence records auditor HTTP 200 before revocation, HTTP 404 after revocation, and unchanged browser token. PostgreSQL integration test now verifies auditor grant revocation, denial using the same token, and persisted audit attribution. Browser evidence and PostgreSQL integration evidence are separate test runs. | Revocation evidence available; Product Lead acceptance pending. Interactive identity-provider login is not a mandatory P01 deliverable per Product Lead clarification. |
| F-06 | Reconcile historical and current test totals. | Historical committed baseline: 59 tests. Latest full backend regression run: 62 passed in 5.62 seconds. Latest identity suite: 11 passed in 0.66 seconds. Latest PostgreSQL constraints file: 8 passed in 2.46 seconds. Targeted F-05 test: 1 passed in 2.74 seconds. Targeted results are included in the full-suite count where applicable and must not be added to it. | Reconciled; Product Lead acceptance pending. |

## Additional non-blocking gaps

| ID | Description | Evidence | Status |
|---|---|---|---|
| N-01 | Three React `set-state-in-effect` warnings remain in `frontend/src/P01Access.tsx`. | Oxlint: 5 files, 116 rules, 0 errors, 3 warnings. | Open; non-blocking. |

## Validation notes

- Latest full backend regression suite: 62 passed, 0 failed, 5.62 seconds, in the Linux Docker backend environment.
- Latest identity test suite: 11 passed, 0 failed, 0.66 seconds.
- Latest PostgreSQL constraint/integration test file: 8 passed, 0 failed, 2.46 seconds.
- Latest targeted F-05 PostgreSQL test: 1 passed, 0 failed, 2.74 seconds.
- The targeted test results are not additional tests to add to the full-suite total.
- Windows Application Control interfered with native Python extension imports on the Windows host; Linux Docker was used for backend validation.
- The local synthetic identity is restricted to `APP_ENV=local`; shared mode rejects it.
- Interactive enterprise identity-provider login is outside the mandatory P01 deliverables, as clarified by the Product Lead.
- The F-05 browser screenshots/results and PostgreSQL integration evidence represent separate test runs. They should not be described as one continuous browser-to-database execution trace.
- The application database and existing local administrator grants were preserved.
- No Product Lead acceptance is implied by these test results.

## Closure rule

P01 must not be represented as accepted or closed until the Product Lead confirms acceptance. The final submission must include the exact tested commit SHA, validation commands and results, V01-01/02/03 evidence, updated gap register, accessible evidence package, and a fresh sanitized Repomix with SHA-256 corresponding to the final commit.
## Product Lead evidence mapping

| Reference | Requirement | Evidence |
|---|---|---|
| V01-01 | F-04: migration, schema upgrade and restart persistence | Migration validation in `P01_VALIDATION_20261220.md`; isolated PostgreSQL test database evidence. |
| V01-02 | F-01/F-03: identity isolation, protected API authorization and scope boundaries | `F01_ROUTE_VERIFICATION_20261220.md`; backend identity and PostgreSQL integration tests. |
| V01-03 | F-05: existing-session revocation and persisted audit attribution | `F05-browser-revocation/F05-browser-results.json`, browser screenshots and PostgreSQL integration test evidence. |

The browser and PostgreSQL F-05 checks are separate test runs, not one continuous execution trace.

## Gap disposition metadata

| Gap / reference | Impact | Severity | Owner | Evidence | Dependent gate | Disposition |
|---|---|---|---|---|---|---|
| N-01 - F-02 lint warnings | Three non-blocking frontend warnings remain; lint exits successfully with zero errors. | Low | Engineering team | P01_VALIDATION_20261220.md - frontend lint results | Product Lead P01 acceptance | Open; non-blocking cleanup item. Do not describe lint as warning-free. |
| Future enterprise IdP - F-01/F-05 scope | Live IdP integration and interactive enterprise login are not delivered in P01. | Informational for P01; future integration dependency | To be assigned | Product Lead scope clarification and P01 validation record | Future identity integration phase; not a P01 acceptance prerequisite | Explicitly outside mandatory P01 scope; retain for future planning. |
