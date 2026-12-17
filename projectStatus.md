# Personal Dashboard v0.1 — MyFitnessPal Local Sync handoff

Last updated: 2026-12-17 (America/New_York)
Repository: https://github.com/Zensqrl/myfitnesspal-local-sync
Readiness: IN_PROGRESS

## Goal and status

Provide locally cached nutrition to Home Assistant. On December 9, the repaired dashboard showed PASS with fresh data after a manual desktop reconnect. The published archive and diary-repair source still needs authenticated acceptance on a verified candidate.

## December 17 deployed candidate

- Labtop now runs the app image `myfitnesspal-mcp-app:labtop-f3e4e97ae1bb`, sealed from `f3e4e97ae1bbfacaa80fedb040de57fac0e4d348`. App and existing browser were healthy; the browser and gateway identities, HTTPS/admin protection, HA-only MCP route and internal MCP tools passed verification. The authenticated HA Nutrition Test read the candidate and showed the owner-accepted incomplete upstream baseline. Maintenance Mode was verified OFF at 2:28:43 p.m. EST.
- The verified private backup is `/opt/myfitnesspal-mcp/backups/20261217T192745Z`. The prior app image/source, durable Compose override and original app/browser state are retained under `backups/rollout-f3e4e97ae1bb-r2`. The initial verifier rejected a legitimate inactive archive without a principal marker; the approved rollback restored the old image before state replacement. Count-only diagnostics confirmed both SQLite and saved-account bindings. The revised verifier passed on the fresh backup, and candidate activation succeeded.
- Site-specific execution and rollback evidence resides in `home-infrastructure/docs/myfitnesspal/labtop-rollout.md` and `general-info.md`. The running app uses the sealed source revision above. Session renewal, reconnect UI, archive utilities and day-boundary freshness require live acceptance against the real account. [SH-32](https://app.todoist.com/app/task/6hc4cV6p6hwJfh4v) and [SH-35](https://app.todoist.com/app/task/6hc4cVJC7hCV99jv) track those outcomes.

## December 17 live acceptance and empty-diary correction

- Owner completed the revised desktop import. Setup reported Connected, the import token field cleared, and the serialized worker reported a real session renewal saved at 2:45 p.m. EST. The authenticated HA card could queue today's source refresh. The current-day sync failed with sanitized `IncompleteNutritionData` metadata, and the prior archive remained intact.
- The archive viewer opened a complete historical day in both rich and raw views on desktop and an emulated 390-pixel viewport. A one-date cached range completed with one skipped and zero failures, and forced one- and two-date inclusive ranges refreshed all selected dates with no failures. A three-date backfill accepted cooperative cancellation, completed its first attempt, reported one failed date and stopped before processing the other two. The invalid-email diary route input was rejected locally, and the verified own-profile route save passed with the connected account and historical archive accessible afterward.
- The signed-in source diary showed today's explicit zero-valued Totals row, valid daily-goal row, and no food entries. The pinned library computes totals by summing entries, leaving an empty dictionary in this legitimate case. The correction reads explicit zeros and validates goals within the same fetched own-diary document, preserving strict failure behavior for missing, ambiguous or malformed data and ordinary populated-diary aggregation. The original candidate later passed a scheduled source fetch when the day contained entries. The sealed hotfix at `5e1d0486e6c357189df656fd9460cb965aebc1e0` passed 233 Python tests, seven card tests and an exact-image isolated empty-day persistence/stale-cache check.
- The approved app-only hotfix was deployed at 3:14 p.m. EST. Its protected timestamped backup is `/opt/myfitnesspal-mcp/backups/20261217T201336Z`, with the prior image, durable override and original writer state in `backups/rollout-5e1d0486e6c3`. The running image `myfitnesspal-mcp-app:labtop-5e1d0486e6c3` matches its sealed identity. The app/browser were healthy, the browser/gateway identities and protected routes worked, the reconnected session survived restart with another live renewal, and a fresh upstream fetch produced HA PASS at 3:15:53 p.m. Maintenance Mode was verified OFF at 3:16:07 p.m. At activation, live genuine empty-day and local-midnight acceptance remained open.

The owner subsequently confirmed today's source diary was empty. The independently observed source contained explicit zero totals and valid daily goals. A forced sync on the deployed hotfix archived a complete zero-entry record with all four numeric totals equal to zero and valid targets at 3:24:04 p.m. EST. Sync and measurement retrieval completed at 3:24:28 p.m., and the authenticated HA card showed PASS at 3:24:38 p.m. Genuine empty-day and populated-day behavior are now both live-verified.

## December 9 session and setup candidate

- The reconnect form puts the profile username, masked token and import action together. The desktop import and embedded browser controls passed synthetic Chromium checks.
- The Labtop sync worker adapts [upstream session renewal](https://github.com/Mason-Levyy/myfitnesspal-mcp/pull/50). It captures eligible cookies reissued during account validation and periodically attempts renewal for the bound principal. It keeps saved credentials on unconfirmed renewal, rejects a superseded credential snapshot and reports the result in setup. These changes are deployed in the December 17 candidate.
- The recovered backup passed a disposable app, Playwright and Caddy restore and state rollback. The approved rollout can hold both writers stopped after the private backup, retain their exact original state and run the candidate against verified copies. See the [backup and restore runbook](docs/backup-restore.md).
- Historical Labtop image provenance, the original missing temporary Compose override and rollback prerequisites are documented in [the deployment checkpoint](https://github.com/Zensqrl/home-infrastructure/blob/main/docs/myfitnesspal/general-info.md). The current app now uses the durable retry override; live automatic renewal and post-restart persistence remain acceptance work.

## September delivery evidence

- Implemented: setup archive utilities commit a58b8a3 on feature/setup-archive-utilities (2026-09-21). Backfill-through-today, inclusive range sync, skip/force, progress/cancellation, protected persistence and rich/raw day viewing are present. Package metadata remains 0.3.0.
- Tested: 2026-09-21: 166 Python tests and six dashboard-card tests passed; setup JavaScript syntax and git whitespace checks passed.
- Released: main was pushed to GitHub on 2026-09-20. No release tag or published package was created.
- Deployed: Ubuntu /opt/myfitnesspal-mcp; app image sha256:9b953e894d65 deployed healthy on 2026-09-21 06:14 EDT from the feature branch. Browser mobile-login image prefix fbf59ec30084cd4fd and Caddy 2.10.2-alpine were retained. HA card v0.1.1 is deployed separately.
- Live-verified: 2026-09-21: all three utility forms were served and the archive API returned the cached day contract (`data`, `day`, `found`, `sync`) without exposing account metadata. Historical execution correctly returned HTTP 409 because the saved upstream session is currently marked reconnect-required; no forced upstream refresh was attempted. Earlier 2026-09-20 user evidence confirms the HA Nutrition Test PASS and complete/fresh nutrition contract.

## Completed

- Scripted LAN deployment, HTTPS/admin setup, HA source-IP restriction, certificate trust, migration and backup utilities. Legacy container retained stopped; rollback images retained.
- Manual cookie import/sync, mobile server-browser viewer, sanitized activity panel, explicit queue rejection and forced manual refresh. Missing nutrition reports incomplete; successful import closes the old browser lease.
- Setup archive utilities: historical backfill through today, inclusive date-range sync, complete-cache skipping, explicit force refresh, progress and cooperative cancellation, plus rich and raw cached-day views. Incomplete upstream nutrition cannot replace a valid cached day.
- Principal-bound diary username correction without renaming credentials/archive identity. Account mismatch fails closed.
- Codex Nutrition Test reads through HA MCP; all eight previous views preserved. Header/encoding defects fixed; live PASS user-confirmed.
- The Labtop inventory confirmed the installed, active recovery timer and container recovery after boot. An end-to-end post-boot session and archive check remains open.

## HA / API / data contract

- MCP: http://192.168.50.220:8484/mcp; allowed HA source IP 192.168.50.10. Setup: https://192.168.50.220:8443/. Not public internet endpoints.
- Web tools: fitness_get_day(day?: YYYY-MM-DD), fitness_connection_status(), fitness_sync_today().
- Day response: cache status, data.nutrition.nutrients/goals, diary date, retrieved_at, stale and refresh_queued. Queue acceptance is not completion; missing data is not zero.
- Verified fields: calorie totals/targets (kcal), protein/carbohydrate/fat totals/targets (g), HA-local date and source freshness. Units are declared archive mappings. PASS requires current-day/non-stale data with source timestamp within 15 minutes.
- The Huzband Dashboard's Nutrition Test uses HA's authenticated per-API MCP route and requires an administrator. Non-admin consumption needs separate design and authorization.

## Remaining coding, testing and deployment

1. Verify scheduled refresh across local midnight and end-to-end saved-session continuity after an agreed Ubuntu recovery check. The live app restart, automatic renewal, manual reconnect, archive preservation, route repair and genuine empty-day acceptance have passed.
2. Preserve both verified Labtop backup and rollback checkpoints. Publish the feature after the remaining acceptance and separate authorization.

## Deferred / optional

- Browser-only Cloudflare login if manual token import is acceptable for v0.1; otherwise it remains a scope blocker.
- Polished production nutrition view, non-admin access, historical charts, MQTT/native sensors and broader web-mode tools. Not required for the completed MCP read contract.

## Actions needed from user

- Await the next local day boundary for scheduled refresh acceptance. Coordinate any deliberate Ubuntu recovery retest and eventual publication approval.

## Maintenance

Canonical status; supersedes resolved diagnostic blockers. Update after meaningful progress with implemented/released/deployed/live-verified distinctions. Do not mark READY from tests alone or store secrets/personal nutrition values.

- Dependency maintenance (2026-10-07): prepared a configuration-only draft PR on `codex/gdm-publish-20261007` from verified remote main. Weekly pip, Actions, Docker and Compose version updates use minor/patch groups and a five-PR limit; major versions remain separate. Local offline validation is recorded in the PR. No runtime version, deployment, credential or service changes. Hosted activation/security settings remain unverified.

- Upstream fixes (2026-10-17): prepared cookie-header `__Host-` browser-profile seeding and one-at-a-time deletion of identical food entries on `review/upstream-cookie-diary`. Upstream main `d719bc2` and fork main `e3dd329` were verified before work. Focused diary/refresh tests: 43 passed; full suite: 167 passed. Fork PR #3 opened for review. No version bump, publication, deployment, credential change or live account verification.
