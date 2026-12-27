"use strict";
(() => {
  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = {"X-IAlocal-Client":"web-v1"};
  const state = {health:null,resources:null,hardware:null,models:null,datasets:null,llama:null,experimental:null,catalog:null,capabilities:null,engineSchema:null,engineSchemaError:null,selectedNode:null,validationAttempted:false,lastUpdated:null};
  const $ = id => document.getElementById(id);

  const graphContracts={
    input:{definition:"ExecutionRequest",description:"Entrada: contrato de solicitação de execução."},
    tokenizer:{definition:"ModelManifest",description:"Tokenizer: contrato de manifesto do modelo; a configuração efetiva do tokenizer não é modelada por este nó."},
    prefill:{definition:"ResourceProfile",description:"Prefill: contrato de perfil de recursos; não descreve o estado real do KV cache."},
    transformer:{definition:"ArchitectureManifest",description:"Transformer: contrato de arquitetura; não descreve camadas individuais em execução."},
    attention:{definition:"ComponentManifest",description:"Attention: contrato de componente; não é um contrato específico de kernel de atenção."},
    mlp:{definition:"ComponentManifest",description:"MLP: contrato de componente; não é um contrato específico de operação MLP."},
    decode:{definition:"ExecutionRequest",description:"Decode: contrato de solicitação de execução, sem trace de tokens por etapa."},
    output:{definition:"EngineEvent",description:"Output: contrato de evento do Engine, sem schema do stream de resposta."}
  };
  function schemaReference(schema) {
    if(!schema||typeof schema!=="object"||typeof schema.$ref!=="string")return null;
    const match=schema.$ref.match(/^#\/\$defs\/([^/]+)$/);
    return match?match[1]:null;
  }
  function schemaForDisplay(schema,documentSchema,depth=0) {
    if(!schema||typeof schema!=="object"||depth>8)return {};
    const ref=schemaReference(schema);
    if(ref&&documentSchema&&documentSchema.$defs&&documentSchema.$defs[ref]){
      return schemaForDisplay({...documentSchema.$defs[ref],...Object.fromEntries(Object.entries(schema).filter(([key])=>key!=="$ref"))},documentSchema,depth+1);
    }
    if(Array.isArray(schema.anyOf)){
      const candidate=schema.anyOf.find(item=>item&&item.type!=="null")||schema.anyOf[0];
      return {...schemaForDisplay(candidate,documentSchema,depth+1),...Object.fromEntries(Object.entries(schema).filter(([key])=>key!=="anyOf"))};
    }
    return schema;
  }
  function validateJsonSchema(value,schema,documentSchema,path,errors,depth=0) {
    if(!schema||typeof schema!=="object"||depth>16)return;
    const ref=schemaReference(schema);
    if(ref&&documentSchema&&documentSchema.$defs&&documentSchema.$defs[ref]){
      validateJsonSchema(value,documentSchema.$defs[ref],documentSchema,path,errors,depth+1);
      const siblings=Object.fromEntries(Object.entries(schema).filter(([key])=>key!=="$ref"));
      if(Object.keys(siblings).length)validateJsonSchema(value,siblings,documentSchema,path,errors,depth+1);
      return;
    }
    if(Array.isArray(schema.anyOf)){
      const valid=schema.anyOf.some(candidate=>{
        const candidateErrors=[];
        validateJsonSchema(value,candidate,documentSchema,path,candidateErrors,depth+1);
        return candidateErrors.length===0;
      });
      if(!valid)errors.push(path+" must match at least one anyOf schema (keyword: anyOf)");
      return;
    }
    if(Object.prototype.hasOwnProperty.call(schema,"const")&&value!==schema.const){
      errors.push(path+" must equal "+JSON.stringify(schema.const)+" (keyword: const)");
      return;
    }
    if(Array.isArray(schema.enum)&&!schema.enum.some(item=>item===value)){
      errors.push(path+" must be one of "+schema.enum.map(item=>JSON.stringify(item)).join(", ")+" (keyword: enum)");
    }
    if(schema.type){
      const matches=schema.type==="object"?value!==null&&typeof value==="object"&&!Array.isArray(value):
        schema.type==="array"?Array.isArray(value):
        schema.type==="integer"?Number.isInteger(value):
        schema.type==="number"?typeof value==="number"&&Number.isFinite(value):
        schema.type==="null"?value===null:
        typeof value===schema.type;
      if(!matches){errors.push(path+" must be "+schema.type+" (keyword: type)");return;}
    }
    if(typeof value==="string"){
      if(Number.isInteger(schema.minLength)&&value.length<schema.minLength)errors.push(path+" must contain at least "+schema.minLength+" characters (keyword: minLength)");
      if(Number.isInteger(schema.maxLength)&&value.length>schema.maxLength)errors.push(path+" must contain at most "+schema.maxLength+" characters (keyword: maxLength)");
      if(typeof schema.pattern==="string"){
        try{if(!(new RegExp(schema.pattern)).test(value))errors.push(path+" does not match the required pattern (keyword: pattern)");}
        catch{errors.push(path+" uses an invalid schema pattern (keyword: pattern)");}
      }
      if(schema.format==="date-time"&&(!/^\d{4}-\d\d-\d\dT/.test(value)||!Number.isFinite(Date.parse(value))))errors.push(path+" must be a valid date-time (keyword: format)");
    }
    if(typeof value==="number"&&Number.isFinite(value)){
      if(typeof schema.minimum==="number"&&value<schema.minimum)errors.push(path+" must be >= "+schema.minimum+" (keyword: minimum)");
      if(typeof schema.maximum==="number"&&value>schema.maximum)errors.push(path+" must be <= "+schema.maximum+" (keyword: maximum)");
    }
    if(Array.isArray(value)){
      if(Number.isInteger(schema.minItems)&&value.length<schema.minItems)errors.push(path+" must contain at least "+schema.minItems+" items (keyword: minItems)");
      if(schema.uniqueItems===true&&new Set(value.map(item=>JSON.stringify(item))).size!==value.length)errors.push(path+" must contain unique items (keyword: uniqueItems)");
      if(schema.items&&typeof schema.items==="object")value.forEach((item,index)=>validateJsonSchema(item,schema.items,documentSchema,path+"/"+index,errors,depth+1));
    }
    if(value&&typeof value==="object"&&!Array.isArray(value)){
      if(Array.isArray(schema.required))schema.required.forEach(key=>{
        if(!Object.prototype.hasOwnProperty.call(value,key))errors.push(path+"/"+key+" is required (keyword: required)");
      });
      const properties=schema.properties&&typeof schema.properties==="object"?schema.properties:{};
      Object.entries(properties).forEach(([key,childSchema])=>{
        if(Object.prototype.hasOwnProperty.call(value,key))validateJsonSchema(value[key],childSchema,documentSchema,path+"/"+key,errors,depth+1);
      });
      if(schema.additionalProperties===false)Object.keys(value).forEach(key=>{
        if(!Object.prototype.hasOwnProperty.call(properties,key))errors.push(path+"/"+key+" is not allowed (keyword: additionalProperties)");
      });
      else if(schema.additionalProperties&&typeof schema.additionalProperties==="object")Object.entries(value).forEach(([key,item])=>{
        if(!Object.prototype.hasOwnProperty.call(properties,key))validateJsonSchema(item,schema.additionalProperties,documentSchema,path+"/"+key,errors,depth+1);
      });
    }
  }
  async function loadEngineSchema() {
    try{
      const response=await fetch("../agent/engine-contracts-v1.schema.json",{method:"GET",credentials:"same-origin",cache:"no-store"});
      if(!response.ok)throw new Error("HTTP "+response.status);
      const schema=await response.json();
      if(schema["x-engine-contract-revision"]!=="1.2"||!schema.$defs)throw new Error("schema_revision_unexpected");
      state.engineSchema=schema;state.engineSchemaError=null;
    }catch(error){
      state.engineSchema=null;state.engineSchemaError=error instanceof Error?error.message:"schema_unavailable";
    }
    if(state.selectedNode)renderNodeProperties(state.selectedNode);
  }
  function schemaFieldMarkup(name,rawSchema,required,documentSchema) {
    const schema=schemaForDisplay(rawSchema,documentSchema);
    const label=escapeHtml(name.replace(/_/g," "));
    const requiredLabel=required?'<em> · obrigatório</em>':'<em> · opcional</em>';
    const nameAttr=escapeHtml(name);
    let control="";
    if(Object.prototype.hasOwnProperty.call(schema,"const")){
      control='<input data-schema-value data-schema-default="'+escapeHtml(String(schema.const))+'" value="'+escapeHtml(String(schema.const))+'" readonly>';
    }else if(Array.isArray(schema.enum)){
      const nullableOption=Array.isArray(rawSchema.anyOf)&&rawSchema.anyOf.some(option=>option&&option.type==="null")?'<option value="null">null</option>':"";
      control='<select data-schema-value data-schema-default=""><option value="">Selecione…</option>'+nullableOption+schema.enum.map(item=>'<option value="'+escapeHtml(String(item))+'">'+escapeHtml(String(item))+'</option>').join("")+'</select>';
    }else if(schema.type==="boolean"){
      control='<select data-schema-value data-schema-default=""><option value="">Selecione…</option><option value="true">true</option><option value="false">false</option></select>';
    }else if(schema.type==="object"||schema.type==="array"){
      control='<textarea data-schema-value data-schema-default="" spellcheck="false" placeholder="'+(schema.type==="array"?"JSON array: []":"JSON object: {}")+'"></textarea>';
    }else{
      const type=schema.type==="integer"||schema.type==="number"?"number":"text";
      const step=schema.type==="integer"?' step="1"':schema.type==="number"?' step="any"':"";
      const min=typeof schema.minimum==="number"?' min="'+schema.minimum+'"':"";
      const max=typeof schema.maximum==="number"?' max="'+schema.maximum+'"':"";
      const minLength=Number.isInteger(schema.minLength)?' minlength="'+schema.minLength+'"':"";
      const maxLength=Number.isInteger(schema.maxLength)?' maxlength="'+schema.maxLength+'"':"";
      const pattern=typeof schema.pattern==="string"?' pattern="'+escapeHtml(schema.pattern)+'"':"";
      control='<input data-schema-value data-schema-default="" type="'+type+'"'+step+min+max+minLength+maxLength+pattern+' placeholder="'+(schema.type||"value")+'">';
    }
    return '<div class="engine-schema-field" data-schema-property="'+nameAttr+'"><label>'+label+requiredLabel+'</label>'+control+'</div>';
  }
  function renderNodeProperties(key) {
    const panel=$("enginePropertiesPanel"),contract=graphContracts[key];
    if(!panel||!contract)return;
    state.selectedNode=key;
    const node=document.querySelector('[data-engine-node="'+key+'"]');
    setText("enginePropertiesTitle",node&&node.querySelector("strong")?node.querySelector("strong").textContent:key);
    setText("enginePropertiesDescription",contract.description);
    const schema=state.engineSchema;
    if(!schema){
      setText("enginePropertiesContract","Contrato: "+contract.definition+" · schema 1.2");
      setHtml("engineNodeSchemaFields",'<div class="engine-empty">'+(state.engineSchemaError?"Não foi possível carregar o schema 1.2: "+escapeHtml(state.engineSchemaError):"Carregando schema 1.2…")+'</div>');
      setHtml("engineNodeSchemaErrors","");
      return;
    }
    const definition=schema.$defs[contract.definition];
    if(!definition||!definition.properties){
      setHtml("engineNodeSchemaFields",'<div class="engine-empty">A definição relacionada não contém campos editáveis.</div>');
      return;
    }
    setText("enginePropertiesContract",contract.definition+" · schema "+schema["x-engine-contract-revision"]);
    const required=Array.isArray(definition.required)?definition.required:[];
    const fields=Object.entries(definition.properties).map(([name,propertySchema])=>schemaFieldMarkup(name,propertySchema,required.includes(name),schema)).join("");
    setHtml("engineNodeSchemaFields",'<div class="engine-schema-fields">'+fields+'</div>');
    setHtml("engineNodeSchemaErrors","");
    state.validationAttempted=false;
  }
  function collectNodeSchemaValue() {
    const key=state.selectedNode,contract=graphContracts[key],schema=state.engineSchema;
    const definition=contract&&schema&&schema.$defs[contract.definition];
    const fields=$("engineNodeSchemaFields");
    if(!definition||!fields)return {value:{},errors:["Schema indisponível"]};
    const value={},errors=[];
    fields.querySelectorAll("[data-schema-property]").forEach(wrapper=>{
      const name=wrapper.dataset.schemaProperty,input=wrapper.querySelector("[data-schema-value]");
      if(!input)return;
      const raw=input.value.trim();
      if(raw==="")return;
      const rawSchema=definition.properties[name],fieldSchema=schemaForDisplay(rawSchema,schema);
      try{
        if(raw==="null"&&Array.isArray(rawSchema.anyOf)&&rawSchema.anyOf.some(option=>option&&option.type==="null")){
          value[name]=null;
        }else if(fieldSchema.type==="integer"||fieldSchema.type==="number"){
          const number=Number(raw);
          if(!Number.isFinite(number))throw new Error("valor numérico inválido");
          value[name]=number;
        }else if(fieldSchema.type==="boolean"){
          value[name]=raw==="true";
        }else if(fieldSchema.type==="object"||fieldSchema.type==="array"){
          value[name]=JSON.parse(raw);
        }else value[name]=raw;
      }catch(error){
        errors.push("#/"+name+" "+(error instanceof Error?error.message:"JSON inválido"));
      }
    });
    return {value,errors};
  }
  function validateNodeSchemaForm() {
    const contract=graphContracts[state.selectedNode],definition=contract&&state.engineSchema&&state.engineSchema.$defs[contract.definition];
    const output=collectNodeSchemaValue();
    if(!definition){
      setHtml("engineNodeSchemaErrors",'<span>Schema indisponível para validação.</span>');
      return;
    }
    const errors=output.errors.slice();
    validateJsonSchema(output.value,definition,state.engineSchema,"#",errors);
    if(errors.length){
      setHtml("engineNodeSchemaErrors",'<span>'+errors.length+' erro(s) de validação no contrato. Corrija os campos destacados:</span><ul>'+errors.map(error=>'<li>'+escapeHtml(error)+'</li>').join("")+'</ul>');
    }else{
      setHtml("engineNodeSchemaErrors",'<span>Payload compatível com os constraints validados do contrato. Nenhum dado foi enviado ou salvo.</span>');
      const status=$("engineNodeSchemaErrors");if(status)status.dataset.state="valid";
    }
  }
  function setPropertiesPanelOpen(open) {
    const panel=$("enginePropertiesPanel");
    if(!panel)return;
    panel.hidden=!open;
    panel.inert=!open;
    panel.setAttribute("aria-hidden",String(!open));
    panel.classList.toggle("is-open",open);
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
    const groups=[];
    const sourceIssues=[];
    if(!modelPayload&&state.modelsError)sourceIssues.push("Inventário de modelos indisponível.");
    if(state.datasetsError)sourceIssues.push("Registro de datasets indisponível.");
    if(models.length){
      const modelRows=models.map(model=>{
        const name=String(model.name||"Modelo sem nome");
        const ready=model.ready===true;
        const telemetry=assetTelemetryTooltip(model);
        const status=ready?"ok":"pending";
        return '<button class="engine-asset-row" type="button" data-engine-open-tab="models" data-engine-tooltip="'+escapeHtml(telemetry.text)+'" data-telemetry-state="'+(telemetry.available?"available":"unavailable")+'"><i class="engine-status-dot '+status+'"></i><span><strong>'+escapeHtml(name)+'</strong><small>'+escapeHtml(model.backend||model.provider||"Runtime não identificado")+' · '+escapeHtml(model.size_bytes?formatBytes(model.size_bytes):"Tamanho não informado")+'</small></span><em>'+(ready?"Disponível":"Não pronto")+'</em></button>';
      }).join("");
      groups.push('<div class="engine-asset-group"><strong>MODELS / WEIGHTS</strong>'+modelRows+'</div>');
    }
    const quantizedModels=models.filter(model=>typeof model.quantization==="string"&&model.quantization.length>0);
    if(quantizedModels.length){
      const rows=quantizedModels.map(model=>{
        const telemetry=assetTelemetryTooltip(model);
        return '<div class="engine-asset-row engine-asset-static" data-engine-tooltip="'+escapeHtml(telemetry.text)+'" data-telemetry-state="'+(telemetry.available?"available":"unavailable")+'"><i class="engine-status-dot neutral"></i><span><strong>'+escapeHtml(model.name||"Modelo sem nome")+'</strong><small>'+escapeHtml(model.quantization)+'</small></span><em>Metadata</em></div>';
      }).join("");
      groups.push('<div class="engine-asset-group"><strong>QUANTIZATIONS</strong>'+rows+'</div>');
    }
    if(datasets.length){
      const rows=datasets.map(dataset=>
        '<div class="engine-asset-row engine-asset-static" data-engine-tooltip="Camada(s): não atribuída · VRAM: não atribuída pelo Resource Manager" data-telemetry-state="unavailable"><i class="engine-status-dot neutral"></i><span><strong>'+escapeHtml(dataset.name||dataset.dataset_id)+'</strong><small>Dataset · SHA-256 '+escapeHtml(String(dataset.sha256||"").slice(0,12))+'</small></span><em>Registrado</em></div>'
      ).join("");
      groups.push('<div class="engine-asset-group"><strong>DATASETS</strong>'+rows+'</div>');
    }
    if(!groups.length){
      const empty=sourceIssues.length?sourceIssues.join(" "):"Nenhum asset foi reportado pelas fontes conectadas.";
      setHtml("engineAssetTree",'<div class="engine-empty">'+escapeHtml(empty)+'</div>');
      return;
    }
    if(sourceIssues.length)groups.push('<div class="engine-asset-muted">'+escapeHtml(sourceIssues.join(" "))+'</div>');
    setHtml("engineAssetTree",groups.join(""));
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
  document.querySelectorAll("[data-engine-node]").forEach(node=>{
    node.dataset.engineTooltip="Camada: não atribuída pelo runtime · VRAM: sem atribuição por nó no Resource Manager";
    node.dataset.telemetryState="unavailable";
  });
  document.addEventListener("click",event=>{
    const node=event.target.closest("[data-engine-node]");
    if(!node)return;
    document.querySelectorAll("[data-engine-node]").forEach(item=>item.classList.toggle("selected",item===node));
    const key=node.dataset.engineNode;
    setText("engineSelectedNode",node.querySelector("strong")?.textContent||"Elemento");
    setText("engineSelectedNodeDescription",graphDetails[key]||"Elemento estrutural.");
    renderNodeProperties(key);
    setPropertiesPanelOpen(true);
  });
  const propertiesClose=$("enginePropertiesClose");
  if(propertiesClose)propertiesClose.addEventListener("click",()=>setPropertiesPanelOpen(false));
  const schemaReset=$("engineSchemaReset");
  if(schemaReset)schemaReset.addEventListener("click",()=>{
    const fields=$("engineNodeSchemaFields");
    if(fields)fields.querySelectorAll("[data-schema-value]").forEach(input=>{input.value=input.dataset.schemaDefault||"";});
    const errors=$("engineNodeSchemaErrors");if(errors){errors.dataset.state="";errors.innerHTML="";}
    state.validationAttempted=false;
  });
  const schemaForm=$("engineNodeSchemaForm");
  if(schemaForm)schemaForm.addEventListener("submit",event=>{
    event.preventDefault();state.validationAttempted=true;validateNodeSchemaForm();
  });
  const schemaFields=$("engineNodeSchemaFields");
  if(schemaFields){
    schemaFields.addEventListener("input",()=>{if(state.validationAttempted)validateNodeSchemaForm();});
    schemaFields.addEventListener("change",()=>{if(state.validationAttempted)validateNodeSchemaForm();});
  }
  document.addEventListener("keydown",event=>{if(event.key==="Escape"&&!$("enginePropertiesPanel")?.hidden)setPropertiesPanelOpen(false);});
  function renderConnection() {
    const node=$("engineConnection"),text=$("engineConnectionText");
    if(!node||!text)return;
    const ok=!!state.health;
    node.dataset.state=ok?"ok":"error";
    text.textContent=ok?"Agent conectado":"Agent indisponível";
    setText("engineAgentVersion",state.health&&state.health.version?"v"+state.health.version:"—");

  }
  function renderAll() {
    renderConnection();renderResources();renderRuntimes();renderModels();renderCapabilities();renderMetrics();renderAssetBrowser();renderInspector();renderOperationalContext();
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
  void loadEngineSchema();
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