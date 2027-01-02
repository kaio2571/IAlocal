// Título, migalha e preferências visuais comuns a todas as páginas.
import {lucideSvg} from "../core/icons.js";
import {$, page, titles} from "../core/dom.js";

export function applyReducedTransparencyPreference(){
  if(typeof window.matchMedia!=="function"||!document.documentElement)return;
  try{
    const preference=window.matchMedia("(prefers-reduced-transparency: reduce)");
    const sync=()=>document.documentElement.classList.toggle(
      "prefers-reduced-transparency",preference.matches===true
    );
    sync();
    if(typeof preference.addEventListener==="function")preference.addEventListener("change",sync);
    else if(typeof preference.addListener==="function")preference.addListener(sync);
  }catch(error){}
}
// Preenche os ícones declarados no HTML com data-lucide.
export function renderStaticIcons(){
  document.querySelectorAll("[data-lucide]").forEach(node=>{
    const markup=lucideSvg(node.dataset.lucide,"lucide-icon");
    if(markup)node.innerHTML=markup;
  });
}
export function renderPageHeading(){
  const [label,heading,description]=titles[page]||titles.home;
  if(page!=="home"){
    const headingNode=$("pageHeading"),descriptionNode=$("pageDescription");
    if(headingNode)headingNode.textContent=heading;
    if(descriptionNode)descriptionNode.textContent=description;
  }
  const eyebrow=$("pageEyebrow");
  if(eyebrow)eyebrow.textContent=page==="home"?"AMBIENTE DE IA LOCAL":"INVENTÁRIO / "+label.toUpperCase();
  const breadcrumb=$("breadcrumbCurrent");
  if(breadcrumb)breadcrumb.textContent=label;
  document.title="IAlocal — "+label;
}
