// Montagem comum das páginas de inventário: mostra o último resultado salvo e atualiza em seguida.
import {page} from "../core/dom.js";
import {setAgentStatus, setPageNotice} from "../shell/agent-status.js";
import {startAutomaticInventoryScan} from "./scan.js";
import {
  renderCurrentPage,
  renderReachableApis,
  setInventoryRenderer,
  showInventoryRequired,
  showInventoryScanning
} from "./views.js";

export function mountInventoryPage(render,payload){
  setInventoryRenderer(render);
  if(payload&&payload.mode==="agent"){
    renderCurrentPage(payload);
  }else if(payload&&payload.mode==="direct"&&page==="executors"){
    renderReachableApis(payload.data.direct||[]);
    setPageNotice("Resultado limitado às APIs ativas. Instale o agente para obter o inventário completo.");
    setAgentStatus(false,"","","Agente necessário");
  }else if(payload&&payload.mode==="direct"){
    showInventoryRequired();
    setPageNotice("O inventário completo exige o IAlocal Agent; APIs acessíveis não fornecem dados de discos e modelos armazenados.");
  }else{
    showInventoryScanning();
  }
  startAutomaticInventoryScan(payload);
}
