// Página inicial.
import {INVENTORY_KEY} from "../core/config.js";
import {$} from "../core/dom.js";
import {setAgentStatus, setScanMessage} from "../shell/agent-status.js";
import {scanComputer} from "../inventory/scan.js";

export function setupHome(payload){
  const button=$("scanButton"),clear=$("clearButton");
  if(button){button.textContent=payload?"Examinar novamente":"Examinar computador";button.addEventListener("click",()=>scanComputer({redirectToOverview:true}));}
  if(clear)clear.addEventListener("click",()=>{
    try{localStorage.removeItem(INVENTORY_KEY);}catch{}
    setAgentStatus(false,"","","Aguardando conexão");
    setScanMessage("Inventário removido desta sessão. Uma nova leitura será feita ao entrar novamente.");
    if(button)button.textContent="Examinar computador";
    clear.hidden=true;
  });
  if(payload&&payload.mode==="agent"){
    const info=payload.data.agent||{},platform=info.platform||{};
    setAgentStatus(true,info.version||"",platform.distribution||platform.system||"Linux");
    const scannedAt=Date.parse(payload.scanned_at||"");
    const age=Number.isFinite(scannedAt)?Math.max(0,Math.round((Date.now()-scannedAt)/60000)):null;
    setScanMessage(age===null?"Inventário disponível nesta sessão.": "Inventário local atualizado há "+age+" min. Atualize a leitura quando necessário.");
    if(clear)clear.hidden=false;
  }else if(payload&&payload.mode==="direct"){
    const online=(payload.data?.direct||[]).filter(item=>item.online).length;
    setAgentStatus(false,"","","Agente necessário");
    setScanMessage(online
      ?online+" API(s) local(is) acessível(is). O agente é necessário para inventariar discos e modelos."
      :"Agente local não detectado. A leitura completa será tentada novamente quando o inventário expirar.");
  }else{
    setAgentStatus(false,"","","Aguardando análise automática");
    setScanMessage("A leitura local começa automaticamente ao entrar no IAlocal.");
  }
}
