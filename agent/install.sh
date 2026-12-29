#!/usr/bin/env bash
set -Eeuo pipefail

AGENT_SOURCE_REF="${IALOCAL_AGENT_SOURCE_REF:-main}"
REPO_API="https://api.github.com/repos/kaio2571/IAlocal"
REPO_RAW=""
OLLAMA_INSTALL_URL="https://ollama.com/install.sh"
DATA_BASE="$(printenv XDG_DATA_HOME 2>/dev/null || true)"
CONFIG_BASE="$(printenv XDG_CONFIG_HOME 2>/dev/null || true)"
LEGACY_XDG_STATE_ROOT="$(printenv XDG_STATE_HOME 2>/dev/null || true)"
[[ -n "$LEGACY_XDG_STATE_ROOT" ]] || LEGACY_XDG_STATE_ROOT="$HOME/.local/state"
LEGACY_XDG_STATE_ROOT="$LEGACY_XDG_STATE_ROOT/ialocal"
[[ -n "$DATA_BASE" ]] || DATA_BASE="$HOME/.local/share"
[[ -n "$CONFIG_BASE" ]] || CONFIG_BASE="$HOME/.config"
APP_DIR=""
SERVICE_DIR="$CONFIG_BASE/systemd/user"
if [[ -n "${IALOCAL_SYSTEMD_USER_DIR:-}" ]]; then
  SERVICE_DIR="$IALOCAL_SYSTEMD_USER_DIR"
fi
AGENT_SERVICE="$SERVICE_DIR/ialocal-agent.service"
GPU_FAN_SERVICE="$SERVICE_DIR/ialocal-gpu-fan.service"
AUTO_UPDATE_SERVICE="$SERVICE_DIR/ialocal-agent-update.service"
AUTO_UPDATE_TIMER="$SERVICE_DIR/ialocal-agent-update.timer"
OLLAMA_USER_SERVICE="$SERVICE_DIR/ollama.service"
AGENT_FILE="$APP_DIR/ialocal_agent.py"

log() { printf '\n[IAlocal] %s\n' "$*"; }
fail() { printf '\n[ERRO] %s\n' "$*" >&2; exit 1; }

# Resolve a branch without depending on the unauthenticated GitHub REST API.
# Git transport is attempted first; REST API is retained as a fallback for tags
# or systems where git is unavailable. A commit SHA can be pinned directly.
resolve_source_sha() {
  local source_ref="$1"
  local expected_ref git_output api_file api_status api_message

  SOURCE_SHA=""
  if [[ "$source_ref" =~ ^[0-9a-f]{40}$ ]]; then
    SOURCE_SHA="$source_ref"
    return 0
  fi

  expected_ref="refs/heads/$source_ref"
  if command -v git >/dev/null 2>&1; then
    git_output="$(GIT_TERMINAL_PROMPT=0 git -c credential.helper= -c http.version=HTTP/1.1 \
      ls-remote --exit-code "https://github.com/kaio2571/IAlocal.git" "$expected_ref" 2>/dev/null || true)"
    SOURCE_SHA="$(printf '%s\n' "$git_output" | awk -v expected="$expected_ref" \
      '$2 == expected && $1 ~ /^[0-9a-f]{40}$/ { print $1; exit }')"
    if [[ "$SOURCE_SHA" =~ ^[0-9a-f]{40}$ ]]; then
      return 0
    fi
  fi

  api_file="$(mktemp)" || return 1
  api_status="$(curl --silent --show-error --location --proto '=https' --tlsv1.2 --get \
    --data-urlencode "sha=$source_ref" --data-urlencode "per_page=1" \
    -H 'Accept: application/vnd.github+json' \
    -H 'X-GitHub-Api-Version: 2022-11-28' \
    -H 'User-Agent: IAlocal-Installer/0.30.0' \
    --output "$api_file" --write-out '%{http_code}' "$REPO_API/commits" 2>/dev/null || true)"
  if [[ "$api_status" == "200" ]]; then
    SOURCE_SHA="$(python3 -c 'import json,re,sys; data=json.load(open(sys.argv[1],encoding="utf-8")); sha=data[0].get("sha","") if isinstance(data,list) and data else ""; print(sha) if re.fullmatch(r"[0-9a-f]{40}",sha) else sys.exit(1)' "$api_file" 2>/dev/null || true)"
  elif [[ "$api_status" == "403" ]]; then
    api_message="$(python3 -c 'import json,sys; data=json.load(open(sys.argv[1],encoding="utf-8")); print(str(data.get("message",""))[:180] if isinstance(data,dict) else "")' "$api_file" 2>/dev/null || true)"
    printf '[IAlocal] GitHub REST API respondeu HTTP 403: %s\n' "$api_message" >&2
  else
    printf '[IAlocal] Não foi possível consultar a API GitHub (HTTP %s).\n' "$api_status" >&2
  fi
  rm -f "$api_file"

  [[ "$SOURCE_SHA" =~ ^[0-9a-f]{40}$ ]]
}
EXPECTED_AGENT_VERSION="0.31.96"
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
command -v systemd-run >/dev/null 2>&1 || fail "systemd-run não foi encontrado; é necessário para o atualizador seguro."
[[ "$SERVICE_DIR" == /* ]] || fail "IALOCAL_SYSTEMD_USER_DIR precisa ser um caminho absoluto."
systemctl --user show-environment >/dev/null 2>&1 || fail "O gerenciador systemd do usuário não está disponível nesta sessão."
[[ "$AGENT_SOURCE_REF" =~ ^[A-Za-z0-9._/-]+$ && "$AGENT_SOURCE_REF" != *..* && "$AGENT_SOURCE_REF" != /* ]] || fail "IALOCAL_AGENT_SOURCE_REF inválida."
resolve_source_sha "$AGENT_SOURCE_REF" || fail "Não foi possível fixar a revisão do repositório. Verifique o acesso HTTPS a github.com ou aguarde a liberação do limite da API GitHub."
REPO_RAW="https://raw.githubusercontent.com/kaio2571/IAlocal/$SOURCE_SHA/agent"
log "Revisão do Agent fixada: $SOURCE_SHA"

# Install Ollama from its official installer only when the executable is absent.
# The official installer may request administrator authorization and may create
# a system-wide service. That service is detected and preserved below.
if ! command -v ollama >/dev/null 2>&1; then
  if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" ]]; then
    fail "O Ollama não foi encontrado. A atualização automática não instalará componentes do sistema nem solicitará privilégios; execute a recuperação do runtime separadamente."
  fi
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
    if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" ]]; then
      fail "O serviço global do Ollama está parado. A atualização automática não solicitará privilégios administrativos."
    fi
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

if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" && "$OLLAMA_MANAGER" == "user-new" ]]; then
  fail "O atualizador não encontrou um serviço Ollama previamente gerenciado. A manutenção automática não criará nem alterará o runtime Ollama."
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

if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" ]]; then
  log "Atualização automática: preservando o estado atual do Ollama sem habilitar, iniciar ou reiniciar o runtime."
elif [[ "$OLLAMA_MANAGER" == user* ]]; then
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
  "$AI_ROOT/Providers" \
  "$AI_ROOT/Agents/Registry" \
  "$AI_ROOT/Agents/Instances" \
  "$AI_ROOT/Agents/Teams" \
  "$AI_ROOT/Agents/TeamConversations" || fail "Não foi possível criar a estrutura de diretórios."

# AgentWorkspace also enforces a private mode on the Agents parent itself.
# Keep this parent outside ReadWritePaths so the Agent cannot modify its own
# application subtree; prepare it as the installing user before the sandbox starts.
[[ ! -L "$AI_ROOT/Agents" ]] || fail "O diretório Agents não pode ser um link simbólico."
AGENTS_MODE="$(stat -c '%a' "$AI_ROOT/Agents" 2>/dev/null || true)"
[[ -n "$AGENTS_MODE" ]] || fail "Não foi possível verificar as permissões do diretório raiz Agents."
if [[ "$AGENTS_MODE" != "700" ]]; then
  chmod 0700 "$AI_ROOT/Agents" || fail "Não foi possível proteger o diretório raiz Agents."
  AGENTS_MODE="$(stat -c '%a' "$AI_ROOT/Agents" 2>/dev/null || true)"
fi
[[ "$AGENTS_MODE" == "700" ]] || fail "O diretório raiz Agents não confirmou permissões privadas 0700."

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

# The pinned manifest is the single source of truth for Agent runtime modules.
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/environment-manifest.json" -o "$STAGING_DIR/environment-manifest.json"
MODULE_LIST="$STAGING_DIR/.agent-module-list"
SUPPORT_LIST="$STAGING_DIR/.agent-support-list"
python3 - "$STAGING_DIR/environment-manifest.json" "$EXPECTED_AGENT_VERSION" > "$MODULE_LIST" <<'PY' || fail "Manifesto de ambiente inválido ou incompatível com a versão do Agent."
import json
import re
import sys

path, expected = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as handle:
    data = json.load(handle)
legacy_modules = data.get("agent_python_modules")
modules = data.get("agent_python_package_modules", legacy_modules)
support = data.get("agent_support_files", [])
safe_modules = isinstance(modules, list) and all(isinstance(item, str) for item in modules)
if "agent_python_package_modules" in data:
    safe_legacy_modules = (
        isinstance(legacy_modules, list)
        and all(isinstance(item, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.py", item) for item in legacy_modules)
        and len(legacy_modules) == len(set(legacy_modules))
        and "environment_provisioner.py" in legacy_modules
    )
else:
    safe_legacy_modules = True
safe_support = isinstance(support, list) and all(isinstance(item, str) for item in support)
safe_modules = safe_modules and all(re.fullmatch(r"(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*\.py", item) for item in modules)
if safe_modules:
    module_set = set(modules)
    for item in modules:
        parts = item.split("/")
        for depth in range(1, len(parts)):
            initializer = "/".join([*parts[:depth], "__init__.py"])
            if initializer not in module_set:
                safe_modules = False
                break
        if not safe_modules:
            break
safe_support = safe_support and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:sh|json|toml|yaml|yml)", item) for item in support)
safe_modules = safe_modules and len(modules) == len(set(modules))
safe_support = safe_support and len(support) == len(set(support))
if data.get("schema_version") != 1 or data.get("agent_version") != expected:
    raise SystemExit(2)
if not safe_modules or not safe_legacy_modules or "environment_provisioner.py" not in modules or not safe_support:
    raise SystemExit(3)
print("\n".join(modules))
PY
python3 - "$STAGING_DIR/environment-manifest.json" > "$SUPPORT_LIST" <<'PY' || fail "Não foi possível ler os arquivos auxiliares do manifesto."
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
print("\n".join(data.get("agent_support_files", [])))
PY

while IFS= read -r module; do
  [[ -n "$module" ]] || continue
  destination="$STAGING_DIR/$module"
  mkdir -p "$(dirname "$destination")" || fail "Não foi possível preparar o diretório do módulo: $module"
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/$module" -o "$destination"
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$destination" || fail "Módulo inválido no pacote: $module"
done < "$MODULE_LIST"

while IFS= read -r support_file; do
  [[ -n "$support_file" ]] || continue
  curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/$support_file" -o "$STAGING_DIR/$support_file"
  case "$support_file" in *.sh) bash -n "$STAGING_DIR/$support_file" || fail "Script auxiliar inválido: $support_file"; chmod 0755 "$STAGING_DIR/$support_file" ;; esac
done < "$SUPPORT_LIST"

curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$REPO_RAW/install_release.py" -o "$RELEASE_HELPER"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$RELEASE_HELPER"
python3 -m compileall -q "$STAGING_DIR" || fail "O pacote temporário do Agent não passou na compilação Python."
python3 "$STAGING_DIR/environment_provisioner.py" --validate-package --package-dir "$STAGING_DIR" --manifest "$STAGING_DIR/environment-manifest.json" --agent-version "$EXPECTED_AGENT_VERSION" >/dev/null || fail "O pacote do Agent diverge do manifesto ou contém imports/módulos ausentes."
DEPLOY_RESULT="$(python3 "$RELEASE_HELPER" "$STAGING_DIR" "$APP_DIR" "$AGENT_ROOT/releases")" || fail "A troca atômica do Agent falhou; a versão ativa foi preservada."
PREVIOUS_RELEASE="$(printf '%s' "$DEPLOY_RESULT" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("previous_release") or "")')"
if [[ "$PREVIOUS_RELEASE" == "$STAGING_DIR" ]]; then
  KEEP_STAGING_DIR=1
  log "Aviso: a versão anterior foi preservada em $PREVIOUS_RELEASE, mas não pôde ser arquivada na pasta releases."
fi
printf '%s\n' "$DEPLOY_RESULT"
log "Pacote validado ativado por troca atômica; versão anterior preservada quando existente."

# Apply the one-time team-only workspace migration outside the Agent systemd sandbox.
# The migration removes obsolete direct children of Agents, which the runtime
# must not be allowed to unlink while ProtectSystem=strict is active.
log "Consolidando o workspace de agentes antes de iniciar o sandbox."
AGENT_SERVICE_WAS_ACTIVE=0
if systemctl --user is-active --quiet ialocal-agent.service; then
  AGENT_SERVICE_WAS_ACTIVE=1
  systemctl --user stop ialocal-agent.service || fail "Não foi possível parar o Agent antes da migração do workspace."
fi
if ! python3 - "$APP_DIR" "$AI_ROOT" <<'PY'
import json
import sys

sys.path.insert(0, sys.argv[1])
from agents_runtime import AgentWorkspace

result = AgentWorkspace(sys.argv[2]).migrate_to_team_only()
print("[IAlocal] Migração team-only:", json.dumps(result, ensure_ascii=False))
PY
then
  if [[ "$AGENT_SERVICE_WAS_ACTIVE" == "1" ]]; then
    systemctl --user start ialocal-agent.service >/dev/null 2>&1 || true
  fi
  fail "Não foi possível concluir a migração team-only do workspace."
fi

# Catalog installed models only during initial/recovery setup, never during Agent-only updates.
if [[ "${IALOCAL_SELF_UPDATE:-0}" == "1" ]]; then
  log "Atualização automática: catálogo e metadados dos modelos existentes serão preservados."
elif [[ "$MODEL_DIR" == /* && "$MODEL_DIR" != "gerenciado pelo sistema" && "$MODEL_DIR" != "configuração existente" ]]; then
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama --weights-root "$MODEL_DIR" || log "Aviso: não foi possível catalogar todos os modelos existentes."
else
  python3 "$APP_DIR/model_organization.py" --root "$AI_ROOT" --seed-ollama || log "Aviso: não foi possível catalogar todos os modelos existentes."
fi

# Prepare optional model-download tooling only during initial/recovery setup.
if [[ "${IALOCAL_SELF_UPDATE:-0}" != "1" ]]; then
  MEDIA_DOWNLOADER_ENV="$AI_ROOT/Environments/MediaDownloader"
  if [[ ! -x "$MEDIA_DOWNLOADER_ENV/bin/python" ]] || ! "$MEDIA_DOWNLOADER_ENV/bin/python" -c 'import huggingface_hub' >/dev/null 2>&1; then
    log "Preparando o ambiente isolado de download de modelos especializados."
    python3 -m venv "$MEDIA_DOWNLOADER_ENV" || fail "Não foi possível criar o ambiente isolado do downloader."
    "$MEDIA_DOWNLOADER_ENV/bin/python" -m pip install --disable-pip-version-check --no-warn-script-location "huggingface_hub>=0.34,<2" || fail "Não foi possível instalar huggingface_hub no ambiente isolado."
  fi
  "$MEDIA_DOWNLOADER_ENV/bin/python" -c 'import huggingface_hub; print("huggingface_hub", huggingface_hub.__version__)' || fail "O ambiente isolado do downloader não passou na verificação."
else
  log "Atualização automática: ambiente de download de modelos preservado."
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
ReadWritePaths="$SERVICE_DIR" "%S/ialocal-agent" -"$LEGACY_XDG_STATE_ROOT/agent-workspaces" -"$HOME/.local/state/ialocal/agent-workspaces" -"$HOME/.cache/ialocal/agent-workspaces" "$AI_ROOT/Providers" "$AI_ROOT/Catalog" "$AI_ROOT/Models" "$AI_ROOT/Caches/HuggingFace" "$AI_ROOT/Caches/Pip" "$AI_ROOT/Environments/TTS" "$AI_ROOT/Executors" "$AI_ROOT/Executors/TTS" "$AI_ROOT/Agents/Registry" "$AI_ROOT/Agents/Instances" "$AI_ROOT/Agents/Teams" "$AI_ROOT/Agents/TeamConversations" "$AI_ROOT/Agents/ialocal-agent/state" "$AI_ROOT/Agents/ialocal-agent/config" "$AI_ROOT/Agents/ialocal-agent/logs" -/mnt/AILocal/AI/Executors/Ollama/models -$HOME/.ollama/models -$HOME/.local/share/ollama/models -/mnt/AILocal/AI/Caches/HuggingFace/hub -$HOME/.cache/huggingface/hub -/mnt/AILocal/AI/Memory/AI-Memory/models -/mnt/AILocal/AI/Models -/mnt/AILocal/AI/Embeddings -$HOME/Models -$HOME/models -$HOME/AI/Models -$HOME/AI/models -$HOME/Documents/AI/models -$HOME/.cache/lm-studio/models -$HOME/.lmstudio/models -$HOME/.local/share/ai-memory/models
# Keep the Agent unprivileged. ProtectKernelTunables=yes remounts /sys read-only
# and blocks AMDGPU writes even when udev grants the narrow group ACL.
# With this disabled, normal kernel DAC permissions remain authoritative:
# ialocal-gpu receives write access only to the enumerated power-cap and fan PWM files.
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

GPU_FAN_PYTHON="$(command -v python3)"
cat > "$GPU_FAN_SERVICE" <<EOF
[Unit]
Description=IAlocal adaptive AMDGPU fan controller
After=default.target
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=notify
ExecStart="$GPU_FAN_PYTHON" "$APP_DIR/gpu_fan.py" --run
ExecStopPost="$GPU_FAN_PYTHON" "$APP_DIR/gpu_fan.py" --restore
Restart=on-failure
RestartSec=8
WatchdogSec=15
NotifyAccess=main
TimeoutStartSec=12
TimeoutStopSec=8
Environment=PYTHONDONTWRITEBYTECODE=1
Environment="IALOCAL_AI_ROOT=$AI_ROOT"
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths="$AI_ROOT/Agents/ialocal-agent/state"
# Keep the ordinary kernel DAC boundary; udev grants this group only pwm1 and pwm1_enable.
ProtectKernelTunables=no
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
UMask=0077

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
if systemctl --user is-active --quiet ialocal-gpu-fan.service; then
  systemctl --user restart ialocal-gpu-fan.service || log "O controlador de ventoinha não reiniciou; o retorno automático do driver foi solicitado."
fi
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

# A small systemd user timer replaces repeated terminal curl invocations.
# It performs a network check every 12 hours and delegates an update only when
# main advances. The timer process runs unprivileged and never installs Ollama.
PYTHON_BIN="$(command -v python3)"
cat > "$AUTO_UPDATE_SERVICE" <<EOF
[Unit]
Description=IAlocal Agent automatic update check
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart="$PYTHON_BIN" "$APP_DIR/self_update.py" --auto
Environment="IALOCAL_AI_ROOT=$AI_ROOT"
Environment="IALOCAL_SYSTEMD_USER_DIR=$SERVICE_DIR"
Nice=10
IOSchedulingClass=idle
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths="$AGENT_ROOT/state"
TimeoutStartSec=45
EOF

cat > "$AUTO_UPDATE_TIMER" <<'EOF'
[Unit]
Description=Periodic IAlocal Agent update check

[Timer]
OnBootSec=10min
OnUnitActiveSec=12h
RandomizedDelaySec=15min
AccuracySec=1min
Unit=ialocal-agent-update.service

[Install]
WantedBy=timers.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now ialocal-agent-update.timer || fail "Não foi possível ativar o verificador automático do Agent."

# Register the exact commit that supplied the validated package. This allows
# the automatic checker to compare installed and upstream revisions reliably.
SOURCE_MARKER="$AGENT_ROOT/state/source_commit"
SOURCE_MARKER_TMP="$(mktemp "$AGENT_ROOT/state/.source-commit.XXXXXX")" || fail "Não foi possível registrar a revisão instalada."
printf '%s\n' "$SOURCE_SHA" > "$SOURCE_MARKER_TMP"
chmod 0600 "$SOURCE_MARKER_TMP"
mv -f "$SOURCE_MARKER_TMP" "$SOURCE_MARKER"


printf '\n[OK] IAlocal preparado.\n'
printf 'Ollama: %s\n' "$OLLAMA_BIN"
printf 'Gerenciador Ollama: %s\n' "$OLLAMA_MANAGER"
printf 'Workspace de IA: %s\n' "$AI_ROOT"
printf 'Armazenamento de modelos: %s\n' "$MODEL_DIR"
printf 'Agent: systemctl --user status ialocal-agent.service\n'
printf 'Diretório isolado do agente: %s\n' "$(dirname "$APP_DIR")"
printf 'Verificador Chromium (instalação única): bash "%s/install-artifact-browser-runtime.sh"\n' "$APP_DIR"
if [[ -x "$APP_DIR/environment_provisioner.py" && -f "$APP_DIR/environment-manifest.json" ]]; then
  python3 "$APP_DIR/environment_provisioner.py" --manifest "$APP_DIR/environment-manifest.json" --ai-root "$AI_ROOT" --agent-version "$EXPECTED_AGENT_VERSION" --summary || log "Diagnóstico inicial incompleto; consulte Configuração > Ambiente."
fi
printf '\nAbra https://kaio2571.github.io/IAlocal/pages/setup.html para verificar e controlar o ambiente.\n'
