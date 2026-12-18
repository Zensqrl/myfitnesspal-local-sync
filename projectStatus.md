# Personal Dashboard v0.1 — MyFitnessPal Local Sync handoff

Last updated: 2026-12-18 (America/New_York)
Repository: https://github.com/Zensqrl/myfitnesspal-local-sync
Readiness: READY for the v0.1 administrator archive workflow.

## Goal and status

Provide locally cached nutrition to Home Assistant. Live acceptance has passed for archive utilities, diary-username repair, desktop reconnect, automatic renewal, app-restart session continuity, and populated- and empty-day nutrition. Day-boundary synchronization passed on December 18. Full Ubuntu recovery passed. The owner authorized source publication (SH-34) on December 18.

## December 18 publication and private HTTPS

[Published source 75c0985](https://github.com/Zensqrl/myfitnesspal-local-sync/commit/75c0985197250688e9beeb559ae804102ecb92d4) reached main on December 18. [Hosted CI](https://github.com/Zensqrl/myfitnesspal-local-sync/actions/runs/50353736706) passed Python 3.10, Python 3.13 and version consistency. No package release, version bump or redeployment was part of this publication.

The deployment runs application revision `568688d62aa71599d34e19b17a63613dee790e19`. The integrated source at `ec2340c` differs from that revision only in this handoff. It includes archive tools, setup and calendar changes, desktop reconnect, session renewal, empty-diary handling, backup improvements and the HA card correction. The older adaptive-cache experiment remains on its separate branch.

Private HTTPS and the long-name redirect passed certificate and routing checks. The owner confirmed administrator sign-in and calendar access. The authenticated HA Nutrition Test returned PASS after refreshing stale data. Deployment-specific addresses and recovery instructions remain in the private infrastructure runbook.

## December 18 Ubuntu recovery · SH-31 passed

On December 18, 2026 (EST), the approved reboot produced a new Ubuntu boot ID at 10:41:36. Maintenance Mode was verified OFF at 10:41:53. Local Sync retained the saved session, the full December coverage set and the previous day's completion and retrieval timestamp. The startup scheduler queued today and yesterday at 10:41:51. Renewal was unconfirmed at 10:42:14, so the app retained its saved credentials. The existing session and diary route worked. The app archived fresh source data at 10:42:47 and completed at 10:42:59. At 10:43:11 the authenticated HA Nutrition Test returned PASS for December 18 with that exact timestamp and all numeric totals and targets. No refresh was queued by HA. No manual sync, reconnect or service repair was needed.

See `home-infrastructure/docs/myfitnesspal/labtop-reboot-recovery.md` for host and service checks.

## December 18 day-boundary check

December 18, 2026 (America/New_York, EST). The live machine and HA showed morning timestamps despite the earlier automation trigger. Before opening HA, Local Sync activity showed paired current/prior-day scheduler jobs at 08:11:46. The December 18 source fetch started at 08:11:47, archived at 08:12:22 and completed at 08:12:34. The 08:26:46 tick used cache. The first midnight tick was outside the visible history.

HA showed the correct December 18 date and numeric totals and targets at 08:29:59, but the scheduled record was 17m 37s old, so the verdict was INCOMPLETE. The HA-queued refresh archived at 08:30:18 and completed at 08:30:29. HA returned PASS at 08:30:28 with a ten-second-old source. Scheduled retrieval and HA refresh both worked. SH-32 was accepted on December 18. The scheduled next-day retrieval, correct local date, stale detection and subsequent fresh HA read demonstrate rollover. No observation at exactly midnight or of the first scheduler tick is required.

## December 17 Local Sync dashboard deployment

The dashboard adds five tabs and a persistent status header. The setup-only monthly coverage query reads saved daily nutrition, including zeros, from the account archive. Date selection supports local inspection and a one-day gap sync. The browser uses the server date for rollover. Labtop deployed `568688d62aa71599d34e19b17a63613dee790e19` after verifying a protected backup and retaining the earlier `5e1d048` image and original state. App and browser health, gateway isolation and internal MCP passed. See `home-infrastructure/docs/myfitnesspal/labtop-dashboard-rollout.md` for the exact procedure and checkpoint.

The authenticated setup showed Connected. All five tabs, previous month, Today, a missing date with a sync action, a saved date with numeric totals and goals, and raw JSON passed in Edge. The calendar displayed distinct green and transparent backgrounds without horizontal overflow at 1676 and 390 pixels. Edge required the approved site-specific private CA exception, also observed before deployment. No system trust setting changed.

At 6:59:36 p.m. EST the stale record correctly returned INCOMPLETE and HA queued a refresh. The saved session fetched a fresh record at 7:00:01 and the Nutrition Test returned PASS at 7:00:03. No rollback was required. The controller verified Maintenance Mode OFF at 7:00:11. The December 18 section records subsequent rollover acceptance.

Local validation passed 240 Python tests on macOS with three Linux-only skips, seven HA card tests and Chromium checks at 1280, 390 and 320 pixels. Synthetic browser checks exercised all tabs, saved zeros, missing-day sync, month navigation, rich and JSON views, reconnect and token clearing. The later boot test is recorded above.

## December 17 initial integrated deployment

- Labtop first deployed the app image `myfitnesspal-mcp-app:labtop-f3e4e97ae1bb`, sealed from `f3e4e97ae1bbfacaa80fedb040de57fac0e4d348`. App and existing browser were healthy; the browser and gateway identities, HTTPS/admin protection, HA-only MCP route and internal MCP tools passed verification. The authenticated HA Nutrition Test read the candidate and showed the owner-accepted incomplete upstream baseline. Maintenance Mode was verified OFF at 2:28:43 p.m. EST.
- The verified private backup is `/opt/myfitnesspal-mcp/backups/20261217T192745Z`. The prior app image/source, durable Compose override and original app/browser state are retained under `backups/rollout-f3e4e97ae1bb-r2`. The initial verifier rejected a legitimate inactive archive without a principal marker; the approved rollback restored the old image before state replacement. Count-only diagnostics confirmed both SQLite and saved-account bindings. The revised verifier passed on the fresh backup, and candidate activation succeeded.
- Site-specific execution and rollback evidence resides in `home-infrastructure/docs/myfitnesspal/labtop-rollout.md` and `general-info.md`. The initial deployment established the protected service and recovery baseline for the real-account checks below. [SH-32](https://app.todoist.com/app/task/6hc4cV6p6hwJfh4v) and [SH-35](https://app.todoist.com/app/task/6hc4cVJC7hCV99jv) track those outcomes.

## December 17 live acceptance and empty-diary correction

- Owner completed the revised desktop import. Setup reported Connected, the import token field cleared, and the serialized worker reported a real session renewal saved at 2:45 p.m. EST. The authenticated HA card could queue today's source refresh. The current-day sync failed with sanitized `IncompleteNutritionData` metadata, and the prior archive remained intact.
- The archive viewer opened a complete historical day in both rich and raw views on desktop and an emulated 390-pixel viewport. A one-date cached range completed with one skipped and zero failures, and forced one- and two-date inclusive ranges refreshed all selected dates with no failures. A three-date backfill accepted cooperative cancellation, completed its first attempt, reported one failed date and stopped before processing the other two. The invalid-email diary route input was rejected locally, and the verified own-profile route save passed with the connected account and historical archive accessible afterward.
- The signed-in source diary showed today's explicit zero-valued Totals row, valid daily-goal row, and no food entries. The pinned library computes totals by summing entries, leaving an empty dictionary in this legitimate case. The correction reads explicit zeros and validates goals within the same fetched own-diary document, preserving strict failure behavior for missing, ambiguous or malformed data and ordinary populated-diary aggregation. The original candidate later passed a scheduled source fetch when the day contained entries. The sealed hotfix at `5e1d0486e6c357189df656fd9460cb965aebc1e0` passed 233 Python tests, seven card tests and an exact-image isolated empty-day persistence/stale-cache check.
- The approved app-only hotfix was deployed at 3:14 p.m. EST. Its protected timestamped backup is `/opt/myfitnesspal-mcp/backups/20261217T201336Z`, with the prior image, durable override and original writer state in `backups/rollout-5e1d0486e6c3`. The running image `myfitnesspal-mcp-app:labtop-5e1d0486e6c3` matches the sealed Git source `5e1d0486e6c357189df656fd9460cb965aebc1e0`. The app/browser were healthy, the browser/gateway identities and protected routes worked, the reconnected session survived restart with another live renewal, and a fresh upstream fetch produced HA PASS at 3:15:53 p.m. Maintenance Mode was verified OFF at 3:16:07 p.m. At activation, live genuine empty-day and local-midnight acceptance remained open.

The owner subsequently confirmed today's source diary was empty. The independently observed source contained explicit zero totals and valid daily goals. A forced sync on the deployed hotfix archived a complete zero-entry record with all four numeric totals equal to zero and valid targets at 3:24:04 p.m. EST. Sync and measurement retrieval completed at 3:24:28 p.m., and the authenticated HA card showed PASS at 3:24:38 p.m. Genuine empty-day and populated-day behavior are now both live-verified.

The ordinary scheduler queued the current date at 3:44:02 p.m. EST. The archive recorded a fresh source retrieval at 3:44:28 p.m., and sync completed at 3:44:51 p.m. Setup remained Connected, and the authenticated HA card showed PASS at 3:49:21 p.m. with no refresh queued. The Labtop recovery timer was enabled and active, with its last successful exit at 3:48:30 p.m. Maintenance Mode was verified OFF at 3:48:31 p.m. At that point the rollover and boot checks were still open.

## December 9 session and setup candidate

- The reconnect form puts the profile username, masked token and import action together. The desktop import and embedded browser controls passed synthetic Chromium checks.
- The Labtop sync worker adapts [upstream session renewal](https://github.com/Mason-Levyy/myfitnesspal-mcp/pull/50). It captures eligible cookies reissued during account validation and periodically attempts renewal for the bound principal. It keeps saved credentials on unconfirmed renewal, rejects a superseded credential snapshot and reports the result in setup. These changes are deployed in the December 17 candidate.
- The recovered backup passed a disposable app, Playwright and Caddy restore and state rollback. The approved rollout can hold both writers stopped after the private backup, retain their exact original state and run the candidate against verified copies. See the [backup and restore runbook](docs/backup-restore.md).
- Historical Labtop image provenance, the original missing temporary Compose override and rollback prerequisites are documented in [the deployment checkpoint](https://github.com/Zensqrl/home-infrastructure/blob/main/docs/myfitnesspal/general-info.md). The current hotfix uses a durable override. Live automatic renewal and app-restart session persistence passed on December 17. The December 18 check verified full reboot recovery.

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
- The Labtop inventory confirmed the installed, active recovery timer and container recovery after boot. The subsequent end-to-end test passed on December 18.

## HA / API / data contract

- MCP: http://192.168.50.220:8484/mcp; allowed HA source IP 192.168.50.10. Setup: https://192.168.50.220:8443/. Not public internet endpoints.
- Web tools: fitness_get_day(day?: YYYY-MM-DD), fitness_connection_status(), fitness_sync_today().
- Day response: cache status, data.nutrition.nutrients/goals, diary date, retrieved_at, stale and refresh_queued. Queue acceptance is not completion; missing data is not zero.
- Verified fields: calorie totals/targets (kcal), protein/carbohydrate/fat totals/targets (g), HA-local date and source freshness. Units are declared archive mappings. PASS requires current-day/non-stale data with source timestamp within 15 minutes.
- The Huzband Dashboard's Nutrition Test uses HA's authenticated per-API MCP route and requires an administrator. Non-admin consumption needs separate design and authorization.

## Source verification

The December 18 review found that the integrated branch contains the previous main revision `debd33f`. Local validation passed 240 Python tests with three Linux-only skips on macOS, seven dashboard tests and JavaScript syntax checks. See [GitHub Actions for main](https://github.com/Zensqrl/myfitnesspal-local-sync/actions/workflows/ci.yml?query=branch%3Amain) for hosted Python 3.10 and 3.13 tests and version consistency. This source update leaves the package version and running deployment unchanged.

## Deferred / optional

- Desktop-session import is the verified reconnect path. Browser-only Cloudflare login remains an optional design decision.
- Polished production nutrition view, non-admin access, historical charts, MQTT/native sensors and broader web-mode tools. Not required for the completed MCP read contract.

## Maintenance

Canonical status; supersedes resolved diagnostic blockers. Update after meaningful progress with implemented/released/deployed/live-verified distinctions. Do not mark READY from tests alone or store secrets/personal nutrition values.

- Dependency maintenance (2026-10-07): prepared a configuration-only draft PR on `codex/gdm-publish-20261007` from verified remote main. Weekly pip, Actions, Docker and Compose version updates use minor/patch groups and a five-PR limit; major versions remain separate. Local offline validation is recorded in the PR. No runtime version, deployment, credential or service changes. Hosted activation/security settings remain unverified.

- Upstream fixes (2026-10-17): prepared cookie-header `__Host-` browser-profile seeding and one-at-a-time deletion of identical food entries on `review/upstream-cookie-diary`. Upstream main `d719bc2` and fork main `e3dd329` were verified before work. Focused diary/refresh tests: 43 passed; full suite: 167 passed. Fork PR #3 opened for review. No version bump, publication, deployment, credential change or live account verification.
