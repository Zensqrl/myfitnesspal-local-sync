# Personal Dashboard v0.1 — MyFitnessPal MCP handoff

Last updated: 2026-12-09 (America/New_York)
Repository: https://github.com/Zensqrl/myfitnesspal-mcp
Readiness: IN_PROGRESS

## Goal and status

Provide locally cached nutrition to Home Assistant. On December 9, the repaired dashboard showed PASS with fresh data after a manual desktop reconnect. The published archive and diary-repair source still needs authenticated acceptance on a verified candidate.

## December 9 session and setup candidate

- The reconnect form puts the profile username, masked token and import action together. The desktop import and embedded browser controls passed synthetic Chromium checks.
- The Labtop sync worker adapts [upstream session renewal](https://github.com/Mason-Levyy/myfitnesspal-mcp/pull/50). It captures eligible cookies reissued during account validation and periodically attempts renewal for the bound principal. It keeps saved credentials on unconfirmed renewal, rejects a superseded credential snapshot and reports the result in setup. These changes are local candidate source.
- Current Labtop image provenance, missing temporary Compose override and rollback prerequisites are documented in [the deployment checkpoint](https://github.com/Zensqrl/home-infrastructure/blob/main/docs/myfitnesspal/general-info.md). Live automatic renewal and post-restart persistence require an approved rollout.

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
- Gateway recovered from boot/network race; persistent recovery service/timer and installer implemented, but installation/reboot verification not confirmed.

## HA / API / data contract

- MCP: http://192.168.50.220:8484/mcp; allowed HA source IP 192.168.50.10. Setup: https://192.168.50.220:8443/. Not public internet endpoints.
- Web tools: fitness_get_day(day?: YYYY-MM-DD), fitness_connection_status(), fitness_sync_today().
- Day response: cache status, data.nutrition.nutrients/goals, diary date, retrieved_at, stale and refresh_queued. Queue acceptance is not completion; missing data is not zero.
- Verified fields: calorie totals/targets (kcal), protein/carbohydrate/fat totals/targets (g), HA-local date and source freshness. Units are declared archive mappings. PASS requires current-day/non-stale data with source timestamp within 15 minutes.
- No native nutrition sensors required or created. dashboard-codex/nutrition-test uses HA's authenticated per-API MCP route and requires an administrator. Non-admin consumption needs separate design/authorization.

## Remaining coding, testing and deployment

1. After reconnecting MyFitnessPal, live-test a small cached range (skip), a small forced range, backfill progress/cancellation, and both viewer tabs; confirm the deployed UI from desktop and mobile.
2. Confirm/install scripted boot recovery, then test an agreed reboot: setup access, HA reads, credentials, archive and diary routing must survive.
3. Test token renewal/expiry and reconnect end to end, including live import/lease cleanup. Verify scheduled refresh across a day boundary and recovery from stale/error states.
4. Make diary-username correction available through setup rather than requiring the repair script; clarify administrator versus MyFitnessPal credentials and continue general setup polish.
5. Merge/push the feature after acceptance, verify backup/restore procedure and establish a traceable release/tag if publishing is later desired.

## Deferred / optional

- Browser-only Cloudflare login if manual token import is acceptable for v0.1; otherwise it remains a scope blocker.
- Polished production nutrition view, non-admin access, historical charts, MQTT/native sensors and broader web-mode tools. Not required for the completed MCP read contract.

## Actions needed from user

- Renew the MyFitnessPal session through the setup page before live historical-sync acceptance; do not send the token in chat.
- Confirm whether boot-recovery installation was completed; otherwise run scripts/install-boot-recovery.ps1 when ready for its sudo prompt, and agree a reboot test window.

## Maintenance

Canonical status; supersedes resolved diagnostic blockers. Update after meaningful progress with implemented/released/deployed/live-verified distinctions. Do not mark READY from tests alone or store secrets/personal nutrition values.

- Dependency maintenance (2026-10-07): prepared a configuration-only draft PR on `codex/gdm-publish-20261007` from verified remote main. Weekly pip, Actions, Docker and Compose version updates use minor/patch groups and a five-PR limit; major versions remain separate. Local offline validation is recorded in the PR. No runtime version, deployment, credential or service changes. Hosted activation/security settings remain unverified.

- Upstream fixes (2026-10-17): prepared cookie-header `__Host-` browser-profile seeding and one-at-a-time deletion of identical food entries on `review/upstream-cookie-diary`. Upstream main `d719bc2` and fork main `e3dd329` were verified before work. Focused diary/refresh tests: 43 passed; full suite: 167 passed. Fork PR #3 opened for review. No version bump, publication, deployment, credential change or live account verification.
