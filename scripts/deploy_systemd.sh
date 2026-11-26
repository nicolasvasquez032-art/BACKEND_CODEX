#!/usr/bin/env bash
set -Eeuo pipefail

release=${1:?Expected a release commit}
repo="$HOME/BACKEND_CODEX"
python="$HOME/venv/bin/python"
cd "$repo"

# Serialize both manual and CI deployments on the production machine.
exec 9>"$HOME/.talentmatch-deploy.lock"
flock 9
git fetch origin main
test "$(git rev-parse origin/main)" = "$release"
previous=$(git rev-parse HEAD)
if [[ "$previous" == "$release" ]]; then
  curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8000/health
  exit 0
fi
git merge-base --is-ancestor "$previous" "$release"
git diff --quiet
git diff --cached --quiet
test -s backend/.env

advance_checkout() {
  if [[ "$(git symbolic-ref --short -q HEAD || true)" == main ]]; then
    git merge --ff-only "$release"
  else
    git switch --detach "$release"
  fi
}
if git diff --quiet "$previous" "$release" -- backend ml_service; then
  advance_checkout
  curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8000/health
  printf '\nRelease %s contains no service code changes.\n' "$release"
  exit 0
fi

stage=$(mktemp -d)
restore_previous=false
ml_changed=false
if ! git diff --quiet "$previous" "$release" -- ml_service; then
  ml_changed=true
fi

on_exit() {
  status=$?
  trap - EXIT
  if (( status != 0 )) && [[ "$restore_previous" == true ]]; then
    printf '%s\n' 'Restoring the previous service release.' >&2
    if git switch --detach "$previous"; then
      if [[ "$ml_changed" == true ]]; then
        sudo systemctl restart talentmatch-ml.service || true
      fi
      sudo systemctl restart talentmatch.service || true
    fi
  fi
  rm -rf -- "$stage"
  exit "$status"
}
trap on_exit EXIT

git archive "$release" backend | tar -x -C "$stage"
ln -s "$repo/backend/.env" "$stage/backend/.env"
(
  cd "$stage/backend"
  "$python" -c 'from main import app; assert app'
  umask 077
  mkdir -p "$HOME/backups"
  export TALENTMATCH_RELEASE_BACKUP="$HOME/backups/predeploy_$(date -u +%Y%m%dT%H%M%SZ)_${release:0:12}.dump"
  "$python" - <<'PY'
import os
from pathlib import Path
import subprocess

from sqlalchemy.engine import make_url
from infrastructure.config import settings

url = make_url(settings.database_url)
backup = Path(os.environ["TALENTMATCH_RELEASE_BACKUP"])
partial = backup.with_suffix(".partial")
env = os.environ.copy()
for key, value in {
    "PGHOST": url.host,
    "PGPORT": url.port,
    "PGUSER": url.username,
    "PGPASSWORD": url.password,
    "PGDATABASE": url.database,
}.items():
    if value is not None:
        env[key] = str(value)
try:
    subprocess.run(
        ["pg_dump", "--format=custom", "--no-password", "--file", str(partial)],
        env=env,
        check=True,
    )
    subprocess.run(
        ["pg_restore", "--list", str(partial)],
        stdout=subprocess.DEVNULL,
        check=True,
    )
    partial.replace(backup)
finally:
    partial.unlink(missing_ok=True)
print(f"Database backup verified: {backup.name}")
PY
  "$python" -m alembic upgrade head
)

restore_previous=true
advance_checkout

wait_for_health() {
  local unit=$1 port=$2
  for (( attempt=0; attempt<36; attempt++ )); do
    if systemctl is-active --quiet "$unit" &&
      curl --fail --silent --max-time 3 "http://127.0.0.1:$port/health"; then
      printf '\n%s is healthy.\n' "$unit"
      return 0
    fi
    sleep 5
  done
  printf 'Health check failed for %s\n' "$unit" >&2
  return 1
}

if [[ "$ml_changed" == true ]]; then
  sudo systemctl restart talentmatch-ml.service
  wait_for_health talentmatch-ml.service 8001
fi
sudo systemctl restart talentmatch.service
wait_for_health talentmatch.service 8000
restore_previous=false
printf 'Release %s is live.\n' "$release"
