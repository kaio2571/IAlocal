"use strict";
(() => {
  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = {"X-IAlocal-Client":"web-v1"};
  const state = {health:null,resources:null,hardware:null,models:null,datasets:null,llama:null,experimental:null,catalog:null,capabilities:null,lastUpdated:null};
  const $ = id => document.getElementById(id);
  const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
  const formatBytes = value => {
    if(value===null||value===undefined||value==="")return "—";
    const amount=Number(value);
    if(!Number.isFinite(amount)||amount<0)return "—";
    if(amount===0)return "0 B";
    const units=["B","KiB","MiB","GiB","TiB"];let n=amount,index=0;
    while(n>=1024&&index<units.length-1){n/=1024;index++;}
    return n.toFixed(index>=3?2:1)+" "+units[index];
  };
  const percent = value => {
    if(value===null||value===undefined||value==="")return null;
    const number=Number(value);
    return Number.isFinite(number)&&number>=0&&number<=100?Math.round(number):null;
  };
  const setText = (id,value) => {const node=$(id);if(node)node.textContent=String(value??"—");};
  const setHtml = (id,value) => {const node=$(id);if(node)node.innerHTML=value;};
  async function get(path, timeoutMs=9000) {
    const controller=new AbortController();
    const timer=window.setTimeout(()=>controller.abort(),timeoutMs);
    try {
      const response=await fetch(API+path,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",signal:controller.signal,
        headers:CLIENT_HEADER,targetAddressSpace:"loopback"
      });
      let data={};
      try{data=await response.json();}catch{}
      if(!response.ok)throw new Error(String(data.error||("HTTP "+response.status)));
      return data;
    } finally {window.clearTimeout(timer);}
  }
  async function read(path) {
    try{return {ok:true,data:await get(path)};}
    catch(error){return {ok:false,error:error instanceof Error?error.message:"Falha de comunicação"};}
  }
  function statePill(label,status) {
    const cls=status==="ok"?"ok":status==="error"?"error":status==="neutral"?"neutral":"pending";
    return '<span class="engine-state-pill '+cls+'">'+escapeHtml(label)+'</span>';
  }
  function resourceLine(label,value,detail) {
    const p=percent(value);
    return '<div class="engine-resource-line"><div class="engine-resource-top"><span>'+escapeHtml(label)+'</span><b>'+(p===null?"—":p+"%")+'</b></div><div class="engine-progress"><span style="width:'+(p===null?0:p)+'%"></span></div><small class="engine-runtime-detail">'+escapeHtml(detail||"Métrica indisponível")+'</small></div>';
  }
  function normalizeGpus(gpu) {
    if(Array.isArray(gpu))return gpu;
    if(gpu&&typeof gpu==="object")return [gpu];
    return [];
  }
  function getGpuLabel(gpu) {
    return String(gpu.name||gpu.product_name||gpu.device||gpu.vendor||"GPU detectada");
  }
  function getGpuMemory(gpu) {
    const total=Number(gpu.vram_total_bytes??gpu.vram_bytes??gpu.memory_total_bytes??gpu.memory_total??0);
    const used=Number(gpu.vram_used_bytes??gpu.memory_used_bytes??gpu.memory_used??0);
    return {total,used,free:Math.max(0,total-used)};
  }
  function renderResources() {
    const item=state.resources;
    if(!item){
      setHtml("engineResourceSummary",'<div class="engine-empty">Telemetria indisponível. Verifique a conexão do Agent.</div>');
      setHtml("engineResourcesDetail",'<div class="engine-empty">Nenhuma telemetria recebida.</div>');
      setText("engineMemoryAvailable","—");setText("engineMemoryFoot","RAM não consultada");
      return;
    }
    const cpu=item.cpu||{},memory=item.memory||{},telemetryGpus=normalizeGpus(item.gpu);
    const hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const gpus=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    const memTotal=Number(memory.total_bytes||0),memUsed=Number(memory.used_bytes||0),memAvailable=Number(memory.available_bytes||0);
    const memPercent=percent(memory.usage_percent);
    const cpuPercent=percent(cpu.usage_percent);
    const gpu=gpus[0]||{},gpuMem=getGpuMemory(gpu);
    setText("engineMemoryAvailable",memory.available_bytes!==null&&memory.available_bytes!==undefined?formatBytes(memAvailable):"—");
    setText("engineMemoryFoot",memory.total_bytes!==null&&memory.total_bytes!==undefined?"Disponível de "+formatBytes(memTotal):"RAM não reportada");
    setHtml("engineResourceSummary",
      resourceLine("CPU",cpuPercent,cpu.name||"Utilização não reportada")+
      resourceLine("RAM",memPercent,memAvailable?formatBytes(memAvailable)+" disponíveis":"Disponibilidade não reportada")+
      resourceLine("GPU",percent(gpu.gpu_busy_percent??gpu.utilization_percent),gpus.length?getGpuLabel(gpu):"GPU não detectada")
    );
    const cards=[];
    cards.push('<article class="engine-resource-card"><h3>CPU</h3><div class="engine-resource-value">'+(cpuPercent===null?"—":cpuPercent+"%")+'</div><div class="engine-resource-sub">'+escapeHtml(cpu.name||"Processador não identificado")+' · '+escapeHtml(cpu.logical_threads??"—")+' threads lógicas</div></article>');
    cards.push('<article class="engine-resource-card"><h3>Memória RAM</h3><div class="engine-resource-value">'+(memPercent===null?"—":memPercent+"%")+'</div><div class="engine-resource-sub">'+formatBytes(memUsed)+' usados · '+formatBytes(memAvailable)+' disponíveis · '+formatBytes(memTotal)+' totais</div></article>');
    if(gpus.length){
      for(const item of gpus){
        const mem=getGpuMemory(item),busy=percent(item.gpu_busy_percent??item.utilization_percent);
        cards.push('<article class="engine-resource-card"><h3>'+escapeHtml(getGpuLabel(item))+'</h3><div class="engine-resource-value">'+(busy===null?"—":busy+"%")+'</div><div class="engine-resource-sub">Atividade reportada · '+(mem.total?formatBytes(mem.used)+" / "+formatBytes(mem.total)+" VRAM":"VRAM não reportada")+'</div></article>');
      }
    } else cards.push('<article class="engine-resource-card"><h3>GPU</h3><div class="engine-resource-value">Não detectada</div><div class="engine-resource-sub">O Agent não reportou um acelerador nesta consulta.</div></article>');
    setHtml("engineResourcesDetail",cards.join(""));
    setText("engineResourceTimestamp",item.generated_at?new Date(item.generated_at).toLocaleTimeString():"Horário não informado");
  }
  function runtimeRows() {
    const models=state.models||{};
    const exp=state.experimental||{};
    const llama=state.llama||{};
    const rows=[
      {name:"Ollama",detail:"Runtime principal de modelos locais",online:models.online===true,known:!!state.models},
      {name:"llama.cpp",detail:"Executor GGUF gerenciado",online:models.llama_cpp_online===true||llama.running===true||llama.state==="running",known:!!state.models||!!state.llama},
      {name:"RustingStrata",detail:"Runtime experimental / GGUF",online:models.rustingstrata_online===true||exp.running===true||exp.state==="running",known:!!state.models||!!state.experimental}
    ];
    return rows;
  }
  function renderRuntimes() {
    const rows=runtimeRows();
    const online=rows.filter(row=>row.online).length;
    setText("engineRuntimeCount",state.models||state.llama||state.experimental?online+" / 3":"—");
    setText("engineRuntimeFoot","Executores observados como ativos");
    const markup=rows.map(row=>{
      const status=!row.known?"pending":row.online?"ok":"pending";
      const label=!row.known?"Sem diagnóstico":row.online?"Disponível":"Não ativo";
      return '<div class="engine-runtime-row"><div><div class="engine-runtime-name">'+escapeHtml(row.name)+'</div><div class="engine-runtime-detail">'+escapeHtml(row.detail)+'</div></div><span class="engine-state-pill '+status+'"><i class="engine-status-dot '+(row.online?"ok":"pending")+'"></i>'+label+'</span></div>';
    }).join("");
    setHtml("engineRuntimeSummary",markup);
    setHtml("engineRuntimesList",rows.map(row=>{
      const status=!row.known?"pending":row.online?"ok":"pending";
      return '<article class="engine-runtime-card"><div class="engine-runtime-head"><h3>'+escapeHtml(row.name)+'</h3>'+statePill(!row.known?"Sem diagnóstico":row.online?"Disponível":"Não ativo",status)+'</div><p>'+escapeHtml(row.detail)+'</p><p>Estado observado por endpoints existentes. O painel não inicia nem encerra processos.</p></article>';
    }).join(""));
  }
  function renderModels() {
    const payload=state.models;
    if(!payload){
      setText("engineModelCount","—");setText("engineModelFoot","Inventário indisponível");
      setText("engineModelsStatus","Falha na consulta");
      setHtml("engineModelsList",'<div class="engine-empty">Não foi possível consultar /v1/chat/models. '+escapeHtml(state.modelsError||"")+'</div>');
      return;
    }
    const models=Array.isArray(payload.models)?payload.models:[];
    const ready=models.filter(item=>item&&item.ready===true);
    setText("engineModelCount",ready.length+" / "+models.length);
    setText("engineModelFoot",payload.online?"Ollama conectado":"Ollama indisponível ou parcialmente acessível");
    setText("engineModelsStatus",models.length+" modelos no inventário");
    if(!models.length){
      setHtml("engineModelsList",'<div class="engine-empty">Nenhum modelo foi reportado pelo inventário do Chat.</div>');
      return;
    }
    setHtml("engineModelsList",models.map(model=>{
      const name=String(model.name||"Modelo sem nome");
      const backend=String(model.backend||model.provider||"Executor não informado");
      const family=String(model.family||model.architecture||"Família não informada");
      const readyState=model.ready===true;
      return '<article class="engine-model-card"><div class="engine-runtime-head"><h3>'+escapeHtml(name)+'</h3>'+statePill(readyState?"Disponível":"Não pronto",readyState?"ok":"pending")+'</div><p>'+escapeHtml(backend)+' · '+escapeHtml(family)+'</p><div class="engine-model-meta"><span class="engine-tag">'+escapeHtml(model.parameter_size||model.quantization||"Metadados parciais")+'</span><span class="engine-tag">'+escapeHtml(model.size_bytes?formatBytes(model.size_bytes):"Tamanho não informado")+'</span></div></article>';
    }).join(""));
  }
  function renderCapabilities() {
    const caps=state.models&&state.models.capabilities?state.models.capabilities:{};
    const contextItems=[
      ["Memória conversacional","conversation_memory","Persistência e recuperação de contexto por conversa."],
      ["Anexos e Deep Inspection","chat_deep_inspection","Extração e preparação de documentos anexados."],
      ["RAG de projeto","project_rag","Recuperação de código e documentação via CodeHub."],
      ["Resolução de arquitetura","architecture_resolver","Detecção de arquitetura e metadados de modelo."]
    ];
    const orchestrationItems=[
      ["Pacotes multimodelo","multi_model_agent_packs","Execução cooperativa de especialistas."],
      ["Chat com streaming","chat_stream","Entrega progressiva de resultados."],
      ["Edição de artefatos","chat_artifact_edits","Fluxo de edição e validação de artefatos."],
      ["Ferramentas CodeHub","codehub_tools","Ferramentas de projeto sujeitas a grants e aprovação."]
    ];
    const capState=(key)=>{
      if(typeof caps[key]==="boolean")return caps[key];
      if(key==="conversation_memory"||key==="project_rag"||key==="codehub_tools")return null;
      return null;
    };
    const card=(item)=>{
      const status=capState(item[1]);
      return '<article class="engine-capability"><strong>'+escapeHtml(item[0])+'</strong><p>'+escapeHtml(item[2])+'</p><div class="engine-model-meta">'+statePill(status===true?"Ativo":status===false?"Inativo":"Sem telemetria",status===true?"ok":status===false?"neutral":"pending")+'</div></article>';
    };
    setHtml("engineContextList",contextItems.map(card).join(""));
    setHtml("engineOrchestrationList",orchestrationItems.map(card).join(""));
    const subsystems=[
      ["Model Intelligence",!!state.models,"Catálogo e capacidades de modelos."],
      ["Resource Manager",!!state.resources,"Telemetria de recursos do sistema."],
      ["Context Engine",!!state.models,"Memória, RAG e anexos."],
      ["Execution Orchestrator",caps.multi_model_agent_packs===true,"Pacotes de agentes e execução coordenada."],
      ["Training & Adaptation",false,"Treinamento LoRA/QLoRA e adaptação de pesos ainda não implementados."]
    ];
    setHtml("engineSubsystems",subsystems.map(item=>'<article class="engine-subsystem"><strong>'+escapeHtml(item[0])+'</strong><small>'+escapeHtml(item[2])+'</small><div class="engine-model-meta">'+statePill(item[1]?(item[0]==="Model Studio"?"Planejado":"Ativo"):"Inativo",item[1]?"ok":"neutral")+'</div></article>').join(""));
  }
  function renderMetrics() {
    const item=state.resources||{},cpu=item.cpu||{},memory=item.memory||{},telemetryGpus=normalizeGpus(item.gpu);
    const hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const gpus=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    const gpu=gpus[0]||{},gpuMem=getGpuMemory(gpu);
    const cards=[
      ["Uso de CPU",percent(cpu.usage_percent)===null?"—":percent(cpu.usage_percent)+"%",cpu.name||"Nome não reportado"],
      ["RAM disponível",formatBytes(memory.available_bytes),formatBytes(memory.total_bytes)+" totais"],
      ["Atividade da GPU",percent(gpu.gpu_busy_percent??gpu.utilization_percent)===null?"—":percent(gpu.gpu_busy_percent??gpu.utilization_percent)+"%",getGpuLabel(gpu)],
      ["VRAM reportada",gpuMem.total?formatBytes(gpuMem.used)+" / "+formatBytes(gpuMem.total):"—","Uso de memória da GPU, não atividade computacional"]
    ];
    setHtml("engineMetricsDetail",cards.map(card=>'<article class="engine-resource-card"><h3>'+escapeHtml(card[0])+'</h3><div class="engine-resource-value">'+escapeHtml(card[1])+'</div><div class="engine-resource-sub">'+escapeHtml(card[2])+'</div></article>').join(""));
  }
  function renderAssetBrowser() {
    const modelPayload=state.models;
    const models=Array.isArray(modelPayload&&modelPayload.models)?modelPayload.models:[];
    const datasets=Array.isArray(state.datasets&&state.datasets.datasets)?state.datasets.datasets:[];
    const modelMarkup=models.length?models.map(model=>{
      const name=String(model.name||"Modelo sem nome");
      const ready=model.ready===true;
      const stateLabel=ready?"Disponível":"Não pronto";
      const status=ready?"ok":"pending";
      return '<button class="engine-asset-row" type="button" data-engine-open-tab="models"><i class="engine-status-dot '+status+'"></i><span><strong>'+escapeHtml(name)+'</strong><small>'+escapeHtml(model.backend||model.provider||"Runtime não identificado")+' · '+escapeHtml(model.size_bytes?formatBytes(model.size_bytes):"Tamanho não informado")+'</small></span><em>'+stateLabel+'</em></button>';
    }).join(""):'<div class="engine-empty">Inventário de modelos indisponível.</div>';
    const datasetMarkup=state.datasetsError?'<div class="engine-asset-muted">Registro de datasets indisponível.</div>':datasets.length?datasets.map(dataset=>
      '<div class="engine-asset-row engine-asset-static"><i class="engine-status-dot neutral"></i><span><strong>'+escapeHtml(dataset.name||dataset.dataset_id)+'</strong><small>Dataset · SHA-256 '+escapeHtml(String(dataset.sha256||"").slice(0,12))+'</small></span><em>Registrado</em></div>'
    ).join(""):'<div class="engine-asset-muted">Nenhum dataset registrado.</div>';
    const quantizedModels=models.filter(model=>typeof model.quantization==="string"&&model.quantization.length>0);
    const quantizationMarkup=quantizedModels.length?quantizedModels.map(model=>
      '<div class="engine-asset-row engine-asset-static"><i class="engine-status-dot neutral"></i><span><strong>'+escapeHtml(model.name||"Modelo sem nome")+'</strong><small>'+escapeHtml(model.quantization)+'</small></span><em>Metadata</em></div>'
    ).join(""):'<div class="engine-asset-muted">Sem metadados de quantização reportados.</div>';
    const unavailable='<div class="engine-asset-muted">Fonte de inventário não conectada</div>';
    setHtml("engineAssetTree",
      '<div class="engine-asset-group"><strong>MODELS / WEIGHTS</strong>'+modelMarkup+'</div>'+
      '<div class="engine-asset-group"><strong>QUANTIZATIONS</strong>'+quantizationMarkup+'</div>'+
      '<div class="engine-asset-group"><strong>DATASETS</strong>'+datasetMarkup+'</div>'+
      '<div class="engine-asset-group"><strong>ADAPTERS</strong>'+unavailable+'</div>'+
      '<div class="engine-asset-group"><strong>COMPILED KERNELS</strong>'+unavailable+'</div>'+
      '<div class="engine-asset-group"><strong>CHECKPOINTS</strong>'+unavailable+'</div>'
    );
  }
  function renderInspector() {
    const resources=state.resources||{},cpu=resources.cpu||{},memory=resources.memory||{};
    const telemetryGpus=normalizeGpus(resources.gpu);
    const hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const gpus=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    const gpu=gpus[0]||{},mem=getGpuMemory(gpu);
    const busy=percent(gpu.gpu_busy_percent??gpu.utilization_percent);
    const temperatures=gpu.temperatures_celsius&&typeof gpu.temperatures_celsius==="object"?gpu.temperatures_celsius:{};
    const temperature=temperatures.junction??temperatures.edge??temperatures.memory??null;
    const power=gpu.power_watts??gpu.power_w??null;
    setText("engineInspectorVRAM",mem.total?formatBytes(mem.used)+" / "+formatBytes(mem.total):"—");
    setText("engineKpiVRAM",mem.total?formatBytes(mem.used):"—");
    setText("engineInspectorVRAMFoot",mem.total?"Telemetria global da GPU":"VRAM indisponível");
    setText("engineInspectorGPU",busy===null?"—":busy+"%");
    setText("engineInspectorRAM",memory.total_bytes?formatBytes(memory.used_bytes||0)+" / "+formatBytes(memory.total_bytes):"—");
    setText("engineInspectorRAMFoot",memory.available_bytes!==undefined?"Disponível "+formatBytes(memory.available_bytes):"RAM indisponível");
    setText("engineInspectorCPU",percent(cpu.usage_percent)===null?"—":percent(cpu.usage_percent)+"%");
    setText("engineInspectorTemperature",temperature===null?"—":Number(temperature).toFixed(1)+" °C");
    setText("engineInspectorPower",power===null?"—":Number(power).toFixed(1)+" W");
  }
  const graphDetails={
    input:"Payload recebido pela camada de entrada.",
    tokenizer:"Transformação do texto em IDs de tokens; detalhes dependem do tokenizer do modelo.",
    prefill:"Processamento inicial do contexto e preparação do KV cache.",
    transformer:"Blocos Transformer: operações de atenção e MLP; kernels são executados dentro dessas operações.",
    attention:"Operação de atenção; chamadas e duração de kernels não são expostas pelo runtime nesta sessão.",
    mlp:"Operações MLP; chamadas e duração de kernels não são expostas pelo runtime nesta sessão.",
    decode:"Iterações autorregressivas de geração de tokens.",
    output:"Resposta entregue ao consumidor da requisição."
  };
  document.addEventListener("click",event=>{
    const node=event.target.closest("[data-engine-node]");
    if(!node)return;
    document.querySelectorAll("[data-engine-node]").forEach(item=>item.classList.toggle("selected",item===node));
    const key=node.dataset.engineNode;
    setText("engineSelectedNode",node.querySelector("strong")?.textContent||"Elemento");
    setText("engineSelectedNodeDescription",graphDetails[key]||"Elemento estrutural.");
  });
  function renderConnection() {
    const node=$("engineConnection"),text=$("engineConnectionText");
    if(!node||!text)return;
    const ok=!!state.health;
    node.dataset.state=ok?"ok":"error";
    text.textContent=ok?"Agent conectado":"Agent indisponível";
    setText("engineAgentVersion",state.health&&state.health.version?"v"+state.health.version:"—");

  }
  function renderAll() {
    renderConnection();renderResources();renderRuntimes();renderModels();renderCapabilities();renderMetrics();renderAssetBrowser();renderInspector();
    const notice=$("engineNotice");
    const ok=!!state.health;
    if(notice){notice.dataset.state=ok?"ok":"error";notice.textContent=ok?"Conexão com o Agent verificada. Os dados são consultados diretamente dos endpoints locais existentes.":"Não foi possível confirmar o Agent. Algumas áreas podem estar indisponíveis; nenhum valor será estimado.";}
    const stamp=state.lastUpdated?new Date(state.lastUpdated).toLocaleString():"—";
    setText("engineLastUpdated",stamp);
    setText("engineActivity","Última consulta: "+stamp+". Runtime e modelos permanecem em modo de inspeção; nenhuma ação de execução é simulada.");
  }
  async function refreshAll() {
    const button=$("engineRefresh"),notice=$("engineNotice");
    if(button){button.disabled=true;button.textContent="Consultando…";}
    if(notice){notice.dataset.state="loading";notice.textContent="Consultando saúde, inventário, runtimes e recursos…";}
    const paths=[
      ["health","/health"],["resources","/v1/telemetry/resources"],["hardware","/v1/hardware"],["models","/v1/chat/models"],["datasets","/v1/engine/model-studio/datasets"],
      ["llama","/v1/models/gguf/runtime"],["experimental","/v1/experimental/models/status"],["catalog","/v1/catalog/status"]
    ];
    const results=await Promise.all(paths.map(async ([key,path])=>[key,await read(path)]));
    for(const [key,result] of results){
      if(result.ok){state[key]=result.data;delete state[key+"Error"];}
      else{state[key]=null;state[key+"Error"]=result.error;}
    }
    state.lastUpdated=Date.now();
    renderAll();
    if(button){button.disabled=false;button.innerHTML='<span aria-hidden="true">↻</span> Atualizar dados';}
  }
  async function refreshResources() {
    const result=await read("/v1/telemetry/resources");
    if(result.ok){state.resources=result.data;renderResources();renderMetrics();renderInspector();}
  }
  function activateTab(name) {
    document.querySelectorAll("[data-engine-tab]").forEach(button=>{
      const active=button.dataset.engineTab===name;
      button.classList.toggle("active",active);
      button.setAttribute("aria-selected",String(active));
      button.tabIndex=active?0:-1;
    });
    document.querySelectorAll("[data-engine-panel]").forEach(panel=>{
      panel.hidden=panel.dataset.enginePanel!==name;
    });
  }
  document.addEventListener("click",event=>{
    const tab=event.target.closest("[data-engine-tab]");
    if(tab){activateTab(tab.dataset.engineTab);return;}
    const jump=event.target.closest("[data-engine-open-tab]");
    if(jump)activateTab(jump.dataset.engineOpenTab);
  });
  const refreshButton=$("engineRefresh");
  if(refreshButton)refreshButton.addEventListener("click",()=>void refreshAll());
  document.querySelectorAll("[data-engine-tab]").forEach((button,index)=>{button.tabIndex=index===0?0:-1;});
  void refreshAll();
  let resourceTimer=window.setInterval(()=>{
    if(!document.hidden)void refreshResources();
  },5000);
  document.addEventListener("visibilitychange",()=>{
    if(document.hidden)return;
    void refreshResources();
  });
  window.addEventListener("pagehide",()=>{if(resourceTimer!==null)window.clearInterval(resourceTimer);},{once:true});
})();