// Painel do runtime llama.cpp adaptativo.
import {GGUF_RUNTIME_URL} from "../core/config.js";
import {$, bytes} from "../core/dom.js";

function llamaRuntimeFetch(path="",options={}){
  const method=options.method||"GET";
  const init={method,mode:"cors",credentials:"omit",cache:"no-store",
    headers:{"X-IAlocal-Client":"web-v1",...(method==="GET"?{}:{"Content-Type":"application/json"})},
    targetAddressSpace:"loopback"};
  if(method!=="GET")init.body=JSON.stringify(options.body||{});
  return fetch(GGUF_RUNTIME_URL+path,init).then(async response=>{
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    return data;
  });
}
function llamaRuntimeErrorLabel(code){
  const labels={
    llama_build_prerequisites_missing:"Dependências de compilação incompletas",
    llama_memory_budget_below_safe_minimum:"RAM disponível insuficiente para reservar margem segura",
    llama_insufficient_system_memory:"O orçamento de RAM não comporta este modelo",
    llama_insufficient_vram:"A VRAM livre não comporta as camadas solicitadas",
    llama_vulkan_gpu_unavailable:"Vulkan físico não está disponível",
    llama_vulkan_build_required:"O executor precisa ser compilado com Vulkan para usar GPU",
    llama_context_exceeds_native_limit:"Contexto solicitado excede o limite declarado no GGUF",
    llama_not_built:"llama.cpp ainda não foi compilado",
    llama_runtime_revision_mismatch:"Os binários pertencem a outra revisão do llama.cpp; recompile a base fixada antes de iniciar.",
    systemd_user_unavailable:"systemd --user indisponível nesta sessão",
    llama_build_in_progress:"A compilação já está em andamento",
    llama_runtime_start_in_progress:"O runtime ainda está inicializando ou encerrando; aguarde a estabilização antes de trocar de modelo",
    llama_runtime_busy:"A fila local está cheia ou expirou; há uma execução ativa e até duas solicitações aguardando.",
    llama_qwen3next_patch_rebuild_required:"Recompile o llama.cpp para ativar o carregamento sob demanda dos especialistas Qwen3-Next",
    llama_smoke_test_timeout:"O teste de inferência excedeu o tempo limite",
    llama_smoke_test_connection_failed:"Não foi possível conectar ao servidor de inferência",
    llama_smoke_test_response_invalid:"O servidor retornou uma resposta inválida",
    llama_smoke_test_empty_response:"O servidor não gerou conteúdo",
    llama_invalid_moe_cache_mib:"O tamanho do cache MoE deve ser 0 ou entre 64 e 4096 MiB",
    llama_moe_cache_mib_below_minimum:"O cache MoE mínimo é de 64 MiB",
    llama_invalid_moe_cache_host_mib:"O cache MoE no host deve ser 0 ou entre 64 e 2048 MiB",
    llama_moe_cache_host_mib_below_minimum:"O cache MoE no host mínimo é de 64 MiB",
    llama_moe_cache_host_requires_gpu_cache:"O cache MoE no host exige o cache MoE na GPU",
    llama_invalid_moe_cache_cpu_share:"A proporção de faltas calculadas pela CPU deve estar entre 0 e 1",
    llama_invalid_speculative_mode:"Modo de speculative decoding não suportado",
    llama_speculative_mode_requires_reload:"O perfil speculative mudou. Descarregue o modelo ativo e carregue-o novamente para aplicar a nova configuração.",
    llama_moe_cache_share_requires_cache:"A proporção de CPU só pode ser definida com o cache MoE habilitado",
    llama_moe_cache_requires_gpu_layers:"O cache MoE exige pelo menos uma camada na GPU",
    llama_moe_cache_model_unsupported:"O cache experimental desta etapa só aceita Qwen3-Coder-Next/Qwen3Next com 512 especialistas",
    llama_build_failed:"A compilação do llama.cpp falhou",
    llama_expected_binary_missing:"A compilação terminou sem produzir llama-cli e llama-server executáveis",
    llama_binary_version_probe_failed:"Os binários foram gerados, mas falharam na verificação --version",
    llama_pinned_commit_verification_failed:"A fonte do llama.cpp não corresponde ao commit fixado",
    llama_source_tree_dirty:"A árvore local do llama.cpp contém alterações inesperadas",
    llama_moe_cache_source_missing:"O código-fonte do cache MoE não foi encontrado",
    llama_vulkan_build_not_selected:"O build terminou sem Vulkan, embora o pré-requisito estivesse disponível; revise o diagnóstico antes de continuar",
    llama_build_did_not_produce_binaries:"A compilação terminou sem produzir os binários esperados",
    llama_build_poll_timeout:"A compilação continua em andamento; atualize o estado para retomar o acompanhamento",
    llama_runtime_other_model_active:"Outro modelo está ativo; descarregue-o antes de selecionar outro",
    llama_active_model_requires_diagnostics:"O modelo já está carregado, mas sua validação não passou; consulte os detalhes antes de tentar novamente",
    llama_adaptive_capacity_pressure:"Mesmo após reduzir o contexto, o pré-flight ainda prevê pressão de recursos. O carregamento automático foi bloqueado para preservar o sistema",
    llama_smoke_test_not_passed:"O smoke test não confirmou inferência válida",
    llama_runtime_validation_not_persisted:"O runtime não persistiu o resultado da validação",
    llama_runtime_start_poll_timeout:"O carregamento ainda não foi confirmado; atualize o estado para retomar a verificação",
    llama_server_not_healthy:"O serviço não atingiu estado saudável",
    llama_external_server_not_managed:"Foi detectado um servidor externo não gerenciado pelo IAlocal",
  };
  const value=String(code||"runtime_error");
  if(value.startsWith("llama_smoke_test_http_"))return "Servidor de inferência respondeu HTTP "+value.slice("llama_smoke_test_http_".length);
  if(value.startsWith("llama_build_step_failed:"))return "Uma etapa da compilação falhou: "+value.slice("llama_build_step_failed:".length).replaceAll("_"," ");
  return labels[value]||value.replaceAll("_"," ");
}
export function populateLlamaRuntimeModels(models){
  const select=$("llamaModelSelect");if(!select)return;
  const previous=select.value;
  const candidates=(Array.isArray(models)?models:[]).filter(item=>{
    if(item?.source!=="model-file"||typeof item.path!=="string"||typeof item.relative_path!=="string"||!String(item.name||"").toLowerCase().endsWith(".gguf"))return false;
    const shard=String(item.name).match(/-(\d{5})-of-(\d{5})\.gguf$/i);
    return !shard||shard[1]==="00001";
  }).sort((a,b)=>String(a.name).localeCompare(String(b.name),"pt-BR"));
  select.replaceChildren();
  if(!candidates.length){
    const option=document.createElement("option");option.value="";option.textContent="Nenhum GGUF reconhecido no inventário";select.appendChild(option);
    select.disabled=true;return;
  }
  candidates.forEach(item=>{
    const option=document.createElement("option");
    option.value=item.path;
    option.dataset.relativePath=item.relative_path;
    option.textContent=String(item.name)+" · "+bytes(item.size_bytes);
    option.title=item.relative_path;
    select.appendChild(option);
  });
  select.disabled=false;
  const preferred=candidates.find(item=>/qwen3[-_ ]?coder[-_ ]?next/i.test(String(item.name||"")));
  select.value=candidates.some(item=>item.path===previous)?previous:(preferred||candidates[0]).path;
}
function llamaRuntimeSelectedModel(){
  const select=$("llamaModelSelect");
  const option=select?.selectedOptions?.[0];
  return {
    path:select?.value||"",
    relativePath:option?.dataset?.relativePath||"",
    label:option?.textContent||"",
    isQwen:/qwen3[- ]?coder[- ]?next|qwen3next/i.test(option?.textContent||"")
  };
}
function llamaRuntimeManualOptions(){
  return {
    context_size:Number($("llamaContextSize")?.value||2048),
    gpu_layers:Number($("llamaGpuLayers")?.value||0),
    moe_cache_mib:Number($("llamaMoeCacheMiB")?.value||0),
    moe_cache_cpu_share:Number($("llamaMoeCacheCpuShare")?.value||0),
    moe_cache_host_mib:Number($("llamaMoeCacheHostMiB")?.value||0),
    speculative_mode:String($("llamaSpeculativeMode")?.value||"off")
  };
}
function llamaRuntimeSetBusy(value){
  window.ialocalLlamaRuntimeBusy=Boolean(value);
  document.querySelectorAll("[data-llama-runtime-action],#llamaRuntimeAutoLoadButton").forEach(button=>{
    button.disabled=Boolean(value);
  });
  const manual=$("llamaManualProfileToggle");
  if(manual)manual.disabled=Boolean(value);
  const resident=$("llamaResidentMode");
  if(resident)resident.disabled=Boolean(value);
  const model=$("llamaModelSelect");
  if(model)model.disabled=Boolean(value)||!model.value;
  const speculative=$("llamaSpeculativeMode");
  if(speculative)speculative.disabled=Boolean(value);
  const refresh=$("llamaRuntimeRefreshButton");
  if(refresh)refresh.disabled=Boolean(value);
  const fields=$("llamaManualProfileFields");
  if(fields)fields.disabled=!manual?.checked||Boolean(value);
}
function llamaRuntimeReport(text){
  const report=$("llamaRuntimeDetails");
  if(report)report.textContent=String(text||"");
}
function llamaRuntimeState(text,kind=""){
  const state=$("llamaRuntimeState");
  if(!state)return;
  state.textContent=String(text||"");
  state.className="llama-runtime-state"+(kind?" is-"+kind:"");
}
function llamaRuntimeWait(ms){
  return new Promise(resolve=>window.setTimeout(resolve,ms));
}
async function llamaRuntimeWaitForBuild(selected,onUpdate,requireVulkan=false){
  const deadline=Date.now()+45*60*1000;
  let status=await llamaRuntimeFetch();
  while(Date.now()<deadline){
    onUpdate?.(status);
    if(status.build_status==="failed"||status.build_error){
      throw new Error(status.build_error||"llama_build_failed");
    }
    const ready=Boolean(status.binary_ready);
    const revisionReady=status.pinned_revision_ready===true;
    const patchReady=!selected.isQwen||status.qwen3next_patch_ready===true;
    const backendReady=!requireVulkan||status.build_backend==="vulkan";
    if(!status.build_active&&ready&&revisionReady&&patchReady&&backendReady)return status;
    if(!status.build_active&&ready&&!revisionReady)throw new Error("llama_runtime_revision_mismatch");
    if(!status.build_active&&ready&&!patchReady)throw new Error("llama_qwen3next_patch_rebuild_required");
    if(!status.build_active&&ready&&patchReady&&!backendReady)throw new Error("llama_vulkan_build_not_selected");
    if(!status.build_active&&!ready)throw new Error(status.reason||"llama_build_did_not_produce_binaries");
    await llamaRuntimeWait(1800);
    status=await llamaRuntimeFetch();
  }
  throw new Error("llama_build_poll_timeout");
}
async function llamaRuntimeEnsureBuild(selected,status,onUpdate,manualOptions=null){
  const qwenNeedsPatch=selected.isQwen&&status.qwen3next_patch_ready!==true;
  const revisionNeedsRebuild=status.pinned_revision_ready!==true;
  const vulkanNeedsRebuild=status.vulkan_ready===true&&status.build_backend!=="vulkan";
  const needsBuild=!status.binary_ready||revisionNeedsRebuild||qwenNeedsPatch||vulkanNeedsRebuild;
  const requireVulkan=status.vulkan_ready===true;
  if(status.build_active)return llamaRuntimeWaitForBuild(selected,onUpdate,requireVulkan);
  if(!needsBuild)return status;
  if(!status.can_build)throw new Error(status.reason||"llama_build_prerequisites_missing");
  onUpdate?.({...status,state:"building"});
  await llamaRuntimeFetch("/build",{method:"POST",body:{}});
  return llamaRuntimeWaitForBuild(selected,onUpdate,requireVulkan);
}
function llamaRuntimeRecommendationText(result){
  const plan=result.recommendation||{};
  const capacity=result.capacity||{};
  const lines=[
    "Perfil automático: "+String(plan.profile_id||"não identificado"),
    "Contexto: "+String(plan.context_size||capacity.context_size||"desconhecido")+" tokens",
    "Camadas GPU: "+String(plan.gpu_layers??0),
    "Cache MoE GPU: "+String(plan.moe_cache_mib??0)+" MiB",
    "Cache MoE Host: "+String(plan.moe_cache_host_mib??capacity.moe_cache_host_mib??0)+" MiB",
    "Faltas do cache na CPU: "+(Number(plan.moe_cache_cpu_share||0)*100).toFixed(0)+"%",
    "KV Cache: "+String(capacity.kv_cache_type||"f16").toUpperCase(),
    "Flash Attention: "+String(capacity.flash_attention||"auto").toUpperCase(),
    "Batch/ubatch: "+String(capacity.batch_size??"auto")+"/"+String(capacity.ubatch_size??"auto"),
    "RADV_PERFTEST: "+String(capacity.radv_perftest||"padrão"),
    "Speculative Decoding: "+String(capacity.speculative_mode||plan.speculative_mode||"off"),
    "Reserva de speculative: "+(Number(capacity.speculative_memory_reserve_bytes||plan.speculative_memory_reserve_bytes)>0?bytes(Number(capacity.speculative_memory_reserve_bytes||plan.speculative_memory_reserve_bytes)):"nenhuma"),
    "Pré-flight: "+String(plan.capacity_status||"desconhecido").toUpperCase(),
    "Motivo: "+String(plan.reason||"não informado"),
    "Estimativa, não medição: "+(plan.estimate_only===true?"sim":"não confirmado"),
    "Medição física exigida: "+(plan.requires_host_measurement===true?"sim":"não informada")
  ];
  if(capacity.kv_cache_ram_budget_bytes>0){
    const share=Number(capacity.kv_cache_ram_share)||0.40;
    lines.push("KV Cache na RAM: "+bytes(capacity.system_ram_kv_estimate_bytes||0)+" estimados · teto de "+bytes(capacity.kv_cache_ram_budget_bytes));
    lines.push("Orçamento dinâmico: "+(share*100).toFixed(0)+"% de MemAvailable no início, limitado após pesos, buffers e reserva do sistema.");
  }
  if(capacity.kv_cache_ram_pressure===true)lines.push("Bloqueio: o KV Cache estimado excede o orçamento seguro de RAM.");
  if(capacity.resource_state)lines.push("Estado de recursos: "+String(capacity.resource_state));
  if(capacity.note)lines.push(String(capacity.note));
  return lines.join("\n");
}
function llamaRuntimeRenderRecommendation(result){
  const plan=result.recommendation||{};
  const summary=$("llamaRuntimeProfileSummary");
  if(summary){
    const name=plan.profile_id==="qwen3next-vulkan-moe-cache"
      ?"Qwen3-Next · Vulkan experimental"
      :plan.profile_id==="qwen3next-cpu-demand-paged"
        ?"Qwen3-Next · CPU demand-paged"
        :plan.profile_id==="generic-vulkan-adaptive"
          ?"GGUF · Vulkan adaptativo"
          :"GGUF · CPU";
    summary.textContent=name+" · "+String(plan.context_size||2048)+" tokens · "+
      String(plan.reason||"perfil selecionado por pré-flight local");
  }
  llamaRuntimeReport(llamaRuntimeRecommendationText(result));
}
function renderLlamaRuntimeBuildOutput(status){
  const panel=$("llamaRuntimeBuildOutputPanel");
  const output=$("llamaRuntimeBuildOutput");
  if(!panel||!output)return;
  const value=String(status.build_log_tail||"");
  const active=Boolean(status.build_active);
  panel.hidden=!value.trim()&&!active;
  const statusNode=$("llamaRuntimeBuildOutputStatus");
  if(statusNode){
    statusNode.textContent=active
      ?"Atualização automática · a cada 1,8 s"
      :status.build_status==="failed"?"Build encerrado com erro"
        :status.binary_ready?"Última compilação concluída":"Sem compilação ativa";
  }
  if(output.textContent!==value){
    const nearBottom=output.scrollHeight-output.clientHeight-output.scrollTop<72;
    output.textContent=value||"Aguardando a primeira saída do compilador…";
    if(nearBottom)output.scrollTop=output.scrollHeight;
  }
}
function renderLlamaRuntimeStatus(status){
  renderLlamaRuntimeBuildOutput(status);
  const stateNode=$("llamaRuntimeState"),details=$("llamaRuntimeDetails");
  if(!stateNode||!details)return;
  const states={not_built:"Não compilado",built:"Compilado · parado",stopped:"Compilado · parado",
    building:"Compilação em andamento",queued:"Compilação na fila",starting:"Carregando modelo",
    running:"Servidor ativo",running_external:"Servidor externo detectado",failed:"Falha na compilação",
    state_unreadable:"Estado local ilegível"};
  const inferenceValidated=Boolean(status.available&&status.last_smoke_test?.status==="passed");
  const lastWarmup=status.last_warmup||{};
  const residencyReady=Boolean(inferenceValidated&&status.resident_enabled&&lastWarmup.status==="passed");
  stateNode.textContent=(residencyReady
    ?"Modelo carregado · aquecido · residência ativa"
    :inferenceValidated
      ?"Modelo carregado · inferência validada"
      :(states[status.state]||status.state||"Estado desconhecido"))+
    (status.available?" · API local saudável":"");
  stateNode.className="llama-runtime-state"+(status.available?" is-ready":status.state==="failed"?" is-error":"");
  const memory=status.memory||{};
  const capacity=status.capacity_preflight||{};
  const checks=Array.isArray(status.prerequisite_checks)?status.prerequisite_checks:[];
  const failed=checks.filter(item=>!item.ok);
  const lastSmoke=status.last_smoke_test||{};
  const selected=llamaRuntimeSelectedModel();
  const activeManaged=Boolean(status.available&&status.managed&&status.service_active);
  const lines=[
    "Backend de compilação: "+String(status.build_backend||"não selecionado").toUpperCase(),
    "RAM disponível no momento: "+(Number(memory.available_bytes)>0?bytes(memory.available_bytes):"desconhecida"),
    "Vulkan físico: "+((status.vulkan_devices||[]).join(", ")||"não confirmado"),
    "Driver Vulkan: "+String(status.vulkan_driver_name||"não identificado"),
    "Mesa: "+String(status.vulkan_mesa_version||"versão não identificada"),
    "RADV nogttspill: "+(status.radv_nogttspill_supported?"disponível (Mesa >= 25.2)":"não disponível/não confirmado"),
    "nogttspill ativo no perfil: "+(status.radv_nogttspill_enabled?"sim":"não"),
    "Vulkan pronto: "+(status.vulkan_ready?"sim":"não"),
    "Dependências ausentes/opcionais: "+(failed.map(item=>item.name).join(", ")||"nenhuma"),
    "Estado da compilação: "+String(status.build_status||"desconhecido")+(status.build_active?" · ativo":""),
    "Último teste de inferência: "+String(lastSmoke.status||"não executado"),
    "Pré-aquecimento: "+String(lastWarmup.status||"não executado"),
    "TTFT do warm-up: "+(Number.isFinite(Number(lastWarmup.first_fragment_ms))?String(lastWarmup.first_fragment_ms)+" ms":"não medido"),
    "Residência na sessão: "+(status.resident_enabled?"habilitada":"desabilitada"),
    "Speculative Decoding ativo: "+String(status.last_speculative_mode||"off"),
    (activeManaged?"Modelo ativo: ":"Último modelo configurado: ")+String(status.last_model||"nenhum"),
    "Motivo/bloqueio: "+(status.reason?llamaRuntimeErrorLabel(status.reason):"nenhum informado")
  ];
  if(Number(capacity.kv_cache_ram_budget_bytes)>0){
    const share=Number(capacity.kv_cache_ram_share)||0.40;
    lines.push("KV Cache na RAM: "+bytes(capacity.system_ram_kv_estimate_bytes||0)+" estimados · limite "+bytes(capacity.kv_cache_ram_budget_bytes));
    lines.push("Orçamento no carregamento: "+(share*100).toFixed(0)+"% de MemAvailable, descontando pesos e reserva de segurança.");
    lines.push("Posicionamento do KV Cache: "+(capacity.kv_cache_ram_placement==="system_ram"?"RAM do sistema":"não confirmado"));
  }
  if(capacity.kv_cache_ram_pressure===true)lines.push("Pressão de KV Cache: contexto bloqueado pelo limite adaptativo.");
  if(lastSmoke.status==="passed")lines.push("Smoke test: PASS");
  if(lastWarmup.status==="passed")lines.push("Warm-up: PASS · "+String(lastWarmup.duration_ms||0)+" ms total");
  if(lastWarmup.status==="failed"&&lastWarmup.error)lines.push("Falha no warm-up: "+llamaRuntimeErrorLabel(lastWarmup.error));
  if(status.resident_enable_error)lines.push("Autoinicialização não habilitada: "+llamaRuntimeErrorLabel(status.resident_enable_error));
  if(lastSmoke.status==="failed"&&lastSmoke.error)lines.push("Falha no último teste de inferência: "+llamaRuntimeErrorLabel(lastSmoke.error));
  if(status.build_patch_version)lines.push("Patch local do loader: "+String(status.build_patch_version)+" · "+String(status.build_patch_sha256||"SHA-256 ausente"));
  if(status.build_error)lines.push("Falha registrada: "+llamaRuntimeErrorLabel(status.build_error));
  if(status.build_diagnostic)lines.push("Diagnóstico original do systemd: "+String(status.build_diagnostic).slice(0,1200));
  if(selected.isQwen&&status.qwen3next_patch_ready!==true)lines.push("Qwen3-Next: o loader com patch de especialistas sob demanda será preparado antes do carregamento");
  details.textContent=lines.join("\n");
  const build=$("llamaRuntimeBuildButton"),stop=$("llamaRuntimeStopButton");
  const smoke=$("llamaRuntimeSmokeButton"),preflight=$("llamaRuntimePreflightButton");
  const primary=$("llamaRuntimeAutoLoadButton");
  const hasModel=Boolean(selected.path);
  const busy=Boolean(window.ialocalLlamaRuntimeBusy);
  const select=$("llamaModelSelect");
  if(select)select.disabled=busy||!hasModel;
  const manualControl=$("llamaManualProfileToggle");
  if(manualControl)manualControl.disabled=busy;
  const manual=Boolean(manualControl?.checked);
  const fields=$("llamaManualProfileFields");
  if(fields)fields.disabled=!manual||busy;
  if(build)build.disabled=busy||!status.can_build;
  if(stop)stop.disabled=busy||!status.can_stop;
  if(smoke)smoke.disabled=busy||!status.can_smoke_test;
  if(preflight)preflight.disabled=busy||!hasModel;
  if(primary){
    const otherModelActive=Boolean((status.server_healthy||status.service_active)&&status.last_model&&status.last_model!==selected.relativePath);
    primary.disabled=busy||!hasModel||otherModelActive;
    primary.textContent=manual?"Carregar com parâmetros manuais":"Preparar e carregar modelo";
    primary.title=otherModelActive?"Descarregue o modelo ativo antes de selecionar outro.":"";
  }
}
let llamaRuntimeStatusRequestSerial=0;
let llamaRuntimeBackgroundPollTimer=null;
function syncLlamaRuntimeBackgroundPolling(status){
  const shouldPoll=!window.ialocalLlamaRuntimeBusy&&Boolean(
    status?.build_active||(status?.service_active&&(!status?.available||!status?.inference_validated))||(status?.resident_mode&&!status?.resident_ready)
  );
  if(shouldPoll&&!llamaRuntimeBackgroundPollTimer){
    llamaRuntimeBackgroundPollTimer=window.setInterval(()=>{
      if(document.visibilityState!=="hidden")void refreshLlamaRuntimeStatus();
    },2500);
  }else if(!shouldPoll&&llamaRuntimeBackgroundPollTimer){
    window.clearInterval(llamaRuntimeBackgroundPollTimer);
    llamaRuntimeBackgroundPollTimer=null;
  }
}
export async function refreshLlamaRuntimeStatus(){
  const requestSerial=++llamaRuntimeStatusRequestSerial;
  const button=$("llamaRuntimeRefreshButton");
  if(button)button.disabled=true;
  try{
    const status=await llamaRuntimeFetch();
    if(requestSerial!==llamaRuntimeStatusRequestSerial)return null;
    renderLlamaRuntimeStatus(status);
    syncLlamaRuntimeBackgroundPolling(status);
    return status;
  }catch(error){
    if(requestSerial===llamaRuntimeStatusRequestSerial){
      llamaRuntimeState("Agente/runtime indisponível","error");
      llamaRuntimeReport(llamaRuntimeErrorLabel(error.message)+" · Confirme a conexão do IAlocal Agent.");
    }
    return null;
  }finally{
    if(button&&requestSerial===llamaRuntimeStatusRequestSerial){
      button.disabled=Boolean(window.ialocalLlamaRuntimeBusy);
    }
  }
}
async function llamaRuntimeWaitForModel(relativePath,onUpdate){
  const deadline=Date.now()+30*60*1000;
  let status=await llamaRuntimeFetch();
  while(Date.now()<deadline){
    if(status.server_healthy&&!status.managed)throw new Error("llama_external_server_not_managed");
    if(status.last_model&&status.last_model!==relativePath)throw new Error("llama_runtime_other_model_active");
    if(status.available){
      if(status.resident_mode){
        if(status.last_smoke_test?.status==="failed")throw new Error(status.last_smoke_test.error||"llama_smoke_test_not_passed");
        if(status.last_warmup?.status==="failed")throw new Error(status.last_warmup.error||"llama_warmup_failed");
        if(status.last_smoke_test?.status==="passed"&&status.last_warmup?.status==="passed")return status;
      }else{
        return status;
      }
      if(status.last_smoke_test?.status==="failed"){
        throw new Error(status.last_smoke_test.error||"llama_smoke_test_not_passed");
      }
    }
    if(status.service_active){
      onUpdate?.(status);
      await llamaRuntimeWait(2500);
      status=await llamaRuntimeFetch();
      continue;
    }
    if(status.state==="failed")throw new Error(status.reason||status.build_error||"llama_server_not_healthy");
    throw new Error("llama_server_not_healthy");
  }
  throw new Error("llama_runtime_start_poll_timeout");
}
async function llamaRuntimeRunSmokeAndConfirm(selected,residentMode){
  let status=await llamaRuntimeFetch();
  const smokePassed=status.last_smoke_test?.status==="passed";
  const warmupPassed=status.last_warmup?.status==="passed";
  if(!smokePassed||(residentMode&&!warmupPassed)){
    if(smokePassed&&residentMode&&status.last_warmup?.status==="failed"){
      const warmed=await llamaRuntimeFetch("/warmup",{method:"POST",body:{}});
      if(warmed.status!=="passed")throw new Error(warmed.error||"llama_warmup_failed");
    }else{
      const smoke=await llamaRuntimeFetch("/smoke-test",{method:"POST",body:{}});
      if(smoke.status!=="passed")throw new Error(smoke.error||"llama_smoke_test_not_passed");
      if(residentMode&&smoke.last_warmup?.status!=="passed"){
        throw new Error(smoke.last_warmup?.error||"llama_warmup_failed");
      }
    }
    status=await llamaRuntimeFetch();
  }
  if(residentMode&&!status.resident_enabled){
    const enabled=await llamaRuntimeFetch("/residency/enable",{method:"POST",body:{}});
    if(!enabled.resident_enabled)throw new Error(enabled.error||"llama_residency_enable_failed");
    status=await llamaRuntimeFetch();
  }
  if(!status.available||status.last_smoke_test?.status!=="passed"||status.last_model!==selected.relativePath){
    throw new Error("llama_runtime_validation_not_persisted");
  }
  if(residentMode&&(!status.resident_enabled||status.last_warmup?.status!=="passed")){
    throw new Error(status.resident_enable_error||"llama_residency_not_enabled");
  }
  return status;
}
async function runLlamaRuntimeWorkflow(){
  const selected=llamaRuntimeSelectedModel();
  if(!selected.path||!selected.relativePath)throw new Error("gguf_model_not_found_in_inventory");
  const speculativeMode=String($("llamaSpeculativeMode")?.value||"off");
  const manual=Boolean($("llamaManualProfileToggle")?.checked);
  const residentMode=$("llamaResidentMode")?.checked===true;
  let status=await llamaRuntimeFetch();

  if(status.server_healthy||status.service_active){
    if(!status.managed)throw new Error("llama_external_server_not_managed");
    if(status.available&&status.last_smoke_test?.status==="passed"&&String(status.last_speculative_mode||"off")!==speculativeMode){
      throw new Error("llama_speculative_mode_requires_reload");
    }
    if(status.last_model!==selected.relativePath)throw new Error("llama_runtime_other_model_active");
    if(status.available&&status.last_smoke_test?.status==="passed"){
      if(residentMode&&!status.resident_mode){
        llamaRuntimeState("Ativando residência · reaplicando perfil validado");
        await llamaRuntimeFetch("/start",{method:"POST",body:{
          model_path:selected.path,
          context_size:Number(status.last_context_size||2048),
          gpu_layers:Number(status.last_gpu_layers||0),
          moe_cache_mib:Number(status.last_moe_cache_mib||0),
          moe_cache_cpu_share:Number(status.last_moe_cache_cpu_share||0),
          moe_cache_host_mib:Number(status.last_moe_cache_host_mib||0),
          resident_mode:true,
          speculative_mode:String(status.last_speculative_mode||"off")
        }});
        status=await llamaRuntimeWaitForModel(selected.relativePath,()=>llamaRuntimeState("Recarregando modelo para residência"));
        status=await llamaRuntimeRunSmokeAndConfirm(selected,true);
      }else if(residentMode&&(!status.resident_enabled||status.last_warmup?.status!=="passed")){
        if(status.last_warmup?.status==="pending"||status.last_smoke_test?.status==="not_run"){
          llamaRuntimeState("Runtime residente · aguardando validação de inicialização");
          status=await llamaRuntimeWaitForModel(selected.relativePath,()=>llamaRuntimeState("Executando smoke test e warm-up da sessão"));
        }
        status=await llamaRuntimeRunSmokeAndConfirm(selected,true);
      }
      llamaRuntimeState(residentMode
        ?"Modelo aquecido · residência da sessão ativa"
        :"Modelo já está carregado e validado","ready");
      llamaRuntimeReport(residentMode
        ?"O modelo já estava ativo; o warm-up e a habilitação de inicialização na sessão foram confirmados."
        :"O GGUF selecionado já está ativo. Nenhuma troca ou reinicialização foi executada.");
      return status;
    }
    if(status.service_active){
      llamaRuntimeState("Runtime gerenciado já iniciou · aguardando saúde local");
      status=await llamaRuntimeWaitForModel(selected.relativePath,current=>{
        llamaRuntimeState(current.state==="starting"?"Aguardando inicialização do servidor":"Verificando saúde local");
      });
      llamaRuntimeState("Runtime saudável · validando inferência e pré-aquecimento");
      const checked=await llamaRuntimeRunSmokeAndConfirm(selected,residentMode);
      llamaRuntimeState(residentMode
        ?"Modelo aquecido · residência da sessão ativa"
        :"Modelo carregado · inferência validada","ready");
      llamaRuntimeReport("O modelo já estava iniciando. Saúde local, smoke test"+(residentMode?", warm-up e autoinicialização":"")+" foram verificados.");
      return checked;
    }
    throw new Error("llama_active_model_requires_diagnostics");
  }

  const updateBuild=status=>{
    renderLlamaRuntimeStatus(status);
    const label=status.build_active?"Preparando llama.cpp · compilação em andamento":"Verificando binários e patch do loader";
    llamaRuntimeState(label);
  };
  const manualConfig=manual?llamaRuntimeManualOptions():null;
  status=await llamaRuntimeEnsureBuild(selected,status,updateBuild,manualConfig);

  let profile;
  if(manual){
    const config=llamaRuntimeManualOptions();
    const preflight=await llamaRuntimeFetch("/preflight",{method:"POST",body:{model_path:selected.path,...config}});
    const capacity=preflight.capacity||{};
    llamaRuntimeReport(llamaRuntimeRecommendationText({
      recommendation:{
        profile_id:"manual",context_size:config.context_size,gpu_layers:config.gpu_layers,
        moe_cache_mib:config.moe_cache_mib,moe_cache_cpu_share:config.moe_cache_cpu_share,
        moe_cache_host_mib:config.moe_cache_host_mib,
        capacity_status:capacity.status,reason:"Configuração manual solicitada pelo usuário.",
        estimate_only:capacity.estimate_only===true,requires_host_measurement:true
      },capacity
    }));
    if(capacity.status!=="pass")throw new Error("llama_adaptive_capacity_pressure");
    profile=config;
  }else{
    const recommendation=await llamaRuntimeFetch("/recommend",{method:"POST",body:{model_path:selected.path,context_size:2048,speculative_mode:speculativeMode}});
    llamaRuntimeRenderRecommendation(recommendation);
    const plan=recommendation.recommendation||{};
    if(plan.capacity_status!=="pass")throw new Error("llama_adaptive_capacity_pressure");
    profile={
      context_size:Number(plan.context_size),gpu_layers:Number(plan.gpu_layers||0),
      moe_cache_mib:Number(plan.moe_cache_mib||0),moe_cache_cpu_share:Number(plan.moe_cache_cpu_share||0),
      moe_cache_host_mib:Number(plan.moe_cache_host_mib||0),
      speculative_mode:String(plan.speculative_mode||"off")
    };
  }

  llamaRuntimeState("Carregando modelo com o perfil validado…");
  await llamaRuntimeFetch("/start",{method:"POST",body:{model_path:selected.path,...profile,resident_mode:residentMode}});
  status=await llamaRuntimeWaitForModel(selected.relativePath,current=>{
    llamaRuntimeState(current.state==="starting"?"Carregando modelo · aguardando saúde local":"Aguardando o runtime local");
  });
  llamaRuntimeState(residentMode
    ?"Runtime saudável · smoke test e pré-aquecimento"
    :"Runtime saudável · executando teste de inferência");
  status=await llamaRuntimeRunSmokeAndConfirm(selected,residentMode);
  llamaRuntimeState(residentMode
    ?"Modelo carregado · aquecido · residência ativa"
    :"Modelo carregado · inferência validada","ready");
  llamaRuntimeReport([
    $("llamaRuntimeDetails")?.textContent||"",
    "",
    "Identidade: "+selected.relativePath,
    "Perfil aplicado: "+(manual?"manual":"automático"),
    "Contexto: "+profile.context_size+" tokens",
    "Camadas GPU: "+profile.gpu_layers,
    "Cache MoE: "+profile.moe_cache_mib+" MiB",
    "CPU share: "+profile.moe_cache_cpu_share,
     "Speculative Decoding: "+String(profile.speculative_mode||"off"),
    "Smoke test: PASS",
    residentMode?"Warm-up: PASS · TTFT "+String(status.last_warmup?.first_fragment_ms??"n/d")+" ms":"Residência: não solicitada",
    residentMode?"Autoinicialização na sessão: habilitada":"Autoinicialização na sessão: desabilitada",
    "Nota: aprovação de pré-flight é estimativa; desempenho, qualidade e pico de memória exigem medição no Zyphon."
  ].filter(Boolean).join("\n"));
  return status;
}
async function runLlamaRuntimeAction(action){
  const selected=llamaRuntimeSelectedModel();
  const report=$("llamaRuntimeDetails");
  const body={
    model_path:selected.path,
    ...llamaRuntimeManualOptions()
  };
  let actionFeedback="";
  let actionFailed=false;
  llamaRuntimeSetBusy(true);
  llamaRuntimeState("Executando "+action+"…");
  try{
    if(action==="build"){
      const current=await llamaRuntimeFetch();
      if(current.server_healthy||current.service_active)throw new Error("llama_runtime_active");
      await llamaRuntimeFetch("/build",{method:"POST",body:{}});
      const built=await llamaRuntimeWaitForBuild(selected,current=>{
        renderLlamaRuntimeStatus(current);
        llamaRuntimeState(current.build_active?"Preparando llama.cpp · compilação em andamento":"Validando binários e patch");
      });
      actionFeedback="Build preparado: "+String(built.build_backend||"backend não identificado").toUpperCase()+
        (selected.isQwen?" · patch Qwen3-Next "+(built.qwen3next_patch_ready?"presente":"pendente"):"");
    }else if(action==="preflight"){
      const result=Boolean($("llamaManualProfileToggle")?.checked)
        ?await llamaRuntimeFetch("/preflight",{method:"POST",body})
        :await llamaRuntimeFetch("/recommend",{method:"POST",body:{
          model_path:selected.path,context_size:2048,speculative_mode:String($("llamaSpeculativeMode")?.value||"off")
         }});
      const plan=result.recommendation||{};
      const config=result.capacity||{};
      if(plan.profile_id)llamaRuntimeRenderRecommendation(result);
      else llamaRuntimeReport(llamaRuntimeRecommendationText({
        recommendation:{
          profile_id:"manual-preflight",
          context_size:config.context_size,
          gpu_layers:config.gpu_layers,
          moe_cache_mib:config.moe_cache_mib,
          moe_cache_cpu_share:config.moe_cache_cpu_share,
          moe_cache_host_mib:config.moe_cache_host_mib,
          capacity_status:config.status,
          estimate_only:config.estimate_only,
          requires_host_measurement:true
        },capacity:config
      }));
      actionFeedback=report?.textContent||"Pré-flight concluído.";
      llamaRuntimeState("Pré-flight "+String(config.status||plan.capacity_status||"desconhecido"));
    }else if(action==="stop"){
      await llamaRuntimeFetch("/stop",{method:"POST",body:{}});
      actionFeedback="Runtime descarregado; autoinicialização na sessão também foi desabilitada.";
    }else if(action==="smoke-test"){
      const result=await llamaRuntimeFetch("/smoke-test",{method:"POST",body:{}});
      if(result.status!=="passed")throw new Error("llama_smoke_test_not_passed");
      actionFeedback="Inferência: PASS · Modelo: "+String(result.model||result.model_relative_path||"");
    }else if(action==="warmup"){
      const result=await llamaRuntimeFetch("/warmup",{method:"POST",body:{}});
      if(result.status!=="passed")throw new Error(result.error||"llama_warmup_failed");
      actionFeedback="Warm-up: PASS · TTFT "+String(result.first_fragment_ms)+" ms · duração "+String(result.duration_ms)+" ms"+(result.resident_enabled?" · residência habilitada":"");
    }
  }catch(error){
    const reason=String(error?.message||"runtime_error");
    actionFeedback="Falha: "+llamaRuntimeErrorLabel(reason)+" ["+reason+"]";
    actionFailed=true;
  }finally{
    llamaRuntimeSetBusy(false);
    const status=await refreshLlamaRuntimeStatus();
    if(report&&actionFeedback)report.textContent=[report.textContent,"Resultado da ação ("+action+"):",actionFeedback].filter(Boolean).join("\n\n");
    if(status)renderLlamaRuntimeStatus(status);
    if(actionFailed)llamaRuntimeState("Ação bloqueada/falhou","error");
  }
}
export function setupLlamaRuntimePanel(){
  if(!$("llamaRuntimePanel"))return;
  const refresh=$("llamaRuntimeRefreshButton");
  if(refresh)refresh.addEventListener("click",()=>void refreshLlamaRuntimeStatus());
  for(const [id,action] of [
    ["llamaRuntimeBuildButton","build"],
    ["llamaRuntimePreflightButton","preflight"],
    ["llamaRuntimeSmokeButton","smoke-test"],
    ["llamaRuntimeWarmupButton","warmup"],
    ["llamaRuntimeStopButton","stop"]
  ]){
    const button=$(id);
    if(button)button.addEventListener("click",()=>void runLlamaRuntimeAction(action));
  }
  const primary=$("llamaRuntimeAutoLoadButton");
  if(primary)primary.addEventListener("click",async()=>{
    let failure="";
    let failureContext="";
    let completedReport="";
    llamaRuntimeSetBusy(true);
    llamaRuntimeState("Verificando capacidade e perfil de execução…");
    try{
      await runLlamaRuntimeWorkflow();
      completedReport=$("llamaRuntimeDetails")?.textContent||"";
    }catch(error){
      failure=String(error?.message||"runtime_error");
      failureContext=$("llamaRuntimeDetails")?.textContent||"";
    }finally{
      const finalStatus=await refreshLlamaRuntimeStatus();
      llamaRuntimeSetBusy(false);
      if(finalStatus){
        renderLlamaRuntimeStatus(finalStatus);
        syncLlamaRuntimeBackgroundPolling(finalStatus);
      }
      if(!failure&&completedReport){
        const current=$("llamaRuntimeDetails")?.textContent||"";
        llamaRuntimeReport([current,"Resumo da automação validada:",completedReport].filter(Boolean).join("\n\n"));
      }
      if(failure){
        const current=$("llamaRuntimeDetails")?.textContent||"";
        const diagnostics=[
          current,
          "Resultado da automação:",
          llamaRuntimeErrorLabel(failure)+" ["+failure+"]",
          finalStatus?.build_error?"Erro registrado pelo Agent: "+finalStatus.build_error:"",
          finalStatus?.build_diagnostic?"Diagnóstico do systemd: "+finalStatus.build_diagnostic:"",
          failureContext?"Contexto imediatamente anterior à falha:\n"+failureContext.slice(-5000):""
        ].filter(Boolean);
        llamaRuntimeReport(diagnostics.join("\n\n"));
        llamaRuntimeState(
          failure==="llama_adaptive_capacity_pressure"
            ?"Perfil bloqueado · estimativa ainda indica pressão de recursos"
            :failure==="llama_runtime_other_model_active"
              ?"Outro modelo está ativo · descarregue-o antes de alternar"
              :"Automação interrompida · causa preservada nos detalhes",
          "error"
        );
      }
    }
  });
  const modelSelect=$("llamaModelSelect");
  if(modelSelect)modelSelect.addEventListener("change",()=>void refreshLlamaRuntimeStatus());
  const details=$("llamaAdvancedDetails"),summary=$("llamaAdvancedSummary");
  if(details&&summary)details.addEventListener("toggle",()=>{
    summary.textContent=details.open?"Ocultar detalhes":"Mostrar detalhes";
  });
  const manual=$("llamaManualProfileToggle");
  if(manual)manual.addEventListener("change",()=>{
    const fields=$("llamaManualProfileFields");
    if(fields)fields.disabled=!manual.checked||Boolean(window.ialocalLlamaRuntimeBusy);
    const primary=$("llamaRuntimeAutoLoadButton");
    if(primary)primary.textContent=manual.checked?"Carregar com parâmetros manuais":"Preparar e carregar modelo";
    const summary=$("llamaRuntimeProfileSummary");
    if(summary)summary.textContent=manual.checked
      ?"Modo manual: contexto, GPU layers e cache MoE serão usados exatamente como configurados; KV Cache na RAM com teto adaptativo de 40%, após pré-flight."
      :"Perfil automático: contexto inicial de 2.048 tokens; KV Cache na RAM com teto dinâmico de 40% de MemAvailable. Vulkan e cache MoE só serão usados após pré-flight aprovado.";
  });
  refreshLlamaRuntimeStatus();
}
