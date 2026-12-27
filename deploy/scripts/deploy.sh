#!/usr/bin/env bash
# Deploy one commit of main from its prebuilt GHCR images (built by .github/workflows/deploy.yml).
# Runs on the server as the ubuntu user, in two ways:
#
#   1. From GitHub Actions, as the forced command of this project's deploy key in
#      ~ubuntu/.ssh/authorized_keys (that key can run nothing else; see docs/DEPLOYMENT.md).
#      The job sends "deploy <sha>" as the command and a registry token on stdin.
#   2. By hand, to roll back or redeploy (as ubuntu, not with sudo):
#        bash /opt/multi-agent-research/deploy/scripts/deploy.sh <sha>    # a commit on main
#        bash /opt/multi-agent-research/deploy/scripts/deploy.sh          # the latest main
#
# Steps: check the commit is on origin/main, move the checkout to it, point APP_IMAGE and WEB_IMAGE
# in backend/.env at its images, pull them, save the database, update it, replace the containers, and
# wait until /api/health reports that commit and the pages are served. If the new version doesn't come
# up, the previous one is put back and the script exits 1. It touches only this project's containers,
# images and files. Tested by deploy/scripts/test_deploy.sh.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/multi-agent-research}"
APP_URL="${APP_URL:-http://127.0.0.1:8001}"
WEB_URL="${WEB_URL:-http://127.0.0.1:8081}"
READY_TIMEOUT="${READY_TIMEOUT:-180}"
ENV_FILE="$APP_DIR/backend/.env"
BACKUPS="$APP_DIR/backups"
BACKUPS_TO_KEEP=7
NEEDED=(POSTGRES_PASSWORD SITE_URL SESSION_SECRET GOOGLE_CLIENT_ID OPENAI_API_KEY ANTHROPIC_API_KEY TAVILY_API_KEY)
NAME=multi-agent-research
LOCK="/tmp/$NAME-deploy.lock"

log() { printf '==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
compose() { docker compose -f "$APP_DIR/deploy/docker-compose.yml" --env-file "$ENV_FILE" "$@"; }

# The requested commit: from the SSH command ("deploy <sha>") or the first argument.
requested_ref() {
  if [[ -n ${SSH_ORIGINAL_COMMAND:-} ]]; then
    [[ $SSH_ORIGINAL_COMMAND =~ ^deploy\ ([0-9a-f]{7,40})$ ]] ||
      die "this key may only run: deploy <commit-sha>"
    echo "${BASH_REMATCH[1]}"
  elif [[ -n ${1:-} ]]; then
    [[ $1 =~ ^[0-9a-f]{7,40}$ ]] || die "usage: deploy.sh [commit-sha on main]"
    echo "$1"
  else
    echo origin/main
  fi
}

set_env_var() { # KEY VALUE: replace the line, or append it
  if grep -q "^$1=" "$ENV_FILE"; then
    sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$1" "$2" >>"$ENV_FILE"
  fi
}

check_env() { # before anything is touched
  local name missing=()
  for name in "${NEEDED[@]}"; do
    grep -q "^$name=." "$ENV_FILE" || missing+=("$name")
  done
  ((${#missing[@]} == 0)) || die "fill in $ENV_FILE first: ${missing[*]}"
}

# To restore one, see docs/DEPLOYMENT.md.
back_up_database() {
  [[ -n $(compose ps -q --status running db) ]] || return 0 # the first deploy
  log "Saving the database"
  local file
  file="$BACKUPS/$(date -u +%Y%m%d-%H%M%S).dump"
  mkdir -p "$BACKUPS" && chmod 700 "$BACKUPS"
  (umask 077 && compose exec -T db pg_dump -U research -Fc research >"$file.part") || return 1
  mv "$file.part" "$file"
  find "$BACKUPS" -name '*.dump' | sort -r | tail -n "+$((BACKUPS_TO_KEEP + 1))" | xargs -r rm --
}

put_back() { # the previous .env and checkout
  mv "$ENV_FILE.before-deploy" "$ENV_FILE"
  git reset -q --keep "$old_head"
}

wait_for() { # SHA: until the app reports this commit (and its database answers) and the pages load
  local health deadline=$((SECONDS + READY_TIMEOUT))
  while ((SECONDS < deadline)); do
    health=$(curl -fsS -m 5 "$APP_URL/api/health" 2>/dev/null) || true
    if [[ $health == *"\"commit\":\"$1\""* ]] &&
      curl -fsS -m 5 -o /dev/null "$WEB_URL/" 2>/dev/null; then
      log "Up: ${1:0:7}"
      return 0
    fi
    sleep 3
  done
  return 1
}

main() {
  [[ $EUID -ne 0 ]] || die "run as ubuntu, not root: bash $0 <sha>"
  exec 9>"$LOCK"
  flock -w 600 9 || die "another deploy is still running"

  local ref sha owner images token=""
  ref=$(requested_ref "${1:-}")
  # A registry token on stdin (from Actions). Skipped for a manual run in a terminal.
  if [[ ! -t 0 ]]; then read -r -t 5 token || true; fi

  cd "$APP_DIR"
  check_env
  git fetch -q origin main
  sha=$(git rev-parse --verify -q "$ref^{commit}") || die "unknown commit: $ref"
  git merge-base --is-ancestor "$sha" origin/main || die "$sha is not on origin/main"
  log "Deploying ${sha:0:7}: $(git log -1 --format=%s "$sha")"

  owner=$(git remote get-url origin | sed -E 's#.*github\.com[:/]([^/]+)/.*#\1#' | tr '[:upper:]' '[:lower:]')
  images="${IMAGE_PREFIX:-ghcr.io/$owner/$NAME}"

  # Remember what runs now, to put it back if the new version fails.
  old_head=$(git rev-parse HEAD)
  cp -p "$ENV_FILE" "$ENV_FILE.before-deploy"

  [[ $(git rev-parse --abbrev-ref HEAD) == main ]] || git checkout -q main
  git reset -q --keep "$sha"
  set_env_var APP_IMAGE "$images-app:$sha"
  set_env_var WEB_IMAGE "$images-web:$sha"

  # A login of our own, deleted afterwards: AutoShield's deploys on this server log in and out
  # of the same registry, and the two must not disturb each other.
  registry_login=$(mktemp -d)
  trap 'rm -rf "$registry_login"' EXIT
  if [[ -n $token ]]; then
    printf '%s' "$token" | DOCKER_CONFIG="$registry_login" \
      docker login ghcr.io -u "$owner" --password-stdin >/dev/null 2>&1 || { put_back; die "registry login failed"; }
  fi
  log "Pulling the images"
  if ! DOCKER_CONFIG="$registry_login" compose pull --quiet app web; then
    put_back
    die "could not pull the images for ${sha:0:7} (nothing was changed)"
  fi

  if ! back_up_database; then
    put_back
    die "could not save the database (nothing was changed)"
  fi

  # On its own, before "up": that would stop the running version first.
  log "Updating the database"
  if ! compose run --rm -T migrate </dev/null; then
    put_back
    die "the database change of ${sha:0:7} failed; the running version was not touched"
  fi

  log "Replacing the containers"
  if compose up -d --no-build --remove-orphans && wait_for "$sha"; then
    rm -f "$ENV_FILE.before-deploy"
    # This project's unused images older than a week (a rollback can pull them again).
    docker image prune -af --filter "label=app=$NAME" --filter "until=168h" >/dev/null || true
    log "Deployed ${sha:0:7}"
    return 0
  fi

  printf 'ERROR: %s did not become ready in %ss; rolling back\n' "${sha:0:7}" "$READY_TIMEOUT" >&2
  compose logs migrate app web --tail 40 >&2 || true
  put_back
  local old_image
  old_image=$(sed -n 's/^APP_IMAGE=//p' "$ENV_FILE")
  if [[ -n $old_image ]]; then
    compose up -d --no-build --remove-orphans || true
    if wait_for "${old_image##*:}"; then
      log "Rolled back"
    else
      printf 'ERROR: the previous version is not ready either: the site is down\n' >&2
    fi
  else
    compose down # the first deploy: there is no earlier version to go back to
  fi
  exit 1
}

# One line: bash has read "exit" before main runs, so a deploy that replaces this file
# (git reset above) can't make bash continue with the new file's bytes.
main "$@"; exit
