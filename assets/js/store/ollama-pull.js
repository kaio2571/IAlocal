// Fluxo de download do Ollama.
import {formatBytes} from "./model-card.js";

export async function consumeOllamaPullStream(response,onEvent){
  if(!response.ok){
    let payload={};
    try{payload=await response.json();}catch{}
    const error=new Error(payload.error||("HTTP "+response.status));
    error.code=payload.error||"ollama_pull_failed";
    throw error;
  }
  if(!response.body?.getReader)throw new Error("Este navegador não oferece suporte ao recebimento progressivo do download.");
  const reader=response.body.getReader(),decoder=new TextDecoder();
  let buffer="",completed=false;
  const handleLine=async line=>{
    if(!line.trim())return;
    let event;
    try{event=JSON.parse(line);}catch{throw new Error("ollama_pull_invalid_stream");}
    if(!event||typeof event!=="object"||Array.isArray(event))throw new Error("ollama_pull_invalid_stream");
    if(event.type==="error"||event.error){
      const error=new Error(String(event.error||"ollama_pull_failed"));
      error.code=String(event.error||"ollama_pull_failed");
      throw error;
    }
    if(event.type==="complete"||String(event.status||"").toLowerCase()==="success")completed=true;
    await onEvent?.(event);
  };
  try{
    while(true){
      const part=await reader.read();
      if(part.done)break;
      buffer+=decoder.decode(part.value||new Uint8Array(),{stream:true});
      const lines=buffer.split("\n");
      buffer=lines.pop()||"";
      for(const line of lines)await handleLine(line);
      if(buffer.length>1_000_000)throw new Error("ollama_pull_response_too_large");
    }
    buffer+=decoder.decode();
    if(buffer.trim())await handleLine(buffer);
  }catch(error){
    try{await reader.cancel();}catch{}
    throw error;
  }
  if(!completed)throw new Error("ollama_pull_incomplete");
  return true;
}
export function ollamaPullErrorMessage(code){
  const messages={
    ollama_unavailable:"O Ollama está offline.",
    cancelled_by_user:"Download cancelado. Os blobs parciais foram preservados para retomada.",
    ollama_pull_cancelled:"Download cancelado. Os blobs parciais foram preservados para retomada.",
    invalid_model_name:"Identificador de modelo inválido.",
    ollama_model_download_in_progress:"Este modelo já está sendo baixado em outra aba ou janela.",
    ollama_model_already_installed:"Este modelo já está instalado no Ollama.",
    ollama_pull_failed:"O Ollama não conseguiu baixar esse modelo. Verifique o identificador e a conexão.",
    ollama_pull_incomplete:"O download foi interrompido antes da confirmação.",
    ollama_pull_invalid_stream:"O Ollama retornou um fluxo de download inválido.",
    ollama_pull_response_too_large:"O Ollama retornou um evento de download acima do limite de segurança."
  };
  return messages[code]||String(code||"Falha na instalação do modelo.");
}
export function renderOllamaPullProgress(event,update){
  if(event.type==="status"){
    update(String(event.status||"Conectando ao Ollama"),null);
    return;
  }
  if(event.type!=="progress")return;
  const total=Number(event.total)||0,done=Number(event.completed)||0;
  const digest=typeof event.digest==="string"?event.digest:"";
  if(event.progress_scope==="digest"&&digest&&total>0){
    const shortDigest=digest.length>20?digest.slice(0,12)+"…"+digest.slice(-6):digest;
    update(
      "Camada atual "+shortDigest+" · "+formatBytes(Math.min(done,total))+" / "+formatBytes(total),
      Math.max(0,Math.min(100,done/total*100))
    );
  }else{
    update(String(event.status||"Etapa do Ollama"),null);
  }
}
