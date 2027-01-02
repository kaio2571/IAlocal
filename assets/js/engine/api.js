// Chamadas da IA Engine ao IAlocal Agent, com tempo limite e erros legíveis.
const AGENT_BASE="http://127.0.0.1:47653";
const ERROR_MESSAGES={
  dataset_already_registered:"Este conjunto já está registrado.",
  dataset_invalid_json_line:"Há uma linha que não é JSON válido.",
  dataset_has_no_valid_examples:"O arquivo não tem nenhum exemplo utilizável.",
  dataset_format_mismatch:"O conteúdo não corresponde ao formato escolhido.",
  dataset_size_invalid:"O arquivo está vazio ou passa de 16 MiB.",
  dataset_storage_quota_exceeded:"O espaço reservado para conjuntos acabou. Exclua algum para continuar.",
  dataset_not_found:"O conjunto não existe mais.",
  invalid_or_unavailable_model:"O Ollama não encontrou este modelo."
};

export async function requestAgent(path,{method="GET",body,timeoutMs=9000}={}){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),timeoutMs);
  const headers={"X-IAlocal-Client":"web-v1"};
  if(body!==undefined)headers["Content-Type"]="application/json";
  try{
    const response=await fetch(AGENT_BASE+path,{
      method,mode:"cors",credentials:"omit",cache:"no-store",headers,signal:controller.signal,
      targetAddressSpace:"loopback",body:body===undefined?undefined:JSON.stringify(body)
    });
    const payload=await response.json().catch(()=>({}));
    if(!response.ok){
      const code=typeof payload.error==="string"?payload.error:"HTTP "+response.status;
      const error=new Error(ERROR_MESSAGES[code]||"O Agent recusou o pedido ("+code+").");
      error.code=code;
      throw error;
    }
    return payload;
  }catch(error){
    if(error.code)throw error;
    throw new Error(error.name==="AbortError"?"O Agent demorou demais para responder.":"Não foi possível conectar ao IAlocal Agent.");
  }finally{clearTimeout(timer);}
}

export const getHealth=()=>requestAgent("/health");
export const getResources=()=>requestAgent("/v1/telemetry/resources");
export const listModels=()=>requestAgent("/v1/chat/models");
export const inspectModel=name=>requestAgent("/v1/chat/models/inspect?model="+encodeURIComponent(name),{timeoutMs:15000});
export const listDatasets=()=>requestAgent("/v1/engine/model-studio/datasets");
export const createDataset=dataset=>requestAgent("/v1/engine/model-studio/datasets",{method:"POST",body:dataset,timeoutMs:60000});
export const deleteDataset=id=>requestAgent("/v1/engine/model-studio/datasets/delete",{method:"POST",body:{dataset_id:id}});
