// Criação de elementos sem HTML em texto: todo conteúdo externo entra como texto puro.
import {bytes} from "../core/dom.js";

export const fileSize=value=>bytes(value).replace(".",",");
export function element(tag,className="",content){
  const node=document.createElement(tag);
  if(className)node.className=className;
  if(Array.isArray(content))node.append(...content.filter(Boolean));
  else if(content!==undefined&&content!==null)node.append(content);
  return node;
}
export function definitionList(className,items){
  return element("dl",className,items.map(item=>element("div","",[element("dt","",item.label),element("dd","",item.value)])));
}
export function meter(label,value,level=""){
  const track=element("div","engine-meter"+(level?" is-"+level:"")),fill=element("span");
  track.setAttribute("role","meter");track.setAttribute("aria-label",label);
  track.setAttribute("aria-valuemin","0");track.setAttribute("aria-valuemax","100");
  track.setAttribute("aria-valuenow",String(Math.min(100,value||0)));
  track.setAttribute("aria-valuetext",value===null?"Sem leitura":value+"%");
  fill.style.width=Math.min(100,value||0)+"%";track.append(fill);
  return track;
}
