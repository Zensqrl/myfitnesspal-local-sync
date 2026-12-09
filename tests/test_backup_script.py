"""Offline fixture checks for the deployment backup script.

The test changes the script's root path and skips its root-user guard. Docker is
mocked; no deployed path, real credential, or container is accessed.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tarfile

import pytest

from myfitnesspal_mcp.store import Store


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "backup.sh"
ACCOUNT = "fixture-account@example.invalid"
PRINCIPAL = hashlib.sha256(b"synthetic-principal-only").hexdigest()


def shell_path(path: Path) -> str:
    if os.name == "nt":
        return "/" + path.drive[0].lower() + path.as_posix()[2:]
    return path.as_posix()


def write(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def prepare(tmp_path: Path, *, app_running: bool = True, browser_running: bool = False,
            diary_marker: bool = True, corrupt_db: bool = False) -> Path:
    fixture = tmp_path / "fixture"
    data = fixture / "state" / "data" / "accounts" / "fixture-account"
    data.mkdir(parents=True)
    database = data / "archive.db"
    if corrupt_db:
        database.write_bytes(b"synthetic-invalid-database")
    else:
        with sqlite3.connect(database) as conn:
            conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO meta VALUES ('account_id', ?)", (ACCOUNT,))
            conn.execute("CREATE TABLE sample (value TEXT)")
            conn.execute("INSERT INTO sample VALUES ('synthetic-row')")
    write(data / "principal.sha256", PRINCIPAL + "\n")
    if diary_marker:
        write(data / "diary-username.json", json.dumps({"username": "fixture-diary", "principal_sha256": PRINCIPAL}) + "\n")
    for name in ("config/deployment.env", "secrets/gateway.env", "state/config/cookies.json",
                 "state/browser/profile.txt", "state/gateway/key.txt", "state/gateway-config/config.txt",
                 "app/deploy/compose.yaml"):
        write(fixture / name, "synthetic-only\n")
    write(fixture / "mock" / "app.state", "1\n" if app_running else "0\n")
    write(fixture / "mock" / "browser.state", "1\n" if browser_running else "0\n")
    (fixture / "backups").mkdir()

    source = SOURCE.read_text(encoding="utf-8")
    assert source.count("ROOT=/opt/myfitnesspal-mcp") == 1
    assert source.count("[[ $EUID -eq 0 ]]") == 1
    source = source.replace("ROOT=/opt/myfitnesspal-mcp", f"ROOT={shlex.quote(shell_path(fixture))}")
    source = "\n".join(line for line in source.splitlines() if "[[ $EUID -eq 0 ]]" not in line) + "\n"
    write(fixture / "app" / "backup-fixture.sh", source)
    write(fixture / "mock-bin" / "docker", """#!/usr/bin/env bash
set -euo pipefail
root=${MFP_FIXTURE_ROOT:?}
[[ $1 == compose ]] || exit 91
shift
while [[ $# -gt 0 && $1 != ps && $1 != stop && $1 != start ]]; do shift; done
action=$1; shift
case "$action" in
  ps)
    service=${@: -1}
    [[ $service == app || $service == browser ]] || exit 92
    if [[ ${MFP_MOCK_PS_FAIL:-} == "$service" ]]; then echo 'synthetic inspection failure' >&2; exit 94; fi
    if [[ $(cat "$root/mock/$service.state") == 1 ]]; then echo "mock-$service"; fi
    ;;
  stop|start)
    for service in "$@"; do
      [[ $service == app || $service == browser ]] || exit 93
      if [[ $action == start && ${MFP_MOCK_START_FAIL:-} == "$service" ]]; then
        echo 'synthetic restart failure' >&2
        exit 95
      fi
      if [[ $action == stop ]]; then echo 0 > "$root/mock/$service.state"; else echo 1 > "$root/mock/$service.state"; fi
      echo "$action $service" >> "$root/mock/events.log"
    done
    ;;
esac
""")
    write(fixture / "mock-bin" / "python3",
          f"#!/usr/bin/env bash\nexec {shlex.quote(shell_path(Path(sys.executable)))} \"$@\"\n")
    for name in ("docker", "python3"):
        (fixture / "mock-bin" / name).chmod(0o700)
    return fixture


def execute(fixture: Path, *options: str, **mock_settings: str) -> subprocess.CompletedProcess[str]:
    if os.name == "nt":
        bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    else:
        bash = shutil.which("bash")
    if not bash or not Path(bash).exists():
        pytest.skip("Bash is not installed")
    env = os.environ.copy()
    env["PATH"] = str(fixture / "mock-bin") + os.pathsep + env.get("PATH", "")
    env["MFP_FIXTURE_ROOT"] = shell_path(fixture)
    env.update(mock_settings)
    return subprocess.run([str(bash), shell_path(fixture / "app" / "backup-fixture.sh"), *options],
                          env=env, text=True, capture_output=True, timeout=30)


def state(fixture: Path) -> dict[str, str]:
    return {name: (fixture / "mock" / f"{name}.state").read_text().strip()
            for name in ("app", "browser")}


def restore(fixture: Path) -> Path:
    backups = list((fixture / "backups").iterdir())
    assert len(backups) == 1
    backup = backups[0]
    restored = fixture / "restored"
    restored.mkdir()
    with tarfile.open(backup / "private-state.tar.gz") as archive:
        for member in archive.getmembers():
            assert (restored / member.name).resolve().is_relative_to(restored.resolve())
            assert not member.issym() and not member.islnk()
        if sys.version_info >= (3, 12):
            archive.extractall(restored, filter="data")
        else:
            archive.extractall(restored)
    shutil.copytree(backup / "sqlite", restored / "state" / "data")
    return restored


def test_backup_restores_diary_marker_and_keeps_browser_stopped(tmp_path: Path) -> None:
    fixture = prepare(tmp_path)
    result = execute(fixture)
    assert result.returncode == 0, result.stderr
    restored = restore(fixture)
    data = restored / "state" / "data" / "accounts" / "fixture-account"
    assert json.loads((data / "diary-username.json").read_text()) == {
        "username": "fixture-diary", "principal_sha256": PRINCIPAL,
    }
    assert (data / "principal.sha256").read_text().strip() == PRINCIPAL
    with sqlite3.connect(data / "archive.db") as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT value FROM sample").fetchone()[0] == "synthetic-row"
    store = Store(data / "archive.db", account_id=ACCOUNT)
    store.conn.close()
    with pytest.raises(ValueError, match="cache belongs to a different account"):
        Store(data / "archive.db", account_id="other-fixture@example.invalid")
    assert (restored / "secrets" / "gateway.env").read_text() == "synthetic-only\n"
    assert state(fixture) == {"app": "1", "browser": "0"}


def test_backup_keeps_running_browser_running(tmp_path: Path) -> None:
    fixture = prepare(tmp_path, browser_running=True)
    result = execute(fixture)
    assert result.returncode == 0, result.stderr
    assert state(fixture) == {"app": "1", "browser": "1"}


def test_rollout_backup_holds_both_writers_only_on_success(tmp_path: Path) -> None:
    success = prepare(tmp_path / "success", browser_running=True)
    result = execute(success, "--leave-writers-stopped")
    assert result.returncode == 0, result.stderr
    assert state(success) == {"app": "0", "browser": "0"}
    assert (restore(success) / "state" / "config" / "cookies.json").is_file()

    failure = prepare(tmp_path / "failure", browser_running=True, corrupt_db=True)
    assert execute(failure, "--leave-writers-stopped").returncode != 0
    assert state(failure) == {"app": "1", "browser": "1"}


def test_rollout_backup_requires_both_writers_running(tmp_path: Path) -> None:
    fixture = prepare(tmp_path)
    assert execute(fixture, "--leave-writers-stopped").returncode != 0
    assert state(fixture) == {"app": "1", "browser": "0"}
    assert not list((fixture / "backups").iterdir())


def test_backup_accepts_absent_optional_diary_marker(tmp_path: Path) -> None:
    fixture = prepare(tmp_path, diary_marker=False)
    result = execute(fixture)
    assert result.returncode == 0, result.stderr
    restored = restore(fixture)
    assert not list((restored / "state" / "data").rglob("diary-username.json"))


@pytest.mark.parametrize("browser_running", [False, True])
def test_failed_backup_restores_only_previously_running_services(
    tmp_path: Path, browser_running: bool,
) -> None:
    fixture = prepare(tmp_path, browser_running=browser_running, corrupt_db=True)
    result = execute(fixture)
    assert result.returncode != 0
    assert state(fixture) == {"app": "1", "browser": "1" if browser_running else "0"}
    expected = ["stop app", "stop browser", "start app"]
    if browser_running:
        expected.append("start browser")
    assert (fixture / "mock" / "events.log").read_text().splitlines() == expected


@pytest.mark.parametrize("browser_running", [False, True])
def test_backup_requires_running_app_without_changing_service_state(
    tmp_path: Path, browser_running: bool,
) -> None:
    fixture = prepare(tmp_path, app_running=False, browser_running=browser_running)
    result = execute(fixture)
    assert result.returncode != 0
    assert state(fixture) == {"app": "0", "browser": "1" if browser_running else "0"}
    assert not (fixture / "mock" / "events.log").exists()
    assert not list((fixture / "backups").iterdir())


@pytest.mark.parametrize("service", ["app", "browser"])
def test_inspection_failure_stops_before_backup(tmp_path: Path, service: str) -> None:
    fixture = prepare(tmp_path)
    result = execute(fixture, MFP_MOCK_PS_FAIL=service)
    assert result.returncode != 0
    assert state(fixture) == {"app": "1", "browser": "0"}
    assert not (fixture / "mock" / "events.log").exists()
    assert not list((fixture / "backups").iterdir())


def test_restart_failure_makes_successful_copy_fail(tmp_path: Path) -> None:
    fixture = prepare(tmp_path)
    result = execute(fixture, MFP_MOCK_START_FAIL="app")
    assert result.returncode != 0
    assert "cleanup failed" in result.stderr
    assert state(fixture) == {"app": "0", "browser": "0"}
    assert list((fixture / "backups").iterdir())
