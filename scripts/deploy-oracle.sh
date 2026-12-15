#!/usr/bin/env bash
# One-shot CodeAnatomy setup for an Ubuntu server (written for Oracle Cloud Always Free, works on
# any Ubuntu 22.04/24.04 VPS). Run from the repository root on the server:
#
#     bash scripts/deploy-oracle.sh
#
# What it does (safe to re-run):
#   1. installs Docker if missing
#   2. opens ports 80/443 in the server's own firewall (Oracle's Ubuntu images block them)
#   3. creates .env (asks for your domain, email and optional LLM key; generates AUTH_SECRET)
#   4. checks that your domain points at this server
#   5. builds and starts CodeAnatomy with HTTPS (docker-compose.prod.yml + Caddy)
set -euo pipefail

cd "$(dirname "$0")/.."
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!!  %s\033[0m\n' "$*"; }
SUDO=""
[ "$(id -u)" -ne 0 ] && SUDO="sudo"

# --- 1. Docker ---------------------------------------------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  say "Installing Docker"
  curl -fsSL https://get.docker.com | $SUDO sh
  $SUDO usermod -aG docker "$USER" || true
fi
if ! docker info >/dev/null 2>&1; then
  # current shell isn't in the docker group yet: use sudo for this run
  [ -n "$SUDO" ] && COMPOSE=(sudo "${COMPOSE[@]}")
fi
if ! "${COMPOSE[@]}" version >/dev/null 2>&1; then
  echo "Docker Compose v2 is required (it ships with current Docker)." >&2
  exit 1
fi

# --- 2. Host firewall --------------------------------------------------------------------
say "Opening ports 80 and 443 in the host firewall"
for port in 80 443; do
  if ! $SUDO iptables -C INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null; then
    # insert near the top so it comes before Oracle's default REJECT rule
    $SUDO iptables -I INPUT 5 -p tcp --dport "$port" -m state --state NEW -j ACCEPT
  fi
done
if ! $SUDO iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null; then
  $SUDO iptables -I INPUT 5 -p udp --dport 443 -j ACCEPT   # HTTP/3
fi
if command -v netfilter-persistent >/dev/null 2>&1; then
  $SUDO netfilter-persistent save >/dev/null
else
  $SUDO apt-get update -qq && $SUDO DEBIAN_FRONTEND=noninteractive apt-get install -y -qq iptables-persistent >/dev/null
  $SUDO netfilter-persistent save >/dev/null
fi
warn "Also allow TCP 80 and 443 in Oracle Cloud: Networking > VCN > Security List > Ingress Rules (see docs/DEPLOY.md)."

# --- 3. .env -----------------------------------------------------------------------------
set_env() {  # set_env KEY VALUE  (adds or replaces KEY=VALUE in .env)
  if grep -q "^$1=" .env; then
    sed -i "s|^$1=.*|$1=$2|" .env
  else
    printf '%s=%s\n' "$1" "$2" >> .env
  fi
}
get_env() { grep -E "^$1=" .env 2>/dev/null | head -1 | cut -d= -f2- || true; }

if [ ! -f .env ]; then
  cp .env.example .env
fi
DOMAIN="$(get_env DOMAIN)"
if [ -z "$DOMAIN" ]; then
  read -rp "Your domain for CodeAnatomy (e.g. mycodeanatomy.duckdns.org): " DOMAIN
  set_env DOMAIN "$DOMAIN"
fi
if [ -z "$(get_env ACME_EMAIL)" ]; then
  read -rp "Email for HTTPS certificate notices: " email
  set_env ACME_EMAIL "$email"
fi
if [ -z "$(get_env AUTH_SECRET)" ]; then
  set_env AUTH_SECRET "$(openssl rand -hex 32)"
fi
set_env CORS_ORIGINS "https://$DOMAIN"
set_env APP_ENV production
if [ -z "$(get_env OPENAI_API_KEY)" ] && [ -z "$(get_env ANTHROPIC_API_KEY)" ]; then
  read -rp "OpenAI API key (optional, Enter to run in free offline mode): " key
  if [ -n "$key" ]; then
    set_env OPENAI_API_KEY "$key"
    warn "Visitors will spend your key. DAILY_TOKEN_BUDGET in .env caps tokens per visitor per day."
  fi
fi
chmod 600 .env

# --- 4. DNS check ------------------------------------------------------------------------
say "Checking that $DOMAIN points at this server"
public_ip="$(curl -fsS --max-time 5 https://api.ipify.org || true)"
dns_ip="$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}' || true)"
if [ -n "$public_ip" ] && [ "$public_ip" = "$dns_ip" ]; then
  echo "OK: $DOMAIN -> $public_ip"
else
  warn "$DOMAIN resolves to '${dns_ip:-nothing}', but this server's public IP is '${public_ip:-unknown}'."
  warn "HTTPS will only work once the domain points here (update DuckDNS / your DNS, then re-run)."
fi

# --- 5. Build and start ------------------------------------------------------------------
say "Building and starting CodeAnatomy (the first build takes 5-15 minutes)"
"${COMPOSE[@]}" up -d --build

say "Waiting for the app to become healthy"
for _ in $(seq 1 60); do
  if "${COMPOSE[@]}" ps --format '{{.Service}} {{.Health}}' 2>/dev/null | grep -q '^web healthy'; then
    break
  fi
  sleep 5
done
"${COMPOSE[@]}" ps

say "Done. Open https://$DOMAIN"
echo "Logs:    ${COMPOSE[*]} logs -f"
echo "Update:  git pull && ${COMPOSE[*]} up -d --build"
echo "Stop:    ${COMPOSE[*]} down"
