// Indicadores de conexão com o Agent e avisos da página.
import {$} from "../core/dom.js";

export function setAgentStatus(connected,version,system,message){
  const label=connected?"Conectado":message||"Não verificado";
  const status=$("sidebarAgentStatus");
  if(status){status.className="status "+(connected?"ok":message?"warn":"");status.textContent=connected?"Online":message?"Offline":"Aguardando";}
  const versionNode=$("sidebarAgentVersion");
  if(versionNode)versionNode.textContent=connected?[version?"v"+version:"",system].filter(Boolean).join(" · "):message||"Aguardando conexão";
  const pageStatus=$("pageAgentStatus");
  if(pageStatus){pageStatus.className="status "+(connected?"ok":message?"warn":"");pageStatus.textContent=label;}
}
export function setAgentScanningStatus(){
  const status=$("sidebarAgentStatus");
  if(status){status.className="status";status.textContent="Analisando";}
  const versionNode=$("sidebarAgentVersion");
  if(versionNode)versionNode.textContent="CPU · RAM · GPU · discos · modelos";
  const pageStatus=$("pageAgentStatus");
  if(pageStatus){pageStatus.className="status";pageStatus.textContent="Analisando computador";}
}
export function setScanMessage(message){const node=$("scanState");if(node)node.textContent=message;}
export function setPageNotice(message){const node=$("pageNotice");if(node)node.textContent=message||"";}
export function setupAgentsPage(){
  if(window.IAlocalAgents&&typeof window.IAlocalAgents.initialize==="function"){
    void window.IAlocalAgents.initialize();
    return;
  }
  const notice=$("agentsNoticeText");
  if(notice)notice.textContent="O módulo da conversa compartilhada não foi carregado. Atualize a página.";
}
