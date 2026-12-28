#!/usr/bin/env bash
# Haalt de nieuwste versie van main op en herstart de agent als er iets veranderd is.
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"
git fetch -q origin main
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
  git reset -q --hard origin/main
  .venv/bin/pip install -q -e .
  systemctl restart personal-agent
  echo "Bijgewerkt naar $(git rev-parse --short HEAD)"
fi
