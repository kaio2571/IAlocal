// Ponto de entrada do IAlocal: prepara a moldura comum e carrega só o módulo da página aberta.
import {page} from "./js/core/dom.js";
import {applyChatFontSize, loadLocalSettings} from "./js/core/settings-store.js";
import {getInventory} from "./js/inventory/inventory-store.js";
import {setPageNotice} from "./js/shell/agent-status.js";
import {setupSidebar} from "./js/shell/navigation.js";
import {applyReducedTransparencyPreference, renderPageHeading, renderStaticIcons} from "./js/shell/page-frame.js";

// O Codehub tem controlador próprio, carregado pela página dele.
const PAGE_LOADERS={
  home:()=>import("./js/pages/home.js"),
  overview:()=>import("./js/pages/inventory.js"),
  executors:()=>import("./js/pages/inventory.js"),
  hardware:()=>import("./js/pages/inventory.js"),
  software:()=>import("./js/pages/inventory.js"),
  models:()=>import("./js/pages/models.js"),
  storage:()=>import("./js/pages/storage.js"),
  store:()=>import("./js/pages/store.js"),
  model:()=>import("./js/pages/model.js"),
  library:()=>import("./js/pages/library.js"),
  chat:()=>import("./js/pages/chat.js"),
  agents:()=>import("./js/pages/agents.js"),
  engine:()=>import("./js/pages/engine.js"),
  setup:()=>import("./js/pages/setup.js")
};

async function initialize(){
  applyReducedTransparencyPreference();
  // Os ícones locais aparecem antes de qualquer leitura de rede.
  renderStaticIcons();
  // O download do módulo começa junto com a leitura das preferências, sem esperar por ela.
  const pageModule=PAGE_LOADERS[page]?.();
  pageModule?.catch(()=>{});
  await loadLocalSettings();
  applyChatFontSize();
  renderPageHeading();
  setupSidebar();
  if(page==="codehub"){
    if(typeof window.setupCodehubPage==="function")void window.setupCodehubPage();
    return;
  }
  if(!pageModule)return;
  try{
    (await pageModule).mountPage(getInventory());
  }catch(error){
    console.error("IAlocal: falha ao carregar a página",error);
    setPageNotice("Não foi possível carregar esta página. Recarregue para tentar novamente.");
  }
}
initialize();
