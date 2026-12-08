#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Physical validation gate for the Qwen3-Coder-Next F16 MoE Direct-I/O v3 path.
# Runs only as the current user. Does not modify GGUF files or install packages.

set -Eeuo pipefail

readonly EXPECTED_AGENT_VERSION="0.31.6"
readonly EXPECTED_PATCH_VERSION="qwen3next-expert-demand-paging-v3-cpu-dio-staging"
readonly API_ROOT="http://127.0.0.1:47653"
readonly API_RUNTIME="$API_ROOT/v1/models/gguf/runtime"
readonly MODEL_PATH="/mnt/AILocal/AI/Models/Qwen3-Coder-Next-F16/Qwen3-Coder-Next-00001-of-00004.gguf"
readonly RUNTIME_UNIT="ialocal-llama-cpp.service"
readonly AGENT_UNIT="ialocal-agent.service"
readonly UPDATE_UNIT="ialocal-agent-update.service"
readonly OUT="$HOME/Downloads/qwen-direct-io-v3-validation.txt"
readonly TRACE="$HOME/Downloads/qwen-direct-io-v3-pread.txt"

TRACE_PID=""

log() { printf '[QWEN-DIO-V3] %s\n' "$*"; }
fail() { log "FAIL: $*"; exit 1; }

api_get() {
    curl --noproxy '*' --fail --silent --show-error --max-time 20 \
        -H "Origin: https://kaio2571.github.io" \
        -H 'X-IAlocal-Client: web-v1' \
        "$1"
}

api_post() {
    curl --noproxy '*' --fail --silent --show-error --max-time 30 \
        -X POST "$1" \
        -H "Origin: https://kaio2571.github.io" \
        -H 'X-IAlocal-Client: web-v1' \
        -H 'Content-Type: application/json' \
        --data "$2"
}

runtime_status() { api_get "$API_RUNTIME"; }

cleanup_trace() {
    if [[ -n "$TRACE_PID" ]]; then
        kill -INT "$TRACE_PID" 2>/dev/null || true
        wait "$TRACE_PID" 2>/dev/null || true
        TRACE_PID=""
    fi
}

mkdir -p "$HOME/Downloads"
exec 3>&1
exec > "$OUT" 2>&1
trap '
    result=$?
    cleanup_trace
    exec 1>&3 2>&1
    if (( result == 0 )); then
        printf "VALIDAÇÃO APROVADA\nRelatório: %s\nTrace: %s\n" "$OUT" "$TRACE"
        tail -n 18 "$OUT"
    else
        printf "VALIDAÇÃO NÃO CONCLUÍDA (código %s)\nRelatório: %s\n" "$result" "$OUT"
        tail -n 70 "$OUT"
    fi
    exit "$result"
' EXIT

for command in curl jq strace systemctl journalctl; do
    command -v "$command" >/dev/null 2>&1 || fail "dependência ausente: $command"
done
[[ -w "$HOME/Downloads" ]] || fail "~/Downloads não está disponível para gravação."
[[ -f "$MODEL_PATH" ]] || fail "primeiro shard GGUF não encontrado: $MODEL_PATH"

log "1/7 Atualizando o Agent pelo serviço de atualização existente."
systemctl --user start "$UPDATE_UNIT"
systemctl --user is-active --quiet "$AGENT_UNIT" || fail "Agent não ficou ativo após a atualização."

health=""
version="indisponível"
for ((attempt=0; attempt<90; attempt++)); do
    health="$(api_get "$API_ROOT/health" 2>/dev/null || true)"
    version="$(jq -r '.version // empty' <<<"$health" 2>/dev/null || true)"
    [[ "$version" == "$EXPECTED_AGENT_VERSION" ]] && break
    sleep 2
done
[[ "$version" == "$EXPECTED_AGENT_VERSION" ]] || fail "Agent esperado $EXPECTED_AGENT_VERSION; versão observada: $version."
log "Agent $version confirmado."

log "2/7 Consultando estado atual do llama.cpp."
runtime="$(runtime_status)"
build_patch="$(jq -r '.build_patch_version // empty' <<<"$runtime")"
build_status="$(jq -r '.build_status // empty' <<<"$runtime")"
build_active="$(jq -r '.build_active // false' <<<"$runtime")"

if [[ "$build_patch" != "$EXPECTED_PATCH_VERSION" || "$build_status" != "built" || "$build_active" == "true" ]]; then
    if [[ "$(jq -r '.service_active // false' <<<"$runtime")" == "true" || "$(jq -r '.server_healthy // false' <<<"$runtime")" == "true" ]]; then
        [[ "$(jq -r '.managed // false' <<<"$runtime")" == "true" ]] || fail "Existe servidor llama.cpp externo; não será encerrado automaticamente."
        log "Parando a instância gerenciada antiga antes do rebuild."
        api_post "$API_RUNTIME/stop" '{}' >/dev/null
        for ((attempt=0; attempt<90; attempt++)); do
            runtime="$(runtime_status)"
            [[ "$(jq -r '.service_active // false' <<<"$runtime")" == "false" ]] && break
            sleep 2
        done
        [[ "$(jq -r '.service_active // false' <<<"$runtime")" == "false" ]] || fail "A instância antiga não parou."
    fi

    log "3/7 Recompilando llama.cpp com o patch de origem v3."
    api_post "$API_RUNTIME/build" '{}' > "$OUT.build.json"
    for ((attempt=0; attempt<1200; attempt++)); do
        runtime="$(runtime_status)"
        build_status="$(jq -r '.build_status // empty' <<<"$runtime")"
        build_patch="$(jq -r '.build_patch_version // empty' <<<"$runtime")"
        build_active="$(jq -r '.build_active // false' <<<"$runtime")"
        if [[ "$build_status" == "failed" && "$build_active" != "true" ]]; then
            jq '{build_status,build_error,build_diagnostic,build_log_tail}' <<<"$runtime"
            fail "build do llama.cpp falhou."
        fi
        if [[ "$build_status" == "built" && "$build_patch" == "$EXPECTED_PATCH_VERSION" && "$build_active" != "true" ]]; then
            break
        fi
        sleep 2
    done
else
    log "Build já está na versão v3; rebuild desnecessário."
fi

runtime="$(runtime_status)"
jq -e --arg patch "$EXPECTED_PATCH_VERSION" \
    '.build_status == "built" and .build_patch_version == $patch and .build_active == false' \
    <<<"$runtime" >/dev/null || fail "binários não confirmam o patch v3."
log "Patch v3 confirmado no estado persistido do build."

log "4/7 Executando preflight do perfil Qwen3Next."
payload="$(jq -cn --arg path "$MODEL_PATH" \
    '{model_path:$path,context_size:2048,gpu_layers:4,moe_cache_mib:256,moe_cache_cpu_share:0.0}')"
preflight="$(api_post "$API_RUNTIME/preflight" "$payload")"
printf '%s\n' "$preflight" > "$OUT.preflight.json"
jq '{model_name,architecture,shard_count,capacity:{status:.capacity.status,source_patch_version:.capacity.source_patch_version,source_patch_ready:.capacity.source_patch_ready,requires_rebuild:.capacity.requires_rebuild,gpu_layers:.capacity.gpu_layers,moe_cache_mib:.capacity.moe_cache_mib,vram_available_bytes:.capacity.vram_available_bytes,gpu_memory_required_estimate_bytes:.capacity.gpu_memory_required_estimate_bytes}}' <<<"$preflight"
jq -e --arg patch "$EXPECTED_PATCH_VERSION" \
    '.capacity.status == "pass" and .capacity.source_patch_version == $patch and .capacity.source_patch_ready == true and .capacity.requires_rebuild == false' \
    <<<"$preflight" >/dev/null || fail "preflight não aprovou o perfil GPU MoE com o patch v3."

log "5/7 Iniciando o perfil validado: contexto 2048, GPU layers 4, cache MoE 256 MiB."
started="$(api_post "$API_RUNTIME/start" "$payload")"
printf '%s\n' "$started" > "$OUT.start.json"

current_state=""
for ((attempt=0; attempt<900; attempt++)); do
    runtime="$(runtime_status)"
    current_state="$(jq -r '.state // empty' <<<"$runtime")"
    if [[ "$(jq -r '.server_healthy // false' <<<"$runtime")" == "true" && "$(jq -r '.available // false' <<<"$runtime")" == "true" ]]; then
        break
    fi
    [[ "$current_state" != "failed" ]] || {
        jq '{state,reason,build_error,build_diagnostic}' <<<"$runtime"
        fail "runtime falhou ao carregar o modelo."
    }
    sleep 2
done
[[ "$(jq -r '.server_healthy // false' <<<"$runtime")" == "true" && "$(jq -r '.available // false' <<<"$runtime")" == "true" ]] || fail "servidor não ficou saudável/gerenciado."
pid="$(systemctl --user show "$RUNTIME_UNIT" --property=MainPID --value)"
[[ "$pid" =~ ^[1-9][0-9]*$ ]] || fail "PID do llama-server não foi identificado."

log "6/7 Capturando pread64 durante o smoke test de inferência."
: > "$TRACE"
strace -f -qq -yy -s 0 -e trace=pread64 -o "$TRACE" -p "$pid" &
TRACE_PID=$!
sleep 2
kill -0 "$TRACE_PID" 2>/dev/null || fail "strace não conseguiu anexar ao llama-server."

smoke="$(curl --noproxy '*' --fail --silent --show-error --max-time 600 \
    -X POST "$API_RUNTIME/smoke-test" \
    -H "Origin: https://kaio2571.github.io" \
    -H 'X-IAlocal-Client: web-v1' \
    -H 'Content-Type: application/json' --data '{}')"
printf '%s\n' "$smoke" > "$OUT.smoke.json"
cleanup_trace
jq -e '.status == "passed" and .local_only == true' <<<"$smoke" >/dev/null || fail "smoke test não foi aprovado."

if grep -E '= -1 (EFAULT|EINVAL|EIO|EBADF)' "$TRACE"; then
    fail "Direct I/O retornou erro no caminho real de especialistas."
fi
grep -q 'Qwen3-Coder-Next-' "$TRACE" || fail "strace não observou acesso aos shards Qwen."
read_count="$(grep -Ec '= [1-9][0-9]*
runtime="$(runtime_status)"
jq -e --arg patch "$EXPECTED_PATCH_VERSION" \
    '.state == "running" and .available == true and .server_healthy == true and .build_patch_version == $patch and .last_smoke_test.status == "passed"' \
    <<<"$runtime" >/dev/null || fail "o estado final não satisfaz todos os gates."
jq '{state,available,server_healthy,build_status,build_patch_version,last_smoke_test}' <<<"$runtime"
log "PREAD64_OK=$read_count"
journalctl --user -u "$RUNTIME_UNIT" -n 100 --no-pager | grep -E 'direct I/O|mmap|Qwen3Next|llama_server' || true
log "Gate físico concluído. O runtime permanece ativo."
 "$TRACE" || true)"
[[ "$read_count" =~ ^[1-9][0-9]*$ ]] || fail "smoke test passou, mas nenhuma leitura pread64 bem-sucedida foi capturada."

log "7/7 Conferindo estado final e journal."
journal="$(grep -E 'direct I/O|mmap|Qwen3Next|llama_server' <<<"$journal" || true
grep -q 'reading the uploaded experts with direct I/O' <<<"$journal" || fail "o leitor Direct I/O MoE não registrou inicialização."
runtime="$(runtime_status)"
jq -e --arg patch "$EXPECTED_PATCH_VERSION" \
    '.state == "running" and .available == true and .server_healthy == true and .build_patch_version == $patch and .last_smoke_test.status == "passed"' \
    <<<"$runtime" >/dev/null || fail "o estado final não satisfaz todos os gates."
jq '{state,available,server_healthy,build_status,build_patch_version,last_smoke_test}' <<<"$runtime"
log "PREAD64_OK=$read_count"
journalctl --user -u "$RUNTIME_UNIT" -n 100 --no-pager | grep -E 'direct I/O|mmap|Qwen3Next|llama_server' || true
log "Gate físico concluído. O runtime permanece ativo."
