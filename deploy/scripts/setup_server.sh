#!/usr/bin/env bash
# Add Multi Agent AI Research to the server that already runs AutoShield. AutoShield's own
# setup_ec2.sh installed Docker, Nginx, certbot and swap; this script only adds this project's
# files next to it and never changes AutoShield's. Full guide: docs/DEPLOYMENT.md
#
# First run (on the server), with a domain that already points at it:
#   curl -fsSL https://raw.githubusercontent.com/<user>/multi-agent-research/main/deploy/scripts/setup_server.sh \
#     | sudo SITE_HOST=<name>.duckdns.org bash -s -- https://github.com/<user>/multi-agent-research.git
#
# Safe to re-run, for example after changing a file in deploy/nginx:
#   sudo bash /opt/multi-agent-research/deploy/scripts/setup_server.sh
#
# What it does:
#   1. clones the repo to /opt/multi-agent-research (or pulls it)
#   2. creates backend/.env with random secrets (never overwrites it)
#   3. gets a Let's Encrypt certificate and installs the Nginx site for SITE_HOST only
# It doesn't build or start the app: deploy.sh does, with the images built by GitHub Actions.
set -euo pipefail

NAME=multi-agent-research
APP_DIR="${APP_DIR:-/opt/$NAME}"
DEPLOY_USER="${SUDO_USER:-ubuntu}"
[[ $DEPLOY_USER == root ]] && DEPLOY_USER=ubuntu
ENV_FILE="$APP_DIR/backend/.env"
SITE="/etc/nginx/sites-available/$NAME"
SITE_LINK="/etc/nginx/sites-enabled/$NAME"
ACME_ROOT=/var/www/certbot

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
as_user() { sudo -u "$DEPLOY_USER" -H "$@"; }
env_value() { sed -n "s/^$1=//p" "$ENV_FILE" | tail -1; }

preflight() {
  [[ $EUID -eq 0 ]] || die "run it with sudo"
  id "$DEPLOY_USER" >/dev/null 2>&1 || die "user $DEPLOY_USER does not exist"
  local tool
  for tool in docker nginx certbot git curl openssl; do
    command -v "$tool" >/dev/null || die "$tool is missing: run AutoShield's setup_ec2.sh first"
  done
  # A config that is already broken would make every check below fail for the wrong reason.
  nginx -t 2>/dev/null || die "the current Nginx config is broken: fix it first (sudo nginx -t)"
  [[ -n $REPO_URL || -d $APP_DIR/.git ]] || die "usage: sudo SITE_HOST=<domain> bash setup_server.sh <repo-url>"
}

fetch_code() {
  if [[ -d $APP_DIR/.git ]]; then
    log "Updating $APP_DIR"
    as_user git -C "$APP_DIR" pull -q --ff-only origin main
  else
    log "Cloning $REPO_URL into $APP_DIR"
    install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$APP_DIR"
    as_user git clone -q --branch main "$REPO_URL" "$APP_DIR"
  fi
}

create_env() {
  if [[ -f $ENV_FILE ]]; then
    log "Keeping the existing backend/.env"
    [[ -n ${SITE_HOST:-} ]] || SITE_HOST=$(env_value SITE_URL | sed 's#^https://##')
  fi
  [[ ${SITE_HOST:-} =~ ^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$ ]] ||
    die "SITE_HOST must be a bare host name: sudo SITE_HOST=my-research.duckdns.org bash $0"
  if [[ -f $ENV_FILE ]]; then
    sed -i "s|^SITE_URL=.*|SITE_URL=https://$SITE_HOST|" "$ENV_FILE"
  else
    log "Creating backend/.env with random secrets"
    install -m 600 /dev/null "$ENV_FILE" # private before anything is written to it
    cat >"$ENV_FILE" <<END
# Made by setup_server.sh. After a change: bash $APP_DIR/deploy/scripts/deploy.sh
SITE_URL=https://$SITE_HOST
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SESSION_SECRET=$(openssl rand -hex 32)

# Fill these in
GOOGLE_CLIENT_ID=
CONTACT_EMAIL=
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
TAVILY_API_KEY=

# Optional
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=multi-agent-research
END
  fi
  chown "$DEPLOY_USER:$DEPLOY_USER" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

# Install the site from the given templates. A config Nginx rejects is taken out again: left in
# place it would stop Nginx, and AutoShield with it, at the next restart.
install_site() {
  local previous="" template
  if [[ -f $SITE ]]; then previous=$(mktemp) && cp "$SITE" "$previous"; fi
  for template in "$@"; do
    sed "s/__DOMAIN__/$SITE_HOST/g" "$APP_DIR/deploy/nginx/$template"
  done >"$SITE"
  chmod 0644 "$SITE"
  ln -sf "$SITE" "$SITE_LINK"
  if ! nginx -t; then
    if [[ -n $previous ]]; then cat "$previous" >"$SITE"; else rm -f "$SITE_LINK" "$SITE"; fi
    die "Nginx rejected the new site, so it was taken out again; AutoShield is not affected"
  fi
  [[ -z $previous ]] || rm -f "$previous"
  systemctl reload nginx
}

get_certificate() {
  local resolved ip token
  resolved=$(getent ahostsv4 "$SITE_HOST" | awk 'NR == 1 { print $1 }') || true
  # EC2 instance metadata (IMDSv2). Empty when unavailable.
  token=$(curl -fsS -m 2 -X PUT http://169.254.169.254/latest/api/token \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 60" 2>/dev/null) || true
  ip=$(curl -fsS -m 2 -H "X-aws-ec2-metadata-token: ${token:-}" \
    http://169.254.169.254/latest/meta-data/public-ipv4 2>/dev/null) || true
  [[ -n $resolved ]] || die "$SITE_HOST does not resolve yet: point it at ${ip:-the Elastic IP} and retry"
  [[ -z $ip || $resolved == "$ip" ]] ||
    die "$SITE_HOST points at $resolved, but this server is $ip: fix the DNS record and retry"
  log "Getting a Let's Encrypt certificate for $SITE_HOST"
  certbot certonly --webroot -w "$ACME_ROOT" -d "$SITE_HOST" --non-interactive --agree-tos \
    --register-unsafely-without-email --deploy-hook "systemctl reload nginx"
}

install_nginx() {
  log "Installing the Nginx site for $SITE_HOST"
  install -d -m 0755 "$ACME_ROOT"
  if [[ ! -f /etc/letsencrypt/live/$SITE_HOST/fullchain.pem ]]; then
    install_site site-http.conf # answers the certificate check
    get_certificate
  fi
  install_site site-http.conf site-https.conf
}

next_steps() {
  local key missing=()
  for key in OPENAI_API_KEY ANTHROPIC_API_KEY TAVILY_API_KEY GOOGLE_CLIENT_ID CONTACT_EMAIL; do
    [[ -n $(env_value "$key") ]] || missing+=("$key")
  done
  if ((${#missing[@]})); then
    log "Fill in backend/.env before the first deploy: ${missing[*]}"
    echo "  nano $ENV_FILE"
  fi
  if [[ -n $(env_value APP_IMAGE) ]]; then
    log "Done. Restart the app if you changed backend/.env: bash $APP_DIR/deploy/scripts/deploy.sh"
  else
    log "Done. Now deploy from GitHub: Actions -> Deploy -> Run workflow"
  fi
}

main() {
  REPO_URL="${1:-}"
  preflight
  fetch_code
  create_env
  install_nginx
  next_steps
}

# Wrapped in main so bash reads the whole file before running: a re-run pulls new code,
# which may replace this very script mid-run.
main "$@"; exit
