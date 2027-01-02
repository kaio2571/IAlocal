// Estados das páginas de inventário e despacho do renderizador ativo.
import {$, esc} from "../core/dom.js";
import {setAgentScanningStatus, setAgentStatus, setPageNotice} from "../shell/agent-status.js";

// Cada página de inventário registra aqui o próprio renderizador ao ser montada.
let activeRenderer=null;
export function setInventoryRenderer(render){activeRenderer=render;}
export function renderCurrentPage(payload){
  if(!payload||!payload.data)return;
  const pageData=$("pageData"),pageContent=$("pageContent");
  if(payload.mode!=="agent"){
    if(pageData)pageData.hidden=true;
    if(pageContent)pageContent.hidden=false;
    const note=$("pageNotice");if(note)note.textContent="O inventário completo exige o agente local. A verificação direta de APIs não fornece dados desta página.";
    return;
  }
  if(pageData)pageData.hidden=false;
  if(pageContent)pageContent.hidden=true;
  const data=payload.data;
  if(activeRenderer)activeRenderer(data);
  const info=data.agent||{},platform=info.platform||{};
  setAgentStatus(true,info.version||"",platform.distribution||platform.system||"Linux");
}
export function showInventoryRequired(){
  const target=$("pageContent"),pageData=$("pageData");
  if(pageData)pageData.hidden=true;
  if(target){
    target.hidden=false;
    target.innerHTML='O inventário completo exige o IAlocal Agent local. O site tenta conectar automaticamente. Instale ou inicie o Agent e atualize a leitura.<br><a href="../index.html">Voltar ao início</a>';
  }
  setAgentStatus(false,"","","Aguardando análise");
}
export function showInventoryScanning(){
  const target=$("pageContent"),pageData=$("pageData");
  if(pageData)pageData.hidden=true;
  if(target){target.hidden=false;target.textContent="Examinando este computador automaticamente. Os dados permanecem no dispositivo.";}
  setPageNotice("Leitura local em andamento…");
  setAgentScanningStatus();
}
export function renderReachableApis(active){
  const pageData=$("pageData"),pageContent=$("pageContent");
  if(pageData)pageData.hidden=false;
  if(pageContent)pageContent.hidden=true;
  const target=$("executorList");
  if(target)target.innerHTML=active.map(item=>'<div class="executor-row"><div class="executor-name">'+esc(item.service.name)+'</div><span class="status '+(item.online?"ok":"")+'">'+(item.online?"API acessível":"Não detectado")+'</span></div>').join("");
  const count=$("executorCount");if(count)count.textContent=active.filter(item=>item.online).length+" APIs acessíveis";
}
