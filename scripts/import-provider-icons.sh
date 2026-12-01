#!/usr/bin/env bash
set -euo pipefail

ZIP_PATH="${1:-}"
if [[ -z "$ZIP_PATH" || ! -f "$ZIP_PATH" ]]; then
  echo "Uso: bash scripts/import-provider-icons.sh /caminho/IAlocal-provider-icons.zip" >&2
  exit 2
fi

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "Execute dentro de um clone Git do IAlocal." >&2
  exit 2
}
cd "$REPO_ROOT"

REMOTE_URL="$(git remote get-url origin)"
case "$REMOTE_URL" in
  *github.com/kaio2571/IAlocal.git|*github.com/kaio2571/IAlocal) ;;
  *) echo "O remote origin não aponta para kaio2571/IAlocal: $REMOTE_URL" >&2; exit 2 ;;
esac

BRANCH="transfer/provider-icons-pack"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "A árvore de trabalho contém alterações. Faça commit/stash antes de continuar." >&2
  exit 2
fi

git fetch origin "$BRANCH"
git switch -C "$BRANCH" "origin/$BRANCH"

python3 - "$ZIP_PATH" "$REPO_ROOT" <<'PY'
import hashlib, json, stat, sys, zipfile
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

archive = Path(sys.argv[1]).expanduser().resolve()
root = Path(sys.argv[2]).resolve()
target_prefix = "assets/provider-icons/"
expected_count = 1001

if not zipfile.is_zipfile(archive):
    raise SystemExit("Arquivo não é um ZIP válido.")

with zipfile.ZipFile(archive) as zf:
    entries = {}
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = info.filename
        path = PurePosixPath(name)
        mode = (info.external_attr >> 16) & 0xFFFF
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise SystemExit(f"Caminho inseguro no ZIP: {name}")
        if not name.startswith(target_prefix):
            raise SystemExit(f"Entrada fora do diretório esperado: {name}")
        if stat.S_ISLNK(mode):
            raise SystemExit(f"Link simbólico não permitido: {name}")
        if name in entries:
            raise SystemExit(f"Entrada duplicada: {name}")
        entries[name] = info

    manifest_path = target_prefix + "manifest.json"
    readme_path = target_prefix + "README.md"
    if manifest_path not in entries or readme_path not in entries:
        raise SystemExit("O pacote precisa conter manifest.json e README.md.")
    manifest = json.loads(zf.read(manifest_path))
    listed = manifest.get("icons", [])
    svg_entries = {name for name in entries if name.lower().endswith(".svg")}
    if manifest.get("svg_count") != expected_count or len(listed) != expected_count:
        raise SystemExit("O manifesto não declara exatamente 1.001 SVGs.")
    if len(svg_entries) != expected_count:
        raise SystemExit(f"Esperados 1.001 SVGs; encontrados {len(svg_entries)}.")

    manifest_paths = set()
    verified_bytes = 0
    for item in listed:
        name = item.get("asset_path")
        if not isinstance(name, str) or name not in svg_entries or name in manifest_paths:
            raise SystemExit(f"Entrada inválida/duplicada no manifesto: {name}")
        payload = zf.read(name)
        if len(payload) != item.get("bytes"):
            raise SystemExit(f"Tamanho divergente: {name}")
        if hashlib.sha256(payload).hexdigest() != item.get("sha256"):
            raise SystemExit(f"SHA-256 divergente: {name}")
        if not payload or b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
            raise SystemExit(f"SVG vazio ou com declaração DTD/ENTITY: {name}")
        try:
            parsed = ET.fromstring(payload)
        except ET.ParseError as exc:
            raise SystemExit(f"XML SVG inválido ({name}): {exc}")
        if not str(parsed.tag).lower().endswith("svg"):
            raise SystemExit(f"Raiz XML não é SVG: {name}")
        manifest_paths.add(name)
        verified_bytes += len(payload)

    if manifest_paths != svg_entries:
        raise SystemExit("O manifesto não cobre exatamente todos os SVGs.")

    for name, info in entries.items():
        payload = zf.read(info)
        destination = root / Path(*PurePosixPath(name).parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        resolved_parent = destination.parent.resolve()
        if root not in resolved_parent.parents and resolved_parent != root:
            raise SystemExit(f"Destino escapou do repositório: {name}")
        if destination.exists() and destination.is_symlink():
            raise SystemExit(f"Destino é link simbólico: {destination}")
        destination.write_bytes(payload)

print(f"Validado e extraído: {len(svg_entries)} SVGs; {verified_bytes:,} bytes.")
print(f"Manifesto preservado: {manifest.get('source_archive_sha256')}")
PY

git add assets/provider-icons
git diff --cached --quiet && { echo "Nenhum arquivo novo foi preparado."; exit 2; }
git commit -m "Add canonical local provider icon pack (1001 SVGs)"
git push origin "$BRANCH"
echo "Pacote enviado para origin/$BRANCH. A branch está pronta para CI e revisão do PR."
