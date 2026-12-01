#!/usr/bin/env bash
set -Eeuo pipefail

AGENT_SOURCE_REF="${IALOCAL_AGENT_SOURCE_REF:-main}"
REPO_RAW="https://raw.githubusercontent.com/kaio2571/IAlocal/${AGENT_SOURCE_REF}/agent"
OLLAMA_INSTALL_URL="https://ollama.com/install.sh"
DATA_BASE="$(printenv XDG_DATA_HOME 2>/dev/null || true)"
CONFIG_BASE="$(printenv XDG_CONFIG_HOME 2>/dev/null || true)"
[[ -n "$DATA_BASE" ]] || DATA_BASE="$HOME/.local/share"
[[ -n "$CONFIG_BASE" ]] || CONFIG_BASE="$HOME/.config"
APP_DIR=""
SERVICE_DIR="$CONFIG_BASE/systemd/user"
AGENT_SERVICE="$SERVICE_DIR/ialocal-agent.service"
OLLAMA_USER_SERVICE="$SERVICE_DIR/ollama.service"
AGENT_FILE="$APP_DIR/ialocal_agent.py"

log() { printf '\n[IAlocal] %s\n' "$*"; }
fail() { printf '\n[ERRO] %s\n' "$*" >&2; exit 1; }
EXPECTED_AGENT_VERSION="0.18.0"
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
SPEECH_ROOT="$AI_ROOT/Speech/Kokoro"
mkdir -p "$AGENT_ROOT/app" "$AGENT_ROOT/config" "$AGENT_ROOT/state" "$AGENT_ROOT/logs" "$AGENT_ROOT/runtime" \
  "$SPEECH_ROOT/app" "$SPEECH_ROOT/config" "$SPEECH_ROOT/models" "$SPEECH_ROOT/voices" \
  "$SPEECH_ROOT/logs" "$SPEECH_ROOT/runtime" "$SERVICE_DIR" || fail "Não foi possível preparar os diretórios isolados do agente e do mecanismo de voz."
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
mkdir -p "$SPEECH_ROOT/app" "$SPEECH_ROOT/config" "$SPEECH_ROOT/models" "$SPEECH_ROOT/voices" "$SPEECH_ROOT/logs" "$SPEECH_ROOT/runtime" || fail "Não foi possível preparar a estrutura de voz."
cat > "$SPEECH_ROOT/README.md" <<'EOF'
# Kokoro TTS — estrutura local

Diretórios reservados para a integração de voz do IAlocal:

- app/: servidor e adaptadores do mecanismo TTS
- config/: configuração local e seleção de voz
- models/: pesos do modelo, quando provisionados
- voices/: metadados e recursos de vozes
- logs/: registros do serviço
- runtime/: estado transitório

O instalador prepara esta estrutura, instala o servidor e o runtime Python
MediaPipe TTS em ambiente isolado e ativa o serviço somente quando encontra
um modelo .litertlm válido. Os pesos não são baixados automaticamente sem
URL upstream e checksum verificados. Não coloque credenciais neste diretório;
o arquivo de configuração do runtime usa permissão 0600.
EOF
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

# Install the pinned Kokoro runtime in an isolated environment.
# Model weights are intentionally not downloaded without a verified upstream
# URL and checksum; an existing local model is reused without modification.
log "Preparando o runtime Kokoro (MediaPipe TTS)."
KOKORO_VENV="$SPEECH_ROOT/runtime/venv"
KOKORO_PYTHON="$KOKORO_VENV/bin/python"
KOKORO_MODEL="${IALOCAL_KOKORO_MODEL_PATH:-$SPEECH_ROOT/models/kokoro_int8_fp16.litertlm}"
KOKORO_CACHE="$SPEECH_ROOT/cache"
mkdir -p "$SPEECH_ROOT/app" "$SPEECH_ROOT/config" "$SPEECH_ROOT/models" "$SPEECH_ROOT/voices" "$SPEECH_ROOT/logs" "$SPEECH_ROOT/runtime" "$KOKORO_CACHE"
python3 -m venv "$KOKORO_VENV" || fail "Não foi possível criar o ambiente Python isolado do Kokoro."
"$KOKORO_PYTHON" -m pip install --disable-pip-version-check --no-input --only-binary=:all: "mediapipe==1.2.3" || fail "Não foi possível instalar MediaPipe TTS 1.2.3."
TMP_TTS="$(mktemp "$SPEECH_ROOT/app/kokoro_server.XXXXXX")"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/tts/kokoro_server.py?cache=$(date +%s)" -o "$TMP_TTS" || fail "Não foi possível baixar o servidor Kokoro."
"$KOKORO_PYTHON" -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$TMP_TTS" || fail "O servidor Kokoro baixado não passou na validação sintática."
install -m 0644 "$TMP_TTS" "$SPEECH_ROOT/app/kokoro_server.py"
rm -f "$TMP_TTS"
cat > "$SPEECH_ROOT/config/kokoro.env" <<EOF
IALOCAL_KOKORO_MODEL=$KOKORO_MODEL
IALOCAL_KOKORO_CACHE=$KOKORO_CACHE
IALOCAL_KOKORO_VOICE=${IALOCAL_KOKORO_VOICE:-pf_dora}
EOF
chmod 0600 "$SPEECH_ROOT/config/kokoro.env"
if [[ -f "$KOKORO_MODEL" ]]; then
  cat > "$SERVICE_DIR/ialocal-kokoro-tts.service" <<EOF
[Unit]
Description=IAlocal Kokoro Portuguese Text-to-Speech
After=default.target

[Service]
Type=simple
EnvironmentFile=$SPEECH_ROOT/config/kokoro.env
ExecStart=$KOKORO_PYTHON $SPEECH_ROOT/app/kokoro_server.py --model \${IALOCAL_KOKORO_MODEL} --cache \${IALOCAL_KOKORO_CACHE} --voice \${IALOCAL_KOKORO_VOICE}
Restart=on-failure
RestartSec=4
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=MPLCONFIGDIR=$SPEECH_ROOT/runtime/matplotlib
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths="$KOKORO_CACHE" "$SPEECH_ROOT/models" "$SPEECH_ROOT/runtime"
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
UMask=0077

[Install]
WantedBy=default.target
EOF
  mkdir -p "$SPEECH_ROOT/runtime/matplotlib"
  systemctl --user daemon-reload
  systemctl --user enable ialocal-kokoro-tts.service
  if curl --silent --fail --max-time 1 http://127.0.0.1:47654/health >/dev/null 2>&1; then
    log "Kokoro já responde na porta 47654; processo existente preservado."
  else
    systemctl --user start ialocal-kokoro-tts.service || {
      systemctl --user status ialocal-kokoro-tts.service --no-pager || true
      journalctl --user -u ialocal-kokoro-tts.service -n 35 --no-pager || true
      fail "O serviço Kokoro não iniciou."
    }
  fi
else
  log "Modelo Kokoro não encontrado em $KOKORO_MODEL. Runtime instalado; serviço não ativado. Defina IALOCAL_KOKORO_MODEL_PATH para um arquivo .litertlm válido e execute novamente o instalador."
fi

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
ReadWritePaths="$AI_ROOT/Providers" "$AI_ROOT/Catalog" "$AI_ROOT/Agents/ialocal-agent/state" "$AI_ROOT/Agents/ialocal-agent/logs" -/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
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
printf 'Diretório isolado do agente: %s\n' "$(dirname "$APP_DIR")"
printf '\nAbra https://kaio2571.github.io/IAlocal/pages/setup.html para verificar e controlar o ambiente.\n'
