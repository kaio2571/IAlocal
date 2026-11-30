#!/usr/bin/env bash
set -Eeuo pipefail

AI_ROOT="${IALOCAL_AI_ROOT:?IALOCAL_AI_ROOT is required}"
APP_ROOT="${IALOCAL_AGENT_APP:?IALOCAL_AGENT_APP is required}"
DATA_ROOT="$AI_ROOT/Speech/Kokoro"
MODEL_DIR="$DATA_ROOT/models"
CACHE_DIR="$DATA_ROOT/cache"
VENV="$AI_ROOT/Environments/kokoro-tts"
SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE_FILE="$SERVICE_DIR/ialocal-kokoro-tts.service"
MODEL_FILE="$MODEL_DIR/kokoro_int8_fp16.litertlm"
MODEL_REPO="litert-community/Kokoro-82M"

log(){ printf '\n[IAlocal TTS] %s\n' "$*"; }
fail(){ printf '\n[ERRO TTS] %s\n' "$*" >&2; exit 1; }

mkdir -p "$MODEL_DIR" "$CACHE_DIR" "$SERVICE_DIR" "$(dirname "$VENV")"
command -v python3 >/dev/null 2>&1 || fail "Python 3 não encontrado."
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' || fail "Python 3.10+ é necessário."
command -v systemctl >/dev/null 2>&1 || fail "systemd não encontrado."
systemctl --user show-environment >/dev/null 2>&1 || fail "systemd --user indisponível."

if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV" || fail "Não foi possível criar o ambiente virtual do TTS."
fi
"$VENV/bin/python" -m pip install --disable-pip-version-check --upgrade pip
"$VENV/bin/python" -m pip install --disable-pip-version-check -r "$APP_ROOT/tts/requirements.txt"

if [[ ! -s "$MODEL_FILE" ]]; then
  log "Baixando Kokoro-82M LiteRT (~295 MB)."
  "$VENV/bin/python" - "$MODEL_DIR" <<'PY'
import sys
from huggingface_hub import hf_hub_download
path = hf_hub_download(
    repo_id="litert-community/Kokoro-82M",
    filename="kokoro_int8_fp16.litertlm",
    local_dir=sys.argv[1],
)
print(path)
PY
fi
[[ -s "$MODEL_FILE" ]] || fail "O bundle Kokoro não foi encontrado após o download."
MODEL_SIZE="$(stat -c %s "$MODEL_FILE")"
(( MODEL_SIZE > 100000000 )) || fail "O bundle Kokoro parece incompleto (tamanho inesperado)."
MODEL_SHA256="$(sha256sum "$MODEL_FILE" | awk '{print $1}')"
printf '%s  %s\n' "$MODEL_SHA256" "$MODEL_FILE" > "$MODEL_DIR/SHA256SUMS"

install -m 0644 "$APP_ROOT/tts/kokoro_server.py" "$AI_ROOT/Agents/ialocal-agent/app/kokoro_server.py"
cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=IAlocal Kokoro Portuguese Text-to-Speech
After=default.target

[Service]
Type=simple
ExecStart=$VENV/bin/python $AI_ROOT/Agents/ialocal-agent/app/kokoro_server.py --model $MODEL_FILE --cache $CACHE_DIR --voice pf_dora
Restart=on-failure
RestartSec=4
Environment=PYTHONDONTWRITEBYTECODE=1
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths="$CACHE_DIR" "$MODEL_DIR"
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
UMask=0077

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now ialocal-kokoro-tts.service
for _ in $(seq 1 30); do
  if curl --silent --fail --max-time 1 http://127.0.0.1:47654/health >/dev/null; then break; fi
  sleep 1
done
curl --silent --fail --max-time 2 http://127.0.0.1:47654/health >/dev/null || {
  systemctl --user status ialocal-kokoro-tts.service --no-pager || true
  journalctl --user -u ialocal-kokoro-tts.service -n 40 --no-pager || true
  fail "O serviço Kokoro não ficou pronto."
}
log "Kokoro instalado e ativo."
printf 'Modelo: %s (%s bytes)\nSHA-256: %s\n' "$MODEL_FILE" "$MODEL_SIZE" "$MODEL_SHA256"
