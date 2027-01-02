// Visão geral, executores, hardware e software.
import {$, bytes, esc} from "../core/dom.js";
import {groupInventoryModels, modelName} from "../inventory/model-groups.js";

export function renderExecutors(data){
  const target=$("executorList");if(!target)return;
  const items=data.executors||[];$("executorCount").textContent=items.length+" encontrados";
  if(!items.length){target.innerHTML='<div class="empty-state">Nenhum executor conhecido foi detectado.</div>';return;}
  target.innerHTML=items.map(item=>{
    const status=item.running?"Em execução":item.installed?"Instalado":"Detectado";
    const version=item.version||item.binary||"";
    return '<div class="executor-row"><div><div class="executor-name">'+esc(item.name)+'</div>'+(version?'<div class="executor-meta">'+esc(version)+'</div>':'')+'</div><span class="status '+(item.running?"ok":"")+'">'+status+'</span></div>';
  }).join("");
}
export function renderOverview(data){
  const models=groupInventoryModels(data.models||[]),executors=data.executors||[],hardware=data.hardware||{};
  const gpus=hardware.gpus||[],disks=hardware.disks||[];
  const target=$("overviewMetrics");if(!target)return;
  target.innerHTML=[[models.length,"Itens detectados"],[executors.length,"Executores"],[gpus.length+disks.length,"Dispositivos"]].map(([value,label])=>'<div class="stat"><div class="stat-value">'+esc(value)+'</div><div class="stat-label">'+label+'</div></div>').join("");
  const summary=$("overviewSummary");if(summary){
    const modelNames=models.slice(0,5).map(m=>modelName(m));
    summary.innerHTML='<div class="resource-row"><div><div class="resource-name">Itens de modelos detectados</div><div class="resource-meta">'+(modelNames.length?modelNames.map(esc).join(" · "):"Nenhum modelo identificado")+'</div></div><a class="text-button" href="models.html">Ver modelos</a></div>'+
      '<div class="resource-row"><div><div class="resource-name">Executores</div><div class="resource-meta">'+(executors.length?executors.map(e=>esc(e.name)).join(" · "):"Nenhum executor reconhecido")+'</div></div><a class="text-button" href="executors.html">Ver executores</a></div>'+
      '<div class="resource-row"><div><div class="resource-name">Hardware</div><div class="resource-meta">'+gpus.length+" GPU(s) · "+disks.length+" disco(s) detectado(s)"+'</div></div><a class="text-button" href="hardware.html">Ver hardware</a></div>';
  }
  const stamp=$("overviewTimestamp");if(stamp)stamp.textContent="Última análise: "+new Date(data.scanned_at||Date.now()).toLocaleString();
}
export function renderHardware(data){
  const target=$("hardwareList");if(!target)return;
  const hardware=data.hardware||{},cpu=hardware.cpu||{},mem=hardware.memory||{},rows=[];
  rows.push(["Processador",(cpu.name||"Não identificado")+" · "+(cpu.logical_threads||0)+" threads · "+(cpu.architecture||"")]);
  rows.push(["Memória RAM",bytes(mem.total_bytes)+" total · "+bytes(mem.available_bytes)+" disponível"]);
  (hardware.gpus||[]).forEach((gpu,i)=>rows.push(["GPU "+(i+1),(gpu.name||"GPU não identificada")+" · "+(gpu.vendor||"")+" · VRAM "+bytes(gpu.vram_bytes)+" · "+(gpu.driver||"driver não informado")]));
  if(!rows.length){target.innerHTML='<div class="empty-state">Nenhum dado de hardware disponível.</div>';return;}
  target.innerHTML=rows.map(([label,value])=>'<div class="hardware-row"><strong>'+esc(label)+'</strong><span>'+esc(value)+'</span></div>').join("");
}

export function renderSoftware(data){
  const libs=data.python_libraries||[],warnings=data.warnings||[];
  const libTarget=$("pythonLibraries"),warningTarget=$("softwareWarnings");
  if(libTarget)libTarget.innerHTML=libs.length?'<div class="chips">'+libs.map(item=>'<span class="chip">'+esc(item.name||item.module)+'</span>').join("")+'</div>':'<div class="empty-state">Nenhuma biblioteca monitorada foi encontrada no interpretador do agente.</div>';
  if(warningTarget)warningTarget.innerHTML=warnings.length?warnings.map(item=>'<div class="resource-row"><span class="resource-meta">'+esc(item)+'</span></div>').join(""):'<div class="empty-state">Nenhum aviso técnico informado pelo agente.</div>';
}
