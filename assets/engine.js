"use strict";
(() => {
  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = {"X-IAlocal-Client":"web-v1"};
  const state = {health:null,resources:null,hardware:null,models:null,datasets:null,llama:null,experimental:null,catalog:null,capabilities:null,selectedNode:null,inspectedModelName:"",propertiesSearch:"",lastUpdated:null,workspace:null,workspaceMode:"simple",sessionDrafts:[],selectedDraftTemplate:"blank"};
  const $ = id => document.getElementById(id);

  const graphNodeProfiles={
    input:{kind:"Etapa de entrada",role:"Recebe o payload da solicitação antes do processamento.",operation:"Entrada de solicitação",details:"O formato efetivo do payload não é descrito pela topologia estrutural atual."},
    tokenizer:{kind:"Etapa de tokenização",role:"Converte texto em IDs de tokens usando o tokenizer associado ao modelo.",operation:"Tokenização",details:"Vocabulário, regras e arquivos do tokenizer não são expostos pelo inventário resumido."},
    prefill:{kind:"Etapa de prefill",role:"Processa o contexto inicial e prepara o caminho de atenção/KV cache.",operation:"Prefill de contexto",details:"O estado real do KV cache por etapa não é fornecido por esta topologia."},
    transformer:{kind:"Bloco arquitetural",role:"Agrupa as operações centrais repetidas pela arquitetura Transformer.",operation:"Transformer block stack",details:"O perfil arquitetural pode informar contagem de blocos e características, quando detectadas."},
    attention:{kind:"Operação neural",role:"Relaciona tokens de consulta, chave e valor para combinar contexto.",operation:"Attention",details:"Cabeças e dimensões são exibidas somente quando o perfil do modelo as reporta."},
    mlp:{kind:"Operação neural",role:"Representa a sub-rede feed-forward dentro de um bloco Transformer.",operation:"Feed-forward / MLP",details:"Dimensões de entrada/intermediária/saída, ativação e bias exigem configuração de camada; o inventário atual não fornece esses parâmetros."},
    decode:{kind:"Etapa de geração",role:"Executa os passos autorregressivos após o processamento inicial do contexto.",operation:"Autoregressive decode",details:"Tokens por etapa e temporização do decode não são expostos sem trace de execução."},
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
  const architectureDimensionLabels={
    block_count:"Blocos Transformer",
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
    return ({reported:"Inventário local",profile:"Perfil arquitetural",structural:"Estrutura do grafo",global:"Telemetria global",unavailable:"Não informado"})[source]||"Não informado";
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
    const searchable=[row.label,value,row.hint||"",propertySourceLabel(source)].join(" ").toLocaleLowerCase();
    return '<div class="engine-property-row" data-property-row data-property-search="'+escapeHtml(searchable)+'">'+
      '<div class="engine-property-label"><span>'+escapeHtml(row.label)+'</span>'+(row.hint?'<small>'+escapeHtml(row.hint)+'</small>':"")+'</div>'+
      '<div class="engine-property-value"><strong>'+escapeHtml(value)+'</strong><span class="engine-property-source engine-property-source--'+escapeHtml(source)+'">'+escapeHtml(propertySourceLabel(source))+'</span></div>'+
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
    const hint=$("enginePropertiesModelHint");
    if(!select)return;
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
    if(!model)return [{label:"Modelo",value:"Selecione um modelo no inventário acima para consultar seus metadados.",source:"unavailable"}];
    const rows=[
      {label:"Backend",value:model.backend||model.provider,source:model.backend||model.provider?"reported":"unavailable"},
      {label:"Família",value:model.family||model.architecture,source:model.family||model.architecture?"reported":"unavailable"},
      {label:"Disponibilidade",value:model.ready===true?"Disponível no inventário":model.ready===false?"Não pronto":"Não informada",source:typeof model.ready==="boolean"?"reported":"unavailable",hint:"Disponibilidade não significa que o modelo esteja carregado."},
      {label:"Tamanho em disco",value:Number(model.size_bytes)>0?formatBytes(model.size_bytes):null,source:Number(model.size_bytes)>0?"reported":"unavailable"},
      {label:"Tamanho de parâmetros",value:model.parameter_size||null,source:model.parameter_size?"reported":"unavailable"},
      {label:"Quantização",value:model.quantization||null,source:model.quantization?"reported":"unavailable"}
    ];
    return rows;
  }
  function modelArchitectureRows(model){
    if(!model)return [{label:"Perfil",value:"Selecione um modelo para consultar o perfil arquitetural.",source:"unavailable"}];
    const profile=model.architecture_profile&&typeof model.architecture_profile==="object"?model.architecture_profile:null;
    if(!profile){
      const family=model.family||model.architecture;
      return [
        {label:"Família arquitetural",value:family||"Não informada",source:family?"reported":"unavailable"},
        unavailableProperty("Perfil arquitetural","O endpoint de inventário não retornou architecture_profile para este modelo.")
      ];
    }
    const rows=[
      {label:"Architecture ID",value:profile.architecture_id,source:"profile"},
      {label:"Família arquitetural",value:profile.architecture_family,source:"profile"},
      {label:"Classe do modelo",value:profile.model_class,source:"profile"},
      {label:"Confiança da detecção",value:profile.confidence,source:"profile"},
      {label:"Detectado a partir de",value:profile.detected_from,source:"profile"}
    ].filter(row=>row.value!==null&&row.value!==undefined&&row.value!=="");
    const dimensions=profile.dimensions&&typeof profile.dimensions==="object"?profile.dimensions:{};
    Object.entries(architectureDimensionLabels).forEach(([key,label])=>{
      const value=dimensions[key];
      if(value!==null&&value!==undefined&&value!=="")rows.push({label:label,value:value,source:"profile"});
    });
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
    const config=graphNodeProfiles[key];
    const rows=[
      {label:"Operação",value:config.operation,source:"structural"},
      {label:"Função no fluxo",value:config.role,source:"structural"},
      {label:"Configuração específica",value:config.details,source:"unavailable"}
    ];
    if(key==="mlp"){
      rows.push(unavailableProperty("Input / Hidden / Output Size","O perfil arquitetural público não expõe dimensões tensoriais específicas da MLP."));
      rows.push(unavailableProperty("Activation / Bias / Dropout","Não há configuração de camada MLP vinculada ao nó."));
    }else if(key==="attention"){
      const dimensions=model&&model.architecture_profile&&model.architecture_profile.dimensions||{};
      const mappings=[
        ["attention_heads","Cabeças de atenção"],
        ["kv_heads","Cabeças Key/Value"],
        ["attention_head_dimension","Dimensão por cabeça"]
      ];
      mappings.forEach(([field,label])=>{
        const value=dimensions[field];
        rows.push(value!==null&&value!==undefined?{label:label,value:value,source:"profile"}:unavailableProperty(label,"A dimensão não foi identificada no perfil deste modelo."));
      });
    }else if(key==="transformer"){
      const dimensions=model&&model.architecture_profile&&model.architecture_profile.dimensions||{};
      const value=dimensions.block_count;
      rows.push(value!==null&&value!==undefined?{label:"Quantidade de blocos",value:value,source:"profile"}:unavailableProperty("Quantidade de blocos","O perfil não identificou a contagem de blocos."));
    }
    return rows;
  }
  function executionRows(){
    return [unavailableProperty("Estado desta etapa","O Agent não informa execução ou estado por nó/camada.")];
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
    const node=document.querySelector('[data-engine-node="'+key+'"]');
    const title=node&&node.querySelector("strong")?node.querySelector("strong").textContent:(key==="draft-root"?"Rascunho vazio":profile.operation);
    const model=getInspectedModel(),currentName=state.workspace&&state.workspace.name?state.workspace.name:"Indisponível";
    setText("engineDetailsModelName",currentName);
    setText("enginePropertiesTitle",title);
    setText("enginePropertiesKind",profile.kind+" · leitura");
    setText("enginePropertiesDescription",profile.role);
    setText("engineSelectedNode",title);
    setText("engineSelectedNodeDescription",profile.role);
    renderInspectedModelOptions();
    const generalRows=[
      {label:"Nome do item",value:title,source:"structural"},
      {label:"Identificador",value:key,source:"structural"},
      {label:"Tipo",value:profile.kind,source:"structural"},
      {label:"Função",value:profile.role,source:"structural"},
      {label:"Edição",value:"Somente leitura",source:"unavailable",hint:"Não há operação de mutação conectada a este item."}
    ];
    const isDraft=state.workspace&&state.workspace.kind==="draft";
    const modelRows=isDraft?[
      {label:"Tipo de projeto",value:"Rascunho conceitual local",source:"structural"},
      {label:"Execução",value:"Não executável",source:"structural"},
      unavailableProperty("Pesos","O rascunho não contém pesos de modelo.")
    ]:modelInventoryRows(model);
    const architectureRows=isDraft?[unavailableProperty("Perfil arquitetural","O rascunho não possui perfil de modelo associado.")]:modelArchitectureRows(model);
    const groups=[
      propertyGroupMarkup("Geral",generalRows,true),
      propertyGroupMarkup("Modelo",modelRows,true),
      propertyGroupMarkup("Arquitetura",architectureRows,false).replace('class="engine-property-group"','class="engine-property-group" data-engine-advanced="true"'),
      propertyGroupMarkup("Operação",operationRows(key,model),true).replace('class="engine-property-group"','class="engine-property-group" data-engine-advanced="true"'),
      propertyGroupMarkup("Execução",executionRows(model),false).replace('class="engine-property-group"','class="engine-property-group" data-engine-advanced="true"')
    ];
    setHtml("enginePropertiesGroups",groups.join(""));
    const advanced=[
      {label:"Nó",value:key,source:"structural"},
      {label:"Representação",value:isDraft?"Etapa conceitual":"Etapa estrutural genérica",source:"structural"},
      {label:"Contrato formal",value:"Indisponível",source:"unavailable"},
      {label:"Vínculo de componente",value:"Indisponível",source:"unavailable"},
      {label:"Persistência de configuração",value:"Indisponível",source:"unavailable"}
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
  function selectEngineNode(key){
    if(!workspaceNodeProfile(key))return;
    state.selectedNode=key;
    function renderConnection() {  function renderConnection() {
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
    if(!outline.length){
      target.innerHTML='<span class="engine-kicker">RASCUNHO LOCAL</span><h3 id="engineGraphDraftTitle">'+escapeHtml(name)+'</h3><p>Este projeto está vazio. Nenhuma operação ou conexão foi adicionada.</p><button type="button" class="engine-graph-draft-empty" data-engine-node="draft-root" aria-pressed="false"><strong>Rascunho vazio</strong><small>Selecione para consultar os detalhes do projeto.</small></button><small class="engine-graph-draft-note">Conceitual · sem pesos · não executável.</small>';
      return;
    }
    target.innerHTML='<span class="engine-kicker">MAPA CONCEITUAL</span><h3 id="engineGraphDraftTitle">'+escapeHtml(name)+'</h3><p>Etapas de referência para planejamento. Não são operações conectadas nem um grafo executável.</p><div class="engine-graph-draft-outline" aria-label="Etapas conceituais">'+outline.map((item,index)=>
      '<button type="button" class="engine-graph-draft-stage" data-engine-node="draft-stage-'+index+'" aria-pressed="false"><span>'+String(index+1).padStart(2,"0")+'</span><strong>'+escapeHtml(item.stage)+'</strong><small>'+escapeHtml(item.detail||"Etapa conceitual")+'</small></button>'
    ).join("")+'</div><div class="engine-graph-draft-template-note"><strong>Rascunho conceitual, não executável.</strong><span>Não contém pesos, operações compiladas ou configuração de runtime.</span></div>';
  }
  function readEngineDrafts(){  function readEngineDrafts(){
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
    state.workspace=workspace;
    state.selectedNode=null;
    state.inspectedModelName=workspace.kind==="model"?workspace.name:"";
    state.propertiesSearch="";
    const name=workspace.name||"Indisponível";
    const draft=workspace.kind==="draft"&&workspace.draft&&typeof workspace.draft==="object"?workspace.draft:null;
    const hasOutline=!!(draft&&Array.isArray(draft.conceptual_outline)&&draft.conceptual_outline.length);
    setText("engineWorkspaceKind",workspace.kind==="model"?"MODELO / INSPEÇÃO":"RASCUNHO LOCAL / CONCEITUAL");
    setText("engineWorkspaceName",name);setText("engineDetailsModelName",name);
    setText("engineWorkspaceDescription",workspace.kind==="model"?"Inspeção somente leitura. Pesos não foram carregados e o runtime ativo não foi alterado.":"Rascunho local — conceitual, sem pesos e não executável.");
    const pipeline=$("engineGraphPipeline"),draftCanvas=$("engineGraphDraft"),genericNotice=$("engineGraphGenericNotice");
    if(pipeline)pipeline.hidden=workspace.kind==="draft";
    if(draftCanvas)draftCanvas.hidden=workspace.kind!=="draft";
    if(genericNotice)genericNotice.hidden=workspace.kind==="draft";
    setText("engineGraphTitle",workspace.kind==="draft"?(hasOutline?"Mapa conceitual":"Rascunho vazio"):"Grafo de inferência");
    setText("engineGraphState",workspace.kind==="draft"?"Não executável":"Esquema genérico");
    if(workspace.kind==="draft")renderEngineDraftBlueprint(draft||{name:name});
    renderEngineWorkspaceSteps();applyWorkspaceMode(state.workspaceMode,false);renderInspectedModelOptions();
    renderEngineStructureTree();configureWorkspacePanels();setEngineWorkspaceVisible(true);
    activateTab("overview");activateWorkspaceBottomTab("resources");
    selectEngineNode(workspace.kind==="draft"?(hasOutline?"draft-stage-0":"draft-root"):"input");
  }
  function returnToEngineStart(){
    state.workspace=null;state.selectedNode=null;state.inspectedModelName="";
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
    target.innerHTML=ENGINE_WORKSPACE_STEPS.map(step=>{
      if(step.available)return '<span class="engine-workspace-step is-current" aria-current="step"><strong>'+step.id+'</strong><span>'+step.label+'</span></span>';
      return '<button class="engine-workspace-step is-disabled" type="button" disabled aria-disabled="true"><strong>'+step.id+'</strong><span>'+step.label+'</span><small>Em breve</small></button>';
    }).join("");
  }
  function configureWorkspacePanels(){
    const narrow=window.matchMedia&&window.matchMedia("(max-width:760px)").matches;
    const structure=$("engineStructureDisclosure"),details=$("engineDetailsDisclosure");
    if(structure)structure.open=!narrow;
    if(details)details.open=!narrow;
  }
  function activateWorkspaceBottomTab(name){
    const allowed=["resources","console","profiler"];
    if(!allowed.includes(name))return;
    document.querySelectorAll("[data-engine-workspace-tab]").forEach(button=>{
      const active=button.dataset.engineWorkspaceTab===name;
      button.setAttribute("aria-selected",String(active));button.tabIndex=active?0:-1;
    });
    allowed.forEach(key=>{
      const panel=$("engineWorkspace"+key.charAt(0).toUpperCase()+key.slice(1));
      if(panel)panel.hidden=key!==name;
    });
  }
  function renderAll(){
    renderConnection();renderResources();renderRuntimes();renderModels();renderEngineStartScreen();renderCapabilities();renderMetrics();renderAssetBrowser();renderInspector();renderOperationalContext();
    if(state.selectedNode&&workspaceNodeProfile(state.selectedNode))renderNodeProperties(state.selectedNode);
    renderEngineWorkspaceSteps();applyWorkspaceMode(state.workspaceMode,false);
    const notice=$("engineNotice"),ok=!!state.health;
    if(notice){notice.dataset.state=ok?"ok":"error";notice.textContent=ok?"Conexão com o Agent verificada. Os dados são consultados diretamente dos endpoints locais existentes.":"Não foi possível confirmar o Agent. Algumas áreas podem estar indisponíveis; nenhum valor será estimado.";}
    const stamp=state.lastUpdated?new Date(state.lastUpdated).toLocaleString():"Indisponível";
    setText("engineLastUpdated",stamp);
    setText("engineActivity","Última consulta: "+stamp+". Inspeção somente leitura; nenhuma ação de execução é simulada.");
  }
  function renderAll() {
    renderConnection();renderResources();renderRuntimes();renderModels();renderEngineStartScreen();renderCapabilities();renderMetrics();renderAssetBrowser();renderInspector();renderOperationalContext();if(state.selectedNode)renderNodeProperties(state.selectedNode);renderEngineWindowDock();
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
    const [result,hardwareResult]=await Promise.all([
      read("/v1/telemetry/resources"),
      read("/v1/hardware")
    ]);
    if(result.ok){state.resources=result.data;renderResources();renderMetrics();renderInspector();}
    if(hardwareResult.ok)state.hardware=hardwareResult.data;
    else state.hardware=null;
    renderEngineStartScreen();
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
    if(!narrow){
      const structure=$("engineStructureDisclosure"),details=$("engineDetailsDisclosure");
      if(structure)structure.open=true;if(details)details.open=true;
    }
  });
  const workspaceModeButton=$("engineWorkspaceModeToggle");
  if(workspaceModeButton)workspaceModeButton.addEventListener("click",()=>applyWorkspaceMode(state.workspaceMode==="simple"?"advanced":"simple",true));
  const workspaceBottomTabs=$("engineWorkspaceBottomTabs");
  if(workspaceBottomTabs)workspaceBottomTabs.addEventListener("click",event=>{
    const button=event.target.closest("[data-engine-workspace-tab]");
    if(button)activateWorkspaceBottomTab(button.dataset.engineWorkspaceTab);
    if(event.target.closest('[data-engine-open-tab="studio"]'))activateTab("studio");
  });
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