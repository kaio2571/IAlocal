// Varredura do computador e atualização automática do inventário.
import {API_CHECKS, INVENTORY_PAGES} from "../core/config.js";
import {$, page} from "../core/dom.js";
import {
  setAgentScanningStatus,
  setAgentStatus,
  setPageNotice,
  setScanMessage
} from "../shell/agent-status.js";
import {fetchAgentInventory, inspectApi, isInventoryFresh, saveInventory} from "./inventory-store.js";
import {
  renderCurrentPage,
  renderReachableApis,
  showInventoryRequired,
  showInventoryScanning
} from "./views.js";

let inventoryScanPromise = null;
export async function scanComputer(options={}){
  const automatic=options&&options.automatic===true;
  const redirectToOverview=options&&options.redirectToOverview!==undefined
    ?options.redirectToOverview===true:!automatic;
  if(inventoryScanPromise)return inventoryScanPromise;
  const button=$(page==="models"?"modelsRefreshButton":"scanButton"),clear=$("clearButton");
  if(button){button.disabled=true;if(page==="models")button.textContent="Atualizando…";}
  if(clear)clear.hidden=true;
  if(page==="home")setScanMessage(automatic?"Examinando o computador automaticamente…":"Examinando o computador…");
  else if(INVENTORY_PAGES.has(page))showInventoryScanning();
  else setAgentScanningStatus();

  const operation=(async()=>{
    try{
      const data=await fetchAgentInventory();
      const payload={mode:"agent",data:data,scanned_at:new Date().toISOString()};
      saveInventory(payload);
      const info=data.agent||{},platform=info.platform||{};
      setAgentStatus(true,info.version||"",platform.distribution||platform.system||"Linux");
      if(page==="home"){
        setScanMessage(automatic
          ?"Análise automática concluída. Hardware, armazenamento, executores e modelos foram identificados."
          :"Análise concluída. Inventário atualizado.");
        if(button)button.textContent="Examinar novamente";
        if(clear)clear.hidden=false;
      }else if(INVENTORY_PAGES.has(page)){
        renderCurrentPage(payload);
        setPageNotice(automatic?"Inventário atualizado automaticamente ao abrir o site.":"Inventário atualizado.");
      }
      if(redirectToOverview&&page==="home")window.location.href="pages/overview.html";
      return payload;
    }catch(error){
      setAgentStatus(false,"","","Agente não encontrado");
      if(page==="home")setScanMessage("Agente local indisponível. Verificando APIs de executores…");
      else if(INVENTORY_PAGES.has(page))setPageNotice("Agente local indisponível. Verificando APIs acessíveis…");
      const direct=await Promise.all(API_CHECKS.map(inspectApi));
      const online=direct.filter(item=>item.online).length;
      const payload={mode:"direct",data:{direct:direct},scanned_at:new Date().toISOString()};
      saveInventory(payload);
      if(online){
        if(page==="home")setScanMessage(online+" serviço(s) acessível(is). Instale o agente para inventariar discos e modelos armazenados.");
        else if(page==="executors"){
          renderReachableApis(direct);
          setPageNotice("Resultado limitado às APIs ativas. Instale o agente para obter o inventário completo.");
        }else if(INVENTORY_PAGES.has(page)){
          showInventoryRequired();
          setPageNotice("Foram encontradas APIs locais, mas o inventário completo exige o IAlocal Agent.");
        }
        if(redirectToOverview&&page==="home")window.location.href="pages/executors.html";
      }else{
        const message="Não foi possível conectar ao IAlocal Agent. Verifique se ele está instalado e em execução.";
        if(page==="home")setScanMessage(message);
        else if(INVENTORY_PAGES.has(page)){showInventoryRequired();setPageNotice(message);}
        setAgentStatus(false,"","",message);
      }
      return payload;
    }finally{
      if(button){
        button.disabled=false;
        if(page==="models")button.textContent="Atualizar inventário";
      }
      inventoryScanPromise=null;
    }
  })();
  inventoryScanPromise=operation;
  return operation;
}
export function startAutomaticInventoryScan(payload){
  if(isInventoryFresh(payload))return false;
  if(page==="home")setScanMessage("Examinando o computador automaticamente…");
  else if(INVENTORY_PAGES.has(page))showInventoryScanning();
  else setAgentScanningStatus();
  void scanComputer({automatic:true,redirectToOverview:false});
  return true;
}
