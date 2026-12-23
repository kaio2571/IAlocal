#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
AGENT_ROOT="$(dirname "$SCRIPT_DIR")"
if [[ -n "${IALOCAL_AI_ROOT:-}" ]]; then
  AI_ROOT="$IALOCAL_AI_ROOT"
elif [[ "$(basename "$SCRIPT_DIR")" == "app" && "$(basename "$AGENT_ROOT")" == "ialocal-agent" ]]; then
  AI_ROOT="$(dirname "$(dirname "$AGENT_ROOT")")"
else
  AI_ROOT="$HOME/.local/share/ialocal/AI"
fi
RUNTIME_ROOT="$AI_ROOT/Agents/ialocal-agent/browser-verifier"
PYTHON_BIN="${PYTHON_BIN:-python3}"
BROWSER_PATH="$RUNTIME_ROOT/browsers"

if [[ "${EUID:-$(id -u)}" -eq 0 ]]; then
  printf '[IAlocal] Execute este instalador com o mesmo usuário não-root que executa o IAlocal Agent.\n' >&2
  exit 1
fi

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  printf '[IAlocal] Python 3 não encontrado: %s\n' "$PYTHON_BIN" >&2
  exit 1
fi

mkdir -p "$RUNTIME_ROOT"
"$PYTHON_BIN" -m venv "$RUNTIME_ROOT"
"$RUNTIME_ROOT/bin/python" -m pip install --disable-pip-version-check "playwright==1.57.0"
PLAYWRIGHT_BROWSERS_PATH="$BROWSER_PATH" \
  "$RUNTIME_ROOT/bin/python" -m playwright install chromium

if ! PLAYWRIGHT_BROWSERS_PATH="$BROWSER_PATH" "$RUNTIME_ROOT/bin/python" - <<'PY'
from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        headless=True,
        channel="chromium",
        chromium_sandbox=True,
    )
    browser.close()
print("Chromium runtime ready")
PY
then
  printf '[IAlocal] Chromium foi baixado, mas não conseguiu iniciar. Verifique as bibliotecas do Chromium e o suporte do kernel a user namespaces/sandbox.\n' >&2
  exit 1
fi

printf '[IAlocal] Verificador isolado instalado em: %s\n' "$RUNTIME_ROOT"
printf '[IAlocal] Reinicie o IAlocal Agent para atualizar o estado do runtime.\n'
