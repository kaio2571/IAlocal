// Aba Modelos: lista dos instalados e anatomia do modelo escolhido.
import {$} from "../core/dom.js";
import {inspectModel, listModels} from "./api.js";
import {describeArchitecture, readProfile} from "./architecture.js";
import {definitionList, element, fileSize, meter} from "./elements.js";
import {estimateFit} from "./resources.js";

const isPackage=model=>model.backend==="agent-pack"||String(model.name).startsWith("ialocal-pack:");
const isNarrow=()=>matchMedia("(max-width:860px)").matches;
const displayName=name=>String(name).replace(/^hf\.co\//,"");

export function createModelView({getResources,onSelect}){
  const list=$("engineModelList"),search=$("engineModelSearch"),detail=$("engineModelDetail"),count=$("engineModelCount");
  const inspections=new Map();
  let models=[],loaded=false,selected="",step="attention",requestId=0,failure="";

  const fitOf=model=>estimateFit(model.size_bytes,getResources());

  function renderList(){
    const query=search.value.trim().toLocaleLowerCase("pt-BR");
    const visible=models.filter(model=>model.name.toLocaleLowerCase("pt-BR").includes(query));
    count.textContent=loaded&&!failure?String(models.length):"";
    if(failure||!loaded||!visible.length){
      const message=failure||(!loaded?"Consultando os modelos instalados…":models.length?"Nenhum modelo com esse nome.":"Nenhum modelo instalado ainda.");
      const empty=element("p","engine-list-empty",message);
      const link=element("a","","Abrir a loja de modelos");link.href="store.html";
      list.replaceChildren(element("li","",loaded&&!models.length&&!failure?[empty,link]:[empty]));
      return;
    }
    list.replaceChildren(...visible.map(model=>{
      const fit=fitOf(model),button=element("button","engine-model-row",[
        element("strong","",displayName(model.name)),
        element("span","",[fileSize(model.size_bytes),element("em","is-"+fit.level,fit.label)])
      ]);
      button.type="button";button.dataset.model=model.name;
      if(model.name===selected)button.setAttribute("aria-current","true");
      button.addEventListener("click",()=>void select(model.name,{reveal:true}));
      return element("li","",[button]);
    }));
  }

  function renderStep(container,architecture){
    const current=architecture.steps.find(item=>item.id===step)||architecture.steps[0];
    container.replaceChildren(
      element("h4","",current.title),element("p","",current.description),
      current.facts.length?definitionList("engine-step-facts",current.facts):element("p","engine-quiet","O modelo não informou números para esta etapa."));
  }
  function renderLayers(layers){
    const wrapper=element("div","engine-layers"),mixed=layers.linear>0;
    const swatch=kind=>element("i","engine-swatch is-"+kind);
    const label=mixed
      ?["Este bloco se repete em "+layers.count+" camadas: ",swatch("full"),layers.full+" de atenção completa e ",swatch("linear"),layers.linear+" lineares ou recorrentes."]
      :"Este bloco se repete em "+layers.count+" camadas.";
    if(layers.count<=128){
      const strip=element("div","engine-layer-strip");strip.setAttribute("aria-hidden","true");
      const cells=layers.cells||Array.from({length:layers.count},(_,index)=>index<layers.linear?"linear":"full");
      if(layers.ordered||!mixed)strip.append(...cells.map(kind=>element("i","is-"+kind)));
      else strip.append(...["linear","full"].map(kind=>{const part=element("i","is-"+kind);part.style.flexGrow=String(layers[kind]);return part;}));
      wrapper.append(strip);
    }
    wrapper.append(element("p","",label));
    return wrapper;
  }
  function renderAnatomy(architecture){
    const flow=element("div","engine-flow"),explanation=element("div","engine-step");
    explanation.setAttribute("aria-live","polite");
    const buttons=[];
    const createButton=item=>{
      const button=element("button","engine-flow-step",[element("strong","",item.title),element("span","",item.summary)]);
      button.type="button";button.setAttribute("aria-pressed",String(item.id===step));
      button.addEventListener("click",()=>{
        step=item.id;buttons.forEach(([other,node])=>node.setAttribute("aria-pressed",String(other===step)));
        renderStep(explanation,architecture);
        if(isNarrow())explanation.scrollIntoView({block:"nearest"});
      });
      buttons.push([item.id,button]);
      return button;
    };
    const block=element("div","engine-flow-block");
    for(const item of architecture.steps){
      if(!item.block){flow.append(createButton(item));continue;}
      if(!block.parentNode)flow.append(block);
      block.append(createButton(item));
    }
    if(architecture.layers)block.append(renderLayers(architecture.layers));
    renderStep(explanation,architecture);
    return element("section","engine-anatomy",[
      element("h3","","Como ele funciona por dentro"),
      element("div","engine-anatomy-grid",[flow,explanation])
    ]);
  }
  function renderDetail(){
    const model=models.find(item=>item.name===selected);
    if(!model){
      const text=failure?"Conecte o IAlocal Agent para ver os modelos deste computador.":loaded&&!models.length?"Baixe um modelo na loja para começar.":"Escolha um modelo na lista para ver como ele é por dentro.";
      detail.replaceChildren(element("p","engine-placeholder",text));
      return;
    }
    const inspection=inspections.get(model.name),architecture=describeArchitecture(readProfile(inspection?.profile,model.architecture_profile),model);
    const fit=fitOf(model),vram=getResources()?.gpu?.total;
    const chat=element("a","engine-primary","Abrir o Chat");chat.href="chat.html";
    const facts=architecture.facts;
    const content=[
      element("header","engine-model-head",[
        element("div","",[element("h2","",displayName(model.name)),element("p","",[architecture.family||model.family,fileSize(model.size_bytes)].filter(Boolean).join(" · "))]),chat
      ]),
      facts.length?definitionList("engine-facts",facts):null,
      element("section","engine-fit",[
        element("p","",[element("strong","is-"+fit.level,fit.label),". "+fit.detail]),
        fit.share===null?null:meter("Tamanho do modelo em relação à VRAM",fit.share,fit.level),
        fit.share===null?null:element("small","",fileSize(model.size_bytes)+" de "+fileSize(vram)+" de VRAM. Estimativa pelo tamanho do arquivo; o contexto da conversa ocupa memória extra.")
      ])
    ];
    if(inspection?.status==="loading"&&!architecture.known)content.push(element("p","engine-quiet","Lendo a estrutura do modelo…"));
    else if(!architecture.known)content.push(element("p","engine-quiet",inspection?.error||"Este modelo não informou sua estrutura, então não há anatomia para mostrar."));
    else{
      content.push(renderAnatomy(architecture));
      const technical=element("details","engine-technical",[element("summary","","Todos os dados técnicos"),definitionList("engine-technical-list",architecture.technical)]);
      content.push(technical,element("p","engine-quiet","Lido dos metadados do modelo, sem carregá-lo na memória."));
    }
    detail.replaceChildren(...content.filter(Boolean));
  }

  async function select(name,{reveal=false}={}){
    selected=name;step="attention";onSelect(name);
    renderList();renderDetail();
    const row=list.querySelector("[aria-current]");
    if(row)list.scrollTop=Math.max(0,row.offsetTop-list.offsetTop-list.clientHeight/2);
    if(reveal&&isNarrow())detail.scrollIntoView({block:"start"});
    const model=models.find(item=>item.name===name);
    if(!model||inspections.get(name)?.status==="ready"||(model.backend||model.provider||"ollama")!=="ollama")return;
    const id=++requestId;
    inspections.set(name,{status:"loading"});renderDetail();
    try{inspections.set(name,{status:"ready",profile:(await inspectModel(name)).architecture_profile||null});}
    catch(error){inspections.set(name,{status:"error",error:error.message});}
    if(id===requestId&&selected===name)renderDetail();
  }
  async function refresh(preferred=""){
    try{
      const payload=await listModels();
      models=(Array.isArray(payload.models)?payload.models:[]).filter(model=>model&&typeof model.name==="string"&&!isPackage(model)&&model.ready!==false)
        .sort((a,b)=>a.name.localeCompare(b.name,"pt-BR"));
      failure="";
    }catch(error){models=[];failure=error.message;}
    loaded=true;
    const next=[selected,preferred].find(name=>models.some(model=>model.name===name))||models[0]?.name||"";
    if(next)return select(next);
    selected="";renderList();renderDetail();
  }
  search.addEventListener("input",renderList);
  renderList();renderDetail();
  return {refresh,update(){renderList();if(!detail.contains(document.activeElement)&&!detail.querySelector("details[open]"))renderDetail();}};
}
