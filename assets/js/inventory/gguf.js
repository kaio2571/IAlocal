// Metadados, inspeção e integridade de arquivos GGUF.
import {GGUF_INSPECT_URL, GGUF_INTEGRITY_URL, GGUF_METADATA_CACHE_KEY} from "../core/config.js";
import {bytes, esc, safeGet, safeSet} from "../core/dom.js";

function ggufInventoryFingerprint(artifacts){
  const files=Array.isArray(artifacts)?artifacts:[];
  if(!files.length||files.some(file=>!file||!file.mtime_ns||!file.ctime_ns))return "";
  return files.map(file=>[
    String(file.name||""),String(file.size_bytes??0),
    String(file.mtime_ns),String(file.ctime_ns)
  ].join("\u001f")).sort().join("\u001e");
}
function ggufQuantizationLabel(header){
  const label=String(header?.file_type_label||"").trim();
  if(label&&label!=="UNKNOWN_OR_UNDECLARED")return label;
  if(header?.file_type!==null&&header?.file_type!==undefined&&header?.file_type!==""){
    return "Tipo GGUF não mapeado (enum "+String(header.file_type)+")";
  }
  return "Quantização não informada";
}
function readGgufMetadataCache(){
  try{
    const value=JSON.parse(safeGet(GGUF_METADATA_CACHE_KEY)||"{}");
    return value&&typeof value==="object"&&!Array.isArray(value)?value:{};
  }catch{return {};}
}
function saveGgufMetadata(relativePath,shards,header){
  const label=ggufQuantizationLabel(header);
  const fingerprint=ggufInventoryFingerprint(shards);
  if(!relativePath||!fingerprint)return label;
  const cache=readGgufMetadataCache();
  Object.defineProperty(cache,relativePath,{
    value:{fingerprint,label,inspected_at:Date.now()},
    enumerable:true,configurable:true,writable:true
  });
  const retained=Object.entries(cache)
    .filter(([,record])=>record&&typeof record==="object"&&Number(record.inspected_at)>0)
    .sort((a,b)=>Number(b[1].inspected_at)-Number(a[1].inspected_at))
    .slice(0,96);
  safeSet(GGUF_METADATA_CACHE_KEY,JSON.stringify(Object.fromEntries(retained)));
  return label;
}
export function ggufMetadataLabel(model,selectedArtifact){
  const declared=String(model?.quantization||"").trim();
  if(declared)return declared;
  const artifact=selectedArtifact||model;
  const relativePath=String(artifact?.relative_path||"");
  if(!relativePath)return "Quantização não informada";
  const available=Array.isArray(model?.artifacts)?model.artifacts:[artifact];
  const filename=String(artifact?.name||"");
  const split=filename.match(/^(.*)-(\d{5})-of-(\d{5})\.gguf$/i);
  let inspectedArtifacts=[artifact];
  if(split){
    const prefix=split[1],count=Number(split[3]);
    const expected=new Set(Array.from({length:count},(_,index)=>
      prefix+"-"+String(index+1).padStart(5,"0")+"-of-"+String(count).padStart(5,"0")+".gguf"
    ).map(name=>name.toLowerCase()));
    inspectedArtifacts=available.filter(file=>expected.has(String(file?.name||"").toLowerCase()));
  }
  const record=readGgufMetadataCache()[relativePath];
  const fingerprint=ggufInventoryFingerprint(inspectedArtifacts);
  return record&&fingerprint&&record.fingerprint===fingerprint&&record.label
    ?String(record.label):"Quantização não informada";
}
function formatGgufValue(value){
  if(value===null||value===undefined||value==="")return "Não informado";
  return typeof value==="number"?new Intl.NumberFormat("pt-BR").format(value):String(value);
}

export async function hashGgufModel(button){
  const container=button.closest(".model-gguf-inspection");
  const panel=container?.querySelector("[data-gguf-integrity]");
  const relativePath=button.dataset.relativePath||"";
  if(!panel||!relativePath)return;
  button.disabled=true;
  panel.hidden=false;
  panel.textContent="Preparando cálculo SHA-256… Os arquivos serão lidos sequencialmente, sem carregar pesos na memória.";
  const requestIntegrity=async payload=>{
    const response=await fetch(GGUF_INTEGRITY_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",
      body:JSON.stringify(payload)
    });
    let data={};try{data=await response.json();}catch{}
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    return data;
  };
  try{
    let state=await requestIntegrity({action:"start",relative_path:relativePath});
    const jobId=state.job_id||"";
    if(!jobId)throw new Error("gguf_integrity_job_id_missing");
    const cancel=document.createElement("button");
    cancel.type="button";cancel.className="uninstall-button";cancel.textContent="Cancelar cálculo";
    cancel.addEventListener("click",async()=>{
      cancel.disabled=true;
      try{await requestIntegrity({action:"cancel",job_id:jobId});}
      catch(error){panel.dataset.cancelError=String(error.message||error);}
    },{once:true});
    panel.replaceChildren();
    const status=document.createElement("div");status.className="model-gguf-state";
    const progress=document.createElement("progress");progress.max=100;progress.value=0;
    const details=document.createElement("div");details.className="model-gguf-state";
    panel.append(status,progress,details,cancel);
    while(["queued","running","cancelling"].includes(state.status)){
      status.textContent=state.status==="cancelling"?"Cancelando leitura…":"Calculando SHA-256 · "+Number(state.progress_percent||0).toFixed(1)+"%";
      progress.value=Number(state.progress_percent||0);
      details.textContent=bytes(state.progress_bytes||0)+" de "+bytes(state.total_bytes||0)+(state.current_shard?" · "+state.current_shard:"");
      await new Promise(resolve=>setTimeout(resolve,900));
      state=await requestIntegrity({action:"status",job_id:jobId});
    }
    panel.replaceChildren();
    if(state.status==="completed"&&state.result){
      const result=state.result;
      const labels={
        baseline_created:"Primeira referência local criada",
        matches_previous_baseline:"SHA-256 coincide com a referência local anterior",
        different_from_previous_baseline:"Divergência em relação à referência local anterior"
      };
      const heading=document.createElement("strong");heading.textContent=labels[result.integrity_status]||"Hash calculado";
      const note=document.createElement("div");note.className="model-gguf-state";
      note.textContent=result.integrity_status==="baseline_created"
        ?"Esta referência registra os bytes observados agora. Ela não autentica a origem do modelo."
        :result.integrity_status==="matches_previous_baseline"
          ?"Os bytes coincidem com o baseline local preservado. Isso não comprova a origem do arquivo."
          :"O baseline anterior foi preservado. Investigue a alteração antes de aceitar uma nova referência.";
      const aggregate=document.createElement("code");aggregate.textContent="SHA-256 do conjunto: "+result.aggregate_sha256;
      panel.append(heading,note,aggregate);
      for(const file of result.files||[]){
        const row=document.createElement("div");row.className="model-gguf-state";
        row.textContent=file.name+" · "+bytes(file.size_bytes)+" · SHA-256 "+file.sha256;
        panel.append(row);
      }
      const origin=document.createElement("div");origin.className="model-gguf-state";
      origin.textContent=(result.origin?.label||"Origem não verificada")+" · "+(result.origin?.meaning||"Hash local não comprova procedência.");
      panel.append(origin);
    }else{
      const error=document.createElement("div");error.className="model-gguf-error";
      error.textContent=state.status==="cancelled"?"Cálculo cancelado; nenhum novo baseline foi gravado.":("Cálculo não concluído: "+(state.error||state.status||"estado desconhecido"));
      panel.append(error);
    }
  }catch(error){
    panel.textContent="Não foi possível calcular a integridade: "+(error.message||"erro desconhecido");
  }finally{
    button.disabled=false;
  }
}

export async function inspectGgufModel(button){
  const container=button.closest(".model-gguf-inspection");
  const report=container?.querySelector("[data-gguf-report]");
  const relativePath=button.dataset.relativePath||"";
  if(!report||!relativePath)return;
  button.disabled=true;
  button.textContent="Lendo cabeçalho…";
  report.hidden=false;
  report.innerHTML='<div class="model-gguf-state">Lendo somente cabeçalho e metadados GGUF; nenhum peso será carregado.</div>';
  try{
    const response=await fetch(GGUF_INSPECT_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",
      body:JSON.stringify({relative_path:relativePath})
    });
    let data={};try{data=await response.json();}catch{}
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    const header=data.header||{},runtime=data.runtime||{},preflight=data.preflight||{},shards=data.shards||[];
    const quantizationLabel=saveGgufMetadata(relativePath,shards,header);
    const card=button.closest(".model-row");
    const cardQuantization=card?.querySelector("[data-model-quantization]");
    if(cardQuantization)cardQuantization.textContent=quantizationLabel;
    const metric=(label,value)=>'<div class="model-gguf-metric"><span>'+esc(label)+'</span><strong>'+esc(formatGgufValue(value))+'</strong></div>';
    const availability=(label,path)=>'<div class="model-gguf-runtime-row"><span>'+esc(label)+'</span><strong class="'+(path?"ok":"warn")+'">'+(path?"Detectado":"Não detectado")+'</strong>'+(path?'<small>'+esc(path)+'</small>':'')+'</div>';
    const capacity=(label,value)=>'<div class="model-gguf-runtime-row"><span>'+esc(label)+'</span><strong>'+esc(value===null||value===undefined?"Não informado":value?"Cabe no limite total":"Excede o limite total")+'</strong></div>';
    const insufficient=preflight.status==="insufficient_capacity_for_full_resident_weights";
    const ram=preflight.system_ram_total_bytes?bytes(preflight.system_ram_total_bytes):"Não informado";
    const vram=preflight.gpu_vram_total_bytes?bytes(preflight.gpu_vram_total_bytes):"Não informado";
    const metrics=[
      metric("Arquitetura",header.architecture),
      metric("Versão GGUF",header.version),
      metric("Contexto nativo",header.context_length?formatGgufValue(header.context_length)+" tokens":null),
      metric("Camadas",header.block_count),
      metric("Dimensão de embedding",header.embedding_length),
      metric("Especialistas totais / ativos",header.expert_count!==null&&header.expert_count!==undefined?formatGgufValue(header.expert_count)+" / "+formatGgufValue(header.expert_used_count):null),
      metric("Cabeças de atenção",header.attention_head_count),
      metric("Tensores no primeiro shard",header.tensor_count_in_first_shard),
      metric("Tipo de arquivo GGUF",header.file_type_description||header.file_type_label||header.file_type),
      metric("Parâmetros declarados",header.parameter_count?formatGgufValue(header.parameter_count):null),
      metric("Bytes lidos no cabeçalho",bytes(header.header_bytes_read))
    ].join("");
    const shardRows=shards.map((shard,index)=>'<div class="model-gguf-shard-row"><span>'+esc(String(index+1).padStart(2,"0"))+' · '+esc(shard.name)+'</span><strong>'+esc(bytes(shard.size_bytes))+'</strong></div>').join("");
    const capacityNote=preflight.note||"A comparação não estima cache KV, memória de runtime ou fragmentação.";
    report.innerHTML=
      '<section class="model-gguf-report-section"><h4>Metadados do modelo</h4><div class="model-gguf-grid">'+metrics+'</div></section>'+
      '<section class="model-gguf-report-section"><h4>Conjunto de shards · '+esc(formatGgufValue(data.shard_count))+' arquivos · '+esc(bytes(data.total_size_bytes))+'</h4>'+shardRows+'</section>'+
      '<section class="model-gguf-report-section"><h4>Runtime llama.cpp</h4>'+availability("llama-cli",runtime.llama_cli)+availability("llama-server",runtime.llama_server)+'</section>'+
      '<section class="model-gguf-report-section"><h4>Pré-verificação de capacidade</h4>'+
      '<div class="model-gguf-runtime-row"><span>RAM total reportada</span><strong>'+esc(ram)+'</strong></div>'+
      '<div class="model-gguf-runtime-row"><span>RAM disponível</span><strong>'+esc(preflight.system_ram_available_bytes?bytes(preflight.system_ram_available_bytes):"Não informado")+'</strong></div>'+
      '<div class="model-gguf-runtime-row"><span>VRAM total reportada</span><strong>'+esc(vram)+'</strong></div>'+
      capacity("Pesos inteiros versus RAM",preflight.weights_fit_in_system_ram)+
      capacity("Pesos inteiros versus VRAM",preflight.weights_fit_in_vram)+
      '<div class="model-gguf-capacity-note '+(insufficient?"warn":"")+'">'+esc(insufficient?"Capacidade insuficiente para manter os pesos inteiros residentes na memória disponível.":preflight.status==="capacity_not_established"?"A capacidade prática ainda não foi estabelecida.":"A comparação é apenas um limite inferior; confirme KV cache e overhead antes de qualquer execução.")+' '+esc(capacityNote)+'</div></section>'+
      '<div class="model-gguf-scope"><strong>Inspeção somente leitura</strong><span>Payloads dos tensores: não lidos · Pesos carregados: não · Checksums: não calculados automaticamente · SHA-256 disponível em ação independente</span></div>';
    button.textContent="Atualizar metadados";
  }catch(error){
    report.innerHTML='<div class="model-gguf-error">Não foi possível inspecionar este conjunto: '+esc(error.message||"erro desconhecido")+'</div>';
    button.textContent="Tentar novamente";
  }finally{
    button.disabled=false;
  }
}
