#!/usr/bin/env bash
# Stop credential/browser writers for a consistent private backup; restore their prior running state.
set -euo pipefail
umask 077
ROOT=/opt/myfitnesspal-mcp
leave_writers_stopped=false
case "${1-}" in
  --leave-writers-stopped) leave_writers_stopped=true; shift ;;
esac
[[ $# -eq 0 ]] || { echo 'Usage: backup.sh [--leave-writers-stopped]' >&2; exit 2; }
[[ $EUID -eq 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
cd "$ROOT/app"
compose=(docker compose --env-file "$ROOT/config/deployment.env" -f deploy/compose.yaml)
app_container=$("${compose[@]}" ps --status running -q app) || { echo 'Could not inspect app state.' >&2; exit 1; }
[[ -n $app_container && $app_container != *$'\n'* ]] || { echo 'Exactly one app container must be running before backup.' >&2; exit 1; }
browser_container=$("${compose[@]}" ps --status running -q browser) || { echo 'Could not inspect browser state.' >&2; exit 1; }
[[ $browser_container != *$'\n'* ]] || { echo 'Unexpected browser container count.' >&2; exit 1; }
if "$leave_writers_stopped" && [[ -z $browser_container ]]; then
  echo 'Rollout backup requires both the app and browser to be running.' >&2
  exit 1
fi
running_services=(app)
if [[ -n $browser_container ]]; then
  running_services+=(browser)
fi
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="$ROOT/backups/$stamp"
mkdir -m 0700 "$backup"
restore_running_services() {
  result=$?
  trap - EXIT
  if "$leave_writers_stopped" && [[ $result -eq 0 ]]; then
    exit 0
  fi
  if ! "${compose[@]}" start "${running_services[@]}" >/dev/null; then
    echo 'Backup cleanup failed to restart the previously running services.' >&2
    exit 1
  fi
  exit "$result"
}
trap restore_running_services EXIT
"${compose[@]}" stop app browser
python3 - "$ROOT/state/data" "$backup" <<'PY'
import pathlib, shutil, sqlite3, sys
source, dest = map(pathlib.Path, sys.argv[1:])
for db in source.rglob('*.db'):
    target = dest / 'sqlite' / db.relative_to(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as old, sqlite3.connect(target) as new:
        old.backup(new)
for name in ('principal.sha256', 'diary-username.json'):
    for marker in source.rglob(name):
        target = dest / 'sqlite' / marker.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(marker, target)
PY
tar -czf "$backup/private-state.tar.gz" -C "$ROOT" config secrets state/config state/browser state/gateway state/gateway-config
chmod -R go-rwx "$backup"
echo "Backup saved to $backup. It contains credentials and private CA keys; store it securely."
