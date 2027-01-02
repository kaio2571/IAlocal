// Aba Computador: uso atual de memória e processamento, e executores disponíveis.
import {$} from "../core/dom.js";
import {element, fileSize, meter} from "./elements.js";

const level=value=>value===null?"":value>=90?"blocked":value>=75?"limited":"good";

export function renderComputer(resources,models,error=""){
  const root=$("engineResources"),runtimes=$("engineRuntimes");
  if(!resources){root.replaceChildren(element("p","engine-list-empty",error||"Consultando o computador…"));}
  else{
    const {cpu,ram,gpu}=resources;
    const card=(title,value,detail)=>element("article","engine-resource",[
      element("h3","",title),element("strong","",value===null?"Sem leitura":value+"%"),meter(title,value,level(value)),element("p","",detail)
    ]);
    root.replaceChildren(...[
      gpu&&card("Memória da GPU",gpu.percent,gpu.total?(gpu.used===null?"Uso não informado":fileSize(gpu.used)+" em uso")+" de "+fileSize(gpu.total):"Capacidade não informada"),
      gpu&&card("Atividade da GPU",gpu.busy,gpu.name+(gpu.temperature===null?"":" · "+Math.round(gpu.temperature)+" °C")),
      card("Memória RAM",ram.percent,ram.total&&ram.used!==null?fileSize(ram.used)+" em uso de "+fileSize(ram.total):"Uso não informado"),
      card("Processador",cpu.busy,cpu.name+(cpu.threads?" · "+cpu.threads+" threads":""))
    ].filter(Boolean));
  }
  if(!models){runtimes.replaceChildren(element("li","engine-list-empty","Sem informação dos executores."));return;}
  runtimes.replaceChildren(...[["Ollama",models.online],["llama.cpp",models.llama_cpp_online],["RustingStrata",models.rustingstrata_online]]
    .map(([name,online])=>element("li","",[element("span","",name),element("em",online===true?"is-good":"is-unknown",online===true?"Ativo":"Parado")])));
}
