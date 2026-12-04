#!/usr/bin/env bash
set -Eeuo pipefail
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ialocal-agent"
SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE_FILE="$SERVICE_DIR/ialocal-agent.service"
COMFYUI_SERVICE="$SERVICE_DIR/ialocal-comfyui.service"
COMFYUI_MARKER="# Managed by IAlocal ComfyUI Runtime. Do not edit this unit directly."

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user disable --now ialocal-agent.service 2>/dev/null || true
  if [[ -f "$COMFYUI_SERVICE" && ! -L "$COMFYUI_SERVICE" ]] && [[ "$(head -n 1 "$COMFYUI_SERVICE" 2>/dev/null || true)" == "$COMFYUI_MARKER" ]]; then
    systemctl --user disable --now ialocal-comfyui.service 2>/dev/null || true
    rm -f "$COMFYUI_SERVICE"
  fi
  systemctl --user daemon-reload
fi
rm -f "$SERVICE_FILE"
rm -rf "$APP_DIR"
echo "IAlocal Agent removido. Nenhum modelo, dataset, cache ou arquivo pessoal foi apagado."
