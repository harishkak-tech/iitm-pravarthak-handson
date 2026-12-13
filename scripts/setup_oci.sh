#!/usr/bin/env bash
# Run as opc from the checkout on Oracle Linux 9.
set -Eeuo pipefail
trap 'echo "Setup stopped at line $LINENO. Fix the error and rerun this script." >&2' ERR
cd -- "${RAG_HOME:-$(dirname "${BASH_SOURCE[0]}")/..}"
root=$(pwd -P)
domain=rag-assistant-hkakarap.duckdns.org
service=rag-assistant
conf=/etc/nginx/conf.d/rag-assistant.conf
cert=/opt/rag-certbot/bin/certbot
webroot=/var/www/rag-acme
fail() { echo "$*" >&2; exit 1; }
[[ $(id -un) == opc ]] || fail "Run as opc, without sudo. The script uses sudo when needed."
[[ -x .venv312/bin/python && -f api/main.py && -f .env && -r .env ]] || fail "Check .venv312, api/main.py and readable .env in $root."
# Test with only the file-based settings available after reboot.
env -i HOME="$HOME" PATH="$PATH" RAG_HOME="$root" .venv312/bin/python - <<'PY'
from dotenv import load_dotenv
load_dotenv(".env")
from api.main import app
PY
if [[ ! -s frontend/dist/index.html ]]; then
    (cd frontend && npm ci && npm run build)
fi
email=${1:-}
if [[ -z $email ]]; then read -rp "Let's Encrypt contact email: " email; fi
[[ $email == ?*@?*.?* ]] || fail "Enter a valid email."
sudo -v
# Start the packaged launcher under systemd, then run the venv as opc.
# Check the same execution context before replacing the running service.
launcher=(/usr/bin/env "$root/.venv312/bin/python")
probe="rag-preflight-$$"
if ! sudo systemd-run --unit="$probe" --wait --pipe --collect \
    --uid=opc --working-directory="$root" --setenv="RAG_HOME=$root" \
    "${launcher[@]}" -c 'from dotenv import load_dotenv; load_dotenv(".env"); import uvicorn; from api.main import app'; then
    sudo journalctl -u "$probe" -n 15 --no-pager || true
    fail "Service preflight failed. Check sudo ausearch -m AVC -ts recent and the permissions on $root/.venv312/bin/python."
fi
sudo dnf install -y nginx policycoreutils python3.12
sudo systemctl is-active --quiet firewalld || fail "Expected firewalld to be active."
if [[ $(getenforce) != Disabled ]]; then
    sudo setsebool -P httpd_can_network_connect on
fi
if ! sudo test -x "$cert"; then
    sudo python3.12 -m venv /opt/rag-certbot
    sudo /opt/rag-certbot/bin/python -m pip install --upgrade pip certbot
fi
sudo mkdir -p "$webroot/.well-known/acme-challenge"
sudo restorecon -RF "$webroot"

# Back up existing configuration once.
backup() {
    if sudo test -f "$1" && ! sudo test -e "$1.before-rag"; then
        sudo cp -p "$1" "$1.before-rag"
    fi
}
unit=/etc/systemd/system/$service.service
backup "$unit"
backup "$conf"
sudo tee "$unit" >/dev/null <<EOF
[Unit]
Description=RAG Assistant API and React UI
Wants=network-online.target
After=network-online.target

[Service]
User=opc
WorkingDirectory=$root
Environment="RAG_HOME=$root"
Environment=PYTHONUNBUFFERED=1
# Load .env as opc so the system manager need not read user_home_t files.
ExecStart=/usr/bin/env "$root/.venv312/bin/python" -m uvicorn api.main:app --env-file .env --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
if ! sudo systemctl is-active --quiet "$service"; then
    pid=$(sudo ss -H -ltnp 'sport = :8000' | sed -nE 's/.*pid=([0-9]+).*/\1/p')
    if [[ -n $pid ]]; then
        [[ $pid =~ ^[0-9]+$ && $(readlink -f "/proc/$pid/cwd") == "$root" &&
           $(ps -o user= -p "$pid") == opc &&
           $(ps -o args= -p "$pid") == *" -m uvicorn api.main:app --host 127.0.0.1 --port 8000" ]] ||
           fail "Another process owns port 8000. Inspect it before proceeding."
        echo "Handing the existing Uvicorn process ($pid) over to systemd."
        kill -TERM "$pid"
        for i in {1..30}; do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
    fi
fi
sudo systemctl enable "$service"
if sudo systemctl is-failed --quiet "$service"; then
    sudo systemctl reset-failed "$service"
fi
sudo systemctl restart "$service"
for i in {1..60}; do
    if curl -fsS --max-time 3 http://127.0.0.1:8000/health >/dev/null 2>&1; then break; fi
    if [[ $(sudo systemctl show "$service" -p ExecMainStatus --value) == 203 ]]; then
        sudo systemctl stop "$service"
        sudo journalctl -u "$service" -n 12 --no-pager
        fail "systemd could not execute the service. Check sudo ausearch -m AVC -ts recent."
    fi
    sleep 2
done
curl -fsS --max-time 5 http://127.0.0.1:8000/health || {
    sudo journalctl -u "$service" -n 25 --no-pager
    fail "FastAPI health check failed."
}
curl -fsS --max-time 10 http://127.0.0.1:8000/ >/dev/null || fail "React UI unavailable."

write_config() {
    {
        cat <<EOF
server {
    listen 80;
    server_name $domain;
    location ^~ /.well-known/acme-challenge/ { root $webroot; }
    location / { return 301 https://$domain\$request_uri; }
}
EOF
        if sudo test -s "/etc/letsencrypt/live/$domain/fullchain.pem"; then
            cat <<EOF
server {
    listen 443 ssl;
    server_name $domain;
    ssl_certificate /etc/letsencrypt/live/$domain/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$domain/privkey.pem;
    client_max_body_size 50M;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_buffering off;
    }
}
EOF
        fi
    } | sudo tee "$conf" >/dev/null
    sudo nginx -t
    sudo systemctl enable --now nginx
    sudo systemctl reload nginx
}
write_config
for protocol in http https; do
    sudo firewall-cmd --zone=public --permanent --add-service="$protocol"
    sudo firewall-cmd --zone=public --add-service="$protocol"
done
echo "Let's Encrypt needs public TCP port 80. Complete its terms prompt if asked."
sudo "$cert" certonly --webroot -w "$webroot" -d "$domain" --cert-name "$domain" \
    --email "$email" --keep-until-expiring || fail "Check public DNS and OCI ingress on TCP 80, then rerun."
write_config
sudo tee /etc/systemd/system/rag-cert-renew.service >/dev/null <<EOF
[Unit]
Description=Renew RAG TLS certificate
[Service]
Type=oneshot
ExecStart=$cert renew --cert-name $domain --webroot -w $webroot --deploy-hook "systemctl reload nginx"
EOF
sudo tee /etc/systemd/system/rag-cert-renew.timer >/dev/null <<'EOF'
[Unit]
Description=Check RAG certificate twice a day
[Timer]
OnCalendar=*-*-* 00,12:00:00
RandomizedDelaySec=3600
Persistent=true
[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now rag-cert-renew.timer
curl -fsS --resolve "$domain:443:127.0.0.1" "https://$domain/health"
curl -fsS --resolve "$domain:443:127.0.0.1" "https://$domain/" >/dev/null
echo
echo "Local HTTPS checks passed. Test https://$domain/ from your laptop."
