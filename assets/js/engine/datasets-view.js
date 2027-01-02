// Aba Dados: importação e exclusão de conjuntos de exemplos guardados pelo Agent.
import {$} from "../core/dom.js";
import {createDataset, deleteDataset, listDatasets} from "./api.js";
import {element, fileSize} from "./elements.js";

const MAX_FILE_BYTES=16*1024*1024;
const FORMAT_LABELS={chatml:"ChatML",alpaca:"Alpaca",sharegpt:"ShareGPT"};

export function createDatasetsView(){
  const list=$("engineDatasetList"),form=$("engineDatasetForm"),file=$("engineDatasetFile"),name=$("engineDatasetName");
  const status=$("engineDatasetStatus"),submit=$("engineDatasetSubmit"),dialog=$("engineDatasetDelete"),target=$("engineDatasetDeleteName");
  let pendingDelete=null,busy=false;
  const say=(message,kind="")=>{status.textContent=message;status.dataset.kind=kind;};

  function render(datasets){
    if(!datasets.length){list.replaceChildren(element("li","engine-list-empty","Nenhum conjunto importado ainda."));return;}
    list.replaceChildren(...datasets.map(item=>{
      const remove=element("button","engine-secondary","Excluir");
      remove.type="button";remove.setAttribute("aria-label","Excluir "+item.name);
      remove.addEventListener("click",()=>{pendingDelete=item;target.textContent=item.name;dialog.showModal();});
      const facts=[Number(item.example_count).toLocaleString("pt-BR")+" exemplos",fileSize(item.size_bytes),FORMAT_LABELS[item.format]||item.format,item.license&&"Licença: "+item.license];
      return element("li","engine-dataset",[element("div","",[element("strong","",item.name),element("span","",facts.filter(Boolean).join(" · "))]),remove]);
    }));
  }
  async function refresh(){
    try{render((await listDatasets()).datasets||[]);}
    catch(error){list.replaceChildren(element("li","engine-list-empty",error.message));}
  }
  file.addEventListener("change",()=>{
    const chosen=file.files[0];
    say("");
    if(chosen&&!name.value.trim())name.value=chosen.name.replace(/\.[^.]+$/,"").slice(0,80);
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    const chosen=file.files[0];
    if(busy)return;
    if(!chosen){say("Escolha um arquivo .jsonl.","error");file.focus();return;}
    if(!chosen.size||chosen.size>MAX_FILE_BYTES){say("O arquivo precisa ter conteúdo e no máximo 16 MiB.","error");return;}
    busy=true;submit.disabled=true;say("Conferindo os exemplos…");
    try{
      const content=new TextDecoder("utf-8",{fatal:true}).decode(await chosen.arrayBuffer());
      const {dataset={}}=await createDataset({name:name.value.trim(),format:$("engineDatasetFormat").value,
        source:$("engineDatasetSource").value.trim(),license:$("engineDatasetLicense").value.trim(),content});
      const repeated=Number(dataset.duplicate_count)||0;
      form.reset();await refresh();
      say("Conjunto importado com "+Number(dataset.example_count||0).toLocaleString("pt-BR")+" exemplos."+(repeated?" "+repeated+" repetidos foram ignorados.":""),"success");
    }catch(error){
      // Os campos continuam preenchidos para a pessoa corrigir e tentar de novo.
      say(error instanceof TypeError?"O arquivo não está em UTF-8.":error.message,"error");
    }finally{busy=false;submit.disabled=false;}
  });
  dialog.addEventListener("close",async()=>{
    const item=pendingDelete;pendingDelete=null;
    if(dialog.returnValue!=="delete"||!item)return;
    try{await deleteDataset(item.dataset_id);say("“"+item.name+"” foi excluído.","success");}
    catch(error){say(error.message,"error");}
    await refresh();
  });
  return {refresh};
}
