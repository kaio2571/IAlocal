// Controlador da IA Engine: abas, endereço da página e atualização dos dados.
import {$} from "../core/dom.js";
import {setAgentStatus} from "../shell/agent-status.js";
import {getHealth, getResources, listModels} from "./api.js";
import {renderComputer} from "./computer-view.js";
import {createDatasetsView} from "./datasets-view.js";
import {createModelView} from "./model-view.js";
import {normalizeResources} from "./resources.js";

const TABS=["modelos","dados","computador"];
const RESOURCE_INTERVAL_MS=4000;

export function setupEnginePage(){
  const tabs=TABS.map(name=>$("engineTab-"+name));
  if(tabs.some(tab=>!tab))return;
  let active="modelos",resources=null,runtimes=null,reading=false;
  const loaded=new Set();

  function writeAddress(model){
    const url=new URL(location.href);
    if(model!==undefined)url.searchParams.set("modelo",model);
    url.hash=active==="modelos"?"":active;
    history.replaceState(null,"",url);
  }
  const modelView=createModelView({getResources:()=>resources,onSelect:writeAddress});
  const datasetsView=createDatasetsView();

  async function readResources(){
    if(reading)return;
    reading=true;
    let message="";
    try{resources=normalizeResources(await getResources());}
    catch(error){resources=null;message=error.message;}
    finally{reading=false;}
    renderComputer(resources,runtimes,message);
  }
  async function readRuntimes(){
    try{runtimes=await listModels();}catch{runtimes=null;}
    renderComputer(resources,runtimes);
  }
  function show(name,{focus=false}={}){
    active=TABS.includes(name)?name:"modelos";
    tabs.forEach((tab,index)=>{
      const current=TABS[index]===active;
      tab.setAttribute("aria-selected",String(current));tab.tabIndex=current?0:-1;
      $("enginePanel-"+TABS[index]).hidden=!current;
      if(current&&focus)tab.focus();
    });
    writeAddress();
    if(active==="dados"&&!loaded.has("dados")){loaded.add("dados");void datasetsView.refresh();}
    if(active==="computador"){void readResources();void readRuntimes();}
  }
  tabs.forEach((tab,index)=>{
    tab.addEventListener("click",()=>show(TABS[index]));
    tab.addEventListener("keydown",event=>{
      const next={ArrowRight:index+1,ArrowLeft:index-1,Home:0,End:TABS.length-1}[event.key];
      if(next===undefined)return;
      event.preventDefault();show(TABS[(next+TABS.length)%TABS.length],{focus:true});
    });
  });
  window.addEventListener("hashchange",()=>{const name=location.hash.slice(1)||"modelos";if(name!==active)show(name);});

  async function readAgent(){
    try{setAgentStatus(true,(await getHealth()).version||"","Linux");}
    catch{setAgentStatus(false,"","","Agente não encontrado");}
  }
  async function refresh(){
    const button=$("engineRefresh");
    button.disabled=true;
    const preferred=new URLSearchParams(location.search).get("modelo")||"";
    await Promise.all([readAgent(),readResources()]);
    await modelView.refresh(preferred);
    if(active==="dados")await datasetsView.refresh();
    if(active==="computador")await readRuntimes();
    button.disabled=false;
  }
  $("engineRefresh").addEventListener("click",()=>void refresh());
  setInterval(()=>{if(active==="computador"&&!document.hidden)void readResources();},RESOURCE_INTERVAL_MS);
  show(location.hash.slice(1));
  void refresh();
}
