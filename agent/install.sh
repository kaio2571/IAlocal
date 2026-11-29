#!/usr/bin/env bash
set -Eeuo pipefail

REPO_RAW="https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ialocal-agent"
SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE_FILE="$SERVICE_DIR/ialocal-agent.service"
AGENT_FILE="$APP_DIR/ialocal_agent.py"

printf '\n IAlocal Agent — instalador Linux\n\n'

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "[ERRO] Esta versão inicial oferece suporte a Linux. Windows e macOS ainda não estão disponíveis."
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERRO] Python 3 não foi encontrado. Instale Python 3.10 ou superior e execute novamente."
  exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "[ERRO] É necessário Python 3.10 ou superior."
  exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "[ERRO] curl não foi encontrado. Instale curl e execute novamente."
  exit 1
fi

if ! command -v systemctl >/dev/null 2>&1 || ! systemctl --user show-environment >/dev/null 2>&1; then
  echo "[ERRO] O gerenciador systemd do usuário não está disponível nesta sessão."
  echo "Esta versão do instalador requer uma distribuição Linux com systemd."
  exit 1
fi

mkdir -p "$APP_DIR" "$SERVICE_DIR"
TMP_FILE="$(mktemp "$APP_DIR/agent.XXXXXX")"
trap 'rm -f "$TMP_FILE"' EXIT

curl --fail --silent --show-error --location \
  --proto '=https' --tlsv1.2 \
  "$REPO_RAW/ialocal_agent.py" -o "$TMP_FILE"

python3 -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$TMP_FILE"
install -m 0644 "$TMP_FILE" "$AGENT_FILE"

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=IAlocal local AI inventory agent
After=default.target

[Service]
Type=simple
ExecStart=$(command -v python3) $AGENT_FILE --serve
Restart=on-failure
RestartSec=3
Environment=PYTHONDONTWRITEBYTECODE=1
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
# Write access is limited to recognized model stores; inventory paths remain read-only.
ReadWritePaths=-/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
UMask=0077

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable ialocal-agent.service
if systemctl --user is-active --quiet ialocal-agent.service; then
  systemctl --user restart ialocal-agent.service
else
  systemctl --user start ialocal-agent.service
fi
sleep 1
if ! systemctl --user is-active --quiet ialocal-agent.service; then
  echo "[ERRO] O agente não iniciou. Diagnóstico:"
  systemctl --user status ialocal-agent.service --no-pager || true
  journalctl --user -u ialocal-agent.service -n 40 --no-pager || true
  exit 1
fi

printf '\n[OK] IAlocal Agent instalado e ativo.\n'
printf 'Endpoint local: http://127.0.0.1:47653/health\n'
printf 'Site autorizado: https://kaio2571.github.io\n'
printf '\nAbra o site, clique em “Examinar meu computador” e permita o acesso à rede local se o navegador perguntar.\n'
printf 'Logs: journalctl --user -u ialocal-agent.service -f\n'
printf 'Desinstalação: consulte agent/README.md no repositório.\n\n'
