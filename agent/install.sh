#!/usr/bin/env bash
set -Eeuo pipefail

AGENT_SOURCE_REF="${IALOCAL_AGENT_SOURCE_REF:-main}"
REPO_API="https://api.github.com/repos/kaio2571/IAlocal"
REPO_RAW=""
OLLAMA_INSTALL_URL="https://ollama.com/install.sh"
DATA_BASE="$(printenv XDG_DATA_HOME 2>/dev/null || true)"
CONFIG_BASE="$(printenv XDG_CONFIG_HOME 2>/dev/null || true)"
[[ -n "$DATA_BASE" ]] || DATA_BASE="$HOME/.local/share"
[[ -n "$CONFIG_BASE" ]] || CONFIG_BASE="$HOME/.config"
APP_DIR=""
SERVICE_DIR="$CONFIG_BASE/systemd/user"
case "$SERVICE_DIR" in
  /*) ;;
  *) printf '[ERRO] O diretório de unidades systemd precisa ser absoluto.\n' >&2; exit 1 ;;
esac
case "$SERVICE_DIR" in
  *'"'*|*\\*) printf '[ERRO] O diretório de unidades systemd contém caracteres não suportados.\n' >&2; exit 1 ;;
esac
OLLAMA_USER_SERVICE="$SERVICE_DIR/ollama.service"
AGENT_FILE="$APP_DIR/ialocal_agent.py"

log() { printf '\n[IAlocal] %s\n' "$*"; }
fail() { printf '\n[ERRO] %s\n' "$*" >&2; exit 1; }
EXPECTED_AGENT_VERSION="0.27.0"
REQUESTED_AI_ROOT="$(printenv IALOCAL_AI_ROOT 2>/dev/null || true)"
if [[ -n "$REQUESTED_AI_ROOT" ]]; then
  [[ "$REQUESTED_AI_ROOT" == /* ]] || fail "IALOCAL_AI_ROOT precisa ser um caminho absoluto."
  AI_ROOT="$REQUESTED_AI_ROOT"
elif [[ -d "/mnt/AILocal" && -w "/mnt/AILocal" ]]; then
  AI_ROOT="/mnt/AILocal/AI"
else
  AI_ROOT="$DATA_BASE/ialocal/AI"
fi
# Validate the selected storage before creating application data.
if [[ -e "$AI_ROOT" && ! -d "$AI_ROOT" ]]; then
  fail "O destino existe, mas não é um diretório: $AI_ROOT"
fi
mkdir -p "$AI_ROOT" || fail "Não foi possível criar o diretório principal de IA: $AI_ROOT"
AI_ROOT="$(realpath -e "$AI_ROOT")" || fail "Não foi possível resolver o caminho do workspace."
[[ -d "$AI_ROOT" && -r "$AI_ROOT" && -w "$AI_ROOT" && -x "$AI_ROOT" ]] || fail "O workspace precisa permitir leitura, escrita e travessia: $AI_ROOT"
WRITE_PROBE="$(mktemp "$AI_ROOT/.ialocal-write-test.XXXXXX")" || fail "O workspace não permite gravação atômica: $AI_ROOT"
rm -f "$WRITE_PROBE" || fail "Não foi possível limpar o teste temporário do workspace."
AVAILABLE_BYTES="$(df -PB1 "$AI_ROOT" | awk 'NR==2 {print $4}')"
[[ "$AVAILABLE_BYTES" =~ ^[0-9]+$ ]] || fail "Não foi possível verificar o espaço livre em $AI_ROOT."
(( AVAILABLE_BYTES >= 134217728 )) || fail "Espaço insuficiente em $AI_ROOT: são necessários pelo menos 128 MiB livres."
if [[ "$AI_ROOT" == /mnt/AILocal/* || "$AI_ROOT" == /mnt/AILocal ]]; then
  command -v findmnt >/dev/null 2>&1 || fail "findmnt é necessário para validar o armazenamento em /mnt/AILocal."
  findmnt -T "$AI_ROOT" >/dev/null 2>&1 || fail "O volume de /mnt/AILocal não está montado."
fi
AGENT_ROOT="$AI_ROOT/Agents/ialocal-agent"
mkdir -p "$AGENT_ROOT" "$AGENT_ROOT/config" "$AGENT_ROOT/state" "$AGENT_ROOT/logs" "$AGENT_ROOT/runtime" "$SERVICE_DIR" || fail "Não foi possível preparar o diretório isolado do agente."
chmod 0700 "$AGENT_ROOT/config" || fail "Não foi possível proteger a pasta de configurações do IAlocal."
APP_DIR="$AGENT_ROOT/app"
AGENT_FILE="$APP_DIR/ialocal_agent.py"
[[ -w "$(dirname "$APP_DIR")" ]] || fail "O diretório isolado do agente não permite escrita."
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
SOURCE_COMMITS="$(curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 --get \
  --data-urlencode "sha=$AGENT_SOURCE_REF" --data-urlencode "per_page=1" "$REPO_API/commits")" || fail "Não foi possível fixar a revisão do repositório."
SOURCE_SHA="$(printf '%s' "$SOURCE_COMMITS" | python3 -c 'import json,re,sys; data=json.load(sys.stdin); sha=data[0].get("sha","") if isinstance(data,list) and data else ""; print(sha) if re.fullmatch(r"[0-9a-f]{40}",sha) else sys.exit(1)')" || fail "O GitHub não retornou um commit SHA válido."
REPO_RAW="https://raw.githubusercontent.com/kaio2571/IAlocal/$SOURCE_SHA/agent"
log "Revisão do Agent fixada: $SOURCE_SHA"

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
  "$AI_ROOT/Caches/Pip" \
  "$AI_ROOT/Catalog" \
  "$AI_ROOT/Datasets" \
  "$AI_ROOT/Embeddings" \
  "$AI_ROOT/Environments" \
  "$AI_ROOT/Environments/TTS/runtimes" \
  "$AI_ROOT/Environments/TTS/sources" \
  "$AI_ROOT/Executors/TTS" \
  "$AI_ROOT/Executors/Ollama/models" \
  "$AI_ROOT/Executors/Ollama/config" \
  "$AI_ROOT/Executors/Ollama/logs" \
  "$AI_ROOT/FineTuning" \
  "$AI_ROOT/Logs" \
  "$AI_ROOT/Memory/AI-Memory" \
  "$AI_ROOT/Providers" || fail "Não foi possível criar a estrutura de diretórios."

log "Instalando o IAlocal Agent a partir de um pacote temporário validado."
mkdir -p "$SERVICE_DIR" "$AGENT_ROOT/releases"
STAGING_DIR="$(mktemp -d "$AGENT_ROOT/.app-staging.XXXXXX")"
RELEASE_HELPER="$(mktemp "$AGENT_ROOT/.install-release.XXXXXX")"
KEEP_STAGING_DIR=0
cleanup_install_staging() {
  if [[ "$KEEP_STAGING_DIR" != "1" ]]; then
    rm -rf "$STAGING_DIR"
  fi
  rm -f "$RELEASE_HELPER"
}
trap cleanup_install_staging EXIT
TMP_AGENT="$STAGING_DIR/ialocal_agent.py"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/ialocal_agent.py" -o "$TMP_AGENT"
python3 -c 'import ast,re,sys; source=open(sys.argv[1],encoding="utf-8").read(); ast.parse(source); match=re.search(r"^VERSION = \"([^\"]+)\"$",source,re.M); actual=match.group(1) if match else "unknown"; expected=sys.argv[2]; sys.exit(0 if actual==expected else (print("Versão baixada ("+actual+") diferente da esperada ("+expected+"); instalação cancelada.",file=sys.stderr) or 1))' "$TMP_AGENT" "$EXPECTED_AGENT_VERSION"
chmod 0644 "$TMP_AGENT"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/dependency_manager.py" -o "$STAGING_DIR/dependency_manager.py"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$STAGING_DIR/dependency_manager.py"
for module in generation_guard.py artifact_validator.py gpu_power.py model_organization.py media_model_manager.py voice_install_manager.py voice_runtime_server.py voice_piper_optimizer.py universal_model_catalog.py self_update.py settings_store.py attachment_store.py attachment_processor.py attachment_uploads.py attachment_intelligence.py attachment_document_processors.py attachment_media_processors.py adaptive_token_manager.py image_generation.py image_model_bridge.py comfyui_runtime.py; do
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/$module" -o "$STAGING_DIR/$module"
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$STAGING_DIR/$module"
done
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/configure-gpu-power-permissions.sh" -o "$STAGING_DIR/configure-gpu-power-permissions.sh"
chmod 0755 "$STAGING_DIR/configure-gpu-power-permissions.sh"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/install_release.py" -o "$RELEASE_HELPER"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$RELEASE_HELPER"
python3 -m py_compile "$STAGING_DIR"/*.py || fail "O pacote temporário do Agent não passou na compilação Python."
DEPLOY_RESULT="$(python3 "$RELEASE_HELPER" "$STAGING_DIR" "$APP_DIR" "$AGENT_ROOT/releases")" || fail "A troca atômica do Agent falhou; a versão ativa foi preservada."
PREVIOUS_RELEASE="$(printf '%s' "$DEPLOY_RESULT" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("previous_release") or "")')"
if [[ "$PREVIOUS_RELEASE" == "$STAGING_DIR" ]]; then
  KEEP_STAGING_DIR=1
  log "Aviso: a versão anterior foi preservada em $PREVIOUS_RELEASE, mas não pôde ser arquivada na pasta releases."
fi
printf '%s\n' "$DEPLOY_RESULT"
log "Pacote validado ativado por troca atômica; versão anterior preservada quando existente."

# Register installed Ollama models as provider/family metadata, never moving weights.
if [[ "$MODEL_DIR" == /* && "$MODEL_DIR" != "gerenciado pelo sistema" && "$MODEL_DIR" != "configuração existente" ]]; then
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama --weights-root "$MODEL_DIR" || log "Aviso: não foi possível catalogar todos os modelos existentes."
else
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama || log "Aviso: não foi possível catalogar todos os modelos existentes."
fi

# Keep the Hugging Face downloader isolated from the agent and system Python.
MEDIA_DOWNLOADER_ENV="$AI_ROOT/Environments/MediaDownloader"
if [[ ! -x "$MEDIA_DOWNLOADER_ENV/bin/python" ]] || ! "$MEDIA_DOWNLOADER_ENV/bin/python" -c 'import huggingface_hub' >/dev/null 2>&1; then
  log "Preparando o ambiente isolado de download de modelos especializados."
  python3 -m venv "$MEDIA_DOWNLOADER_ENV" || fail "Não foi possível criar o ambiente isolado do downloader."
  "$MEDIA_DOWNLOADER_ENV/bin/python" -m pip install --disable-pip-version-check --no-warn-script-location "huggingface_hub>=0.34,<2" || fail "Não foi possível instalar huggingface_hub no ambiente isolado."
fi
"$MEDIA_DOWNLOADER_ENV/bin/python" -c 'import huggingface_hub; print("huggingface_hub", huggingface_hub.__version__)' || fail "O ambiente isolado do downloader não passou na verificação."

OLLAMA_AGENT_ENV=""
if [[ "$MODEL_DIR" == /* ]]; then
  OLLAMA_AGENT_ENV='Environment="OLLAMA_MODELS='"$MODEL_DIR"'"'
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
Environment="IALOCAL_SYSTEMD_USER_DIR=$SERVICE_DIR"
$OLLAMA_AGENT_ENV
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
StateDirectory=ialocal-agent
StateDirectoryMode=0700
LogsDirectory=ialocal-agent
LogsDirectoryMode=0700
RuntimeDirectory=ialocal-agent
RuntimeDirectoryMode=0700
ReadWritePaths="$SERVICE_DIR" "$AI_ROOT/Providers" "$AI_ROOT/Catalog" "$AI_ROOT/Models" "$AI_ROOT/Caches/HuggingFace" "$AI_ROOT/Caches/Pip" "$AI_ROOT/Environments/TTS" "$AI_ROOT/Executors/TTS" "$AI_ROOT/Agents/ialocal-agent/state" "$AI_ROOT/Agents/ialocal-agent/config" "$AI_ROOT/Agents/ialocal-agent/logs" -/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
# Keep the Agent unprivileged. ProtectKernelTunables=yes remounts /sys read-only
# and blocks AMDGPU power-cap writes even when udev grants the narrow group ACL.
# With this disabled, normal kernel DAC permissions remain authoritative: only
# the ialocal-gpu group receives write access to the single power1_cap attribute.
ProtectKernelTunables=no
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

# Confirm the real HTTP contract after systemd reports the process active.
# Use the same Origin/client headers as the web UI and bypass configured proxies.
AGENT_HEALTH_URL="http://127.0.0.1:47653/health"
AGENT_HEALTH_ORIGIN="https://kaio2571.github.io"
AGENT_HEALTH_OK=0
for attempt in 1 2 3 4 5; do
  if curl --noproxy '*' --fail --silent --show-error --max-time 1 -H "Origin: $AGENT_HEALTH_ORIGIN" -H 'X-IAlocal-Client: web-v1' "$AGENT_HEALTH_URL" >/dev/null 2>&1; then
    AGENT_HEALTH_OK=1
    break
  fi
  sleep 1
done
if [[ "$AGENT_HEALTH_OK" != "1" ]]; then
  systemctl --user status ialocal-agent.service --no-pager || true
  journalctl --user -u ialocal-agent.service -n 40 --no-pager || true
  fail "O IAlocal Agent iniciou, mas o endpoint HTTP de saúde não respondeu."
fi


printf '\n[OK] IAlocal preparado.\n'
printf 'Ollama: %s\n' "$OLLAMA_BIN"
printf 'Gerenciador Ollama: %s\n' "$OLLAMA_MANAGER"
printf 'Workspace de IA: %s\n' "$AI_ROOT"
printf 'Armazenamento de modelos: %s\n' "$MODEL_DIR"
printf 'Agent: systemctl --user status ialocal-agent.service\n'
printf 'Diretório isolado do agente: %s\n' "$(dirname "$APP_DIR")"
printf '\nAbra https://kaio2571.github.io/IAlocal/pages/setup.html para verificar e controlar o ambiente.\n'
\n'*) printf '[ERRO] O diretório de unidades systemd contém caracteres não suportados.\n' >&2; exit 1 ;;
esac
AGENT_SERVICE="$SERVICE_DIR/ialocal-agent.service"
OLLAMA_USER_SERVICE="$SERVICE_DIR/ollama.service"
AGENT_FILE="$APP_DIR/ialocal_agent.py"

log() { printf '\n[IAlocal] %s\n' "$*"; }
fail() { printf '\n[ERRO] %s\n' "$*" >&2; exit 1; }
EXPECTED_AGENT_VERSION="0.27.0"
REQUESTED_AI_ROOT="$(printenv IALOCAL_AI_ROOT 2>/dev/null || true)"
if [[ -n "$REQUESTED_AI_ROOT" ]]; then
  [[ "$REQUESTED_AI_ROOT" == /* ]] || fail "IALOCAL_AI_ROOT precisa ser um caminho absoluto."
  AI_ROOT="$REQUESTED_AI_ROOT"
elif [[ -d "/mnt/AILocal" && -w "/mnt/AILocal" ]]; then
  AI_ROOT="/mnt/AILocal/AI"
else
  AI_ROOT="$DATA_BASE/ialocal/AI"
fi
# Validate the selected storage before creating application data.
if [[ -e "$AI_ROOT" && ! -d "$AI_ROOT" ]]; then
  fail "O destino existe, mas não é um diretório: $AI_ROOT"
fi
mkdir -p "$AI_ROOT" || fail "Não foi possível criar o diretório principal de IA: $AI_ROOT"
AI_ROOT="$(realpath -e "$AI_ROOT")" || fail "Não foi possível resolver o caminho do workspace."
[[ -d "$AI_ROOT" && -r "$AI_ROOT" && -w "$AI_ROOT" && -x "$AI_ROOT" ]] || fail "O workspace precisa permitir leitura, escrita e travessia: $AI_ROOT"
WRITE_PROBE="$(mktemp "$AI_ROOT/.ialocal-write-test.XXXXXX")" || fail "O workspace não permite gravação atômica: $AI_ROOT"
rm -f "$WRITE_PROBE" || fail "Não foi possível limpar o teste temporário do workspace."
AVAILABLE_BYTES="$(df -PB1 "$AI_ROOT" | awk 'NR==2 {print $4}')"
[[ "$AVAILABLE_BYTES" =~ ^[0-9]+$ ]] || fail "Não foi possível verificar o espaço livre em $AI_ROOT."
(( AVAILABLE_BYTES >= 134217728 )) || fail "Espaço insuficiente em $AI_ROOT: são necessários pelo menos 128 MiB livres."
if [[ "$AI_ROOT" == /mnt/AILocal/* || "$AI_ROOT" == /mnt/AILocal ]]; then
  command -v findmnt >/dev/null 2>&1 || fail "findmnt é necessário para validar o armazenamento em /mnt/AILocal."
  findmnt -T "$AI_ROOT" >/dev/null 2>&1 || fail "O volume de /mnt/AILocal não está montado."
fi
AGENT_ROOT="$AI_ROOT/Agents/ialocal-agent"
mkdir -p "$AGENT_ROOT" "$AGENT_ROOT/config" "$AGENT_ROOT/state" "$AGENT_ROOT/logs" "$AGENT_ROOT/runtime" "$SERVICE_DIR" || fail "Não foi possível preparar o diretório isolado do agente."
chmod 0700 "$AGENT_ROOT/config" || fail "Não foi possível proteger a pasta de configurações do IAlocal."
APP_DIR="$AGENT_ROOT/app"
AGENT_FILE="$APP_DIR/ialocal_agent.py"
[[ -w "$(dirname "$APP_DIR")" ]] || fail "O diretório isolado do agente não permite escrita."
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
SOURCE_COMMITS="$(curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 --get \
  --data-urlencode "sha=$AGENT_SOURCE_REF" --data-urlencode "per_page=1" "$REPO_API/commits")" || fail "Não foi possível fixar a revisão do repositório."
SOURCE_SHA="$(printf '%s' "$SOURCE_COMMITS" | python3 -c 'import json,re,sys; data=json.load(sys.stdin); sha=data[0].get("sha","") if isinstance(data,list) and data else ""; print(sha) if re.fullmatch(r"[0-9a-f]{40}",sha) else sys.exit(1)')" || fail "O GitHub não retornou um commit SHA válido."
REPO_RAW="https://raw.githubusercontent.com/kaio2571/IAlocal/$SOURCE_SHA/agent"
log "Revisão do Agent fixada: $SOURCE_SHA"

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
  "$AI_ROOT/Caches/Pip" \
  "$AI_ROOT/Catalog" \
  "$AI_ROOT/Datasets" \
  "$AI_ROOT/Embeddings" \
  "$AI_ROOT/Environments" \
  "$AI_ROOT/Environments/TTS/runtimes" \
  "$AI_ROOT/Environments/TTS/sources" \
  "$AI_ROOT/Executors/TTS" \
  "$AI_ROOT/Executors/Ollama/models" \
  "$AI_ROOT/Executors/Ollama/config" \
  "$AI_ROOT/Executors/Ollama/logs" \
  "$AI_ROOT/FineTuning" \
  "$AI_ROOT/Logs" \
  "$AI_ROOT/Memory/AI-Memory" \
  "$AI_ROOT/Providers" || fail "Não foi possível criar a estrutura de diretórios."

log "Instalando o IAlocal Agent a partir de um pacote temporário validado."
mkdir -p "$SERVICE_DIR" "$AGENT_ROOT/releases"
STAGING_DIR="$(mktemp -d "$AGENT_ROOT/.app-staging.XXXXXX")"
RELEASE_HELPER="$(mktemp "$AGENT_ROOT/.install-release.XXXXXX")"
KEEP_STAGING_DIR=0
cleanup_install_staging() {
  if [[ "$KEEP_STAGING_DIR" != "1" ]]; then
    rm -rf "$STAGING_DIR"
  fi
  rm -f "$RELEASE_HELPER"
}
trap cleanup_install_staging EXIT
TMP_AGENT="$STAGING_DIR/ialocal_agent.py"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/ialocal_agent.py" -o "$TMP_AGENT"
python3 -c 'import ast,re,sys; source=open(sys.argv[1],encoding="utf-8").read(); ast.parse(source); match=re.search(r"^VERSION = \"([^\"]+)\"$",source,re.M); actual=match.group(1) if match else "unknown"; expected=sys.argv[2]; sys.exit(0 if actual==expected else (print("Versão baixada ("+actual+") diferente da esperada ("+expected+"); instalação cancelada.",file=sys.stderr) or 1))' "$TMP_AGENT" "$EXPECTED_AGENT_VERSION"
chmod 0644 "$TMP_AGENT"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/dependency_manager.py" -o "$STAGING_DIR/dependency_manager.py"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$STAGING_DIR/dependency_manager.py"
for module in generation_guard.py artifact_validator.py gpu_power.py model_organization.py media_model_manager.py voice_install_manager.py voice_runtime_server.py voice_piper_optimizer.py universal_model_catalog.py self_update.py settings_store.py attachment_store.py attachment_processor.py attachment_uploads.py attachment_intelligence.py attachment_document_processors.py attachment_media_processors.py adaptive_token_manager.py image_generation.py image_model_bridge.py comfyui_runtime.py; do
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/$module" -o "$STAGING_DIR/$module"
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$STAGING_DIR/$module"
done
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/configure-gpu-power-permissions.sh" -o "$STAGING_DIR/configure-gpu-power-permissions.sh"
chmod 0755 "$STAGING_DIR/configure-gpu-power-permissions.sh"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/install_release.py" -o "$RELEASE_HELPER"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$RELEASE_HELPER"
python3 -m py_compile "$STAGING_DIR"/*.py || fail "O pacote temporário do Agent não passou na compilação Python."
DEPLOY_RESULT="$(python3 "$RELEASE_HELPER" "$STAGING_DIR" "$APP_DIR" "$AGENT_ROOT/releases")" || fail "A troca atômica do Agent falhou; a versão ativa foi preservada."
PREVIOUS_RELEASE="$(printf '%s' "$DEPLOY_RESULT" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("previous_release") or "")')"
if [[ "$PREVIOUS_RELEASE" == "$STAGING_DIR" ]]; then
  KEEP_STAGING_DIR=1
  log "Aviso: a versão anterior foi preservada em $PREVIOUS_RELEASE, mas não pôde ser arquivada na pasta releases."
fi
printf '%s\n' "$DEPLOY_RESULT"
log "Pacote validado ativado por troca atômica; versão anterior preservada quando existente."

# Register installed Ollama models as provider/family metadata, never moving weights.
if [[ "$MODEL_DIR" == /* && "$MODEL_DIR" != "gerenciado pelo sistema" && "$MODEL_DIR" != "configuração existente" ]]; then
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama --weights-root "$MODEL_DIR" || log "Aviso: não foi possível catalogar todos os modelos existentes."
else
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama || log "Aviso: não foi possível catalogar todos os modelos existentes."
fi

# Keep the Hugging Face downloader isolated from the agent and system Python.
MEDIA_DOWNLOADER_ENV="$AI_ROOT/Environments/MediaDownloader"
if [[ ! -x "$MEDIA_DOWNLOADER_ENV/bin/python" ]] || ! "$MEDIA_DOWNLOADER_ENV/bin/python" -c 'import huggingface_hub' >/dev/null 2>&1; then
  log "Preparando o ambiente isolado de download de modelos especializados."
  python3 -m venv "$MEDIA_DOWNLOADER_ENV" || fail "Não foi possível criar o ambiente isolado do downloader."
  "$MEDIA_DOWNLOADER_ENV/bin/python" -m pip install --disable-pip-version-check --no-warn-script-location "huggingface_hub>=0.34,<2" || fail "Não foi possível instalar huggingface_hub no ambiente isolado."
fi
"$MEDIA_DOWNLOADER_ENV/bin/python" -c 'import huggingface_hub; print("huggingface_hub", huggingface_hub.__version__)' || fail "O ambiente isolado do downloader não passou na verificação."

OLLAMA_AGENT_ENV=""
if [[ "$MODEL_DIR" == /* ]]; then
  OLLAMA_AGENT_ENV='Environment="OLLAMA_MODELS='"$MODEL_DIR"'"'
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
Environment="IALOCAL_SYSTEMD_USER_DIR=$SERVICE_DIR"
$OLLAMA_AGENT_ENV
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
StateDirectory=ialocal-agent
StateDirectoryMode=0700
LogsDirectory=ialocal-agent
LogsDirectoryMode=0700
RuntimeDirectory=ialocal-agent
RuntimeDirectoryMode=0700
ReadWritePaths="$SERVICE_DIR" "$AI_ROOT/Providers" "$AI_ROOT/Catalog" "$AI_ROOT/Models" "$AI_ROOT/Caches/HuggingFace" "$AI_ROOT/Caches/Pip" "$AI_ROOT/Environments/TTS" "$AI_ROOT/Executors/TTS" "$AI_ROOT/Agents/ialocal-agent/state" "$AI_ROOT/Agents/ialocal-agent/config" "$AI_ROOT/Agents/ialocal-agent/logs" -/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
# Keep the Agent unprivileged. ProtectKernelTunables=yes remounts /sys read-only
# and blocks AMDGPU power-cap writes even when udev grants the narrow group ACL.
# With this disabled, normal kernel DAC permissions remain authoritative: only
# the ialocal-gpu group receives write access to the single power1_cap attribute.
ProtectKernelTunables=no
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

# Confirm the real HTTP contract after systemd reports the process active.
# Use the same Origin/client headers as the web UI and bypass configured proxies.
AGENT_HEALTH_URL="http://127.0.0.1:47653/health"
AGENT_HEALTH_ORIGIN="https://kaio2571.github.io"
AGENT_HEALTH_OK=0
for attempt in 1 2 3 4 5; do
  if curl --noproxy '*' --fail --silent --show-error --max-time 1 -H "Origin: $AGENT_HEALTH_ORIGIN" -H 'X-IAlocal-Client: web-v1' "$AGENT_HEALTH_URL" >/dev/null 2>&1; then
    AGENT_HEALTH_OK=1
    break
  fi
  sleep 1
done
if [[ "$AGENT_HEALTH_OK" != "1" ]]; then
  systemctl --user status ialocal-agent.service --no-pager || true
  journalctl --user -u ialocal-agent.service -n 40 --no-pager || true
  fail "O IAlocal Agent iniciou, mas o endpoint HTTP de saúde não respondeu."
fi


printf '\n[OK] IAlocal preparado.\n'
printf 'Ollama: %s\n' "$OLLAMA_BIN"
printf 'Gerenciador Ollama: %s\n' "$OLLAMA_MANAGER"
printf 'Workspace de IA: %s\n' "$AI_ROOT"
printf 'Armazenamento de modelos: %s\n' "$MODEL_DIR"
printf 'Agent: systemctl --user status ialocal-agent.service\n'
printf 'Diretório isolado do agente: %s\n' "$(dirname "$APP_DIR")"
printf '\nAbra https://kaio2571.github.io/IAlocal/pages/setup.html para verificar e controlar o ambiente.\n'
