#!/usr/bin/env bash
set -Eeuo pipefail
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ialocal-agent"
SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE_FILE="$SERVICE_DIR/ialocal-agent.service"
COMFYUI_SERVICE="$SERVICE_DIR/ialocal-comfyui.service"
COMFYUI_MARKER="# Managed by IAlocal ComfyUI Runtime. Do not edit this unit directly."
SD_CPP_SERVICE="$SERVICE_DIR/ialocal-sd-cpp.service"
SD_CPP_BUILD_SERVICE="$SERVICE_DIR/ialocal-sd-cpp-build.service"
SD_CPP_MARKER="# Managed by IAlocal stable-diffusion.cpp Runtime. Do not edit directly."
SD_CPP_BUILD_MARKER="# Managed by IAlocal stable-diffusion.cpp Builder. Do not edit directly."

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user disable --now ialocal-agent.service 2>/dev/null || true
  if [[ -f "$COMFYUI_SERVICE" && ! -L "$COMFYUI_SERVICE" ]] && [[ "$(head -n 1 "$COMFYUI_SERVICE" 2>/dev/null || true)" == "$COMFYUI_MARKER" ]]; then
    systemctl --user disable --now ialocal-comfyui.service 2>/dev/null || true
    rm -f "$COMFYUI_SERVICE"
  fi
  if [[ -f "$SD_CPP_SERVICE" && ! -L "$SD_CPP_SERVICE" ]] && [[ "$(head -n 1 "$SD_CPP_SERVICE" 2>/dev/null || true)" == "$SD_CPP_MARKER" ]]; then
    systemctl --user disable --now ialocal-sd-cpp.service 2>/dev/null || true
    rm -f "$SD_CPP_SERVICE"
  fi
  if [[ -f "$SD_CPP_BUILD_SERVICE" && ! -L "$SD_CPP_BUILD_SERVICE" ]] && [[ "$(head -n 1 "$SD_CPP_BUILD_SERVICE" 2>/dev/null || true)" == "$SD_CPP_BUILD_MARKER" ]]; then
    systemctl --user stop ialocal-sd-cpp-build.service 2>/dev/null || true
    systemctl --user reset-failed ialocal-sd-cpp-build.service 2>/dev/null || true
    rm -f "$SD_CPP_BUILD_SERVICE"
  fi
  systemctl --user daemon-reload
fi
rm -f "$SERVICE_FILE"
rm -rf "$APP_DIR"
echo "IAlocal Agent removido. Nenhum modelo, dataset, cache ou arquivo pessoal foi apagado."
