#!/usr/bin/env bash
# Installeert of herstelt de personal agent op een Ubuntu/Debian-server (bijv. een DigitalOcean Droplet).
# Draai als root vanuit de gekloonde repo:  bash /opt/personal-agent/deploy/install-server.sh
# Veilig om opnieuw te draaien: bestaande .env en data blijven staan.
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DATA_DIR=/var/lib/personal-agent
SERVICE=personal-agent
RUN_USER=agent

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mFOUT: %s\033[0m\n' "$*"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Draai dit als root."

say "Benodigde pakketten installeren"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git python3 python3-venv curl >/dev/null
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || fail "Python 3.11 of nieuwer nodig, gevonden: $(python3 --version). Stuur dit naar Claude."

say "Tailscale (privé-verbinding met je iPhone en Mac)"
if ! command -v tailscale >/dev/null; then
  curl -fsSL https://tailscale.com/install.sh | sh
fi
if ! tailscale ip -4 >/dev/null 2>&1; then
  echo "Open de link hieronder op je Mac en log in met hetzelfde Tailscale-account als op je iPhone."
  tailscale up
fi
TS_IP="$(tailscale ip -4 | head -1)"
[ -n "$TS_IP" ] || fail "Geen Tailscale-adres gevonden."

say "Gebruiker '$RUN_USER' en datamap"
id "$RUN_USER" >/dev/null 2>&1 || useradd --system --home-dir "$DATA_DIR" --shell /usr/sbin/nologin "$RUN_USER"
install -d -m 700 -o "$RUN_USER" -g "$RUN_USER" "$DATA_DIR"

say "Python-omgeving en de agent installeren"
[ -d "$APP_DIR/.venv" ] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -e "$APP_DIR"

ENV_FILE="$APP_DIR/.env"
if [ ! -s "$ENV_FILE" ]; then
  say "Je instellingen (.env)"
  echo "Er opent zo een editor. Plak daar de inhoud van de .env van je Mac."
  echo "Daarna: Control+O, Enter (opslaan) en Control+X (sluiten)."
  read -r -p "Druk op Enter om te beginnen... " _
  nano "$ENV_FILE"
fi
[ -s "$ENV_FILE" ] || fail ".env is leeg. Draai het script opnieuw."
# Serverinstellingen: data in de datamap, alleen bereikbaar via Tailscale.
sed -i -E '/^(DB_PATH|HEALTH_HOST|HEALTH_PORT)=/d' "$ENV_FILE"
printf 'DB_PATH=%s/agent.db\nHEALTH_HOST=%s\nHEALTH_PORT=8787\n' "$DATA_DIR" "$TS_IP" >> "$ENV_FILE"
chown root:"$RUN_USER" "$ENV_FILE"
chmod 640 "$ENV_FILE"

say "Automatisch starten (systemd)"
cat > /etc/systemd/system/$SERVICE.service <<UNIT
[Unit]
Description=Personal agent (Telegram-bot, health-ontvangst, dashboard)
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User=$RUN_USER
WorkingDirectory=$DATA_DIR
ExecStart=$APP_DIR/.venv/bin/personal-agent
Restart=always
RestartSec=10
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA_DIR
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT

say "Automatische updates na een merge op GitHub (elke 10 minuten)"
cat > /etc/systemd/system/$SERVICE-update.service <<UNIT
[Unit]
Description=Personal agent bijwerken vanaf GitHub

[Service]
Type=oneshot
ExecStart=/bin/bash $APP_DIR/deploy/update.sh
UNIT
cat > /etc/systemd/system/$SERVICE-update.timer <<UNIT
[Unit]
Description=Personal agent elke 10 minuten bijwerken

[Timer]
OnBootSec=5min
OnUnitActiveSec=10min

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now $SERVICE-update.timer >/dev/null
systemctl enable $SERVICE >/dev/null
systemctl restart $SERVICE
sleep 5

if systemctl is-active --quiet $SERVICE; then
  say "Klaar! De agent draait."
  echo "Health Auto Export URL:  http://$TS_IP:8787/health"
  echo "Dashboard:               http://$TS_IP:8787/"
  echo "Logboek bekijken:        journalctl -u $SERVICE -f"
  echo
  echo "Vergeet niet de agent op je Mac te stoppen (Control+C), er mag er maar één draaien."
else
  journalctl -u $SERVICE -n 30 --no-pager
  fail "De agent start niet. Stuur een screenshot van de regels hierboven naar Claude."
fi
