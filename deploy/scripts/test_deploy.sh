#!/usr/bin/env bash
# Tests deploy.sh with real containers, on this computer or in GitHub Actions: first deploy, a database
# change, a version that crashes, a database change that fails, and going back. Needs only Docker and git.
# It has its own project name, ports, folder and registry, and removes them at the end. No AI is called.
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
WORK=$(mktemp -d)
REGISTRY=maar-deploy-test-registry
export COMPOSE_PROJECT_NAME=maar-deploy-test
export APP_PORT=18001 WEB_PORT=18081 REGISTRY_PORT=18500
export APP_DIR="$WORK/site" IMAGE_PREFIX="127.0.0.1:$REGISTRY_PORT/maar"
export APP_URL="http://127.0.0.1:$APP_PORT" WEB_URL="http://127.0.0.1:$WEB_PORT" READY_TIMEOUT=25

ok() { printf '\033[32mok\033[0m   %s\n' "$*"; }
fail() { printf '\033[31mFAIL\033[0m %s\n' "$*"; tail -40 "$WORK/log" 2>/dev/null; exit 1; }
check() { local what=$1; shift; if "$@"; then ok "$what"; else fail "$what"; fi; }

clean_up() {
  [[ ! -f $APP_DIR/backend/.env ]] || compose down --volumes --timeout 2 >/dev/null 2>&1 || true
  docker rm -f "$REGISTRY" >/dev/null 2>&1 || true
  docker images --format '{{.Repository}}:{{.Tag}}' | grep "^$IMAGE_PREFIX-" | xargs -r docker rmi -f >/dev/null || true
  rm -rf "$WORK"
}
trap clean_up EXIT

compose() { docker compose -f "$APP_DIR/deploy/docker-compose.yml" --env-file "$APP_DIR/backend/.env" "$@"; }
sql() { compose exec -T db psql -U research -d research -Atc "$1"; }
live() { [[ $(curl -fsS -m 5 "$APP_URL/api/health") == *"\"commit\":\"$1\""* ]]; }
deploy() { bash "$APP_DIR/deploy/scripts/deploy.sh" "$@" </dev/null >"$WORK/log" 2>&1; }
deploy_fails() { if deploy "$@"; then return 1; fi; }
app_container() { compose ps -q app; }
git_as_test() { git -C "$WORK/code" -c user.name=test -c user.email=test@localhost "$@"; }

# Commits what is in $WORK/code, builds its API image on top of the base and pushes both. Sets VERSION.
release() { # NAME [extra Dockerfile line]
  git_as_test add -A
  git_as_test commit -q --allow-empty -m "$1"
  git_as_test push -q origin main
  VERSION=$(git_as_test rev-parse HEAD)
  docker build -q -t "$IMAGE_PREFIX-app:$VERSION" -f - "$WORK/code/backend" >/dev/null <<END
FROM $IMAGE_PREFIX-app:base
COPY migrations migrations
ENV GIT_SHA=$VERSION
${2:-}
END
  docker tag "$IMAGE_PREFIX-web:base" "$IMAGE_PREFIX-web:$VERSION"
  docker push -q "$IMAGE_PREFIX-app:$VERSION" >/dev/null
  docker push -q "$IMAGE_PREFIX-web:$VERSION" >/dev/null
}

add_migration() { # NAME PARENT SQL
  cat >"$WORK/code/backend/migrations/versions/$1.py" <<END
from alembic import op

revision, down_revision, branch_labels, depends_on = "$1", "$2", None, None


def upgrade():
    op.execute("$3")
END
}

mkdir "$WORK/code"
git -C "$REPO" ls-files -co --exclude-standard -z | (cd "$REPO" && tar --null -T - --ignore-failed-read -cf -) | tar -xf - -C "$WORK/code"
git init -q --bare -b main "$WORK/origin.git"
git init -q -b main "$WORK/code"
git_as_test remote add origin "$WORK/origin.git"

echo "Building the images"
docker build -q -t "$IMAGE_PREFIX-app:base" "$WORK/code/backend" >/dev/null &
docker build -q -t "$IMAGE_PREFIX-web:base" "$WORK/code/frontend" >/dev/null &
wait -n && wait -n
docker run -d --name "$REGISTRY" -p "127.0.0.1:$REGISTRY_PORT:5000" registry:3 >/dev/null
for _ in $(seq 30); do curl -fsS "http://127.0.0.1:$REGISTRY_PORT/v2/" >/dev/null 2>&1 && break; sleep 0.5; done

release "first version" && FIRST=$VERSION
git clone -q "$WORK/origin.git" "$APP_DIR"
printf '%s\n' POSTGRES_PASSWORD=test SITE_URL=https://research.test SESSION_SECRET= GOOGLE_CLIENT_ID=test \
  OPENAI_API_KEY=test ANTHROPIC_API_KEY=test TAVILY_API_KEY=test >"$APP_DIR/backend/.env"

check "a missing setting stops the deploy" deploy_fails "$FIRST"
check "and it is named" grep -q "SESSION_SECRET" "$WORK/log"
sed -i "s/^SESSION_SECRET=.*/SESSION_SECRET=$(printf 'x%.0s' {1..32})/" "$APP_DIR/backend/.env"

check "first deploy" deploy "$FIRST"
check "the first version is live" live "$FIRST"
sql "insert into users (google_id, email, name, created_at) values ('1', 'a@test', 'Asha', now())" >/dev/null
HEAD_REVISION=$(sql "select version_num from alembic_version")

add_migration test_good "$HEAD_REVISION" "alter table users add column test_note text"
release "second version, changes the database" && SECOND=$VERSION
check "second deploy" deploy "$SECOND"
check "the second version is live" live "$SECOND"
check "the database was changed" [ "$(sql "select count(*) from information_schema.columns where column_name = 'test_note'")" = 1 ]
check "a backup was made first" [ "$(find "$APP_DIR/backups" -name '*.dump' -size +1k | wc -l)" = 1 ]
sql "delete from users" >/dev/null
compose exec -T db pg_restore -U research -d research --data-only -t users <"$(find "$APP_DIR/backups" -name '*.dump')"
check "the backup can be read back" [ "$(sql "select name from users")" = Asha ]

release "crashes at the start" 'CMD ["python", "-c", "raise SystemExit(1)"]' && BROKEN=$VERSION
check "a version that crashes fails to deploy" deploy_fails "$BROKEN"
check "and the second version is back" live "$SECOND"

RUNNING=$(app_container)
add_migration test_bad test_good "alter table no_such_table add column x text"
release "its database change fails" && BAD_CHANGE=$VERSION
check "a database change that fails stops the deploy" deploy_fails "$BAD_CHANGE"
check "the second version still works" live "$SECOND"
check "and was never stopped" [ "$(app_container)" = "$RUNNING" ]

check "going back to the first version" deploy "$FIRST"
check "it works with the newer database" live "$FIRST"
check "and the data is still there" [ "$(sql "select name from users")" = Asha ]

git_as_test checkout -q -b not-main && git_as_test commit -q --allow-empty -m "not on main"
git_as_test push -q origin not-main && git -C "$APP_DIR" fetch -q origin not-main
check "a commit outside main is refused" deploy_fails "$(git_as_test rev-parse HEAD)"
export SSH_ORIGINAL_COMMAND="cat backend/.env"
check "the deploy key can run nothing else" deploy_fails
unset SSH_ORIGINAL_COMMAND
check "the first version is still live" live "$FIRST"
echo "All good"
