# Deployment backup, restore, and rollback

This runbook applies to the Ubuntu Compose deployment at
`/opt/myfitnesspal-mcp`. It is a **reviewed procedure, not a completed
production restore**. The backup script and the procedure below need a
separately approved maintenance window before use on deployed state. Never
paste credentials, archive contents, diary entries, private CA keys, or
account identifiers into issues or task comments.

## What the backup contains

`sudo bash /opt/myfitnesspal-mcp/app/scripts/backup.sh` requires one running
`app` container. It records whether `browser` was running, stops both writers,
and attempts to restore their prior running state even if the copy fails;
a failed restart makes the command fail and needs operator attention. It writes a
root-private timestamped directory under `backups/`:

| Backup member | Restore destination | Notes |
| --- | --- | --- |
| `private-state.tar.gz`: `config`, `secrets`, `state/config`, `state/browser`, `state/gateway`, `state/gateway-config` | Same paths beneath deployment root | Includes administrator material, browser state, gateway token and private CA keys. |
| `sqlite/**/*.db` | `state/data/**/*.db` | SQLite backup API snapshot; no WAL sidecar is needed for these copied databases. |
| `sqlite/**/principal.sha256` | `state/data/**/principal.sha256` | Account principal binding. |
| `sqlite/**/diary-username.json` | `state/data/**/diary-username.json` | Optional principal-bound diary route; added on the local feature branch. Older backups may omit it. |

The archive does **not** contain `app/`, Docker images, host systemd units,
or arbitrary files in `state/data`. This procedure assumes the deployed
account database uses the repository's `.db` path; an overridden database
path with another suffix is not covered by `backup.sh`. Check the exact
deployed script revision before making a new backup. Environment-only
MyFitnessPal cookies are not included. Keep a separate, authorized source
revision and image inventory for recovery. Do not substitute
`scripts/migrate-deployment.sh`'s legacy-container rollback trap for this
procedure: it applies only while migrating the old `mfp-mcp` container.

An approved app rollout can use `backup.sh --leave-writers-stopped` when
both writers are running. A successful copy holds app and browser stopped
through the checkpoint. A failed copy still attempts to restart the
original services. Use `labtop-state-checkpoint.sh stage CHECKPOINT` while
both writers are stopped to retain the exact original app and browser
directories and install verified copies on their existing binds.
`labtop-state-checkpoint.sh restore CHECKPOINT` puts the retained originals
back and quarantines candidate state. The Caddy container continues running.
Its archived files are a supplementary recovery copy. A whole-stack Caddy
restore requires its own consistent checkpoint and approval.

## Before a production restore

1. Obtain an approved maintenance window and record its expiry. Confirm
   healthy Maintenance Mode status before privileged commands. Arrange a
   reachable human recovery path and enough space for a staging tree plus a
   retained copy of current state. Do not reboot, rebuild, pull images, or
   change ports/network policy as part of this restore.
2. Record the deployed source revision, app/browser/gateway image IDs, and
   `docker compose ... ps` output without printing environment or secrets.
   Require exactly one running `app`, `browser`, and `gateway` container for
   this procedure. If one was intentionally stopped, use a separately
   reviewed plan that preserves its state. Use source and images compatible
   with the archive schema; retain the pre-restore image IDs because a newer
   app may migrate a restored database on startup.
3. Choose a **specific** trusted backup directory. Keep it read-only and
   retained. Confirm it has `private-state.tar.gz`, `sqlite/`, expected
   account database(s), and any required diary-route marker. An older
   archive without `diary-username.json` cannot restore a route that was
   pinned later; obtain a newer archive or separately repair the route after
   authenticating the account. Never infer a route from an email address.
   If live `state/data` contains files outside the script's three copied
   patterns (`*.db`, `principal.sha256`, `diary-username.json`), determine
   whether they are needed before relying on a new backup.
4. Check the archive hash against a separately retained value if available.
   Reject unexpected paths, unsafe links, malformed or incomplete archives,
   corrupt databases, or mismatched account/principal data. Do not print
   metadata values. The application account ID for an account-scoped `.db`
   must match its hashed account directory; an optional diary marker's
   `principal_sha256` must match its sibling `principal.sha256`. A legacy
   unbound database needs separate reconciliation, never automatic claiming.
5. Stage into a new private directory **on the same filesystem** as the
   deployment. Extract the private-state tar with Python 3.12's `data`
   filter after checking its expected top-level paths; copy the `sqlite/`
   tree into staged `state/data/`. Reject symlinks and nonregular entries in
   `sqlite/`. Run `PRAGMA integrity_check` on every staged `.db` before
   touching live state. Keep the staging path and backup contents private.
6. Restore ownership and modes **in the staging tree**: the app image runs
   as UID/GID `10001:10001`, so `state/config`, `state/data`, and
   `state/browser` must be owned by that UID. The app-readable
   `secrets/browser_token` and `secrets/gateway_token` must also be owned by
   `10001:10001` and mode `0600`. Keep `config/deployment.env` and
   `secrets/gateway.env` root-private at `0600`; preserve the gateway data
   tree's original ownership. Verify restrictive directory modes and actual
   access as UID 10001. The SQLite backup files are created by the root-run
   script, so merely copying them into place is insufficient. The isolated
   October 12 restore required an explicit ownership correction.
7. Compare staged `config/deployment.env` and `config/root.crt` with the
   current deployment. If either differs, stop and review the bind address,
   HA source restriction, certificate trust, and client impact before
   cutover. Confirm the staged Compose config references the intended root
   and that all required images are already installed. Do not display secret
   environment values during comparison.

## Cutover and rollback

The following is an **operator sequence to review at action time**, not a
command block that was run against production. Keep the selected backup
and a separate current-state rollback tree. Do not overwrite either.

1. With the staging checks complete, stop only this deployment's `gateway`,
   `browser`, and `app` Compose services. Check they are stopped. Do not
   use `docker compose down --volumes` against the deployed project.

   ```bash
   cd /opt/myfitnesspal-mcp/app
   sudo -n docker compose --env-file /opt/myfitnesspal-mcp/config/deployment.env \
     -f deploy/compose.yaml stop gateway browser app
   ```

   This command pattern has not been executed for a production restore.
2. Create a new root-owned mode `0700` rollback directory under
   `/opt/myfitnesspal-mcp`. Move the existing `config/`, `secrets/`, and
   `state/` directories into it **without deleting them**. Move their
   validated staged replacements into the same three original paths.
   Each move is individually reversible; the three moves are not one
   atomic transaction. If a move fails, do not start containers. Reverse
   only the moves already completed, then inspect and retry under a new
   reviewed plan.

   | Live directory | Retained original | Staged replacement |
   | --- | --- | --- |
   | `$ROOT/config` | `$ROLLBACK/config` | `$STAGE/config` |
   | `$ROOT/secrets` | `$ROLLBACK/secrets` | `$STAGE/secrets` |
   | `$ROOT/state` | `$ROLLBACK/state` | `$STAGE/state` |

3. From `/opt/myfitnesspal-mcp/app`, run the existing Compose definition
   with the restored `config/deployment.env`, `--no-build`, `--pull never`,
   and `--wait --wait-timeout 180`. Verify all three services healthy.
   Run `scripts/verify-deployment.sh` for internal backend health, gateway
   isolation, MCP handshake/tool list, and connection-status call. These
   commands reference private tokens internally; never print or copy them.

   ```bash
   cd /opt/myfitnesspal-mcp/app
   sudo -n docker compose --env-file /opt/myfitnesspal-mcp/config/deployment.env \
     -f deploy/compose.yaml up -d --no-build --pull never --wait --wait-timeout 180
   sudo -n bash scripts/verify-deployment.sh
   ```

   This is the reviewed source-consistent command pattern. It was **not run
   against deployed restored state**. Stop and roll back if either command
   fails; do not rebuild or pull as an automatic repair.
4. From Home Assistant and the approved setup client, verify the LAN route,
   HA source-IP restriction, setup/admin access, browser sidecar, saved
   session state, account-bound archive and diary routing. A successful
   internal script alone does not prove the HA network route, real browser
   flow, or restored production account. Record sanitized results and the
   tested image/source revisions.
5. If any cutover or verification check fails, stop the restored services,
   move the failed `config/`, `secrets/`, and `state/` into a separate
   root-private investigation directory, move the untouched pre-restore
   directories back from the rollback directory, and start the previous
   Compose/source/images without building or pulling. Re-run the same
   health and HA checks. Retain the failed tree and backup for diagnosis;
   do not claim rollback succeeded until these checks pass.
6. After a successful restore, retain the pre-restore rollback tree until
   the owner accepts recovery and the retention plan. Disable Maintenance
   Mode through Home Assistant when finished; refresh and verify OFF.

## Evidence and remaining acceptance

On October 12, ten mock-Docker fixture cases and a native Linux synthetic
restore passed. A separate no-network, no-port Compose project used the
installed MFP app image with synthetic state: after explicit UID 10001
ownership correction, the app reached healthy, read a `0600` SQLite archive
and diary marker, accepted its matching account, rejected a different one,
and recovered after a disposable restart. The browser in that project was
an inert lifecycle stand-in, not the real browser image. All test resources
were removed. The real browser/gateway/MCP route, production permissions
across all service users, deployed-state restoration, and the rollback
sequence above have **not** been acceptance-tested. Do not mark production
recovery verified from the synthetic results.
