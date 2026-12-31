"use strict";
(() => {
  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = {"X-IAlocal-Client":"web-v1"};
  let graphNodeClickGuard=null;
  const state = {health:null,resources:null,hardware:null,models:null,datasets:null,llama:null,experimental:null,catalog:null,capabilities:null,selectedNode:null,inspectedModelName:"",propertiesSearch:"",lastUpdated:null,workspace:null,workspaceMode:"simple",sessionDrafts:[],selectedDraftTemplate:"blank",resourceHistory:[],architectureInspecting:"",architectureInspectedName:"",architectureInspection:null,architectureInspectionAt:null,architectureInspectionCache:new Map(),architectureRequestId:0,treeSearch:"",treeGroupOpen:{entry:true,blocks:true,output:true},treeHidden:false,bottomDockSize:"compact",resourceSampleAt:null,graphView:{x:0,y:0,scale:1},graphDetailsExpanded:false,graphNodePositions:{},graphNodePositionsKey:""};
  const ARCHITECTURE_INSPECTION_TTL_MS=300000;
  const $ = id => document.getElementById(id);

  const graphNodeProfiles={
    input:{kind:"Etapa de entrada",role:"Recebe o payload da solicitação antes do processamento.",operation:"Entrada de solicitação",details:"O formato efetivo do payload não é descrito pela topologia estrutural atual."},
    tokenizer:{kind:"Etapa de tokenização",role:"Converte texto em IDs de tokens usando o tokenizer associado ao modelo.",operation:"Tokenização",details:"Vocabulário, regras e arquivos do tokenizer não são expostos pelo inventário resumido."},
    prefill:{kind:"Etapa de prefill",role:"Processa o contexto inicial e prepara o caminho de atenção/KV cache.",operation:"Prefill de contexto",details:"O estado real do KV cache por etapa não é fornecido por esta topologia."},
    transformer:{kind:"Pipeline Transformer",role:"Executa o prefill inicial do contexto através dos blocos Transformer e prepara o KV cache reutilizado durante a geração.",operation:"Prefill + Blocos Transformer",details:"A contagem e as características dos blocos aparecem somente quando reportadas pelo perfil arquitetural."},
    attention:{kind:"Operação neural",role:"Relaciona tokens de consulta, chave e valor para combinar contexto.",operation:"Atenção",details:"Cabeças e dimensões são exibidas somente quando o perfil do modelo as reporta."},
    mlp:{kind:"Operação neural",role:"Representa a sub-rede feed-forward dentro de um bloco Transformer.",operation:"MLP feed-forward",details:"Dimensões de entrada/intermediária/saída, ativação e bias exigem configuração de camada; o inventário atual não fornece esses parâmetros."},
    decode:{kind:"Etapa de geração",role:"Executa os passos autorregressivos após o processamento inicial do contexto.",operation:"Autoregressive decode",details:"Tokens por etapa e temporização do decode não são expostos sem trace de execução."},
    embedding:{kind:"Representação vetorial",role:"Projeta IDs de tokens no espaço vetorial usado pela rede.",operation:"Embedding",details:"A largura vetorial aparece quando consta no perfil arquitetural."},
    lm_head:{kind:"Cabeça de linguagem",role:"Projeta a representação final para o vocabulário de saída.",operation:"LM Head",details:"A dimensão do vocabulário aparece somente quando reportada."},
    sampler:{kind:"Amostragem",role:"Seleciona o próximo token conforme a estratégia configurada no runtime.",operation:"Sampler",details:"A configuração de amostragem não é consultada por este painel."},
    output:{kind:"Etapa de saída",role:"Entrega a resposta produzida ao consumidor da solicitação.",operation:"Resposta",details:"O schema de resposta não está conectado a este nó estrutural."}
  };
  const ENGINE_WORKSPACE_MODE_KEY="ialocal.engine.workspace-mode.v1";
  const ENGINE_WORKSPACE_STEPS=[
    {id:1,label:"Inspecionar",available:true},
    {id:2,label:"Modificar",available:false},
    {id:3,label:"Treinar",available:false},
    {id:4,label:"Avaliar",available:false},
    {id:5,label:"Exportar",available:false}
  ];
  const ENGINE_GENERIC_NODES=[
    ["input","Entrada"],["tokenizer","Tokenização"],["prefill","Pré-processamento"],
    ["transformer","Blocos Transformer"],["attention","Atenção"],["mlp","MLP"],
    ["decode","Decodificação"],["output","Saída"]
  ];
  const architectureDimensionLabels={
    block_count:"Blocos Transformer",
    embedding_length:"Dimensão oculta / embedding",
    feed_forward_length:"Dimensão intermediária FFN",
    vocabulary_size:"Tamanho do vocabulário",
    context_length:"Contexto máximo declarado",
    parameter_count:"Quantidade de parâmetros",
    expert_count:"Total de experts",
    experts_per_token:"Experts por token",
    attention_heads:"Cabeças de atenção",
    kv_heads:"Cabeças Key/Value",
    attention_head_dimension:"Dimensão por cabeça",
    full_attention_interval:"Intervalo de full attention",
    full_attention_layers:"Camadas de full attention",
    linear_attention_layers:"Camadas de linear attention",
    topology_source:"Fonte da topologia"
  };
  const architectureTraitLabels={
    mixture_of_experts:"Mixture of Experts",
    state_space_or_mamba:"State Space / Mamba",
    linear_attention:"Linear attention",
    vision_input:"Entrada de visão",
    audio:"Áudio",
    video:"Vídeo",
    diffusion:"Difusão"
  };
  function propertySourceLabel(source){
    const normalized=({reported:"verified",global:"verified",structural:"conceptual"})[source]||source;
    return ({verified:"Verificado · Agent/runtime",profile:"Perfil arquitetural",conceptual:"Fluxo conceitual",unavailable:"Indisponível",disconnected:"Desconectado"})[normalized]||"Indisponível";
  }
  function modelArchitectureProfile(model){
    const profile=model&&model.architecture_profile;
    if(!profile||typeof profile!=="object"||Array.isArray(profile))return null;
    if(typeof profile.architecture_id!=="string"||!profile.dimensions||typeof profile.dimensions!=="object"||Array.isArray(profile.dimensions))return null;
    if(!profile.traits||typeof profile.traits!=="object"||Array.isArray(profile.traits))return null;
    if(!profile.memory_profile||typeof profile.memory_profile!=="object"||Array.isArray(profile.memory_profile))return null;
    return profile;
  }
  function hasInspectableArchitectureProfile(model){
    const profile=modelArchitectureProfile(model);
    if(!profile)return false;
    if(profile.confidence==="high"||profile.confidence==="medium")return true;
    const dimensions=Object.entries(profile.dimensions).some(([key,value])=>key!=="topology_source"&&value!==null&&value!==undefined&&value!=="");
    return dimensions||Object.values(profile.traits).some(value=>value===true);
  }
  function propertyValueText(value){
    if(value===null||value===undefined||value==="")return "Indisponível";
    if(typeof value==="boolean")return value?"Sim":"Não";
    if(Array.isArray(value))return value.length?value.map(item=>String(item)).join(", "):"Nenhum";
    if(typeof value==="object")return JSON.stringify(value);
    return String(value);
  }
  function propertyRowMarkup(row){
    const value=propertyValueText(row.value);
    const source=row.source||"unavailable";
    const sourceLabel=propertySourceLabel(source);
    const searchable=[row.label,value,row.hint||"",sourceLabel].join(" ").toLocaleLowerCase();
    return '<div class="engine-property-row" data-property-row data-property-search="'+escapeHtml(searchable)+'">'+
      '<div class="engine-property-label" title="Origem: '+escapeHtml(sourceLabel)+'"><span>'+escapeHtml(row.label)+'</span>'+(row.hint?'<small>'+escapeHtml(row.hint)+'</small>':"")+'</div>'+
      '<div class="engine-property-value"><strong>'+escapeHtml(value)+'</strong></div>'+
      '</div>';
  }
  function propertyGroupMarkup(title,rows,open){
    const content=rows.map(propertyRowMarkup).join("");
    return '<details class="engine-property-group" data-property-group data-property-group-search="'+escapeHtml(title.toLocaleLowerCase())+'" '+(open?"open":"")+'>'+
      '<summary><span>'+escapeHtml(title)+'</span><small>'+rows.length+'</small></summary>'+
      '<div class="engine-property-group-content">'+content+'</div></details>';
  }
  function unavailableProperty(label,hint){
    return {label:label,value:"Indisponível",source:"unavailable",hint:hint||"Este dado não está disponível no inventário atual."};
  }
  function getInspectedModel(){
    const models=Array.isArray(state.models&&state.models.models)?state.models.models:[];
    return models.find(model=>model&&model.name===state.inspectedModelName)||null;
  }
  function renderInspectedModelOptions(){
    const select=$("enginePropertiesModelSelect");
    const picker=$("engineWorkspaceModelPicker");
    const hint=$("enginePropertiesModelHint");
    if(!select)return;
    if(picker)picker.hidden=!(state.workspace&&state.workspace.kind==="model");
    const models=Array.isArray(state.models&&state.models.models)?state.models.models.filter(model=>model&&typeof model.name==="string"):[];
    if(state.inspectedModelName&&!models.some(model=>model.name===state.inspectedModelName))state.inspectedModelName="";
    select.innerHTML='<option value="">Nenhum modelo selecionado</option>'+models.map(model=>
      '<option value="'+escapeHtml(model.name)+'">'+escapeHtml(model.name)+'</option>'
    ).join("");
    select.disabled=models.length===0;
    select.value=state.inspectedModelName;
    if(hint){
      hint.textContent=models.length?
        "Consulta o inventário local. Isso não carrega o modelo nem altera a seleção ativa do runtime.":
        state.modelsError?"Inventário indisponível: "+state.modelsError:"Nenhum modelo foi reportado pelo inventário local.";
    }
  }
  function modelInventoryRows(model){
    if(!model)return [unavailableProperty("Modelo","O Agent não reportou os metadados deste modelo.")];
    const inventorySource=state.health?"verified":"disconnected";
    const candidates=[
      {label:"Backend",value:model.backend||model.provider,source:inventorySource},
      {label:"Família",value:model.family||model.architecture,source:inventorySource},
      {label:"Disponibilidade",value:model.ready===true?"Disponível no inventário":model.ready===false?"Não pronto":null,source:inventorySource,hint:"Disponibilidade não significa que o modelo esteja carregado."},
      {label:"Tamanho em disco",value:Number(model.size_bytes)>0?formatBytes(model.size_bytes):null,source:inventorySource},
      {label:"Tamanho de parâmetros",value:model.parameter_size||null,source:inventorySource},
      {label:"Quantização",value:model.quantization||null,source:inventorySource}
    ];
    const rows=candidates.filter(row=>row.value!==null&&row.value!==undefined&&row.value!=="");
    return rows;
  }
  function modelArchitectureRows(model){
    if(!model)return [{label:"Perfil",value:"Selecione um modelo para consultar o perfil arquitetural.",source:"unavailable"}];
    const profile=modelArchitectureProfile(model);
    if(!profile){
      const family=model.family||model.architecture;
      return [
        {label:"Família arquitetural",value:family||"Indisponível",source:family?(state.health?"verified":"disconnected"):"unavailable"},
        unavailableProperty("Perfil arquitetural","O endpoint de inventário não retornou architecture_profile para este modelo.")
      ];
    }
    const rows=[
      {label:"ID da arquitetura",value:profile.architecture_id,source:"profile"},
      {label:"Família arquitetural",value:profile.architecture_family,source:"profile"},
      {label:"Classe do modelo",value:profile.model_class,source:"profile"},
      {label:"Confiança da detecção",value:profile.confidence,source:"profile"},
      {label:"Detectado a partir de",value:profile.detected_from,source:"profile"}
    ].filter(row=>row.value!==null&&row.value!==undefined&&row.value!=="");
    const dimensions=profile.dimensions&&typeof profile.dimensions==="object"?profile.dimensions:{};
    Object.entries(architectureDimensionLabels).forEach(([key,label])=>{
      const value=dimensions[key];
      if(value!==null&&value!==undefined&&value!==""){
        const formatted=key==="parameter_count"?Number(value).toLocaleString("pt-BR"):value;
        rows.push({label:label,value:formatted,source:"profile"});
      }
    });
    if(Array.isArray(dimensions.layer_types)&&dimensions.layer_types.length){
      const counts=dimensions.layer_types.reduce((all,item)=>{const key=String(item);all[key]=(all[key]||0)+1;return all;},{});
      rows.push({label:"Distribuição das camadas",value:Object.entries(counts).map(([key,count])=>key+": "+count).join(" · "),source:"profile"});
    }
    const traits=profile.traits&&typeof profile.traits==="object"?profile.traits:{};
    Object.entries(architectureTraitLabels).forEach(([key,label])=>{
      if(typeof traits[key]==="boolean")rows.push({label:label,value:traits[key],source:"profile"});
    });
    const memory=profile.memory_profile&&typeof profile.memory_profile==="object"?profile.memory_profile:{};
    if(memory.kv_strategy)rows.push({label:"Estratégia de KV cache",value:memory.kv_strategy,source:"profile"});
    if(memory.weight_residency)rows.push({label:"Residência dos pesos",value:memory.weight_residency,source:"profile"});
    if(Array.isArray(profile.supported_tasks)&&profile.supported_tasks.length)rows.push({label:"Tarefas suportadas",value:profile.supported_tasks,source:"profile"});
    if(!rows.length)return [unavailableProperty("Metadados arquiteturais","O perfil foi retornado sem dimensões ou características identificadas.")];
    return rows;
  }
  function operationRows(key,model){
    const config=workspaceNodeProfile(key);
    if(!config)return [unavailableProperty("Operação")];
    const rows=[
      {label:"Operação",value:config.operation,source:"conceptual"},
      {label:"Função no fluxo",value:config.role,source:"conceptual"}
    ];
    const dimensions=modelArchitectureProfile(model)&&modelArchitectureProfile(model).dimensions||{};
    if(key==="prefill"){
      if(dimensions.context_length)rows.push({label:"Contexto máximo declarado",value:dimensions.context_length,source:"profile",hint:"Limite de arquitetura/configuração, não o contexto ativo desta sessão."});
    }else if(key==="tokenizer"){
      if(dimensions.vocabulary_size)rows.push({label:"Tamanho do vocabulário",value:dimensions.vocabulary_size,source:"profile"});
    }else if(key==="embedding"){
      if(dimensions.embedding_length)rows.push({label:"Largura vetorial",value:dimensions.embedding_length,source:"profile"});
    }else if(key==="lm_head"){
      if(dimensions.vocabulary_size)rows.push({label:"Dimensão de saída / vocabulário",value:dimensions.vocabulary_size,source:"profile"});
    }else if(key==="mlp"){
      if(dimensions.feed_forward_length)rows.push({label:"Dimensão intermediária FFN",value:dimensions.feed_forward_length,source:"profile"});
      if(modelArchitectureProfile(model)&&modelArchitectureProfile(model).traits&&modelArchitectureProfile(model).traits.mixture_of_experts&&dimensions.expert_count){
        rows.push({label:"Experts",value:dimensions.expert_count,source:"profile"});
        if(dimensions.experts_per_token)rows.push({label:"Experts por token",value:dimensions.experts_per_token,source:"profile"});
      }
    }else if(key==="attention"){
      const dimensions=modelArchitectureProfile(model)&&modelArchitectureProfile(model).dimensions||{};
      const mappings=[
        ["attention_heads","Cabeças de atenção"],
        ["kv_heads","Cabeças Key/Value"],
        ["attention_head_dimension","Dimensão por cabeça"]
      ];
      mappings.forEach(([field,label])=>{
        const value=dimensions[field];
        if(value!==null&&value!==undefined)rows.push({label:label,value:value,source:"profile"});
      });
    }else if(key==="transformer"){
      const value=dimensions.block_count;
      if(value!==null&&value!==undefined)rows.push({label:"Quantidade de blocos",value:value,source:"profile"});
      if(dimensions.full_attention_layers!==null&&dimensions.full_attention_layers!==undefined)rows.push({label:"Camadas full attention",value:dimensions.full_attention_layers,source:"profile"});
      if(dimensions.linear_attention_layers!==null&&dimensions.linear_attention_layers!==undefined)rows.push({label:"Camadas linear attention",value:dimensions.linear_attention_layers,source:"profile"});
    }
    return rows;
  }
  function executionRows(model){
    if(!model)return [unavailableProperty("Execução","Selecione um modelo para consultar o backend reportado.")];
    const runtimeSource=state.health?"verified":"disconnected";
    return [
      {label:"Backend declarado",value:model.backend||model.provider,source:model.backend||model.provider?runtimeSource:"unavailable"},
      {label:"Disponibilidade",value:model.ready===true?"Disponível":model.ready===false?"Indisponível":"Não informada",source:typeof model.ready==="boolean"?runtimeSource:"unavailable",hint:"Não indica que exista uma sessão ou inferência ativa."},
      unavailableProperty("Estado deste nó","O Workbench não recebe estado de execução por nó ou por camada.")
    ];
  }
  function resourceRows(){
    const telemetry=normalizeGpus(state.resources&&state.resources.gpu);
    const gpu=telemetry[0]||{};
    const memory=getGpuMemory(gpu);
    const busy=percent(gpu.gpu_busy_percent??gpu.utilization_percent);
    const rows=[
      unavailableProperty("VRAM atribuída a este nó","O Resource Manager atual reporta memória global da GPU, não alocação por camada."),
      unavailableProperty("Latência desta operação","Não há trace de kernel ou temporização por nó conectado ao Workbench.")
    ];
    rows.push({
      label:"VRAM global da GPU",
      value:memory.total?formatBytes(memory.used)+" / "+formatBytes(memory.total):"Não disponível",
      source:memory.total?"verified":"unavailable",
      hint:"Contexto do dispositivo; não é atribuído a este nó."
    });
    rows.push({
      label:"Atividade global da GPU",
      value:busy===null?"Não disponível":busy+"%",
      source:busy===null?"unavailable":"verified",
      hint:"Amostra global do dispositivo."
    });
    return rows;
  }
  function workspaceNodeProfile(key){
    if(graphNodeProfiles[key])return graphNodeProfiles[key];
    if(!state.workspace||state.workspace.kind!=="draft")return null;
    const draft=state.workspace.draft||{};
    const outline=Array.isArray(draft.conceptual_outline)?draft.conceptual_outline:[];
    const match=String(key).match(/^draft-stage-(\d+)$/);
    if(match){
      const index=Number(match[1]),item=outline[index];
      if(item)return {kind:"Etapa conceitual",role:String(item.detail||"Etapa de referência para planejamento."),operation:String(item.stage||"Etapa conceitual"),details:"Elemento de um mapa conceitual local; não é uma operação conectada ou executável."};
    }
    if(key==="draft-root")return {kind:"Rascunho local",role:"Projeto conceitual salvo neste navegador.",operation:"Rascunho sem operações",details:"Este rascunho não contém pesos, grafo executável ou integração de treinamento."};
    return null;
  }
  function renderNodeProperties(key){
    const panel=$("enginePropertiesPanel"),profile=workspaceNodeProfile(key);
    if(!panel||!profile)return;
    state.selectedNode=key;
    const node=document.querySelector('#engineGraphNodes [data-engine-node="'+key+'"]')||document.querySelector('[data-engine-node="'+key+'"]');
    const title=node&&(node.dataset.nodeTitle||(node.querySelector("strong")&&node.querySelector("strong").textContent))?(node.dataset.nodeTitle||(node.querySelector("strong")&&node.querySelector("strong").textContent)):(key==="draft-root"?"Rascunho vazio":profile.operation);
    const model=getInspectedModel(),currentName=state.workspace&&state.workspace.name?state.workspace.name:"Indisponível";
    const architecture=modelArchitectureProfile(model),inspection=state.architectureInspection&&state.architectureInspection.model===currentName?state.architectureInspection:null;
    const provenanceState=!state.health?"disconnected":inspection&&inspection.status==="received"?"verified":architecture?"profile":"unavailable";
    const provenance=$("enginePropertiesSource");
    if(provenance){
      provenance.dataset.state=provenanceState;
      provenance.textContent=provenanceState==="verified"?"Verificado · metadados /api/show":provenanceState==="profile"?"Perfil · não medido":provenanceState==="disconnected"?"Desconectado":"Indisponível";
    }
    const selectionNote=$("enginePropertiesSelectionNote");
    if(selectionNote){
      selectionNote.textContent=key==="transformer"?"Agrupamento lógico: Prefill e blocos Transformer. Não representa uma camada individual.":(key==="attention"||key==="mlp")?"Dimensões derivadas do perfil arquitetural; não há inspeção de tensores ou medição por camada.":architecture?"Metadados estruturais do modelo. O estágio exibido é conceitual, não um trace de execução.":"Etapa conceitual do fluxo. O runtime não expôs introspecção para este elemento.";
      selectionNote.hidden=false;
    }
    setText("engineDetailsModelName",currentName);
    setText("enginePropertiesKind",profile.kind+" · leitura");
    setText("enginePropertiesDescription",profile.role);
    setText("engineSelectedNode",title);
    renderInspectedModelOptions();
    const generalRows=[
      {label:"Identificador",value:key,source:"conceptual"},
      ...(node&&node.getAttribute("data-node-meta")?[{label:"Rótulo complementar",value:node.getAttribute("data-node-meta"),source:"conceptual"}]:[]),
      {label:"Edição",value:"Somente leitura",source:"unavailable",hint:"Não há operação de mutação conectada a este item."}
    ];
    const isDraft=state.workspace&&state.workspace.kind==="draft";
    const modelRows=isDraft?[
      {label:"Tipo de projeto",value:"Rascunho conceitual local",source:"conceptual"},
      {label:"Execução",value:"Não executável",source:"conceptual"},
      unavailableProperty("Pesos","O rascunho não contém pesos de modelo.")
    ]:modelInventoryRows(model);
    const architectureRows=isDraft?[unavailableProperty("Perfil arquitetural","O rascunho não possui perfil de modelo associado.")]:modelArchitectureRows(model);
    const groups=[
      propertyGroupMarkup("Identificação",generalRows,false),
      propertyGroupMarkup("Modelo",modelRows,false),
      propertyGroupMarkup("Arquitetura",architectureRows,false).replace('class="engine-property-group"','class="engine-property-group" data-engine-advanced="true"'),
      propertyGroupMarkup("Operação",operationRows(key,model),false).replace('class="engine-property-group"','class="engine-property-group" data-engine-advanced="true"'),
      propertyGroupMarkup("Execução",executionRows(model),false).replace('class="engine-property-group"','class="engine-property-group" data-engine-advanced="true"')
    ];
    setHtml("enginePropertiesGroups",groups.join(""));
    const advanced=[
      {label:"Nó",value:key,source:"conceptual"},
      {label:"Representação",value:isDraft?"Etapa conceitual":"Etapa estrutural genérica",source:"conceptual"},
      {label:"Contrato formal",value:"Indisponível",source:"unavailable",hint:"No registered ComponentManifest is attached to this graph node."},
      {label:"Vínculo de componente",value:"Indisponível",source:"unavailable",hint:"No registered ComponentManifest is attached to this graph node."},
      {label:"Persistência de configuração",value:"Indisponível",source:"unavailable",hint:"No architecture mutation or operation-config endpoint is connected."}
    ];
    setHtml("enginePropertiesAdvancedContent",advanced.map(propertyRowMarkup).join(""));
    const search=$("enginePropertiesSearch");
    if(search)search.value=state.propertiesSearch||"";
    applyNodePropertySearch();
    applyWorkspaceMode(state.workspaceMode,false);
  }
  function applyNodePropertySearch(){
    const panel=$("enginePropertiesPanel");
    const search=$("enginePropertiesSearch");
    if(!panel||!search)return;
    const query=String(search.value||"").trim().toLocaleLowerCase();
    state.propertiesSearch=query;
    let visible=0;
    panel.querySelectorAll("[data-property-group]").forEach(group=>{
      const rows=Array.from(group.querySelectorAll("[data-property-row]"));
      let groupVisible=0;
      rows.forEach(row=>{
        const matches=!query||String(row.dataset.propertySearch||"").includes(query);
        row.hidden=!matches;
        if(matches)groupVisible++;
      });
      const groupMatches=!query||String(group.dataset.propertyGroupSearch||"").includes(query);
      if(groupMatches&&query){
        rows.forEach(row=>{row.hidden=false;});
        groupVisible=rows.length;
      }
      group.hidden=groupVisible===0;
      if(query&&groupVisible>0)group.open=true;
      visible+=groupVisible;
    });
    const advanced=$("enginePropertiesAdvanced");
    if(advanced){
      const advancedText=String($("enginePropertiesAdvancedContent")?.textContent||"").toLocaleLowerCase();
      const advancedMatch=!!query&&advancedText.includes(query);
      advanced.hidden=!!query&&!advancedMatch;
      if(advancedMatch)advanced.open=true;
    }
    const noResults=$("enginePropertiesNoResults");
    if(advanced&&query&&!advanced.hidden)visible++;
    if(noResults)noResults.hidden=!query||visible>0;
  }
  function setPropertiesPanelOpen(open){
    const panel=$("enginePropertiesPanel");
    if(!panel)return;
    panel.hidden=false;panel.inert=false;
    panel.setAttribute("aria-hidden","false");
    panel.classList.toggle("is-open",!!open);
  }
  function assetTelemetryTooltip(model) {
    const bytes=Number.isSafeInteger(model.model_vram_bytes)&&model.model_vram_bytes>=0?formatBytes(model.model_vram_bytes):"não atribuída pelo Resource Manager";
    return {text:"Camada(s): não atribuída pelo runtime · VRAM: "+bytes,available:Number.isSafeInteger(model.model_vram_bytes)&&model.model_vram_bytes>=0};
  }
  function renderOperationalContext() {
    const models=Array.isArray(state.models&&state.models.models)?state.models.models:[];
    const rows=runtimeRows();
    const known=rows.some(row=>row.known);
    const active=rows.filter(row=>row.online).length;
    const telemetryGpus=normalizeGpus(state.resources&&state.resources.gpu);
    const hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const gpus=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    setText("engineContextAgent",state.health?"Conectado":"Indisponível");
    setText("engineContextModels",state.models?models.length+" no inventário":"Indisponível");
    setText("engineContextRuntimes",known?active+" / "+rows.length+" ativos":"Indisponível");
    setText("engineContextDevice",gpus.length?getGpuLabel(gpus[0]):"Não identificado");
    setText("engineContextSession","Sem telemetria de sessão");
  }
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
    const totalValue=Number(gpu.vram_total_bytes??gpu.vram_bytes??gpu.memory_total_bytes??gpu.memory_total??0);
    const total=Number.isFinite(totalValue)&&totalValue>0?totalValue:0;
    const usedRaw=gpu.vram_used_bytes??gpu.memory_used_bytes??gpu.memory_used;
    const usedValue=usedRaw===undefined||usedRaw===null?null:Number(usedRaw);
    const usedKnown=usedValue!==null&&Number.isFinite(usedValue)&&usedValue>=0;
    const used=usedKnown?usedValue:0;
    const reportedFree=gpu.vram_free_bytes??gpu.memory_free_bytes;
    const reportedFreeValue=reportedFree===undefined||reportedFree===null?null:Number(reportedFree);
    const free=reportedFreeValue!==null&&Number.isFinite(reportedFreeValue)&&reportedFreeValue>=0
      ?reportedFreeValue:(total>0&&usedKnown?Math.max(0,total-used):null);
    return {total,used,usedKnown,free};
  }
  function getEngineCapacitySnapshot() {
    const resources=state.resources||{},memory=resources.memory||{};
    const telemetryGpus=normalizeGpus(resources.gpu);
    const hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const devices=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    const candidates=devices.map(device=>({device,memory:getGpuMemory(device)}))
      .filter(item=>item.memory.total>0)
      .sort((a,b)=>(b.memory.free??-1)-(a.memory.free??-1));
    const rawRam=memory.available_bytes;
    const ramAvailable=rawRam!==undefined&&rawRam!==null&&Number.isFinite(Number(rawRam))?Math.max(0,Number(rawRam)):null;
    const rawRamTotal=memory.total_bytes;
    const ramTotal=rawRamTotal!==undefined&&rawRamTotal!==null&&Number.isFinite(Number(rawRamTotal))?Math.max(0,Number(rawRamTotal)):null;
    return {gpu:candidates[0]||null,ramAvailable,ramTotal};
  }
  function estimateModelCapacity(model) {
    const bytes=Number(model&&model.size_bytes);
    const snapshot=getEngineCapacitySnapshot();
    if(!Number.isFinite(bytes)||bytes<=0)return {label:"Indisponível",tone:"unknown"};
    const gpu=snapshot.gpu,ram=snapshot.ramAvailable;
    const vramFree=gpu?gpu.memory.free:null;
    if(!gpu||vramFree===null)return {label:"Indisponível",tone:"unknown",detail:"VRAM livre não reportada."};
    if(bytes<=vramFree)return {label:"Cabe na VRAM",tone:"fits"};
    if(ram!==null&&bytes<=vramFree+ram)return {label:"VRAM + RAM",tone:"partial"};
    if(ram!==null)return {label:"Não cabe",tone:"blocked"};
    return {label:"Indisponível",tone:"unknown"};
  }
  function modelAvailabilityDetail(model) {
    const supplied=[model&&model.availability_detail,model&&model.detail,model&&model.reason,model&&model.status_detail]
      .find(value=>typeof value==="string"&&value.trim());
    if(supplied)return supplied.trim();
    const path=model&&model.execution_path&&model.execution_path.status;
    if(path==="no_compatible_backend")return "Nenhum backend compatível foi confirmado para esta arquitetura.";
    if(path==="candidate_requires_validation")return "Existe um backend candidato, mas ele ainda exige validação para este modelo.";
    if(path==="task_not_declared")return "O inventário não declarou suporte à tarefa esperada.";
    return "O Agent marcou este modelo como não pronto, mas não informou o motivo específico.";
  }
  function isEnginePackageModel(model) {
    return !!model&&(model.backend==="agent-pack"||String(model.name||"").startsWith("ialocal-pack:")||typeof model.pack_id==="string");
  }
  function enginePackageMissingComponents(model) {
    const detail=modelAvailabilityDetail(model);
    const missing=detail.match(/^Faltam\s*:\s*(.+)$/i);
    return missing?missing[1].split(/\s*,\s*/).map(value=>value.trim()).filter(Boolean):[];
  }
  function renderEngineStartResourceSummary(models,packages) {
    const target=$("engineStartResourceSummary");
    if(!target)return;
    const snapshot=getEngineCapacitySnapshot();
    const memory=state.resources&&state.resources.memory?state.resources.memory:{};
    const gpu=snapshot.gpu;
    const gpuMemory=gpu?gpu.memory:null;
    const vramKnown=!!(gpuMemory&&gpuMemory.total>0&&gpuMemory.free!==null&&gpuMemory.free<=gpuMemory.total);
    const vramValue=vramKnown?formatBytes(gpuMemory.free)+" / "+formatBytes(gpuMemory.total):"Indisponível";
    const vramDetail=gpu?getGpuLabel(gpu.device):"GPU/VRAM não reportada";
    const ramKnown=snapshot.ramAvailable!==null&&snapshot.ramTotal!==null&&snapshot.ramTotal>0&&snapshot.ramAvailable<=snapshot.ramTotal;
    const ramValue=ramKnown?formatBytes(snapshot.ramAvailable)+" / "+formatBytes(snapshot.ramTotal):"Indisponível";
    let ramUsage=percent(memory.usage_percent);
    if(ramUsage===null&&ramKnown)ramUsage=Math.round((1-snapshot.ramAvailable/snapshot.ramTotal)*100);
    if(ramUsage!==null)ramUsage=Math.max(0,Math.min(100,ramUsage));
    const ramMeter=ramUsage===null
      ?'<div class="engine-start-ram-meter is-unknown" aria-hidden="true"><span></span></div><small>Uso de RAM: Indisponível</small>'
      :'<div class="engine-start-ram-meter" role="progressbar" aria-label="Uso de RAM" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+ramUsage+'"><span style="width:'+ramUsage+'%"></span></div><small>Uso de RAM: '+ramUsage+'%</small>';
    const ready=models.filter(model=>model&&model.ready===true).length;
    const incompletePackages=packages.filter(model=>model&&model.ready!==true&&enginePackageMissingComponents(model).length>0).length;
    const modelValue=state.models?ready+" / "+models.length:"Indisponível";
    const inventoryDetail=state.models
      ?packages.length+" pacote(s) · "+incompletePackages+" incompleto(s)"
      :"Inventário de modelos e pacotes indisponível";
    target.innerHTML=
      '<div class="engine-start-resource-metric"><span>VRAM livre / total</span><strong>'+escapeHtml(vramValue)+'</strong><small>'+escapeHtml(vramDetail)+'</small></div>'+
      '<div class="engine-start-resource-metric"><span>RAM disponível / total</span><strong>'+escapeHtml(ramValue)+'</strong>'+ramMeter+'</div>'+
      '<div class="engine-start-resource-metric"><span>Modelos prontos</span><strong>'+escapeHtml(modelValue)+'</strong><small>'+escapeHtml(inventoryDetail)+'</small></div>';
    const note=$("engineStartPreflightNote");
    if(note)note.textContent="Estimativa inicial por tamanho do artefato e memória livre observada. KV cache, contexto, buffers e overhead não estão incluídos; a estimativa não garante carregamento.";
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

  function getEngineGraphBounds(){
    const compact=!!(window.matchMedia&&window.matchMedia("(max-width:760px)").matches);
    const height=state.graphDetailsExpanded?645:500;
    return compact?{width:560,height:height,layout:"compact"}:{width:1000,height:height,layout:"wide"};
  }
  function engineGraphNodePositionStorageKey(bounds){
    const workspace=state.workspace||{};
    const scope=workspace.name||workspace.kind||"default";
    return "ialocal.engine.graph-node-positions.v1:"+encodeURIComponent(scope)+":"+bounds.layout+":"+(state.graphDetailsExpanded?"expanded":"macro");
  }
  function renderEngineArchitectureGraph(){
    const edges=$("engineGraphEdges"),nodes=$("engineGraphNodes"),svg=$("engineGraphSvg"),model=getInspectedModel();
    if(!edges||!nodes||!svg)return;
    const bounds=getEngineGraphBounds();
    if(state.graphView.layout!==bounds.layout)state.graphView={x:0,y:0,scale:1,layout:bounds.layout};
    const profile=modelArchitectureProfile(model)||{},d=profile.dimensions||{},traits=profile.traits||{},confidence=profile.confidence||"unknown";
    const positive=value=>value!==null&&value!==undefined&&Number.isFinite(Number(value))&&Number(value)>0?Number(value):null;
    const blockCount=positive(d.block_count),embedding=positive(d.embedding_length),ffn=positive(d.feed_forward_length);
    const heads=positive(d.attention_heads),kvHeads=positive(d.kv_heads),headDim=positive(d.attention_head_dimension);
    const vocab=positive(d.vocabulary_size),context=positive(d.context_length);
    const layerComposition=d.full_attention_layers!==null&&d.full_attention_layers!==undefined&&d.linear_attention_layers!==null&&d.linear_attention_layers!==undefined
      ?String(d.full_attention_layers)+"F/"+String(d.linear_attention_layers)+"L"
      :Array.isArray(d.layer_types)&&d.layer_types.length?String(d.layer_types.length)+" tipos":"";
    const attentionTitle=traits.state_space_or_mamba?"Estado + atenção":traits.linear_attention?"Atenção híbrida":"Atenção";
    const attentionDetail=[heads?heads+" heads":null,kvHeads?kvHeads+" KV":null,headDim?headDim+"/head":null].filter(Boolean).join(" · ")||"Projeções Q / K / V / O";
    const mlpDetail=traits.mixture_of_experts
      ?(positive(d.expert_count)?d.expert_count+" experts":"Rede de experts")+(positive(d.experts_per_token)?" · "+d.experts_per_token+" ativos/token":"")+(ffn?" · FFN "+ffn:"")
      :ffn?"FFN · "+ffn:"Rede feed-forward";
    const transformerDetail=blockCount?blockCount+" blocos"+(layerComposition?" · "+layerComposition:""):"Blocos repetidos";
    const transformerMeta=["Prefill inicial · KV cache",layerComposition||(traits.linear_attention?"Atenção híbrida":"Bloco causal")].join(" · ");
    const missingDimensions=[
      ["block_count","blocos Transformer",blockCount],["embedding_length","dimensão de embedding",embedding],
      ["feed_forward_length","dimensão FFN",ffn],["attention_heads","cabeças de atenção",heads],
      ["kv_heads","cabeças KV",kvHeads],["attention_head_dimension","dimensão por cabeça",headDim],
      ["vocabulary_size","vocabulário",vocab],["context_length","contexto máximo",context]
    ].filter(item=>item[2]===null).map(item=>item[1]);
    const inspection=state.architectureInspection&&model&&state.architectureInspection.model===model.name?state.architectureInspection:null;
    const family=profile.architecture_id&&profile.architecture_id!=="unknown"?profile.architecture_id.replace(/_/g," "):"";
    const hasDetails=hasInspectableArchitectureProfile(model);
    if(!hasDetails)state.graphDetailsExpanded=false;
    const status=!state.health?"Agent desconectado":inspection&&inspection.status==="received"?"Metadados verificados":hasDetails?"Perfil arquitetural":"Fluxo conceitual";
    setText("engineGraphState",status);
    const provenance=$("engineGraphProvenance");
    if(provenance){
      const sourceState=!state.health?"disconnected":inspection&&inspection.status==="received"?"verified":hasDetails?"profile":"unavailable";
      provenance.dataset.state=sourceState;
      provenance.textContent=sourceState==="verified"?"VERIFICADO · METADADOS /API/SHOW · NÃO MEDIDO":sourceState==="profile"?"PERFIL · NÃO MEDIDO":sourceState==="disconnected"?"DESCONECTADO · PERFIL NÃO ATUALIZADO":"FLUXO CONCEITUAL · SEM PERFIL";
    }
    setText("engineGraphSummary",model?(family?family+" · ":"")+[
      blockCount?blockCount+" camadas":null,embedding?"hidden "+embedding:null,ffn?"FFN "+ffn:null,context?"contexto máx. "+context:null
    ].filter(Boolean).join(" · ")||"Perfil sem dimensões publicadas":"Selecione um modelo para visualizar sua arquitetura.");
    setText("engineGraphLegendStatus","Fluxo conceitual · Prefill integrado ao Transformer · sem trace por camada/tensor.");
    setText("engineGraphLoopNote","Loop conceitual de KV cache no decode; sem medição por camada neste modo.");
    const detailToggle=$("engineGraphDetailsToggle");
    if(detailToggle){
      detailToggle.disabled=!hasDetails;
      detailToggle.title=hasDetails?"Alterna entre fluxo macro e operações descritas pelo perfil arquitetural.":"Operações internas indisponíveis: o modelo não forneceu um perfil arquitetural detalhado.";
      detailToggle.textContent=state.graphDetailsExpanded?"Fluxo macro":"Operações internas";
      detailToggle.setAttribute("aria-expanded",String(state.graphDetailsExpanded));
    }
    const notice=$("engineGraphGenericNotice");
    if(notice){
      let noticeText="";
      if(inspection&&inspection.status==="unavailable"){
        noticeText="Não foi possível obter model_info em /api/show do Ollama. O fluxo permanece conceitual; nenhum dado ausente foi estimado."
      }else if(!profile.architecture_id||profile.architecture_id==="unknown"){
        noticeText="Sem architecture_profile detalhado. O canvas mostra somente o fluxo conceitual; operações internas não estão disponíveis.";
      }else if(missingDimensions.length){
        const source=model&&model.backend==="ollama"&&inspection&&(inspection.status==="received"||inspection.status==="incomplete")?"Ollama não forneceu":"O perfil local não forneceu";
        noticeText="Dados de arquitetura ausentes — "+source+": "+missingDimensions.join(", ")+". Os valores não são estimados.";
      }else if(confidence==="medium"){
        noticeText="Perfil parcial: a família foi identificada, mas a topologia completa ainda não foi confirmada.";
      }else if(confidence!=="high"){
        noticeText="Arquitetura não identificada nos metadados disponíveis. O fluxo é uma referência conceitual, não um grafo medido do modelo.";
      }
      notice.hidden=!noticeText;
      notice.textContent=noticeText;
    }

    const profileBackedFor=key=>({
      tokenizer:!!vocab,embedding:!!embedding,transformer:!!(blockCount||context||layerComposition),
      attention:!!(heads||kvHeads||headDim||traits.linear_attention||traits.state_space_or_mamba),
      mlp:!!(ffn||traits.mixture_of_experts),lm_head:!!vocab
    })[key]===true;
    const measureCanvas=document.createElement("canvas");
    const measureContext=measureCanvas.getContext("2d");
    const textWidth=(value,size,weight=550,tracking=0)=>{
      const text=String(value||"");
      if(measureContext){
        measureContext.font=weight+" "+size+"px Inter, system-ui, sans-serif";
        return measureContext.measureText(text).width+Array.from(text).length*tracking;
      }
      return Array.from(text).reduce((total,char)=>{
        if(/\s/u.test(char))return total+size*.3;
        if(/[ilí.,:;!'|·]/iu.test(char))return total+size*.28;
        if(/[MW@%]/u.test(char))return total+size*.82;
        if(/[A-ZÁÉÍÓÚÃÕÇ]/u.test(char))return total+size*.58;
        return total+size*.52;
      },0)*1.2;
    };
    const fitText=(value,size,maxWidth,weight=550,tracking=0)=>{
      const chars=Array.from(String(value||""));
      if(textWidth(chars.join(""),size,weight,tracking)<=maxWidth)return chars.join("");
      while(chars.length&&textWidth(chars.join("")+"…",size,weight,tracking)>maxWidth)chars.pop();
      return chars.length?chars.join("")+"…":"";
    };
    const NODE_HEIGHT=25;
    const NODE_WIDTH_SCALE=.5; // Keep node-card width unchanged; resize the outer graph board in CSS.
    const nodeWidth=(title,detail,badge)=>{
      const titleWidth=textWidth(title,14,700),badgeWidth=textWidth(badge,8,750,.44),detailWidth=textWidth(detail,10.5,550);
      const originalWidth=Math.max(144,Math.min(240,Math.ceil(Math.max(titleWidth+badgeWidth+32,detailWidth+22))));
      return Math.round(originalWidth*NODE_WIDTH_SCALE);
    };
    const centerX=bounds.width/2,expanded=state.graphDetailsExpanded,compactLayout=bounds.layout==="compact";
    const tokenizerDetail=vocab?"Vocabulário "+vocab.toLocaleString("pt-BR"):"IDs de tokens";
    const embeddingDetail=embedding?embedding.toLocaleString("pt-BR")+" dim":"Dimensão vetorial";
    const lmHeadDetail=vocab?"Vocabulário "+vocab.toLocaleString("pt-BR"):"Projeção vocab.";
    const nodeSpecs={
      input:{title:"Entrada",detail:"Prompt · payload",meta:"Solicitação"},
      tokenizer:{title:"Tokenizer",detail:tokenizerDetail,meta:"Codificação"},
      embedding:{title:"Embedding",detail:embeddingDetail,meta:"Representação"},
      transformer:{title:"Prefill + Transformer",detail:transformerDetail,meta:transformerMeta},
      attention:{title:attentionTitle,detail:attentionDetail,meta:traits.linear_attention?"Padrão híbrido":"Operação interna"},
      mlp:{title:traits.mixture_of_experts?"Experts / MLP":"MLP / FFN",detail:mlpDetail,meta:traits.mixture_of_experts?"Experts esparsos":"Feed-forward"},
      lm_head:{title:"LM Head",detail:lmHeadDetail,meta:"Logits"},
      decode:{title:"Decodificação",detail:"Próximo token",meta:"Amostragem"},
      output:{title:"Saída",detail:"Resposta",meta:"Fim do fluxo"}
    };
    const nodeWidths={};
    Object.entries(nodeSpecs).forEach(([key,spec])=>{
      nodeWidths[key]=nodeWidth(spec.title,spec.detail,profileBackedFor(key)?"PERFIL":"CONCEITO");
    });
    const positionStorageKey=engineGraphNodePositionStorageKey(bounds);
    if(state.graphNodePositionsKey!==positionStorageKey){
      state.graphNodePositionsKey=positionStorageKey;state.graphNodePositions={};
      try{
        const saved=JSON.parse(localStorage.getItem(positionStorageKey)||"{}");
        if(saved&&typeof saved==="object"&&!Array.isArray(saved))state.graphNodePositions=saved;
      }catch(_error){state.graphNodePositions={};}
    }
    const defaults={
      input:{x:centerX,y:10},tokenizer:{x:centerX,y:70},embedding:{x:centerX,y:130},
      transformer:{x:centerX,y:245},attention:{x:centerX,y:305},mlp:{x:centerX,y:365},
      lm_head:{x:centerX,y:expanded?436:310},decode:{x:centerX,y:expanded?496:370},
      output:{x:centerX,y:expanded?556:430}
    };
    const positions={};
    Object.entries(defaults).forEach(([key,base])=>{
      const saved=state.graphNodePositions[key]||{},width=nodeWidths[key]||72;
      const savedX=Number(saved.x),savedY=Number(saved.y);
      positions[key]={
        x:Math.max(width/2+8,Math.min(bounds.width-width/2-8,Number.isFinite(savedX)?savedX:base.x)),
        y:Math.max(8,Math.min(bounds.height-NODE_HEIGHT-8,Number.isFinite(savedY)?savedY:base.y))
      };
    });
    const positionFor=key=>positions[key]||{x:centerX,y:8};
    const node=key=>{
      const spec=nodeSpecs[key];if(!spec)return "";
      const profileBacked=profileBackedFor(key),source=profileBacked?"profile":"conceptual";
      const badge=profileBacked?"P":"C";
      const provenance=profileBacked?"PERFIL · NÃO MEDIDO":"FLUXO · CONCEITUAL";
      const provenanceTitle=profileBacked?"Dimensões estáticas do architecture_profile; sem medição por camada ou tensor.":"Estágio conceitual do fluxo; sem trace de execução.";
      const width=nodeWidths[key],position=positionFor(key),left=-width/2;
      const badgeWidth=textWidth(badge,6,750,.18);
      const visibleTitle=fitText(spec.title,8.5,Math.max(8,width-badgeWidth-20),700);
      const accessible=[spec.title,spec.detail,spec.meta,provenance].filter(Boolean).join(". ");
      const hover=[spec.title,spec.detail,spec.meta,provenanceTitle].filter(Boolean).join(". ");
      return '<g class="engine-svg-node'+(state.selectedNode===key?" selected":"")+'" data-engine-node="'+key+'" data-node-title="'+escapeHtml(spec.title)+'" data-node-meta="'+escapeHtml(spec.meta||"")+'" data-provenance="'+source+'" data-measured="false" data-node-x="'+position.x+'" data-node-y="'+position.y+'" role="button" tabindex="0" aria-roledescription="Nó arrastável" aria-pressed="'+String(state.selectedNode===key)+'" aria-label="'+escapeHtml(accessible)+'" transform="translate('+position.x+' '+position.y+')"><title>'+escapeHtml(hover)+'</title>'+
        '<rect x="'+left+'" y="0" width="'+width+'" height="'+NODE_HEIGHT+'" rx="4"></rect>'+
        '<text class="engine-svg-node-title" x="'+(left+7)+'" y="16">'+escapeHtml(visibleTitle)+'</text>'+
        '<text class="engine-svg-node-provenance" x="'+(width/2-7)+'" y="16" text-anchor="end">'+badge+'</text></g>';
    };
    const edge=(path,kind,from,to)=>'<path class="engine-svg-edge'+(kind==="loop"?" is-loop":"")+'" data-edge-from="'+from+'" data-edge-to="'+to+'" d="'+path+'" marker-end="url(#'+(kind==="loop"?"engineGraphLoopArrow":"engineGraphArrow") +')">'+(kind==="loop"?'<title>Loop conceitual de KV cache no decode; sem medição por camada neste modo.</title>':"")+'</path>';
    const connect=(from,to)=>{
      const source=positionFor(from),target=positionFor(to),startY=source.y+NODE_HEIGHT,endY=target.y,midY=(startY+endY)/2;
      return edge("M"+source.x+" "+startY+" C"+source.x+" "+midY+" "+target.x+" "+midY+" "+target.x+" "+endY,"flow",from,to);
    };
    const internalKeys=expanded?["transformer","attention","mlp"]:["transformer"];
    const internalLeft=Math.min(...internalKeys.map(key=>positionFor(key).x-nodeWidths[key]/2));
    const internalRight=Math.max(...internalKeys.map(key=>positionFor(key).x+nodeWidths[key]/2));
    const clusterWidth=Math.max(180,Math.min(bounds.width-16,internalRight-internalLeft+28));
    const clusterX=Math.max(8,Math.min(bounds.width-clusterWidth-8,(internalLeft+internalRight-clusterWidth)/2));
    const internalTop=Math.min(...internalKeys.map(key=>positionFor(key).y));
    const internalBottom=Math.max(...internalKeys.map(key=>positionFor(key).y+NODE_HEIGHT));
    const clusterY=Math.max(8,internalTop-45),clusterBottom=Math.min(bounds.height-8,internalBottom+15);
    const clusterHeight=Math.max(48,clusterBottom-clusterY);
    const flowLinks=[
      ["input","tokenizer"],["tokenizer","embedding"],["embedding","transformer"],
      ...(expanded?[["transformer","attention"],["attention","mlp"],["mlp","lm_head"]]:[["transformer","lm_head"]]),
      ["lm_head","decode"],["decode","output"]
    ];
    const loopSource=positionFor("decode"),loopTarget=positionFor("transformer");
    const loopX=Math.min(bounds.width-8,Math.max(loopSource.x,loopTarget.x)+Math.max(48,compactLayout?58:72));
    const loopStartX=loopSource.x+nodeWidths.decode/2,loopEndX=loopTarget.x+nodeWidths.transformer/2;
    const loopStartY=loopSource.y+NODE_HEIGHT/2,loopEndY=loopTarget.y+NODE_HEIGHT/2;
    edges.innerHTML=flowLinks.map(([from,to])=>connect(from,to)).join("")+
      edge("M"+loopStartX+" "+loopStartY+" L"+loopX+" "+loopStartY+" L"+loopX+" "+loopEndY+" L"+loopEndX+" "+loopEndY,"loop","decode","transformer");
    const nodeOrder=["input","tokenizer","embedding","transformer",...(expanded?["attention","mlp"]:[]),"lm_head","decode","output"];
    const loopLabelX=Math.max(8,Math.min(bounds.width-105,loopX+6));
    nodes.innerHTML=
      '<rect class="engine-svg-cluster" x="'+clusterX+'" y="'+clusterY+'" width="'+clusterWidth+'" height="'+clusterHeight+'" rx="8"></rect>'+
      '<text class="engine-svg-cluster-label" x="'+(clusterX+10)+'" y="'+(clusterY+15)+'">PREFILL + BLOCOS TRANSFORMER</text>'+
      '<text class="engine-svg-cluster-detail" x="'+(clusterX+10)+'" y="'+(clusterY+29)+'">Primeira passagem · KV cache</text>'+
      nodeOrder.map(node).join("")+
      '<text class="engine-svg-loop-label" x="'+loopLabelX+'" y="'+(loopStartY-7)+'">KV reutilizado</text>';
    const viewport=$("engineGraphViewport");
    if(viewport&&!viewport.dataset.graphPanBound){
      viewport.dataset.graphPanBound="true";
      let drag=null;
      const graphPoint=event=>{
        const point=svg.createSVGPoint();point.x=event.clientX;point.y=event.clientY;
        const matrix=svg.getScreenCTM();
        return matrix?point.matrixTransform(matrix.inverse()):{x:event.clientX,y:event.clientY};
      };
      viewport.addEventListener("pointerdown",event=>{
        if(event.button!==0||event.isPrimary===false)return;
        const targetNode=event.target.closest&&event.target.closest("[data-engine-node]");
        if(targetNode){
          const rect=targetNode.querySelector("rect");
          drag={kind:"node",id:event.pointerId,key:targetNode.dataset.engineNode,startPoint:graphPoint(event),
            startPosition:{x:Number(targetNode.dataset.nodeX),y:Number(targetNode.dataset.nodeY)},
            width:Number(rect&&rect.getAttribute("width"))||72,moved:false,captured:false};
          viewport.classList.add("is-dragging-node");event.preventDefault();return;
        }
        drag={kind:"pan",id:event.pointerId,x:event.clientX,y:event.clientY,view:{...state.graphView}};
        viewport.classList.add("is-panning");
        try{viewport.setPointerCapture(event.pointerId);}catch(_error){}
      });
      viewport.addEventListener("pointermove",event=>{
        if(!drag||drag.id!==event.pointerId)return;
        if(drag.kind==="node"){
          const point=graphPoint(event),dx=point.x-drag.startPoint.x,dy=point.y-drag.startPoint.y;
          if(!drag.moved&&Math.hypot(dx,dy)>=3){
            drag.moved=true;
            try{viewport.setPointerCapture(event.pointerId);drag.captured=true;}catch(_error){}
          }
          if(!drag.moved)return;
          const current=getEngineGraphBounds();
          const x=Math.max(drag.width/2+8,Math.min(current.width-drag.width/2-8,drag.startPosition.x+dx));
          const y=Math.max(8,Math.min(current.height-33,drag.startPosition.y+dy));
          state.graphNodePositions[drag.key]={x:Math.round(x*10)/10,y:Math.round(y*10)/10};
          renderEngineArchitectureGraph();return;
        }
        const rect=viewport.getBoundingClientRect(),current=getEngineGraphBounds();
        const width=current.width/drag.view.scale,height=current.height/drag.view.scale;
        const dx=(event.clientX-drag.x)*width/Math.max(1,rect.width),dy=(event.clientY-drag.y)*height/Math.max(1,rect.height);
        const minX=Math.min(0,current.width-width),maxX=Math.max(0,current.width-width),minY=Math.min(0,current.height-height),maxY=Math.max(0,current.height-height);
        state.graphView.x=Math.max(minX,Math.min(maxX,drag.view.x-dx));
        state.graphView.y=Math.max(minY,Math.min(maxY,drag.view.y-dy));updateEngineGraphView();
      });
      const finish=event=>{
        if(!drag||drag.id!==event.pointerId)return;
        if(drag.kind==="node"){
          if(drag.moved){
            graphNodeClickGuard={key:drag.key,at:Date.now()};
            try{localStorage.setItem(engineGraphNodePositionStorageKey(getEngineGraphBounds()),JSON.stringify(state.graphNodePositions));}catch(_error){}
          }
          viewport.classList.remove("is-dragging-node");
        }else viewport.classList.remove("is-panning");
        drag=null;
      };
      viewport.addEventListener("pointerup",finish);viewport.addEventListener("pointercancel",finish);
      viewport.addEventListener("wheel",event=>{
        if(!event.ctrlKey&&!event.metaKey)return;
        event.preventDefault();applyEngineGraphZoom(event.deltaY<0?1.12:1/1.12);
      },{passive:false});
      viewport.addEventListener("keydown",event=>{
        const selected=event.target.closest("[data-engine-node]");
        if(selected&&(event.key==="Enter"||event.key===" ")){event.preventDefault();selectEngineNode(selected.dataset.engineNode);}
      });
    }
    updateEngineGraphView();
  }
  function updateEngineGraphView(){
    const svg=$("engineGraphSvg");if(!svg)return;
    const bounds=getEngineGraphBounds(),scale=Math.max(.35,Math.min(1.7,Number(state.graphView.scale)||1));
    const width=bounds.width/scale,height=bounds.height/scale;
    state.graphView.scale=scale;
    const minX=Math.min(0,bounds.width-width),maxX=Math.max(0,bounds.width-width),minY=Math.min(0,bounds.height-height),maxY=Math.max(0,bounds.height-height);
    state.graphView.x=Math.max(minX,Math.min(maxX,Number(state.graphView.x)||0));
    state.graphView.y=Math.max(minY,Math.min(maxY,Number(state.graphView.y)||0));
    svg.setAttribute("viewBox",state.graphView.x+" "+state.graphView.y+" "+width+" "+height);
    const label=$("engineGraphZoomReset");if(label)label.textContent=Math.round(scale*100)+"%";
  }
  function applyEngineGraphZoom(factor){
    const bounds=getEngineGraphBounds(),oldScale=state.graphView.scale||1,next=Math.max(.35,Math.min(1.7,oldScale*factor));
    if(next===oldScale)return;
    const centerX=state.graphView.x+(bounds.width/2)/oldScale,centerY=state.graphView.y+(bounds.height/2)/oldScale;
    state.graphView.scale=next;state.graphView.x=centerX-(bounds.width/2)/next;state.graphView.y=centerY-(bounds.height/2)/next;updateEngineGraphView();
  }
  function fitEngineGraphToViewport(){
    const viewport=$("engineGraphViewport"),bounds=getEngineGraphBounds();
    if(!viewport)return;
    const rect=viewport.getBoundingClientRect();
    const width=Math.max(1,rect.width-36),height=Math.max(1,rect.height-36);
    const scale=Math.max(.35,Math.min(1.7,Math.min(width/bounds.width,height/bounds.height)));
    const viewWidth=bounds.width/scale,viewHeight=bounds.height/scale;
    state.graphView.scale=scale;
    state.graphView.x=(bounds.width-viewWidth)/2;
    state.graphView.y=(bounds.height-viewHeight)/2;
    updateEngineGraphView();
  }
  function applyArchitectureInspection(name,payload,at){
    const models=Array.isArray(state.models&&state.models.models)?state.models.models:[];
    const model=models.find(item=>item&&item.name===name&&String(item.backend||item.provider||"").toLowerCase()==="ollama");
    if(model&&payload){
      const profile=modelArchitectureProfile({architecture_profile:payload.architecture_profile});
      if(profile){
        model.architecture_profile=profile;
        if(payload.execution_path)model.execution_path=payload.execution_path;
      }else{
        delete model.architecture_profile;
        delete model.execution_path;
      }
    }
    state.architectureInspection={model:name,source:payload&&payload.source||"ollama_api_show",status:payload&&payload.status||"unavailable",measured:false};
    state.architectureInspectionAt=at||Date.now();
    state.architectureInspectedName=name;
    if(!hasInspectableArchitectureProfile(model))state.graphDetailsExpanded=false;
    if((state.selectedNode==="attention"||state.selectedNode==="mlp")&&!hasInspectableArchitectureProfile(model))state.selectedNode="transformer";
    renderInspectedModelOptions();
  }
  async function inspectSelectedModelArchitecture({force=false}={}){
    const workspace=state.workspace,model=getInspectedModel();
    if(!workspace||workspace.kind!=="model"||!model||String(model.backend||model.provider||"").toLowerCase()!=="ollama"||model.ready!==true)return;
    const name=model.name,cached=state.architectureInspectionCache.get(name);
    if(!force&&cached&&Date.now()-cached.at<ARCHITECTURE_INSPECTION_TTL_MS){
      applyArchitectureInspection(name,cached.data,cached.at);
      renderWorkspaceInspectionStatus();renderEngineStructureTree();
      if(state.selectedNode)selectEngineNode(state.selectedNode);else selectEngineNode("input");
      return;
    }
    if(state.architectureInspecting===name)return;
    const requestId=++state.architectureRequestId;
    state.architectureInspecting=name;
    renderWorkspaceInspectionStatus();
    setText("engineGraphState","Consultando metadados locais…");
    setText("engineGraphSummary","Lendo o perfil do modelo selecionado sem reconstruir o inventário.");
    const result=await read("/v1/chat/models/inspect?model="+encodeURIComponent(name));
    if(state.architectureInspecting===name)state.architectureInspecting="";
    if(requestId!==state.architectureRequestId||!state.workspace||state.workspace.kind!=="model"||state.workspace.name!==name)return;
    const at=Date.now();
    if(result.ok&&result.data&&result.data.model===name&&["received","incomplete","unavailable"].includes(result.data.status)){
      const payload={model:name,source:result.data.source||"ollama_api_show",status:result.data.status,architecture_profile:result.data.architecture_profile||null,execution_path:result.data.execution_path||null,measured:false};
      state.architectureInspectionCache.set(name,{at,data:payload});
      applyArchitectureInspection(name,payload,at);
    }else{
      const status=state.health?"unavailable":"disconnected";
      const payload={model:name,source:"agent_request",status,architecture_profile:null,measured:false};
      state.architectureInspectionCache.set(name,{at,data:payload});
      applyArchitectureInspection(name,payload,at);
    }
    renderWorkspaceInspectionStatus();renderEngineStructureTree();
    if(state.selectedNode)selectEngineNode(state.selectedNode);else selectEngineNode("input");
  }
  function renderEngineStructureTree(){
    const target=$("engineAssetTree"),workspace=state.workspace;
    if(!target)return;
    if(!workspace){target.innerHTML='<div class="engine-empty">Selecione um modelo ou rascunho.</div>';return;}
    const query=String(state.treeSearch||"").trim().toLocaleLowerCase("pt-BR");
    const model=workspace.kind==="model"?getInspectedModel():null;
    const profile=modelArchitectureProfile(model)||{},dimensions=profile.dimensions||{},traits=profile.traits||{};
    const hasDetails=hasInspectableArchitectureProfile(model);
    const note=workspace.kind==="draft"
      ?'<p class="engine-tree-note">Mapa conceitual local · não representa operações executáveis.</p>'
      :'<p class="engine-tree-note">'+escapeHtml(profile.architecture_family||model&&model.family||"Sem perfil arquitetural")+' · '+escapeHtml(profile.confidence||"fluxo conceitual")+' · não medido</p>';
    const treeIcons={"input":"arrow-right","tokenizer":"type","embedding":"layout-dashboard","transformer":"cpu","attention":"brain-circuit","mlp":"workflow","lm_head":"brain","decode":"activity","output":"send"};
    const treeIcon=key=>window.IAlocalLucideSvg(treeIcons[key]||"file","engine-tree-icon");
    const item=(key,label,detail,level)=>'<button type="button" class="engine-tree-item engine-tree-level-'+(level||0)+'" data-engine-node="'+key+'" aria-pressed="'+String(state.selectedNode===key)+'"><span class="engine-tree-marker" aria-hidden="true">'+treeIcon(key)+'</span><span><strong>'+escapeHtml(label)+'</strong>'+(detail?'<small>'+escapeHtml(detail)+'</small>':"")+'</span></button>';
    const group=(key,label,items)=>{
      const matches=items.filter(entry=>(entry.label+" "+(entry.detail||"")).toLocaleLowerCase("pt-BR").includes(query));
      if(!matches.length)return "";
      const open=!!query||state.treeGroupOpen[key]!==false;
      return '<details class="engine-tree-group" data-tree-group="'+key+'" '+(open?"open":"")+'><summary><span>'+escapeHtml(label)+'</span><small>'+matches.length+(matches.length!==items.length?"/"+items.length:"")+'</small></summary><div class="engine-tree-group-items">'+matches.map(entry=>item(entry.key,entry.label,entry.detail,entry.level)).join("")+'</div></details>';
    };
    let groups="";
    if(workspace.kind==="draft"){
      const outline=workspace.draft&&Array.isArray(workspace.draft.conceptual_outline)?workspace.draft.conceptual_outline:[];
      const items=outline.length?outline.map((entry,index)=>({key:"draft-stage-"+index,label:String(entry.stage||("Etapa "+(index+1))),detail:String(entry.detail||"Etapa conceitual")})):[{key:"draft-root",label:"Rascunho vazio",detail:"Nenhuma operação adicionada"}];
      groups=group("entry","Etapas conceituais",items);
    }else{
      const entryItems=[
        {key:"input",label:"Entrada",detail:"Prompt · payload"},
        {key:"tokenizer",label:"Tokenizer",detail:dimensions.vocabulary_size?"Vocabulário · "+dimensions.vocabulary_size:"IDs de tokens"},
        {key:"embedding",label:"Embedding",detail:dimensions.embedding_length?"Dimensão · "+dimensions.embedding_length:"Representação vetorial"}
      ];
      const blockItems=[
        {key:"transformer",label:"Prefill + Camadas Transformer",detail:(dimensions.context_length?"Contexto máx. · "+dimensions.context_length+" · ":"")+(dimensions.block_count?dimensions.block_count+" blocos":"Blocos Transformer"),level:0}
      ];
      if(hasDetails){
        const attentionDetail=[dimensions.attention_heads?dimensions.attention_heads+" heads":null,dimensions.kv_heads?dimensions.kv_heads+" KV heads":null,dimensions.attention_head_dimension?dimensions.attention_head_dimension+" por cabeça":null].filter(Boolean).join(" · ")||"Parâmetros de atenção no perfil";
        const ffnDetail=dimensions.feed_forward_length?"FFN · "+dimensions.feed_forward_length+" unidades":"Rede feed-forward";
        blockItems.push({key:"attention",label:traits.linear_attention?"Atenção híbrida / linear":"Atenção · Q / K / V / O",detail:attentionDetail,level:1});
        blockItems.push({key:"mlp",label:traits.mixture_of_experts?"Experts / MLP":"MLP / FFN",detail:traits.mixture_of_experts?(dimensions.expert_count||"Experts")+" experts · "+ffnDetail:ffnDetail,level:1});
      }
      const outputItems=[
        {key:"lm_head",label:"LM Head",detail:dimensions.vocabulary_size?"Projeção · "+dimensions.vocabulary_size+" tokens":"Projeção para o vocabulário"},
        {key:"decode",label:"Decodificação",detail:"Geração autorregressiva · conceitual"},
        {key:"output",label:"Saída",detail:"Resposta ao consumidor"}
      ];
      groups=group("entry","Entrada",entryItems)+group("blocks","Blocos",blockItems)+group("output","Saída",outputItems);
    }
    target.innerHTML=note+groups+(groups?"":'<div class="engine-empty">Nenhum item corresponde à pesquisa.</div>');
    target.querySelectorAll("details[data-tree-group]").forEach(disclosure=>disclosure.addEventListener("toggle",()=>{
      state.treeGroupOpen[disclosure.dataset.treeGroup]=disclosure.open;
    }));
    renderEngineArchitectureGraph();
  }
  function renderAssetBrowser(){renderEngineStructureTree();}
  function setResourceMeter(id,value){
    const element=$(id);if(!element)return;
    const known=value!==null&&value!==undefined&&Number.isFinite(Number(value)),amount=known?Math.max(0,Math.min(100,Number(value))):0;
    const fill=element.querySelector("span");if(fill)fill.style.width=amount+"%";
    if(known){element.setAttribute("aria-valuenow",String(Math.round(amount)));element.setAttribute("aria-valuetext",Math.round(Number(value))+"%");element.dataset.available="true";}
    else{element.removeAttribute("aria-valuenow");element.removeAttribute("aria-valuetext");element.dataset.available="false";}
  }
  function renderResourceSparkline(id,key){
    const line=$(id),samples=state.resourceHistory.map(sample=>sample[key]).filter(value=>value!==null&&value!==undefined&&Number.isFinite(value));
    if(!line)return;
    const values=samples.slice(-30);
    line.setAttribute("points",values.length?values.map((value,index)=>{
      const x=values.length===1?0:index*120/(values.length-1),y=27-(Math.max(0,Math.min(100,value))/100)*23;
      return x.toFixed(1)+","+y.toFixed(1);
    }).join(" "):"");
  }
  function recordResourceHistory(){
    const resources=state.resources||{},cpu=resources.cpu||{},memory=resources.memory||{};
    const telemetryGpus=normalizeGpus(resources.gpu),hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const gpus=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    const gpu=gpus[0]||{},gpuMemory=getGpuMemory(gpu),ramTotal=Number(memory.total_bytes),ramUsed=Number(memory.used_bytes);
    const ram=Number.isFinite(ramTotal)&&ramTotal>0&&Number.isFinite(ramUsed)&&ramUsed>=0?Math.round(ramUsed/ramTotal*100):percent(memory.usage_percent);
    state.resourceHistory.push({
      at:Date.now(),
      vram:gpuMemory.total>0&&gpuMemory.usedKnown?Math.round(gpuMemory.used/gpuMemory.total*100):null,
      ram:ram,gpu:percent(gpu.gpu_busy_percent??gpu.utilization_percent),cpu:percent(cpu.usage_percent)
    });
    if(state.resourceHistory.length>30)state.resourceHistory=state.resourceHistory.slice(-30);
  }
  function renderWorkspaceResources(){
    const resources=state.resources||{},cpu=resources.cpu||{},memory=resources.memory||{};
    const telemetryGpus=normalizeGpus(resources.gpu),hardwareGpus=state.hardware&&state.hardware.hardware&&Array.isArray(state.hardware.hardware.gpus)?state.hardware.hardware.gpus:[];
    const gpus=hardwareGpus.length?hardwareGpus.map((gpu,index)=>({...gpu,...(telemetryGpus[index]||{})})):telemetryGpus;
    const gpu=gpus[0]||{},gpuMemory=getGpuMemory(gpu),gpuBusy=percent(gpu.gpu_busy_percent??gpu.utilization_percent),cpuBusy=percent(cpu.usage_percent);
    const totalBytes=Number(memory.total_bytes),usedBytes=Number(memory.used_bytes);
    const ramKnown=memory.total_bytes!==null&&memory.total_bytes!==undefined&&memory.used_bytes!==null&&memory.used_bytes!==undefined&&Number.isFinite(totalBytes)&&totalBytes>0&&Number.isFinite(usedBytes)&&usedBytes>=0;
    const ramPercent=ramKnown?Math.max(0,Math.min(100,Math.round(usedBytes/totalBytes*100))):percent(memory.usage_percent);
    const vramPercent=gpuMemory.total>0&&gpuMemory.usedKnown?Math.max(0,Math.min(100,gpuMemory.used/gpuMemory.total*100)):null;
    setText("engineInspectorVRAM",gpuMemory.total>0?(gpuMemory.usedKnown?formatBytes(gpuMemory.used):"Uso indisponível")+" / "+formatBytes(gpuMemory.total):"Indisponível");
    setText("engineInspectorVRAMPercent",vramPercent===null?"—":Math.round(vramPercent)+"%");
    setText("engineInspectorVRAMFoot",gpuMemory.total>0?getGpuLabel(gpu)+(gpuMemory.free!==null?" · "+formatBytes(gpuMemory.free)+" livre":""):"VRAM não reportada pelo Agent");
    setResourceMeter("engineInspectorVRAMBar",vramPercent);
    setText("engineInspectorRAM",ramKnown?formatBytes(usedBytes)+" / "+formatBytes(totalBytes):"Indisponível");
    setText("engineInspectorRAMPercent",ramPercent===null?"—":Math.round(ramPercent)+"%");
    setText("engineInspectorRAMFoot",ramKnown&&memory.available_bytes!==undefined&&memory.available_bytes!==null?"Disponível "+formatBytes(memory.available_bytes):"RAM não reportada pelo Agent");
    setResourceMeter("engineInspectorRAMBar",ramPercent);
    setText("engineInspectorGPU",gpuBusy===null?"Indisponível":gpuBusy+"%");
    setText("engineInspectorGPUPercent",gpuBusy===null?"—":gpuBusy+"%");
    setText("engineWorkspaceGPUFoot",gpus.length?getGpuLabel(gpu):"GPU não reportada pelo Agent");
    setResourceMeter("engineInspectorGPUBar",gpuBusy);
    setText("engineInspectorCPU",cpuBusy===null?"Indisponível":cpuBusy+"%");
    setText("engineInspectorCPUPercent",cpuBusy===null?"—":cpuBusy+"%");
    setText("engineWorkspaceCPUFoot",cpu.name||"CPU não identificada pelo Agent");
    setResourceMeter("engineInspectorCPUBar",cpuBusy);
    renderResourceSparkline("engineInspectorVRAMSparkline","vram");
    renderResourceSparkline("engineInspectorRAMSparkline","ram");
    renderResourceSparkline("engineInspectorGPUSparkline","gpu");
    renderResourceSparkline("engineInspectorCPUSparkline","cpu");
    const sample=$("engineWorkspaceResourceSample");if(sample)sample.textContent=state.resourceSampleAt?"Última amostra: "+new Date(state.resourceSampleAt).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"Última amostra: —";
    const model=getInspectedModel(),artifactBytes=Number(model&&model.size_bytes),estimate=Number.isFinite(artifactBytes)&&artifactBytes>0&&gpuMemory.total>0?artifactBytes/gpuMemory.total*100:null;
    setText("engineInspectorVRAMEstimate",estimate===null?"Não estimado":formatBytes(artifactBytes)+" · "+estimate.toFixed(1)+"% da VRAM");
    setResourceMeter("engineInspectorVRAMEstimateBar",estimate);
    setText("engineInspectorVRAMEstimateFoot",estimate===null
      ?"Tamanho do artefato ou VRAM total não reportados."
      :"Comparação de tamanho em disco com capacidade total. Não estima alocação real, KV cache, buffers ou overhead do runtime.");
  }
  function renderInspector(){renderWorkspaceResources();}
  function focusEngineGraphNode(key){
    const selected=document.querySelector('#engineGraphNodes [data-engine-node="'+key+'"]');
    const rect=selected&&selected.querySelector("rect"),viewport=$("engineGraphViewport");
    if(!rect||!viewport)return;
    const bounds=getEngineGraphBounds(),scale=state.graphView.scale||1;
    const viewWidth=bounds.width/scale,viewHeight=bounds.height/scale;
    const x=Number(selected.dataset.nodeX),y=Number(selected.dataset.nodeY)+Number(rect.getAttribute("height"))/2;
    state.graphView.x=x-viewWidth/2;state.graphView.y=y-viewHeight/2;
    updateEngineGraphView();
  }
  function selectEngineNode(key){
    if(!workspaceNodeProfile(key))return;
    if((key==="attention"||key==="mlp")&&!state.graphDetailsExpanded&&hasInspectableArchitectureProfile(getInspectedModel())){
      state.graphDetailsExpanded=true;renderEngineArchitectureGraph();
    }
    state.selectedNode=key;
    document.querySelectorAll("[data-engine-node]").forEach(node=>{
      const selected=node.dataset.engineNode===key;
      node.classList.toggle("selected",selected);
      node.setAttribute("aria-pressed",String(selected));
    });
    focusEngineGraphNode(key);
    renderNodeProperties(key);
  }
  document.addEventListener("click",event=>{
    const node=event.target.closest("[data-engine-node]");
    if(graphNodeClickGuard){
      const suppress=!!(node&&node.dataset.engineNode===graphNodeClickGuard.key&&Date.now()-graphNodeClickGuard.at<600);
      graphNodeClickGuard=null;
      if(suppress)return;
    }
    if(node)selectEngineNode(node.dataset.engineNode);
  });
  const propertiesModelSelect=$("enginePropertiesModelSelect");
  if(propertiesModelSelect)propertiesModelSelect.addEventListener("change",()=>{
    const next=propertiesModelSelect.value||"";
    const models=Array.isArray(state.models&&state.models.models)?state.models.models:[];
    const selected=models.find(model=>model&&model.name===next);
    if(selected&&next!==state.inspectedModelName)openEngineWorkspace({kind:"model",name:selected.name});
    else propertiesModelSelect.value=state.inspectedModelName;
  });
  const propertiesSearch=$("enginePropertiesSearch");
  if(propertiesSearch)propertiesSearch.addEventListener("input",applyNodePropertySearch);
  const structureSearch=$("engineStructureSearch");
  if(structureSearch)structureSearch.addEventListener("input",()=>{state.treeSearch=structureSearch.value||"";renderEngineStructureTree();});
  const inspectorZoomGuard=$("enginePropertiesPanel");
  if(inspectorZoomGuard)inspectorZoomGuard.addEventListener("wheel",event=>{if(event.ctrlKey||event.metaKey){event.preventDefault();event.stopPropagation();}},{passive:false});
  const allPropertiesButton=$("engineAllPropertiesButton");
  if(allPropertiesButton)allPropertiesButton.addEventListener("click",()=>{
    applyWorkspaceMode("advanced",true);
    const disclosure=$("enginePropertiesAdvanced");
    if(disclosure)disclosure.open=true;
    document.querySelectorAll("#enginePropertiesGroups [data-engine-advanced]").forEach(group=>{group.hidden=false;group.open=true;});
  });
  function renderConnection() {
    const node=$("engineConnection"),text=$("engineConnectionText");
    if(!node||!text)return;
    const ok=!!state.health;
    node.dataset.state=ok?"ok":"error";
    text.textContent=ok?"Agent conectado":"Agent indisponível";
    setText("engineAgentVersion",state.health&&state.health.version?"v"+state.health.version:"—");
    const workspaceStatus=$("engineWorkspaceAgentStatus");
    if(workspaceStatus){workspaceStatus.dataset.state=ok?"ok":"error";workspaceStatus.textContent=ok?"Agent conectado":"Agent indisponível";}

  }

  const ENGINE_DRAFT_STORAGE_KEY="ialocal.engine.architecture-drafts.v1";
  const ENGINE_DRAFT_TEMPLATES={
    "blank":{
      label:"Em branco",
      description:"Grafo vazio. Você define as operações e conexões quando o editor estiver disponível.",
      outline:[]
    },
    "micro-llm":{
      label:"Micro-LLM (Estudo)",
      description:"Trilha conceitual para estudar um modelo pequeno: preparação dos dados, tokenização, atenção, gradientes e avaliação.",
      outline:[
        {stage:"Dataset",detail:"Exemplos de treino, limpeza e separação de validação."},
        {stage:"Tokenizer",detail:"Vocabulário, codificação e limites de sequência."},
        {stage:"Embedding",detail:"Conversão de IDs de token em vetores."},
        {stage:"Transformer",detail:"Blocos de atenção e MLP em uma arquitetura causal."},
        {stage:"Loss + backprop",detail:"Objetivo de treino, gradientes e propagação reversa."},
        {stage:"Optimizer",detail:"Atualização dos pesos e controle da taxa de aprendizado."},
        {stage:"Evaluation",detail:"Loss de validação, amostras e checkpoints."}
      ]
    },
    "classifier-chat":{
      label:"Classificador / Chat simples",
      description:"Mapa conceitual de uma rede de entrada e representação até uma cabeça de tarefa e sua saída.",
      outline:[
        {stage:"Dataset",detail:"Entradas e rótulos, ou pares de prompt e resposta."},
        {stage:"Tokenizer",detail:"Normalização e conversão do texto em IDs."},
        {stage:"Embedding",detail:"Representações vetoriais da sequência."},
        {stage:"Encoder / Transformer",detail:"Extração de contexto e relações entre tokens."},
        {stage:"Task head",detail:"Cabeça de classificação ou de geração, definida depois."},
        {stage:"Output + metrics",detail:"Predição ou resposta, métricas e validação."}
      ]
    }
  };
  function updateDraftTemplateSelection(templateId) {
    const selectedId=Object.prototype.hasOwnProperty.call(ENGINE_DRAFT_TEMPLATES,templateId)?templateId:"blank";
    const template=ENGINE_DRAFT_TEMPLATES[selectedId];
    state.selectedDraftTemplate=selectedId;
    document.querySelectorAll("[data-engine-template]").forEach(button=>{
      const selected=button.dataset.engineTemplate===selectedId;
      button.classList.toggle("is-selected",selected);
      button.setAttribute("aria-pressed",String(selected));
    });
    setText("engineDraftTemplateDescription",template.description);
    const submit=$("engineCreateDraftButton");
    if(submit)submit.innerHTML=selectedId==="blank"
      ?"Criar rascunho vazio <span aria-hidden=\"true\">→</span>"
      :"Criar rascunho com template <span aria-hidden=\"true\">→</span>";
  }
  function renderEngineDraftBlueprint(draft) {
    const target=$("engineGraphDraft");
    if(!target)return;
    const outline=Array.isArray(draft&&draft.conceptual_outline)?draft.conceptual_outline.filter(item=>item&&typeof item.stage==="string"):[];
    const name=String(draft&&draft.name||"Rascunho local");
    setText("engineGraphDraftTitle",name);
    if(!outline.length){
      target.innerHTML='<span class="engine-kicker">RASCUNHO LOCAL</span><h3>'+escapeHtml(name)+'</h3><p>Este projeto está vazio. Nenhuma operação ou conexão foi adicionada.</p><button type="button" class="engine-graph-draft-empty" data-engine-node="draft-root" aria-pressed="false"><strong>Rascunho vazio</strong><small>Selecione para consultar os detalhes do projeto.</small></button><small class="engine-graph-draft-note">Conceitual · sem pesos · não executável.</small>';
      return;
    }
    target.innerHTML='<span class="engine-kicker">MAPA CONCEITUAL</span><h3>'+escapeHtml(name)+'</h3><p>Etapas de referência para planejamento. Não são operações conectadas nem um grafo executável.</p><div class="engine-graph-draft-outline" aria-label="Etapas conceituais">'+outline.map((item,index)=>
      '<button type="button" class="engine-graph-draft-stage" data-engine-node="draft-stage-'+index+'" aria-pressed="false"><span>'+String(index+1).padStart(2,"0")+'</span><strong>'+escapeHtml(item.stage)+'</strong><small>'+escapeHtml(item.detail||"Etapa conceitual")+'</small></button>'
    ).join("")+'</div><div class="engine-graph-draft-template-note"><strong>Rascunho conceitual, não executável.</strong><span>Não contém pesos, operações compiladas ou configuração de runtime.</span></div>';
  }
  function readEngineDrafts(){
    let stored=[];
    try{
      const value=JSON.parse(window.localStorage.getItem(ENGINE_DRAFT_STORAGE_KEY)||"[]");
      if(Array.isArray(value))stored=value.filter(item=>item&&typeof item.id==="string"&&typeof item.name==="string");
    }catch(_error){}
    const memory=Array.isArray(state.sessionDrafts)?state.sessionDrafts:[];
    const unique=new Map();
    stored.concat(memory).forEach(item=>{if(item&&typeof item.id==="string"&&typeof item.name==="string")unique.set(item.id,item);});
    return Array.from(unique.values()).slice(-50);
  }
  function writeEngineDrafts(drafts){
    try{
      const clean=drafts.map(item=>{
        const copy={...item};
        delete copy.persisted;
        return copy;
      });
      window.localStorage.setItem(ENGINE_DRAFT_STORAGE_KEY,JSON.stringify(clean));
      state.sessionDrafts=[];
      return true;
    }catch(_error){return false;}
  }
  function renderEngineStartScreen(){
    const modelTarget=$("engineStartModelList");
    const inventory=Array.isArray(state.models&&state.models.models)?state.models.models.filter(model=>model&&typeof model.name==="string"):[];
    const models=inventory.filter(model=>!isEnginePackageModel(model));
    const packages=inventory.filter(isEnginePackageModel);
    renderEngineStartResourceSummary(models,packages);
    setText("engineStartInventoryCount",state.models?models.length+" modelo(s) · "+packages.length+" pacote(s)":"Inventário indisponível");

    if(modelTarget){
      if(!state.models){
        modelTarget.innerHTML='<p class="engine-start-empty">'+(state.modelsError?"Inventário indisponível: "+escapeHtml(state.modelsError):"Consultando o inventário local…")+'</p>'+
          '<a class="engine-start-import-card" href="store.html"><img src="../launcher/data/icons/library.svg" alt="" width="22" height="22"><span><strong>Procurar ou importar modelos</strong><small>Abrir a Loja de modelos do IAlocal.</small></span><span class="engine-start-model-arrow" aria-hidden="true">↗</span></a>';
      }else{
        const search=String($("engineStartModelSearch")&&$("engineStartModelSearch").value||"").trim().toLocaleLowerCase("pt-BR");
        const activeFilter=$("engineStartFilterGroup")&&$("engineStartFilterGroup").querySelector('button[aria-pressed="true"]');
        const filter=activeFilter?activeFilter.dataset.engineStartFilter:"all";
        const modelRows=models.map(model=>({model,capacity:estimateModelCapacity(model)}));
        modelRows.sort((a,b)=>{
          const rank=row=>row.model.ready!==true?3:row.capacity.tone==="fits"?0:row.capacity.tone==="partial"?1:2;
          return rank(a)-rank(b)||String(a.model.name).localeCompare(String(b.model.name),"pt-BR");
        });
        let visibleModels=modelRows.filter(row=>!search||String(row.model.name).toLocaleLowerCase("pt-BR").includes(search));
        let visiblePackages=packages.filter(model=>{
          const label=String(model.label||model.name).toLocaleLowerCase("pt-BR");
          return !search||label.includes(search)||String(model.name).toLocaleLowerCase("pt-BR").includes(search);
        });
        if(filter==="fit"){
          visibleModels=visibleModels.filter(row=>row.model.ready===true&&row.capacity.tone==="fits");
          visiblePackages=[];
        }else if(filter==="incomplete"){
          visibleModels=visibleModels.filter(row=>row.model.ready!==true);
          visiblePackages=visiblePackages.filter(model=>model.ready!==true);
        }

        const modelCards=visibleModels.map(({model,capacity})=>{
          const name=String(model.name);
          const ready=model.ready===true;
          const runtime=String(model.runtime||model.backend||model.provider||"Indisponível");
          const family=String(model.family||model.architecture||"Indisponível");
          const rawSize=Number(model.size_bytes);
          const size=Number.isFinite(rawSize)&&rawSize>0?formatBytes(rawSize):"Indisponível";
          const reason=ready?"":modelAvailabilityDetail(model);
          return '<button type="button" class="engine-start-model" data-engine-start-model="'+escapeHtml(name)+'" aria-label="Inspecionar modelo '+escapeHtml(name)+'">'+
            '<span class="engine-start-model-main"><strong>'+escapeHtml(name)+'</strong><span class="engine-start-model-main-right"><span class="engine-start-model-status '+(ready?"is-ready":"is-pending")+'">'+(ready?"Disponível":"Não pronto")+'</span><span class="engine-start-model-arrow" aria-hidden="true">↗</span></span></span>'+
            '<span class="engine-start-model-family">Runtime: '+escapeHtml(runtime)+' · Família: '+escapeHtml(family)+'</span>'+
            '<span class="engine-start-model-meta"><span>Tamanho: '+escapeHtml(size)+'</span><span class="engine-start-model-capacity '+escapeHtml(capacity.tone)+'">'+escapeHtml(capacity.label)+'</span></span>'+
            (ready?"":'<span class="engine-start-model-reason">'+escapeHtml(reason)+'</span>')+
            '</button>';
        }).join("");

        const packageCards=visiblePackages.map(model=>{
          const name=String(model.name);
          const label=String(model.label||name);
          const ready=model.ready===true;
          const missing=enginePackageMissingComponents(model);
          const incomplete=!ready&&missing.length>0;
          const status=ready?"Disponível":incomplete?"Incompleto":"Indisponível";
          const runtime=String(model.runtime||model.backend||model.provider||"Indisponível");
          const rawSize=Number(model.size_bytes);
          const size=Number.isFinite(rawSize)&&rawSize>0?formatBytes(rawSize):"Indisponível";
          const missingList=incomplete
            ?'<div class="engine-start-package-missing"><strong>Componentes faltantes</strong><ul>'+missing.map(item=>'<li>'+escapeHtml(item)+'</li>').join("")+'</ul></div>'+
              '<a class="engine-start-package-store" href="store.html">Abrir Loja <span aria-hidden="true">↗</span></a>'
            :'<p class="engine-start-package-detail">'+escapeHtml(modelAvailabilityDetail(model))+'</p>';
          return '<article class="engine-start-package-card">'+
            '<button type="button" class="engine-start-model" data-engine-start-model="'+escapeHtml(name)+'" aria-label="Inspecionar pacote '+escapeHtml(label)+'">'+
              '<span class="engine-start-model-main"><strong>'+escapeHtml(label)+'</strong><span class="engine-start-model-main-right"><span class="engine-start-model-status '+(ready?"is-ready":incomplete?"is-incomplete":"is-pending")+'">'+status+'</span><span class="engine-start-model-arrow" aria-hidden="true">↗</span></span></span>'+
              '<span class="engine-start-model-family">Pacote · Runtime: '+escapeHtml(runtime)+'</span>'+
              '<span class="engine-start-model-meta"><span>Tamanho do pacote: '+escapeHtml(size)+'</span></span>'+
            '</button>'+missingList+
          '</article>';
        }).join("");

        const sections=[];
        if(modelCards){
          sections.push('<section class="engine-start-inventory-section" aria-label="Modelos"><h4>Modelos ('+visibleModels.length+')</h4><div class="engine-start-model-grid">'+modelCards+'</div></section>');
        }
        if(packageCards){
          sections.push('<section class="engine-start-inventory-section engine-start-packages" aria-label="Pacotes"><h4>Pacotes ('+visiblePackages.length+')</h4><div class="engine-start-package-grid">'+packageCards+'</div></section>');
        }
        if(!sections.length){
          sections.push('<p class="engine-start-empty">'+(search?"Nenhum item corresponde à busca.":filter==="fit"?"Nenhum modelo pronto foi estimado como compatível com a VRAM livre.":filter==="incomplete"?"Nenhum item incompleto ou não pronto foi encontrado.":"Nenhum modelo ou pacote foi encontrado no inventário local.")+'</p>');
        }
        sections.push('<a class="engine-start-import-card" href="store.html"><img src="../launcher/data/icons/library.svg" alt="" width="22" height="22"><span><strong>Procurar ou importar modelos</strong><small>Abrir a Loja de modelos do IAlocal.</small></span><span class="engine-start-model-arrow" aria-hidden="true">↗</span></a>');
        modelTarget.innerHTML=sections.join("");
      }
    }

    const drafts=readEngineDrafts();
    const draftTarget=$("engineStartDraftList");
    setText("engineStartDraftCount",drafts.length);
    if(draftTarget){
      draftTarget.innerHTML=drafts.length?drafts.slice().reverse().map(draft=>{
        const templateLabel=String(draft.template_label||"Em branco");
        const draftDetail=draft.template_id&&draft.template_id!=="blank"?"Mapa conceitual · "+templateLabel:"Rascunho local · grafo vazio";
        return '<div class="engine-start-draft-row"><div><strong>'+escapeHtml(draft.name)+'</strong><small>'+escapeHtml(draftDetail)+'</small></div><button type="button" data-engine-open-draft="'+escapeHtml(draft.id)+'">Abrir</button></div>';
      }).join(""):'<p class="engine-start-empty">Nenhum rascunho salvo neste navegador.</p>';
    }
    const dot=$("engineStartConnectionDot");
    const connection=$("engineStartConnectionText");
    if(dot)dot.className="engine-status-dot "+(state.health?"ok":state.healthError?"error":"pending");
    if(connection){
      if(state.health)connection.textContent="Agent conectado · "+models.length+" modelo(s) no inventário";
      else if(state.healthError)connection.textContent="Agent indisponível · você pode criar um rascunho local";
      else connection.textContent="Consultando Agent e inventário local…";
    }
  }
  function setEngineWorkspaceVisible(visible){
    const start=$("engineStartScreen"),workspace=$("engineWorkspaceContent");
    const operational=$("engineOperationalBar"),notice=$("engineNotice");
    if(start)start.hidden=visible;
    if(workspace)workspace.hidden=!visible;
    if(operational)operational.hidden=true;
    if(notice)notice.hidden=true;
    document.body.classList.toggle("engine-workspace-active",visible);
  }
  function openEngineWorkspace(workspace){
    const previousName=state.workspace&&state.workspace.kind==="model"?state.workspace.name:"";
    const nextName=workspace&&workspace.kind==="model"?workspace.name:"";
    if(previousName!==nextName){state.architectureInspectionCache.clear();state.architectureRequestId+=1;state.architectureInspecting="";}
    state.workspace=workspace;state.selectedNode=null;state.architectureInspectedName="";state.architectureInspection=null;state.architectureInspectionAt=null;
    state.inspectedModelName=workspace.kind==="model"?workspace.name:"";state.graphView={x:0,y:0,scale:1};state.graphDetailsExpanded=false;
    state.propertiesSearch="";
    const name=workspace.name||"Indisponível";
    const draft=workspace.kind==="draft"&&workspace.draft&&typeof workspace.draft==="object"?workspace.draft:null;
    const hasOutline=!!(draft&&Array.isArray(draft.conceptual_outline)&&draft.conceptual_outline.length);
    setText("engineWorkspaceKind",workspace.kind==="model"?"MODELO / INSPEÇÃO":"RASCUNHO LOCAL / CONCEITUAL");
    setText("engineWorkspaceName",name);setText("engineDetailsModelName",name);
    setText("engineWorkspaceDescription",workspace.kind==="model"?"Inspeção somente leitura. O modelo não foi carregado nem alterou o runtime ativo; pesos não foram carregados.":"Rascunho local — conceitual, sem pesos e não executável.");
    const pipeline=$("engineGraphPipeline"),draftCanvas=$("engineGraphDraft"),genericNotice=$("engineGraphGenericNotice");
    if(pipeline)pipeline.hidden=workspace.kind==="draft";
    if(draftCanvas)draftCanvas.hidden=workspace.kind!=="draft";
    if(genericNotice)genericNotice.hidden=workspace.kind==="draft";
    setText("engineGraphTitle",workspace.kind==="draft"?(hasOutline?"Mapa conceitual":"Rascunho vazio"):"Grafo de inferência");
    setText("engineGraphState",workspace.kind==="draft"?"Não executável":"Esquema genérico");
    if(workspace.kind==="draft")renderEngineDraftBlueprint(draft||{name:name});
    renderEngineWorkspaceSteps();applyWorkspaceMode(state.workspaceMode,false);
    renderInspectedModelOptions();renderEngineStructureTree();configureWorkspacePanels();
    setEngineWorkspaceVisible(true);activateTab("overview");activateWorkspaceBottomTab("resources");renderWorkspaceInspectionStatus();renderWorkspaceDatasets();
    selectEngineNode(workspace.kind==="draft"?(hasOutline?"draft-stage-0":"draft-root"):"input");
    if(workspace.kind==="model")void inspectSelectedModelArchitecture();
  }
  function returnToEngineStart(){
    state.architectureInspectionCache.clear();state.architectureRequestId+=1;state.architectureInspecting="";
    state.workspace=null;state.selectedNode=null;state.inspectedModelName="";state.architectureInspectedName="";state.architectureInspection=null;state.architectureInspectionAt=null;
    setEngineWorkspaceVisible(false);renderInspectedModelOptions();renderEngineStructureTree();
    activateTab("overview");renderEngineStartScreen();
  }
  function createEngineDraft(name,templateId){
    const cleanName=String(name||"").trim().slice(0,80);
    if(!cleanName)return null;
    const selectedId=Object.prototype.hasOwnProperty.call(ENGINE_DRAFT_TEMPLATES,templateId)?templateId:"blank";
    const template=ENGINE_DRAFT_TEMPLATES[selectedId];
    const drafts=readEngineDrafts();
    const draft={
      id:"architecture-draft-"+Date.now().toString(36)+"-"+Math.random().toString(36).slice(2,8),
      name:cleanName,
      schemaVersion:1,
      kind:selectedId==="blank"?"blank-architecture-draft":"template-architecture-draft",
      template_id:selectedId,
      template_label:template.label,
      template_description:template.description,
      conceptual_outline:template.outline.map(item=>({stage:item.stage,detail:item.detail})),
      nodes:[],
      edges:[],
      createdAt:new Date().toISOString(),
      updatedAt:new Date().toISOString()
    };
    const persisted=writeEngineDrafts(drafts.concat(draft).slice(-50));
    draft.persisted=persisted;
    if(!persisted)state.sessionDrafts.push(draft);
    renderEngineStartScreen();
    openEngineWorkspace({kind:"draft",id:draft.id,name:draft.name,persisted:persisted,draft:draft});
    return draft;
  }
  function loadWorkspaceMode(){
    try{return window.localStorage.getItem(ENGINE_WORKSPACE_MODE_KEY)==="advanced"?"advanced":"simple";}catch(_error){return "simple";}
  }
  function applyWorkspaceMode(mode,persist=true){
    state.workspaceMode=mode==="advanced"?"advanced":"simple";
    const root=$("engineWorkspaceContent"),button=$("engineWorkspaceModeToggle");
    if(root)root.dataset.mode=state.workspaceMode;
    if(button){
      button.textContent=state.workspaceMode==="advanced"?"Avançado":"Simples";
      button.setAttribute("aria-pressed",String(state.workspaceMode==="advanced"));
      button.setAttribute("aria-label",state.workspaceMode==="advanced"?"Alternar para modo simples":"Alternar para modo avançado");
    }
    if(persist){try{window.localStorage.setItem(ENGINE_WORKSPACE_MODE_KEY,state.workspaceMode);}catch(_error){}}
    const advanced=$("enginePropertiesAdvanced");
    if(advanced&&state.workspaceMode==="simple")advanced.open=false;
    const groups=$("enginePropertiesGroups");
    if(groups)groups.querySelectorAll("[data-engine-advanced]").forEach(group=>{group.hidden=state.workspaceMode==="simple";});
  }
  function renderEngineWorkspaceSteps(){
    const target=$("engineWorkspaceSteps");
    if(!target)return;
    const steps=ENGINE_WORKSPACE_STEPS;
    const current=steps.find(step=>step.available);
    const pending=steps.filter(step=>!step.available).map(step=>step.label).join(" · ");
    target.innerHTML='<span class="engine-workspace-step is-current" aria-current="step"><strong>'+current.id+'</strong><span>'+current.label+'</span></span>'+
      '<span class="engine-workspace-step-status">Modo somente leitura · '+pending+' indisponíveis</span>';
  }
  function updateStructureToggle(){
    const structure=$("engineStructureDisclosure"),button=$("engineStructureToggle"),grid=document.querySelector(".engine-workspace-main-grid");
    if(!structure||!button)return;
    structure.hidden=!!state.treeHidden;
    if(grid)grid.classList.toggle("is-tree-collapsed",!!state.treeHidden);
    button.setAttribute("aria-expanded",String(!state.treeHidden));
    button.textContent=state.treeHidden?"Mostrar árvore":"Ocultar árvore";
  }
  function configureWorkspacePanels(){
    const narrow=window.matchMedia&&window.matchMedia("(max-width:760px)").matches;
    const structure=$("engineStructureDisclosure"),details=$("engineDetailsDisclosure");
    if(structure)structure.open=!narrow;
    if(details)details.open=!narrow;
    updateStructureToggle();
  }
  function activateWorkspaceBottomTab(name){
    const allowed=["resources","console","profiler","datasets"];
    if(!allowed.includes(name))return;
    if(state.bottomDockSize==="minimized")setWorkspaceBottomDockSize("compact");
    document.querySelectorAll("[data-engine-workspace-tab]").forEach(button=>{
      const active=button.dataset.engineWorkspaceTab===name;
      button.setAttribute("aria-selected",String(active));button.tabIndex=active?0:-1;
    });
    allowed.forEach(key=>{
      const panel=$("engineWorkspace"+key.charAt(0).toUpperCase()+key.slice(1));
      if(panel)panel.hidden=key!==name;
    });
  }
  function renderWorkspaceDatasets(){
    const target=$("engineWorkspaceDatasetsSummary");if(!target)return;
    if(!state.datasets){
      target.textContent=state.datasetsError?"Inventário de datasets indisponível: "+state.datasetsError:"Inventário de datasets aguardando a primeira leitura do Agent.";
      return;
    }
    const data=state.datasets;
    const rows=Array.isArray(data)?data:Array.isArray(data.datasets)?data.datasets:Array.isArray(data.items)?data.items:null;
    target.textContent=rows
      ?"Inventário consultado pelo Agent · "+rows.length+" dataset(s) reportado(s). A preparação e a importação continuam no Model Studio."
      :"Inventário consultado pelo Agent. Abra o Model Studio para visualizar e preparar os datasets.";
  }
  function renderWorkspaceInspectionStatus(){
    const target=$("engineWorkspaceInspectionStatus"),last=$("engineWorkspaceLastUpdated"),origin=$("engineWorkspaceOrigin"),model=getInspectedModel();
    const inspection=state.architectureInspection&&model&&state.architectureInspection.model===model.name?state.architectureInspection:null;
    let label="Perfil arquitetural · não consultado",status="unavailable";
    if(!state.health){label="Agent desconectado";status="disconnected";}
    else if(state.workspace&&state.workspace.kind==="draft"){label="Rascunho · fluxo conceitual";status="profile";}
    else if(!model){label="Modelo não selecionado";status="unavailable";}
    else if(state.architectureInspecting===model.name){label="Consultando /api/show sob demanda";status=modelArchitectureProfile(model)?"profile":"unavailable";}
    else if(inspection&&inspection.status==="unavailable"){label="/api/show indisponível";status="unavailable";}
    else if(inspection&&inspection.status==="disconnected"){label="Agent desconectado";status="disconnected";}
    else if(inspection&&inspection.status==="received"){label="Verificado · metadados /api/show · não medido";status="verified";}
    else if(inspection&&inspection.status==="incomplete"){label="Perfil parcial · /api/show";status="profile";}
    else if(modelArchitectureProfile(model)){label="Perfil arquitetural · não medido";status="profile";}
    else{label="architecture_profile indisponível";status="unavailable";}
    if(target){target.textContent=label;target.dataset.state=status;}
    if(origin){
      origin.textContent=state.workspace&&state.workspace.kind==="draft"?"Rascunho local · conceitual":model?"Inventário "+String(model.backend||model.provider||"local")+(state.health?"":" · em cache"):"Origem indisponível";
      origin.dataset.state=state.workspace&&state.workspace.kind==="draft"?"profile":model?(state.health?"verified":"disconnected"):"unavailable";
    }
    if(last){
      const agentStamp=state.lastUpdated?new Date(state.lastUpdated).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"aguardando";
      const inspectionStamp=state.architectureInspectionAt?new Date(state.architectureInspectionAt).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"—";
      last.textContent="Agent: "+agentStamp+" · /api/show: "+inspectionStamp;
    }
    const resourceSample=$("engineWorkspaceResourceSample");
    if(resourceSample)resourceSample.textContent=state.resourceSampleAt?"Última amostra: "+new Date(state.resourceSampleAt).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",second:"2-digit"}):"Última amostra: —";
  }
  function renderAll(){
    renderConnection();renderResources();renderRuntimes();renderModels();renderEngineStartScreen();renderCapabilities();renderMetrics();renderAssetBrowser();renderInspector();renderOperationalContext();renderWorkspaceDatasets();renderWorkspaceInspectionStatus();
    if(state.selectedNode&&workspaceNodeProfile(state.selectedNode))selectEngineNode(state.selectedNode);
    renderEngineWorkspaceSteps();applyWorkspaceMode(state.workspaceMode,false);
    const notice=$("engineNotice"),ok=!!state.health;
    if(notice){notice.dataset.state=ok?"ok":"error";notice.textContent=ok?"Conexão com o Agent verificada. Os dados são consultados diretamente dos endpoints locais existentes.":"Não foi possível confirmar o Agent. Algumas áreas podem estar indisponíveis; nenhum valor será estimado.";}
    const stamp=state.lastUpdated?new Date(state.lastUpdated).toLocaleString("pt-BR"):"Indisponível";
    setText("engineLastUpdated",stamp);
    setText("engineActivity","Última consulta: "+stamp+". Inspeção somente leitura; nenhuma ação de execução é simulada.");
    setText("engineWorkspaceFreshness",state.lastUpdated?(state.workspace?"Dados locais atualizados · ":"Inventário atualizado · ")+new Date(state.lastUpdated).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"}):"Inventário pendente");
    renderWorkspaceInspectionStatus();renderWorkspaceDatasets();
  }
  async function refreshAll() {
    const button=state.workspace?$("engineWorkspaceRefresh"):$("engineRefresh"),notice=$("engineNotice");
    if(button){button.disabled=true;button.textContent="Consultando…";}
    if(notice){notice.dataset.state="loading";notice.textContent="Consultando saúde, inventário, runtimes e recursos…";}
    if(state.workspace&&state.workspace.kind==="model"){
      state.architectureInspectionCache.delete(state.workspace.name);
      state.architectureRequestId+=1;state.architectureInspecting="";
      state.architectureInspectedName="";state.architectureInspection=null;state.architectureInspectionAt=null;
    }
    const paths=[
      ["health","/health"],["resources","/v1/telemetry/resources"],["hardware","/v1/hardware"],["datasets","/v1/engine/model-studio/datasets"],
      ["llama","/v1/models/gguf/runtime"],["experimental","/v1/experimental/models/status"],["catalog","/v1/catalog/status"]
    ];
    if(!state.workspace)paths.splice(3,0,["models","/v1/chat/models"]);
    const results=await Promise.all(paths.map(async ([key,path])=>[key,await read(path)]));
    for(const [key,result] of results){
      if(result.ok){state[key]=result.data;delete state[key+"Error"];if(key==="resources")state.resourceSampleAt=Date.now();}
      else{state[key]=null;state[key+"Error"]=result.error;if(key==="resources")state.resourceSampleAt=null;}
    }
    state.lastUpdated=Date.now();
    recordResourceHistory();
    renderAll();
    if(state.workspace&&state.workspace.kind==="model")void inspectSelectedModelArchitecture({force:true});
    if(button){button.disabled=false;button.innerHTML=state.workspace?'<span aria-hidden="true">↻</span> Atualizar':'<span aria-hidden="true">↻</span> Atualizar dados';}
  }
  async function refreshResources() {
    const [result,hardwareResult]=await Promise.all([
      read("/v1/telemetry/resources"),
      read("/v1/hardware")
    ]);
    if(result.ok){state.resources=result.data;state.resourceSampleAt=Date.now();}
    else state.resourceSampleAt=null;
    if(hardwareResult.ok)state.hardware=hardwareResult.data;
    else state.hardware=null;
    recordResourceHistory();
    if(result.ok){renderResources();renderMetrics();}
    renderInspector();renderEngineStartScreen();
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
  state.workspaceMode=loadWorkspaceMode();
  applyWorkspaceMode(state.workspaceMode,false);
  renderEngineWorkspaceSteps();configureWorkspacePanels();
  window.addEventListener("resize",()=>{
    if(!state.workspace)return;
    const narrow=window.matchMedia&&window.matchMedia("(max-width:760px)").matches;
    const structure=$("engineStructureDisclosure"),details=$("engineDetailsDisclosure");
    if(structure)structure.open=!narrow;if(details)details.open=!narrow;
    updateStructureToggle();
    const layout=narrow?"compact":"wide";
    if(state.graphView.layout!==layout){state.graphView={x:0,y:0,scale:1,layout};renderEngineArchitectureGraph();}
  });
  const graphZoomIn=$("engineGraphZoomIn"),graphZoomOut=$("engineGraphZoomOut"),graphZoomReset=$("engineGraphZoomReset"),graphZoomFit=$("engineGraphZoomFit");
  if(graphZoomIn)graphZoomIn.addEventListener("click",()=>applyEngineGraphZoom(1.18));
  if(graphZoomOut)graphZoomOut.addEventListener("click",()=>applyEngineGraphZoom(1/1.18));
  if(graphZoomReset)graphZoomReset.addEventListener("click",()=>{state.graphView={x:0,y:0,scale:1,layout:state.graphView.layout};updateEngineGraphView();});
  if(graphZoomFit)graphZoomFit.addEventListener("click",fitEngineGraphToViewport);
  const workspaceModeButton=$("engineWorkspaceModeToggle");
  if(workspaceModeButton)workspaceModeButton.addEventListener("click",()=>applyWorkspaceMode(state.workspaceMode==="simple"?"advanced":"simple",true));
  const graphDetailsToggle=$("engineGraphDetailsToggle");
  if(graphDetailsToggle)graphDetailsToggle.addEventListener("click",()=>{
    if(!hasInspectableArchitectureProfile(getInspectedModel()))return;
    state.graphDetailsExpanded=!state.graphDetailsExpanded;
    state.graphView={x:0,y:0,scale:1,layout:state.graphView.layout};
    renderEngineArchitectureGraph();
  });
  const structureToggle=$("engineStructureToggle"),structureDisclosure=$("engineStructureDisclosure");
  if(structureToggle&&structureDisclosure)structureToggle.addEventListener("click",()=>{
    state.treeHidden=!state.treeHidden;updateStructureToggle();
  });
  if(structureDisclosure)structureDisclosure.addEventListener("toggle",updateStructureToggle);
  const workspaceBottomTabs=$("engineWorkspaceBottomTabs");
  if(workspaceBottomTabs)workspaceBottomTabs.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-workspace-tab]");
    if(button)activateWorkspaceBottomTab(button.dataset.engineWorkspaceTab);
  });
  const workspaceDockControls=$("engineWorkspaceDockControls");
  function setWorkspaceBottomDockSize(size){
    if(!["minimized","compact","expanded"].includes(size))return;
    state.bottomDockSize=size;
    const dock=document.querySelector(".engine-workspace-bottom");
    if(dock)dock.dataset.size=size;
    if(workspaceDockControls)workspaceDockControls.querySelectorAll("[data-engine-dock-size]").forEach(button=>{
      button.setAttribute("aria-pressed",String(button.dataset.engineDockSize===size));
    });
  }
  if(workspaceDockControls)workspaceDockControls.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-dock-size]");
    if(button)setWorkspaceBottomDockSize(button.dataset.engineDockSize);
  });
  setWorkspaceBottomDockSize(state.bottomDockSize);
  const workspaceRefresh=$("engineWorkspaceRefresh");
  if(workspaceRefresh)workspaceRefresh.addEventListener("click",()=>void refreshAll());
  const startSearch=$("engineStartModelSearch");
  if(startSearch)startSearch.addEventListener("input",()=>renderEngineStartScreen());
  const startFilters=$("engineStartFilterGroup");
  if(startFilters)startFilters.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-start-filter]");
    if(!button)return;
    startFilters.querySelectorAll("[data-engine-start-filter]").forEach(item=>{
      const active=item===button;
      item.setAttribute("aria-pressed",String(active));
      item.classList.toggle("is-active",active);
    });
    renderEngineStartScreen();
  });
  const startModels=$("engineStartModelList");
  if(startModels)startModels.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-start-model]");
    if(!button)return;
    const name=button.dataset.engineStartModel;
    const models=Array.isArray(state.models&&state.models.models)?state.models.models:[];
    const model=models.find(item=>item&&item.name===name);
    if(model)openEngineWorkspace({kind:"model",name:name,ready:model.ready===true,model:model});
  });
  const startDrafts=$("engineStartDraftList");
  if(startDrafts)startDrafts.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-open-draft]");
    if(!button)return;
    const draft=readEngineDrafts().find(item=>item.id===button.dataset.engineOpenDraft);
    if(draft)openEngineWorkspace({kind:"draft",id:draft.id,name:draft.name,persisted:draft.persisted!==false,draft:draft});
  });
  const templateSelector=$("engineStartTemplateSelector");
  if(templateSelector)templateSelector.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-template]");
    if(!button)return;
    updateDraftTemplateSelection(button.dataset.engineTemplate);
    setText("engineStartFeedback","");
  });
  updateDraftTemplateSelection(state.selectedDraftTemplate);
  const newArchitectureForm=$("engineNewArchitectureForm");
  if(newArchitectureForm)newArchitectureForm.addEventListener("submit",event=>{
    event.preventDefault();
    const input=$("engineNewArchitectureName");
    const name=input?input.value.trim():"";
    if(!name){if(input)input.focus();setText("engineStartFeedback","Informe um nome para o novo rascunho.");return;}
    const draft=createEngineDraft(name,state.selectedDraftTemplate);
    if(draft&&input)input.value="";
  });
  const backToStart=$("engineBackToStart");
  if(backToStart)backToStart.addEventListener("click",returnToEngineStart);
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