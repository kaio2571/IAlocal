#!/usr/bin/env bash
set -Eeuo pipefail
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ialocal-agent"
SERVICE_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/ialocal-agent.service"

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user disable --now ialocal-agent.service 2>/dev/null || true
  systemctl --user daemon-reload
fi
rm -f "$SERVICE_FILE"
rm -rf "$APP_DIR"
echo "IAlocal Agent removido. Nenhum modelo, dataset, cache ou arquivo pessoal foi apagado."
