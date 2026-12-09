#!/usr/bin/env bash
# Give a rollout copies of quiesced state, and retain the originals for rollback.
set -euo pipefail
umask 077
ROOT=/opt/myfitnesspal-mcp
die() { echo "$*" >&2; exit 1; }

[[ $# -eq 2 ]] || die 'Usage: labtop-state-checkpoint.sh stage|restore CHECKPOINT'
mode=$1
checkpoint=$2
[[ $EUID -eq 0 ]] || die 'Run with sudo.'
[[ $checkpoint =~ ^$ROOT/backups/rollout-[a-z0-9-]+$ ]] || die 'Invalid checkpoint path.'
[[ -d $checkpoint && $(realpath -e -- "$checkpoint") == "$checkpoint" ]] ||
  die 'Invalid checkpoint directory.'
[[ $(stat -c '%u:%a' -- "$checkpoint") == 0:700 ]] || die 'Checkpoint must be root-owned mode 0700.'
[[ $(realpath -e -- "$ROOT/state") == "$ROOT/state" ]] || die 'Invalid state directory.'
[[ $(stat -c '%d' -- "$checkpoint") == "$(stat -c '%d' -- "$ROOT/state")" ]] ||
  die 'Checkpoint and state must be on the same filesystem.'

for service in app browser; do
  running=$(docker ps -q --filter 'label=com.docker.compose.project=myfitnesspal-mcp' \
    --filter "label=com.docker.compose.service=$service")
  [[ -z $running ]] || die "Stop MyFitnessPal $service before changing state."
done

parts=(config data browser)
original="$checkpoint/original"
staged="$checkpoint/staged"
[[ ! -L $original && ! -L $staged ]] || die 'Checkpoint trees must be ordinary directories.'

case "$mode" in
  stage)
    # Create both private trees before copying; a second stage cannot replace originals.
    mkdir -m 0700 -- "$original" "$staged"
    for part in "${parts[@]}"; do
      live="$ROOT/state/$part"
      [[ -d $live && $(realpath -e -- "$live") == "$live" ]] || die "Invalid $part state directory."
      [[ $(stat -c '%d' -- "$live") == "$(stat -c '%d' -- "$original")" ]] ||
        die "$part state is on another filesystem."
      cp -a --reflink=auto -- "$live" "$staged/$part"
      [[ $(stat -c '%u:%g:%a' -- "$live") == "$(stat -c '%u:%g:%a' -- "$staged/$part")" ]] ||
        die "$part ownership or mode changed while staging."
      diff -qr --no-dereference -- "$live" "$staged/$part" >/dev/null ||
        die "$part copy differs from quiesced state."
    done
    sync -f "$checkpoint"
    for part in "${parts[@]}"; do
      mv -T -- "$ROOT/state/$part" "$original/$part"
      mv -T -- "$staged/$part" "$ROOT/state/$part"
    done
    sync -f "$checkpoint"
    echo 'Retained original app and browser state; installed verified copies.'
    ;;
  restore)
    [[ -d $original ]] || die 'No original checkpoint directory to restore.'
    failed=$(mktemp -d -- "$checkpoint/failed.XXXXXX")
    for part in "${parts[@]}"; do
      live="$ROOT/state/$part"
      previous="$original/$part"
      if [[ -e $previous || -L $previous ]]; then
        [[ -d $previous && ! -L $previous ]] || die "Invalid original $part state."
        if [[ -e $live || -L $live ]]; then
          mv -T -- "$live" "$failed/$part"
        fi
        mv -T -- "$previous" "$live"
      fi
      [[ -d $live && ! -L $live ]] || die "Missing $part state after rollback."
    done
    sync -f "$checkpoint"
    echo 'Restored the retained app and browser state; candidate state is quarantined.'
    ;;
  *) die 'Usage: labtop-state-checkpoint.sh stage|restore CHECKPOINT' ;;
esac
