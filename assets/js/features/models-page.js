// Página Modelos: listagem, remoção e ações GGUF.
import {UNINSTALL_URL} from "../core/config.js";
import {$, bytes, esc} from "../core/dom.js";
import {ggufMetadataLabel, hashGgufModel, inspectGgufModel} from "../inventory/gguf.js";
import {fetchAgentInventory, saveInventory} from "../inventory/inventory-store.js";
import {groupInventoryModels, modelName, modelSource} from "../inventory/model-groups.js";
import {scanComputer} from "../inventory/scan.js";
import {renderCurrentPage} from "../inventory/views.js";
import {
  populateLlamaRuntimeModels,
  refreshLlamaRuntimeStatus,
  setupLlamaRuntimePanel
} from "./llama-runtime.js";

export function renderModels(data){
  const target=$("modelList");if(!target)return;
  populateLlamaRuntimeModels(data.models||[]);
  const models=groupInventoryModels(data.models||[]);
  const managed=Number(data.summary?.managed_by_ialocal)||0;const unknown=Number(data.summary?.origin_unverified)||0;
  const artifacts=models.reduce((sum,item)=>sum+(item.artifact_count||0),0);
  $("modelCount").textContent=models.length+" grupos/itens · "+managed+" arquivos/itens rastreados · "+unknown+" sem origem confirmada"+(artifacts?" · "+artifacts+" arquivos agrupados":"");
  $("uninstallScopeNote").hidden=!models.some(m=>!String(m.source||"").startsWith("ollama"));
  if(!models.length){target.innerHTML='<div class="empty-state">Nenhum modelo foi encontrado nos diretórios examinados.</div>';void refreshLlamaRuntimeStatus();return;}
  target.innerHTML=models.map(model=>{
    const name=modelName(model),source=modelSource(model);
    const locations=Array.isArray(model.locations)?model.locations:[model.path].filter(Boolean);
    const pathText=locations.length?locations.join("\n"):"Localização não informada";
    const copyCount=locations.length>1?locations.length+" cópias":locations.length+" localização";
    const origin=model.origin_label||"Origem não verificada";
    const artifactDetails=model.grouped_artifacts?'<div class="model-artifact-list">'+model.artifacts.map(file=>'<div class="model-artifact-row"><span>'+esc(file.name)+' · '+esc(bytes(file.size_bytes))+'</span><button class="uninstall-button" type="button" data-remove-id="'+esc(file.relative_path||"")+'" data-remove-source="model-file" data-remove-label="'+esc(file.name)+'">Remover arquivo</button></div>').join("")+'</div>':esc(copyCount)+'<br>'+esc(pathText).replace(/\n/g,"<br>");
    const locationDetails=model.grouped_artifacts&&model.location_roots?.length?'<div class="model-location-list"><strong>Locais detectados</strong>'+model.location_roots.map(location=>'<div class="model-location-row"><span class="model-location-path" title="'+esc(location)+'">'+esc(location)+'</span><button class="uninstall-button" type="button" data-remove-id="'+esc(model.relative_path||"")+'" data-remove-source="model-file-location" data-remove-location="'+esc(location)+'" data-remove-label="'+esc(name)+'">Remover local</button></div>').join("")+'</div>':'';
    const ggufArtifact=model.grouped_artifacts?(model.artifacts||[]).find(file=>String(file.name||"").toLowerCase().endsWith(".gguf")):null;
    const ggufInspection=ggufArtifact?'<div class="model-gguf-inspection"><div class="model-gguf-actions"><button class="uninstall-button model-gguf-inspect-button" type="button" data-inspect-gguf="true" data-relative-path="'+esc(ggufArtifact.relative_path||"")+'">Inspecionar metadados GGUF</button><button class="uninstall-button model-gguf-hash-button" type="button" data-hash-gguf="true" data-relative-path="'+esc(ggufArtifact.relative_path||"")+'">Calcular SHA-256</button></div><div class="model-gguf-report" data-gguf-report hidden></div><div class="model-gguf-integrity" data-gguf-integrity hidden></div></div>':'';
    const details='<details class="model-details"><summary>Detalhes</summary><div class="model-details-content">'+esc(bytes(model.size_bytes))+' · <span data-model-quantization>'+esc(ggufMetadataLabel(model,ggufArtifact))+'</span><br>Origem: '+esc(origin)+'<br>'+ggufInspection+locationDetails+artifactDetails+'</div></details>';
    const supported=String(model.source||"").startsWith("ollama")||model.source==="huggingface-cache"||(model.source==="model-file"&&!model.grouped_artifacts);
    const id=model.source==="model-file"?(model.relative_path||""):model.name;
    const action=supported?'<button class="uninstall-button" type="button" data-remove-id="'+esc(id)+'" data-remove-source="'+esc(model.source)+'" data-remove-label="'+esc(name)+'">Remover</button>':'';
    return '<article class="model-row"><div class="model-main"><div class="model-name">'+esc(name)+'</div>'+details+'</div><div class="model-actions"><div class="model-type">'+esc(source)+'</div>'+action+'</div></article>';
  }).join("");
  void refreshLlamaRuntimeStatus();
}
async function removeModel(modelId,source,displayName,button,location=null){
  let scope="somente o arquivo de pesos selecionado";
  if(source.startsWith("ollama"))scope="o modelo Ollama e blobs exclusivos; blobs compartilhados serão preservados";
  else if(source==="huggingface-cache")scope="a pasta de cache específica deste repositório Hugging Face";
  else if(source==="model-file-location")scope="somente os arquivos de modelo reconhecidos nesta pasta; configurações e outros arquivos serão preservados";
  const accepted=window.confirm('Remover "'+displayName+'" ('+source+')'+(location?' em '+location:'')+'? Será removido '+scope+'. Esta ação não pode ser desfeita.');
  if(!accepted)return;
  button.disabled=true;button.textContent="Removendo…";
  const notice=$("pageNotice");if(notice)notice.textContent="Removendo "+displayName+"…";
  try{
    const response=await fetch(UNINSTALL_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",
      body:JSON.stringify({source:source,model_id:modelId,confirm_model:displayName,...(location?{location}: {})})
    });
    let result={};try{result=await response.json();}catch{}
    if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
    const fresh=await fetchAgentInventory();
    const payload={mode:"agent",data:fresh,scanned_at:new Date().toISOString()};
    saveInventory(payload);renderCurrentPage(payload);
    if(notice){
      if(source==="model-file-location"){
        const count=Number(result.removed_files)||0;
        const freed=bytes(result.freed_bytes);
        notice.textContent=displayName+": "+count+" arquivo(s) de modelo removido(s) · "+freed+" liberados. "+
          (result.directory_removed?"A pasta local ficou vazia e foi removida.":"A pasta foi preservada porque ainda contém configurações ou arquivos não removidos.")+
          " Inventário atualizado.";
      }else{
        notice.textContent=displayName+" foi removido. Inventário atualizado.";
      }
    }
  }catch(error){
    if(notice)notice.textContent="Não foi possível remover "+displayName+": "+(error.message||"erro de conexão");
    button.disabled=false;button.textContent="Tentar novamente";
  }
}
export function setupModelsPage(){
  const refreshButton=$("modelsRefreshButton");
  if(refreshButton)refreshButton.addEventListener("click",()=>void scanComputer({automatic:false,redirectToOverview:false}));
  setupLlamaRuntimePanel();
  const modelList=$("modelList");
  if(modelList)modelList.addEventListener("click",event=>{
    const inspectButton=event.target.closest("[data-inspect-gguf]");
    if(inspectButton){void inspectGgufModel(inspectButton);return;}
    const hashButton=event.target.closest("[data-hash-gguf]");
    if(hashButton){void hashGgufModel(hashButton);return;}
    const button=event.target.closest("[data-remove-id]");
    if(button)removeModel(button.dataset.removeId,button.dataset.removeSource,button.dataset.removeLabel,button,button.dataset.removeLocation||null);
  });
}
