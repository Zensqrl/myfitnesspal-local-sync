"""Test interrupted and complete state swaps using disposable Linux directories."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Requires Linux coreutils")
SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "labtop-state-checkpoint.sh"
PARTS = ("config", "data", "browser")


@pytest.fixture
def checkpoint(tmp_path):
    root = tmp_path / "installation"
    checkpoint_path = root / "backups" / "rollout-fixture"
    checkpoint_path.mkdir(parents=True, mode=0o700)
    for part in PARTS:
        live = root / "state" / part
        live.mkdir(parents=True, mode=0o700)
        marker = live / "marker"
        marker.write_text("original", encoding="utf-8")
        marker.chmod(0o600)

    source = SOURCE.read_text(encoding="utf-8")
    assert source.count("ROOT=/opt/myfitnesspal-mcp") == 1
    source = source.replace("ROOT=/opt/myfitnesspal-mcp", f"ROOT={shlex.quote(str(root))}")
    source = source.replace('[[ $EUID -eq 0 ]] || die \'Run with sudo.\'\n', "")
    source = source.replace("== 0:700", '== "$EUID:700"')
    script = tmp_path / "fixture.sh"
    script.write_text(source, encoding="utf-8")

    bin_path = tmp_path / "bin"
    bin_path.mkdir()
    docker = bin_path / "docker"
    docker.write_text(
        '#!/usr/bin/env bash\nset -eu\n[[ $1 == ps && $2 == -q ]]\n'
        '[[ ${MFP_TEST_RUNNING:-} == "${@: -1}" ]] && echo fixture || true\n',
        encoding="utf-8",
    )
    docker.chmod(0o700)
    mv = bin_path / "mv"
    mv.write_text(
        '#!/usr/bin/env bash\nset -eu\n'
        'if [[ ${MFP_TEST_BREAK_SWAP:-} == yes && "${@: -2:1}" == */staged/data ]]; then exit 42; fi\n'
        f'exec {shlex.quote(shutil.which("mv"))} "$@"\n',
        encoding="utf-8",
    )
    mv.chmod(0o700)

    def run(mode, **options):
        environment = {**os.environ, **options, "PATH": str(bin_path) + os.pathsep + os.environ["PATH"]}
        return subprocess.run(
            ["bash", str(script), mode, str(checkpoint_path)],
            env=environment, capture_output=True, text=True, timeout=15,
        )

    return root, checkpoint_path, run


def test_complete_swap_restores_originals_and_quarantines_candidate(checkpoint):
    root, backup, run = checkpoint
    result = run("stage")
    assert result.returncode == 0, result.stderr
    for part in PARTS:
        candidate = root / "state" / part / "marker"
        assert candidate.stat().st_mode & 0o777 == 0o600
        candidate.write_text("candidate", encoding="utf-8")
    result = run("restore")
    assert result.returncode == 0, result.stderr
    failed, = backup.glob("failed.*")
    for part in PARTS:
        assert (root / "state" / part / "marker").read_text() == "original"
        assert (failed / part / "marker").read_text() == "candidate"
        assert not (backup / "original" / part).exists()


def test_rollback_from_partial_state_swap_can_be_retried(checkpoint):
    root, backup, run = checkpoint
    assert run("stage", MFP_TEST_BREAK_SWAP="yes").returncode == 42
    assert not (root / "state" / "data").exists()
    assert (backup / "original" / "data").is_dir()
    for _ in range(2):
        result = run("restore")
        assert result.returncode == 0, result.stderr
    assert all((root / "state" / part / "marker").read_text() == "original" for part in PARTS)


def test_checkpoint_refuses_to_touch_state_while_browser_is_running(checkpoint):
    root, backup, run = checkpoint
    result = run("stage", MFP_TEST_RUNNING="label=com.docker.compose.service=browser")
    assert result.returncode != 0
    assert "Stop MyFitnessPal browser" in result.stderr
    assert not (backup / "original").exists()
    assert all((root / "state" / part / "marker").read_text() == "original" for part in PARTS)
