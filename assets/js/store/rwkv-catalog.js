// Seção RWKV da Loja: filtros por geração e porte, com todas as quantizações visíveis.
import {$} from "../core/dom.js";
import {appendModelBrandVisual, getModelCompatibilityGuidance} from "./model-card.js";
import {RWKV_GENERATIONS, RWKV_RELEASES, RWKV_SIZES, rwkvRequirements} from "./rwkv-data.js";

const QUANTIZATION_HINTS={
  Q4_K_M:"Menor download",Q5_K_M:"Meio-termo",Q6_K:"Mais fiel",Q8_0:"Quase sem perda",FP16:"Pesos em 16 bits"
};

const gib=value=>value.toLocaleString("pt-BR",{maximumFractionDigits:2})+" GiB";

function element(tag,className,text){
  const node=document.createElement(tag);
  if(className)node.className=className;
  if(text!==undefined)node.textContent=text;
  return node;
}

export function setupRwkvCatalog(store){
  const root=$("rwkvCatalogList"),generation=$("rwkvGeneration"),size=$("rwkvSize"),count=$("rwkvCatalogCount");
  if(!root||!generation||!size||!store)return;
  const compatibility=window.IAlocalMediaCompatibility;
  let hardware=null,rows=[];

  RWKV_GENERATIONS.forEach((name,index)=>generation.append(new Option(name+(index===0?" (mais recente)":""),name)));
  generation.append(new Option("Todas as gerações","all"));
  size.append(new Option("Todos os portes","all"));
  RWKV_SIZES.forEach(name=>size.append(new Option(name,name)));

  function createFileRow(release,file){
    const row=element("li","rwkv-file");
    const label=element("div","rwkv-file-name");
    label.append(element("strong","",file.quantization),element("span","",file.quantization===release.recommended?"Recomendado":QUANTIZATION_HINTS[file.quantization]));
    if(file.quantization===release.recommended)label.classList.add("is-recommended");
    const fit=element("span","rwkv-file-fit");
    const button=element("button","rwkv-file-action"+(file.quantization===release.recommended?" is-recommended":""),"Baixar");
    button.type="button";
    button.addEventListener("click",()=>void store.pullModel(file.model));
    row.append(label,element("span","rwkv-file-size","≈ "+gib(file.sizeGib)),fit,button);
    rows.push({row,fit,button,release,file});
    return row;
  }
  function createReleaseCard(release){
    const card=element("article","rwkv-card");
    const title="RWKV-7 "+release.generation+" · "+release.size;
    card.setAttribute("aria-label",title);
    const head=element("header","rwkv-card-head"),mark=element("span","model-brand-mark"),copy=element("div");
    mark.setAttribute("aria-hidden","true");appendModelBrandVisual(mark,"rwkv");
    const facts=[release.published&&"Publicado em "+release.published,release.contextTokens&&"Contexto de "+release.contextTokens.toLocaleString("pt-BR")+" tokens"].filter(Boolean);
    copy.append(element("h3","",title),element("p","",facts.join(" · ")||"Data e contexto não informados no arquivo"));
    const source=element("a","rwkv-card-source","Ver origem");
    source.href="https://huggingface.co/"+release.repository;source.target="_blank";source.rel="noopener noreferrer";
    source.setAttribute("aria-label","Ver "+title+" no Hugging Face");
    head.append(mark,copy,source);
    const files=element("ul","rwkv-files");
    release.files.forEach(file=>files.append(createFileRow(release,file)));
    card.append(head,files);
    return card;
  }
  // Atualiza só os textos e botões: a lista não é recriada a cada consulta da fila.
  function update(){
    const state=store.getState();
    for(const {row,fit,button,release,file} of rows){
      const requirements=rwkvRequirements(release,file);
      const result=compatibility&&hardware?.detected?compatibility.evaluateModelFit(requirements,hardware):{fit:"unknown"};
      const guidance=getModelCompatibilityGuidance(result,requirements,"catalog_reference");
      row.dataset.fit=result.fit;
      fit.textContent={green:"Compatível",yellow:"Limitado",red:"Incompatível"}[result.fit]||"Não verificado";
      fit.title=guidance.statusLabel+". RAM ≈ "+gib(requirements.ramGb)+" · VRAM ≈ "+gib(requirements.vramGb);
      const installed=state.isInstalled(file.model),status=state.pullStatus(file.model);
      const active=status==="running"||status==="cancelling";
      const retry=["failed","interrupted","cancelled","uninstalled"].includes(status);
      const text=installed?"Instalado":active?"Baixando…":retry?"Retomar":"Baixar";
      if(button.textContent!==text)button.textContent=text;
      button.disabled=installed||active||!state.canPull;
      button.title=installed?"Modelo já instalado no Ollama.":active?"Download em andamento.":state.canPull?"Baixar "+file.model:state.blockedReason;
      button.setAttribute("aria-label",text+" RWKV-7 "+release.generation+" "+release.size+" "+file.quantization);
    }
  }
  function render(){
    const releases=RWKV_RELEASES.filter(release=>
      (generation.value==="all"||release.generation===generation.value)&&(size.value==="all"||release.size===size.value));
    rows=[];
    root.replaceChildren(...releases.map(createReleaseCard));
    if(!releases.length)root.append(element("p","empty-state","Esta geração não foi publicada nesse porte. Escolha outro porte ou outra geração."));
    if(count)count.textContent=releases.length+(releases.length===1?" modelo · ":" modelos · ")+rows.length+(rows.length===1?" arquivo":" arquivos");
    update();
  }
  generation.addEventListener("change",render);
  size.addEventListener("change",render);
  store.subscribe(update);
  compatibility?.subscribeHardware(state=>{hardware=state?.profile||null;update();});
  render();
}
