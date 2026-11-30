#!/usr/bin/env bash
set -Eeuo pipefail

AGENT_SOURCE_REF="${IALOCAL_AGENT_SOURCE_REF:-main}"
REPO_RAW="https://raw.githubusercontent.com/kaio2571/IAlocal/${AGENT_SOURCE_REF}/agent"
OLLAMA_INSTALL_URL="https://ollama.com/install.sh"
DATA_BASE="$(printenv XDG_DATA_HOME 2>/dev/null || true)"
CONFIG_BASE="$(printenv XDG_CONFIG_HOME 2>/dev/null || true)"
[[ -n "$DATA_BASE" ]] || DATA_BASE="$HOME/.local/share"
[[ -n "$CONFIG_BASE" ]] || CONFIG_BASE="$HOME/.config"
APP_DIR="$DATA_BASE/ialocal-agent"
SERVICE_DIR="$CONFIG_BASE/systemd/user"
AGENT_SERVICE="$SERVICE_DIR/ialocal-agent.service"
OLLAMA_USER_SERVICE="$SERVICE_DIR/ollama.service"
AGENT_FILE="$APP_DIR/ialocal_agent.py"

log() { printf '\n[IAlocal] %s\n' "$*"; }
fail() { printf '\n[ERRO] %s\n' "$*" >&2; exit 1; }
EXPECTED_AGENT_VERSION="0.16.0"
REQUESTED_AI_ROOT="$(printenv IALOCAL_AI_ROOT 2>/dev/null || true)"
if [[ -n "$REQUESTED_AI_ROOT" ]]; then
  [[ "$REQUESTED_AI_ROOT" == /* ]] || fail "IALOCAL_AI_ROOT precisa ser um caminho absoluto."
  AI_ROOT="$REQUESTED_AI_ROOT"
elif [[ -d "/mnt/AILocal" && -w "/mnt/AILocal" ]]; then
  AI_ROOT="/mnt/AILocal/AI"
else
  AI_ROOT="$DATA_BASE/ialocal/AI"
fi
mkdir -p "$AI_ROOT" || fail "Não foi possível criar o diretório principal de IA: $AI_ROOT"
[[ -w "$AI_ROOT" ]] || fail "O diretório de IA não permite escrita: $AI_ROOT"
case "$AI_ROOT" in *'"'*|*\\*) fail "IALOCAL_AI_ROOT contém aspas ou barras invertidas não suportadas." ;; esac
SSD_MODEL_DIR="$AI_ROOT/Executors/Ollama/models"
REQUESTED_MODEL_DIR="$(printenv OLLAMA_MODELS 2>/dev/null || true)"


printf '\n IAlocal — instalador Linux\n\n'

[[ "$(uname -s)" == "Linux" ]] || fail "Esta versão oferece suporte a Linux."
command -v python3 >/dev/null 2>&1 || fail "Python 3.10 ou superior é necessário."
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' || fail "Python 3.10 ou superior é necessário."
command -v curl >/dev/null 2>&1 || fail "curl não foi encontrado."
command -v systemctl >/dev/null 2>&1 || fail "systemd não foi encontrado."
systemctl --user show-environment >/dev/null 2>&1 || fail "O gerenciador systemd do usuário não está disponível nesta sessão."
[[ "$AGENT_SOURCE_REF" =~ ^[A-Za-z0-9._/-]+$ && "$AGENT_SOURCE_REF" != *..* && "$AGENT_SOURCE_REF" != /* ]] || fail "IALOCAL_AGENT_SOURCE_REF inválida."

# Install Ollama from its official installer only when the executable is absent.
# The official installer may request administrator authorization and may create
# a system-wide service. That service is detected and preserved below.
if ! command -v ollama >/dev/null 2>&1; then
  log "Ollama não encontrado. Baixando o instalador oficial."
  OLLAMA_TMP="$(mktemp)"
  trap 'rm -f "$OLLAMA_TMP"' EXIT
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$OLLAMA_INSTALL_URL" -o "$OLLAMA_TMP"
  bash "$OLLAMA_TMP"
  rm -f "$OLLAMA_TMP"
  trap - EXIT
fi

OLLAMA_BIN="$(command -v ollama || true)"
[[ -n "$OLLAMA_BIN" && -x "$OLLAMA_BIN" ]] || fail "O executável Ollama não foi encontrado após a instalação."

SYSTEM_LOAD="$(systemctl show ollama.service --property=LoadState --value 2>/dev/null || true)"
USER_LOAD="$(systemctl --user show ollama.service --property=LoadState --value 2>/dev/null || true)"
OLLAMA_MANAGER=""

if [[ -n "$SYSTEM_LOAD" && "$SYSTEM_LOAD" != "not-found" ]]; then
  OLLAMA_MANAGER="system"
  MODEL_DIR="gerenciado pelo sistema"
  if ! systemctl is-active --quiet ollama.service; then
    log "O serviço global do Ollama existe, mas está parado."
    if command -v sudo >/dev/null 2>&1 && sudo -v; then
      sudo systemctl enable --now ollama.service || fail "Não foi possível iniciar o serviço global do Ollama."
    else
      fail "O serviço global existe, mas está parado. Execute: sudo systemctl enable --now ollama.service"
    fi
  fi
elif [[ -n "$USER_LOAD" && "$USER_LOAD" != "not-found" ]]; then
  OLLAMA_MANAGER="user-existing"
  MODEL_DIR="configuração existente"
else
  OLLAMA_MANAGER="user-new"
fi

if [[ "$OLLAMA_MANAGER" == "user-new" ]]; then
  # Prefer an explicitly configured store, then a populated IAlocal SSD store.
  # Otherwise keep the user's current Ollama store to avoid moving any weights.
  if [[ -n "$REQUESTED_MODEL_DIR" ]]; then
    MODEL_DIR="$REQUESTED_MODEL_DIR"
  elif [[ -d "$SSD_MODEL_DIR/manifests" ]] && find "$SSD_MODEL_DIR/manifests" -type f -print -quit 2>/dev/null | grep -q .; then
    MODEL_DIR="$SSD_MODEL_DIR"
  elif [[ -d "$HOME/.ollama/models" ]]; then
    MODEL_DIR="$HOME/.ollama/models"
  else
    MODEL_DIR="$DATA_BASE/ollama/models"
  fi

  case "$MODEL_DIR" in
    *'"'*|*\\*) fail "O caminho dos modelos contém aspas ou barras invertidas não suportadas pelo instalador." ;;
  esac

  mkdir -p "$MODEL_DIR" "$HOME/.ollama" "$SERVICE_DIR"
  cat > "$OLLAMA_USER_SERVICE" <<EOF
[Unit]
Description=Ollama Local Runtime (IAlocal)
After=default.target

[Service]
Type=simple
ExecStart=$OLLAMA_BIN serve
Environment="OLLAMA_MODELS=$MODEL_DIR"
Restart=on-failure
RestartSec=4
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ProtectHome=read-only
ReadWritePaths="$MODEL_DIR" "$HOME/.ollama"
RestrictSUIDSGID=yes
UMask=0077

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
elif [[ "$OLLAMA_MANAGER" == "user-existing" ]]; then
  log "Preservando a unidade ollama.service existente no systemd do usuário."
fi

if [[ "$OLLAMA_MANAGER" == user* ]]; then
  systemctl --user enable ollama.service
  # Never stop or restart a runtime that is already answering requests.
  if curl --silent --fail --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    log "Ollama já está respondendo. O processo atual será preservado."
  else
    systemctl --user start ollama.service || {
      systemctl --user status ollama.service --no-pager || true
      journalctl --user -u ollama.service -n 35 --no-pager || true
      fail "O serviço do Ollama não iniciou."
    }
  fi
fi

# Create the shared workspace without moving or deleting any existing model weights.
log "Preparando a organização local de IA em $AI_ROOT."
mkdir -p \
  "$AI_ROOT/Backups" \
  "$AI_ROOT/Caches/HuggingFace" \
  "$AI_ROOT/Catalog" \
  "$AI_ROOT/Datasets" \
  "$AI_ROOT/Embeddings" \
  "$AI_ROOT/Environments" \
  "$AI_ROOT/Executors/Ollama/models" \
  "$AI_ROOT/Executors/Ollama/config" \
  "$AI_ROOT/Executors/Ollama/logs" \
  "$AI_ROOT/FineTuning" \
  "$AI_ROOT/Logs" \
  "$AI_ROOT/Memory/AI-Memory" \
  "$AI_ROOT/Providers" || fail "Não foi possível criar a estrutura de diretórios."

log "Instalando o IAlocal Agent."
mkdir -p "$APP_DIR" "$SERVICE_DIR"
TMP_AGENT="$(mktemp "$APP_DIR/agent.XXXXXX")"
trap 'rm -f "$TMP_AGENT"' EXIT
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/ialocal_agent.py?cache=$(date +%s)" -o "$TMP_AGENT"
python3 -c 'import ast,re,sys; source=open(sys.argv[1],encoding="utf-8").read(); ast.parse(source); match=re.search(r"^VERSION = \"([^\"]+)\"$",source,re.M); actual=match.group(1) if match else "unknown"; expected=sys.argv[2]; sys.exit(0 if actual==expected else (print("Versão baixada ("+actual+") diferente da esperada ("+expected+"); instalação cancelada.",file=sys.stderr) or 1))' "$TMP_AGENT" "$EXPECTED_AGENT_VERSION"
install -m 0644 "$TMP_AGENT" "$AGENT_FILE"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/dependency_manager.py?cache=$(date +%s)" -o "$APP_DIR/dependency_manager.py"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$APP_DIR/dependency_manager.py"
for module in generation_guard.py artifact_validator.py gpu_power.py model_organization.py; do
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/$module?cache=$(date +%s)" -o "$APP_DIR/$module"
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$APP_DIR/$module"
done
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/configure-gpu-power-permissions.sh?cache=$(date +%s)" -o "$APP_DIR/configure-gpu-power-permissions.sh"
chmod 0755 "$APP_DIR/configure-gpu-power-permissions.sh"
# Register installed Ollama models as provider/family metadata, never moving weights.
if [[ "$MODEL_DIR" == /* && "$MODEL_DIR" != "gerenciado pelo sistema" && "$MODEL_DIR" != "configuração existente" ]]; then
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama --weights-root "$MODEL_DIR" || log "Aviso: não foi possível catalogar todos os modelos existentes."
else
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama || log "Aviso: não foi possível catalogar todos os modelos existentes."
fi

cat > "$AGENT_SERVICE" <<EOF
[Unit]
Description=IAlocal local computer and runtime agent
After=default.target

[Service]
Type=simple
ExecStart=$(command -v python3) $AGENT_FILE --serve
Restart=on-failure
RestartSec=3
Environment=PYTHONDONTWRITEBYTECODE=1
Environment="IALOCAL_AI_ROOT=$AI_ROOT"
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
RuntimeDirectory=ialocal-agent
RuntimeDirectoryMode=0700
ReadWritePaths="$AI_ROOT/Providers" "$AI_ROOT/Catalog" -/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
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
systemctl --user is-active --quiet ialocal-agent.service || {
  systemctl --user status ialocal-agent.service --no-pager || true
  journalctl --user -u ialocal-agent.service -n 40 --no-pager || true
  fail "O IAlocal Agent não iniciou."
}

printf '\n[OK] IAlocal preparado.\n'
printf 'Ollama: %s\n' "$OLLAMA_BIN"
printf 'Gerenciador Ollama: %s\n' "$OLLAMA_MANAGER"
printf 'Workspace de IA: %s\n' "$AI_ROOT"
printf 'Armazenamento de modelos: %s\n' "$MODEL_DIR"
printf 'Agent: systemctl --user status ialocal-agent.service\n'
printf '\nAbra https://kaio2571.github.io/IAlocal/pages/setup.html para verificar e controlar o ambiente.\n'
\n'*) fail "IALOCAL_AI_ROOT contém caracteres não suportados." ;; esac
SSD_MODEL_DIR="$AI_ROOT/Executors/Ollama/models"
REQUESTED_MODEL_DIR="$(printenv OLLAMA_MODELS 2>/dev/null || true)"


printf '\n IAlocal — instalador Linux\n\n'

[[ "$(uname -s)" == "Linux" ]] || fail "Esta versão oferece suporte a Linux."
command -v python3 >/dev/null 2>&1 || fail "Python 3.10 ou superior é necessário."
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' || fail "Python 3.10 ou superior é necessário."
command -v curl >/dev/null 2>&1 || fail "curl não foi encontrado."
command -v systemctl >/dev/null 2>&1 || fail "systemd não foi encontrado."
systemctl --user show-environment >/dev/null 2>&1 || fail "O gerenciador systemd do usuário não está disponível nesta sessão."
[[ "$AGENT_SOURCE_REF" =~ ^[A-Za-z0-9._/-]+$ && "$AGENT_SOURCE_REF" != *..* && "$AGENT_SOURCE_REF" != /* ]] || fail "IALOCAL_AGENT_SOURCE_REF inválida."

# Install Ollama from its official installer only when the executable is absent.
# The official installer may request administrator authorization and may create
# a system-wide service. That service is detected and preserved below.
if ! command -v ollama >/dev/null 2>&1; then
  log "Ollama não encontrado. Baixando o instalador oficial."
  OLLAMA_TMP="$(mktemp)"
  trap 'rm -f "$OLLAMA_TMP"' EXIT
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$OLLAMA_INSTALL_URL" -o "$OLLAMA_TMP"
  bash "$OLLAMA_TMP"
  rm -f "$OLLAMA_TMP"
  trap - EXIT
fi

OLLAMA_BIN="$(command -v ollama || true)"
[[ -n "$OLLAMA_BIN" && -x "$OLLAMA_BIN" ]] || fail "O executável Ollama não foi encontrado após a instalação."

SYSTEM_LOAD="$(systemctl show ollama.service --property=LoadState --value 2>/dev/null || true)"
USER_LOAD="$(systemctl --user show ollama.service --property=LoadState --value 2>/dev/null || true)"
OLLAMA_MANAGER=""

if [[ -n "$SYSTEM_LOAD" && "$SYSTEM_LOAD" != "not-found" ]]; then
  OLLAMA_MANAGER="system"
  MODEL_DIR="gerenciado pelo sistema"
  if ! systemctl is-active --quiet ollama.service; then
    log "O serviço global do Ollama existe, mas está parado."
    if command -v sudo >/dev/null 2>&1 && sudo -v; then
      sudo systemctl enable --now ollama.service || fail "Não foi possível iniciar o serviço global do Ollama."
    else
      fail "O serviço global existe, mas está parado. Execute: sudo systemctl enable --now ollama.service"
    fi
  fi
elif [[ -n "$USER_LOAD" && "$USER_LOAD" != "not-found" ]]; then
  OLLAMA_MANAGER="user-existing"
  MODEL_DIR="configuração existente"
else
  OLLAMA_MANAGER="user-new"
fi

if [[ "$OLLAMA_MANAGER" == "user-new" ]]; then
  # Prefer an explicitly configured store, then a populated IAlocal SSD store.
  # Otherwise keep the user's current Ollama store to avoid moving any weights.
  if [[ -n "$REQUESTED_MODEL_DIR" ]]; then
    MODEL_DIR="$REQUESTED_MODEL_DIR"
  elif [[ -d "$SSD_MODEL_DIR/manifests" ]] && find "$SSD_MODEL_DIR/manifests" -type f -print -quit 2>/dev/null | grep -q .; then
    MODEL_DIR="$SSD_MODEL_DIR"
  elif [[ -d "$HOME/.ollama/models" ]]; then
    MODEL_DIR="$HOME/.ollama/models"
  else
    MODEL_DIR="$DATA_BASE/ollama/models"
  fi

  case "$MODEL_DIR" in
    *'"'*|*\\*) fail "O caminho dos modelos contém aspas ou barras invertidas não suportadas pelo instalador." ;;
  esac

  mkdir -p "$MODEL_DIR" "$HOME/.ollama" "$SERVICE_DIR"
  cat > "$OLLAMA_USER_SERVICE" <<EOF
[Unit]
Description=Ollama Local Runtime (IAlocal)
After=default.target

[Service]
Type=simple
ExecStart=$OLLAMA_BIN serve
Environment="OLLAMA_MODELS=$MODEL_DIR"
Restart=on-failure
RestartSec=4
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ProtectHome=read-only
ReadWritePaths="$MODEL_DIR" "$HOME/.ollama"
RestrictSUIDSGID=yes
UMask=0077

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
elif [[ "$OLLAMA_MANAGER" == "user-existing" ]]; then
  log "Preservando a unidade ollama.service existente no systemd do usuário."
fi

if [[ "$OLLAMA_MANAGER" == user* ]]; then
  systemctl --user enable ollama.service
  # Never stop or restart a runtime that is already answering requests.
  if curl --silent --fail --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    log "Ollama já está respondendo. O processo atual será preservado."
  else
    systemctl --user start ollama.service || {
      systemctl --user status ollama.service --no-pager || true
      journalctl --user -u ollama.service -n 35 --no-pager || true
      fail "O serviço do Ollama não iniciou."
    }
  fi
fi

# Create the shared workspace without moving or deleting any existing model weights.
log "Preparando a organização local de IA em $AI_ROOT."
mkdir -p \
  "$AI_ROOT/Backups" \
  "$AI_ROOT/Caches/HuggingFace" \
  "$AI_ROOT/Catalog" \
  "$AI_ROOT/Datasets" \
  "$AI_ROOT/Embeddings" \
  "$AI_ROOT/Environments" \
  "$AI_ROOT/Executors/Ollama/models" \
  "$AI_ROOT/Executors/Ollama/config" \
  "$AI_ROOT/Executors/Ollama/logs" \
  "$AI_ROOT/FineTuning" \
  "$AI_ROOT/Logs" \
  "$AI_ROOT/Memory/AI-Memory" \
  "$AI_ROOT/Providers" || fail "Não foi possível criar a estrutura de diretórios."

log "Instalando o IAlocal Agent."
mkdir -p "$APP_DIR" "$SERVICE_DIR"
TMP_AGENT="$(mktemp "$APP_DIR/agent.XXXXXX")"
trap 'rm -f "$TMP_AGENT"' EXIT
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/ialocal_agent.py?cache=$(date +%s)" -o "$TMP_AGENT"
python3 -c 'import ast,re,sys; source=open(sys.argv[1],encoding="utf-8").read(); ast.parse(source); match=re.search(r"^VERSION = \"([^\"]+)\"$",source,re.M); actual=match.group(1) if match else "unknown"; expected=sys.argv[2]; sys.exit(0 if actual==expected else (print("Versão baixada ("+actual+") diferente da esperada ("+expected+"); instalação cancelada.",file=sys.stderr) or 1))' "$TMP_AGENT" "$EXPECTED_AGENT_VERSION"
install -m 0644 "$TMP_AGENT" "$AGENT_FILE"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/dependency_manager.py?cache=$(date +%s)" -o "$APP_DIR/dependency_manager.py"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$APP_DIR/dependency_manager.py"
for module in generation_guard.py artifact_validator.py gpu_power.py model_organization.py; do
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/$module?cache=$(date +%s)" -o "$APP_DIR/$module"
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$APP_DIR/$module"
done
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/configure-gpu-power-permissions.sh?cache=$(date +%s)" -o "$APP_DIR/configure-gpu-power-permissions.sh"
chmod 0755 "$APP_DIR/configure-gpu-power-permissions.sh"
# Register installed Ollama models as provider/family metadata, never moving weights.
if [[ "$MODEL_DIR" == /* && "$MODEL_DIR" != "gerenciado pelo sistema" && "$MODEL_DIR" != "configuração existente" ]]; then
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama --weights-root "$MODEL_DIR" || log "Aviso: não foi possível catalogar todos os modelos existentes."
else
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama || log "Aviso: não foi possível catalogar todos os modelos existentes."
fi

cat > "$AGENT_SERVICE" <<EOF
[Unit]
Description=IAlocal local computer and runtime agent
After=default.target

[Service]
Type=simple
ExecStart=$(command -v python3) $AGENT_FILE --serve
Restart=on-failure
RestartSec=3
Environment=PYTHONDONTWRITEBYTECODE=1
Environment="IALOCAL_AI_ROOT=$AI_ROOT"
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
RuntimeDirectory=ialocal-agent
RuntimeDirectoryMode=0700
ReadWritePaths="$AI_ROOT/Providers" "$AI_ROOT/Catalog" -/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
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
systemctl --user is-active --quiet ialocal-agent.service || {
  systemctl --user status ialocal-agent.service --no-pager || true
  journalctl --user -u ialocal-agent.service -n 40 --no-pager || true
  fail "O IAlocal Agent não iniciou."
}

printf '\n[OK] IAlocal preparado.\n'
printf 'Ollama: %s\n' "$OLLAMA_BIN"
printf 'Gerenciador Ollama: %s\n' "$OLLAMA_MANAGER"
printf 'Workspace de IA: %s\n' "$AI_ROOT"
printf 'Armazenamento de modelos: %s\n' "$MODEL_DIR"
printf 'Agent: systemctl --user status ialocal-agent.service\n'
printf '\nAbra https://kaio2571.github.io/IAlocal/pages/setup.html para verificar e controlar o ambiente.\n'
