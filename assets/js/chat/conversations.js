// Conversas do Chat: normalização, títulos e persistência.
import {CHAT_STATE_KEY} from "../core/config.js";
import {safeGet} from "../core/dom.js";

function normalizeChatMessages(items){
  return (Array.isArray(items)?items:[])
    .filter(item=>item&&["user","assistant"].includes(item.role)&&typeof item.content==="string")
    .slice(-40)
    .map(item=>{
      const normalized={
        id:typeof item.id==="string"&&/^[A-Za-z0-9_-]{1,128}$/.test(item.id)?item.id:createChatId(),
        role:item.role,content:item.content,model:item.model||"",eval_count:Number(item.eval_count)||0
      };
      if(Number.isFinite(Number(item.generatedAt))&&Number(item.generatedAt)>0)normalized.generatedAt=Number(item.generatedAt);
      if(Array.isArray(item.activity))normalized.activity=item.activity.filter(step=>step&&typeof step.label==="string").slice(-12).map(step=>({label:step.label,detail:String(step.detail||""),kind:step.kind==="done"?"done":step.kind==="error"?"error":"active"}));
      if(item.role==="user"){
        const attachments=normalizeChatAttachmentReferences(item.attachments);
        if(attachments.length)normalized.attachments=attachments;
        const attachmentContext=normalizeChatAttachmentContext(item.attachmentContext);
        if(attachmentContext)normalized.attachmentContext=attachmentContext;
      }
      if(item.role==="assistant"&&Array.isArray(item.files)){
        const files=item.files.filter(file=>file&&typeof file.filename==="string"&&typeof file.language==="string"&&typeof file.content==="string").slice(0,12)
          .map(file=>{
            const normalizedFile={filename:file.filename,language:file.language,content:file.content};
            if(file.edit&&file.edit.mode==="surgical"&&/^[a-f0-9]{64}$/.test(file.edit.base_sha256||"")&&/^[a-f0-9]{64}$/.test(file.edit.result_sha256||"")){
              normalizedFile.edit={
                mode:"surgical",base_sha256:file.edit.base_sha256,result_sha256:file.edit.result_sha256,
                operation_count:Number(file.edit.operation_count)||0,
                changes:Array.isArray(file.edit.changes)?file.edit.changes.filter(item=>typeof item==="string").slice(0,24):[]
              };
            }
            return normalizedFile;
          });
        const total=files.reduce((sum,file)=>sum+file.content.length,0);
        if(files.length&&total<=1200000)normalized.files=files;
      }
      if(item.artifactIntent===true)normalized.artifactIntent=true;
      if(typeof item.summary==="string")normalized.summary=item.summary;
      if(item.fileEditMode==="surgical")normalized.fileEditMode="surgical";
      if(typeof item.snapshotId==="string"&&/^[a-f0-9]{64}$/.test(item.snapshotId))normalized.snapshotId=item.snapshotId;
      if(item.role==="assistant"&&item.image&&window.IAlocalChatImageGeneration){
        const reference=window.IAlocalChatImageGeneration.normalizeImageEditSource(item.image,item.model||"");
        if(reference)normalized.image={
          ...reference,
          model:typeof item.image.model==="string"?item.image.model.slice(0,160):"ComfyUI",
          seed:Number.isFinite(Number(item.image.seed))?Number(item.image.seed):0
        };
      }
      if(typeof item.thinking==="string")normalized.thinking=item.thinking;
      if(item.validation&&typeof item.validation==="object")normalized.validation=item.validation;
      return normalized;
    });
}

export function normalizeChatAttachmentContext(value){
  if(!value||typeof value!=="object"||Array.isArray(value))return null;
  const count=value=>Number.isFinite(Number(value))?Math.max(0,Math.floor(Number(value))):0;
  const boundedText=(value,max=160)=>typeof value==="string"?value.slice(0,max):"";
  const normalizeLocator=locator=>{
    if(!locator||typeof locator!=="object"||Array.isArray(locator))return null;
    const result={kind:boundedText(locator.kind,64)};
    if(Number.isFinite(Number(locator.start_byte)))result.startByte=count(locator.start_byte);
    if(Number.isFinite(Number(locator.end_byte)))result.endByte=count(locator.end_byte);
    return result.kind||result.startByte!==undefined||result.endByte!==undefined?result:null;
  };
  const sources=(Array.isArray(value.sources)?value.sources:[]).slice(0,10).map(source=>{
    if(!source||typeof source!=="object"||Array.isArray(source))return null;
    const filename=boundedText(source.filename,255);
    if(!filename)return null;
    const digest=typeof source.sha256==="string"&&/^[a-f0-9]{64}$/i.test(source.sha256)?source.sha256.toLowerCase():"";
    const attachmentId=typeof source.attachment_id==="string"&&/^[a-f0-9]{32}$/i.test(source.attachment_id)?source.attachment_id.toLowerCase():"";
    return {
      attachmentId,filename,processor:boundedText(source.processor,100),sha256:digest,
      coverage:boundedText(source.coverage,40)||"full",
      indexCoverage:boundedText(source.index_coverage,64),indexedBytes:count(source.indexed_bytes),
      locator:normalizeLocator(source.locator),
      segments:(Array.isArray(source.segments)?source.segments:[]).slice(0,40)
        .map(segment=>{const locator=normalizeLocator(segment?.locator);return locator?{locator}:null;}).filter(Boolean)
    };
  }).filter(Boolean);
  if(!sources.length)return null;
  return {
    mode:value.mode==="deep_inspection"?"deep_inspection":"full_context",
    coverage:boundedText(value.coverage,40)||"unknown",
    sourceBytes:count(value.source_bytes),indexedBytes:count(value.indexed_bytes),
    retrievedBytes:count(value.retrieved_bytes),retrievedSegments:count(value.retrieved_segments),
    estimatedTotalWithReserve:count(value.estimated_total_with_reserve),
    contextWindowTokens:count(value.context_window_tokens),sources
  };
}

function loadChatState(){
  try{
    const raw=safeGet(CHAT_STATE_KEY);
    const parsed=raw?JSON.parse(raw):null;
    if(parsed&&Array.isArray(parsed.messages))return {model:parsed.model||"",messages:normalizeChatMessages(parsed.messages)};
  }catch{}
  return {model:"",messages:[]};
}
const CHAT_HISTORY_KEY="ialocal.chat.history.v1";
const MAX_CHAT_HISTORY_CONVERSATIONS=30;
export function createChatId(){
  try{if(window.crypto&&typeof window.crypto.randomUUID==="function")return window.crypto.randomUUID();}catch{}
  return "chat-"+Date.now().toString(36)+"-"+Math.random().toString(36).slice(2,10);
}
export function truncateChatTitle(value,maxLength=48){
  const text=String(value||"").replace(/\s+/g," ").trim();
  if(text.length<=maxLength)return text;
  const shortened=text.slice(0,maxLength-1).replace(/\s+\S*$/,"").trim();
  return (shortened||text.slice(0,maxLength-1).trim())+"…";
}
export function deriveChatTitle(firstMessage){
  const original=String(firstMessage||"").replace(/\s+/g," ").trim().replace(/[.!?]+$/,"");
  if(!original)return "Nova conversa";
  const normalized=original.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
  const actions=[
    {pattern:/\b(crie|criar|gere|gerar|faca|fazer|monte|montar|desenvolva|desenvolver|escreva|escrever|construa|construir|programe|programar|produza|produzir|implemente|implementar)\b/,label:"Criar"},
    {pattern:/\b(corrija|corrigir|conserte|consertar|resolva|resolver|depure|depurar)\b/,label:"Corrigir"},
    {pattern:/\b(melhore|melhorar|otimize|otimizar|aperfeicoe|aperfeicoar)\b/,label:"Melhorar"},
    {pattern:/\b(ajuste|ajustar|modifique|modificar|altere|alterar|mude|mudar|adicione|adicionar|remova|remover|atualize|atualizar)\b/,label:"Ajustar"},
    {pattern:/\b(explique|explicar|entenda|entender|compreenda|compreender)\b/,label:"Entender"},
    {pattern:/\b(compare|comparar)\b/,label:"Comparar"},
    {pattern:/\b(liste|listar|enumere|enumerar)\b/,label:"Listar"},
    {pattern:/\b(planeje|planejar|organize|organizar)\b/,label:"Planejar"},
    {pattern:/\b(pesquise|pesquisar|investigue|investigar)\b/,label:"Pesquisar"}
  ];
  let label="",subject="";
  for(const action of actions){
    const match=action.pattern.exec(normalized);
    if(!match)continue;
    label=action.label;
    subject=original.slice(match.index+match[0].length);
    break;
  }
  if(!label){
    const question=/^(?:como|porque|por que|o que e|qual|quais|quem|quando|onde)\b/.exec(normalized);
    if(question){
      label="Entender";
      subject=original.slice(question[0].length).replace(/^\s*(?:e|eh|funciona|funcionam|significa|sao|seria)\s+/i,"");
    }else{
      subject=original.replace(/^(?:(?:oi|ola|bom dia|boa tarde|boa noite)[,! .-]*|por favor[,: ]*|poderia me ajudar a[,: ]*|voce pode[,: ]*|quero saber[,: ]*)+/i,"").trim();
    }
  }
  subject=subject
    .replace(/^\s*(?:(?:um|uma|uns|umas|o|a|os|as|me|para mim|por favor|por gentileza)\s+)+/i,"")
    .replace(/\s+(?:por favor|por gentileza|agora)$/i,"")
    .replace(/\s+(?:em|usando|utilizando|no formato|na linguagem)\s+(?:html|htm|css|javascript|js|typescript|ts|python|py|rust|java|c\+\+|cpp|json|xml|svg)\b.*$/i,"")
    .replace(/\s+com\s+(?:html|css|javascript|js|python|rust)(?:\s*,?\s*(?:css|javascript|js|python|rust))*$/i,"")
    .replace(/\s+/g," ").trim();
  subject=subject.split(" ").filter(Boolean).slice(0,7).join(" ").replace(/[,;:]+$/,"").trim();
  if(!subject)subject=original;
  const title=(label?label+" ":"")+subject;
  return truncateChatTitle(title.charAt(0).toLocaleUpperCase("pt-BR")+title.slice(1));
}
export function createChatConversation(model="",messages=[]){
  const normalizedMessages=normalizeChatMessages(messages);
  const firstUser=normalizedMessages.find(item=>item.role==="user");
  const now=Date.now();
  return {id:createChatId(),title:firstUser?deriveChatTitle(firstUser.content):"Nova conversa",createdAt:now,updatedAt:now,model:model||"",messages:normalizedMessages,attachments:[],imageEditReference:null};
}
export function normalizeChatAttachmentReferences(items){
  return (Array.isArray(items)?items:[])
    .filter(item=>item&&typeof item.id==="string"&&/^[a-f0-9]{32}$/.test(item.id)&&
      typeof item.filename==="string"&&Number.isFinite(Number(item.sizeBytes))&&
      typeof item.sha256==="string"&&/^[a-f0-9]{64}$/.test(item.sha256))
    .slice(0,10)
    .map(item=>({id:item.id,filename:item.filename.slice(0,255),sizeBytes:Number(item.sizeBytes)||0,
      sha256:item.sha256,expiresAt:typeof item.expiresAt==="string"?item.expiresAt:""}));
}

export function getChatConversationAttachmentReferences(conversation){
  const candidates=[
    ...(Array.isArray(conversation?.attachments)?conversation.attachments:[]),
    ...(Array.isArray(conversation?.messages)
      ?conversation.messages.flatMap(message=>message?.role==="user"&&Array.isArray(message.attachments)?message.attachments:[])
      :[])
  ];
  const seen=new Set(),unique=[];
  for(const item of candidates){
    if(!item||typeof item.id!=="string"||seen.has(item.id))continue;
    seen.add(item.id);unique.push(item);
  }
  return normalizeChatAttachmentReferences(unique);
}

function normalizeChatConversation(item){
  if(!item||typeof item!=="object")return null;
  const messages=normalizeChatMessages(item.messages);
  if(!messages.length)return null;
  const firstUser=messages.find(message=>message.role==="user");
  const createdAt=Number(item.createdAt)||Date.now();
  return {
    id:typeof item.id==="string"&&item.id?item.id:createChatId(),
    title:typeof item.title==="string"&&item.title!=="Nova conversa"?truncateChatTitle(item.title):(firstUser?deriveChatTitle(firstUser.content):"Nova conversa"),
    createdAt,updatedAt:Number(item.updatedAt)||createdAt,
    model:typeof item.model==="string"?item.model:"",
    messages,
    attachments:normalizeChatAttachmentReferences(item.attachments),
    imageEditReference:window.IAlocalChatImageGeneration?.normalizeImageEditSource(item.imageEditReference)||null
  };
}
export function loadChatHistory(){
  try{
    const raw=localStorage.getItem(CHAT_HISTORY_KEY);
    const parsed=raw?JSON.parse(raw):null;
    if(parsed&&Array.isArray(parsed.conversations)){
      const conversations=parsed.conversations.map(normalizeChatConversation).filter(Boolean).sort((a,b)=>b.updatedAt-a.updatedAt).slice(0,MAX_CHAT_HISTORY_CONVERSATIONS);
      const activeId=conversations.some(item=>item.id===parsed.activeId)?parsed.activeId:(conversations[0]?.id||"");
      return {version:1,activeId,model:typeof parsed.model==="string"?parsed.model:"",conversations};
    }
  }catch{}
  // Migrate the previous single-chat sessionStorage state without discarding the existing conversation.
  const legacy=loadChatState();
  const migrated=legacy.messages.length?createChatConversation(legacy.model,legacy.messages):null;
  const history={version:1,activeId:migrated?.id||"",model:legacy.model||"",conversations:migrated?[migrated]:[]};
  if(migrated){try{localStorage.setItem(CHAT_HISTORY_KEY,JSON.stringify(history));}catch{}}
  return history;
}
export function saveChatHistory(history,activeId){
  let conversations=history.conversations.filter(item=>item&&item.messages&&item.messages.length).sort((a,b)=>b.updatedAt-a.updatedAt).slice(0,MAX_CHAT_HISTORY_CONVERSATIONS);
  history.activeId=activeId||history.activeId||"";
  while(true){
    try{
      localStorage.setItem(CHAT_HISTORY_KEY,JSON.stringify({version:1,activeId:history.activeId,model:history.model||"",conversations}));
      history.conversations=conversations;
      return true;
    }catch{
      const removable=conversations.filter(item=>item.id!==activeId).sort((a,b)=>a.updatedAt-b.updatedAt)[0];
      if(!removable)return false;
      conversations=conversations.filter(item=>item.id!==removable.id);
    }
  }
}
