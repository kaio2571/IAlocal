// Biblioteca de arquivos gerados em IndexedDB e sincronização entre abas.
import {GENERATED_LIBRARY_DB, GENERATED_LIBRARY_STORE} from "../core/config.js";
import {isChatFileCreationRequest} from "../chat/intent.js";
import {loadChatHistory, saveChatHistory} from "../chat/conversations.js";
import {
  extractChatArtifactSummary,
  extractChatCodeArtifacts,
  sanitizeChatFilename
} from "../chat/code-artifacts.js";

function generatedFileHash(value){
  let hash=2166136261;
  for(let i=0;i<value.length;i++){hash^=value.charCodeAt(i);hash=Math.imul(hash,16777619);}
  return (hash>>>0).toString(16).padStart(8,"0");
}
function generatedLibraryTombstoneId(id){
  return "__ialocal_deleted_generated_file__:"+String(id||"");
}
function openGeneratedLibrary(){
  return new Promise((resolve,reject)=>{
    if(!("indexedDB" in window)){reject(new Error("Este navegador não oferece armazenamento persistente IndexedDB."));return;}
    const request=indexedDB.open(GENERATED_LIBRARY_DB,1);
    request.onupgradeneeded=()=>{
      const db=request.result;
      if(!db.objectStoreNames.contains(GENERATED_LIBRARY_STORE)){
        const store=db.createObjectStore(GENERATED_LIBRARY_STORE,{keyPath:"id"});
        store.createIndex("createdAt","createdAt",{unique:false});
      }
    };
    request.onsuccess=()=>resolve(request.result);
    request.onerror=()=>reject(request.error||new Error("Não foi possível abrir a biblioteca local."));
    request.onblocked=()=>reject(new Error("A biblioteca está sendo atualizada em outra aba. Feche abas antigas do IAlocal e tente novamente."));
  });
}
const GENERATED_LIBRARY_SYNC_CHANNEL_NAME="ialocal.generated-library.sync.v1";
const GENERATED_LIBRARY_SYNC_STORAGE_KEY="ialocal.generated-library.sync.v1";
let generatedLibrarySyncChannel=null;
function getGeneratedLibrarySyncChannel(){
  if(typeof BroadcastChannel!=="function")return null;
  if(!generatedLibrarySyncChannel){
    try{generatedLibrarySyncChannel=new BroadcastChannel(GENERATED_LIBRARY_SYNC_CHANNEL_NAME);}
    catch{generatedLibrarySyncChannel=null;}
  }
  return generatedLibrarySyncChannel;
}
function notifyGeneratedLibraryChanged(reason="updated"){
  const message={type:"changed",reason:String(reason||"updated").slice(0,32),at:Date.now(),nonce:Math.random().toString(36).slice(2)};
  const channel=getGeneratedLibrarySyncChannel();
  if(channel){
    try{channel.postMessage(message);return true;}catch{}
  }
  try{window.localStorage.setItem(GENERATED_LIBRARY_SYNC_STORAGE_KEY,JSON.stringify(message));return true;}
  catch{return false;}
}
export function subscribeGeneratedLibraryChanges(listener){
  if(typeof listener!=="function")return ()=>{};
  const channel=getGeneratedLibrarySyncChannel();
  const onMessage=event=>{if(event?.data?.type==="changed")listener(event.data);};
  const onStorage=event=>{
    if(event.key!==GENERATED_LIBRARY_SYNC_STORAGE_KEY||!event.newValue)return;
    try{const message=JSON.parse(event.newValue);if(message?.type==="changed")listener(message);}catch{}
  };
  if(channel)channel.addEventListener("message",onMessage);
  else window.addEventListener("storage",onStorage);
  return ()=>{
    if(channel)channel.removeEventListener("message",onMessage);
    else window.removeEventListener("storage",onStorage);
  };
}
export async function saveGeneratedFilesToLibrary(files,conversation,createdAt=Date.now(),revisionMetadata={},options={}){
  if(!Array.isArray(files)||!files.length)return 0;
  const preserveDeleted=options?.preserveDeleted===true;
  const generationTime=Number(createdAt)>0?Number(createdAt):Date.now();
  const db=await openGeneratedLibrary();
  let savedCount=0;
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readwrite"),store=tx.objectStore(GENERATED_LIBRARY_STORE);
    files.slice(0,12).forEach((file,index)=>{
      if(!file||typeof file.filename!=="string"||typeof file.content!=="string"||!file.content.trim())return;
      const filename=sanitizeChatFilename(file.filename,"txt",index),content=String(file.content);
      const id=[conversation?.id||"conversation",generationTime,index,generatedFileHash(filename+"|"+content)].join(":");
      const tombstoneId=generatedLibraryTombstoneId(id);
      const record={
        id,filename,language:String(file.language||filename.split(".").pop()||"text"),content,
        conversationId:conversation?.id||"",conversationTitle:conversation?.title||"Conversa sem título",
        model:conversation?.model||"",createdAt:generationTime,
        ...(file.edit?.mode==="surgical"?{edit:{...file.edit}}:{}),
        ...(typeof revisionMetadata.snapshotId==="string"?{snapshotId:revisionMetadata.snapshotId}:{})
      };
      const tombstoneRequest=store.get(tombstoneId);
      tombstoneRequest.onsuccess=()=>{
        if(preserveDeleted&&tombstoneRequest.result)return;
        const existingRequest=store.get(id);
        existingRequest.onsuccess=()=>{
          const existing=existingRequest.result;
          const unchanged=existing
            &&existing.filename===record.filename
            &&existing.language===record.language
            &&existing.content===record.content
            &&existing.conversationId===record.conversationId
            &&existing.conversationTitle===record.conversationTitle
            &&existing.model===record.model
            &&existing.createdAt===record.createdAt
            &&existing.snapshotId===record.snapshotId
            &&JSON.stringify(existing.edit||null)===JSON.stringify(record.edit||null);
          if(!unchanged){store.put(record);savedCount++;}
          if(!preserveDeleted)store.delete(tombstoneId);
        };
      };
    });
    await new Promise((resolve,reject)=>{
      tx.oncomplete=resolve;
      tx.onerror=()=>reject(tx.error||new Error("Falha ao salvar os arquivos na Biblioteca."));
      tx.onabort=()=>reject(tx.error||new Error("A gravação dos arquivos foi cancelada."));
    });
    if(savedCount)notifyGeneratedLibraryChanged("saved");
    return savedCount;
  }finally{db.close();}
}
export async function listGeneratedLibraryFiles(){
  const db=await openGeneratedLibrary();
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readonly");
    return await new Promise((resolve,reject)=>{
      const request=tx.objectStore(GENERATED_LIBRARY_STORE).getAll();
      request.onsuccess=()=>resolve((request.result||[]).filter(file=>!file?.libraryTombstone).sort((a,b)=>(b.createdAt||0)-(a.createdAt||0)));
      request.onerror=()=>reject(request.error);
    });
  }finally{db.close();}
}
export async function deleteGeneratedLibraryFile(id){
  const db=await openGeneratedLibrary();
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readwrite"),store=tx.objectStore(GENERATED_LIBRARY_STORE);
    store.put({id:generatedLibraryTombstoneId(id),libraryTombstone:true,fileId:String(id),deletedAt:Date.now()});
    store.delete(id);
    await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});
    notifyGeneratedLibraryChanged("deleted");
  }finally{db.close();}
}
export async function clearGeneratedLibrary(){
  const db=await openGeneratedLibrary();
  let deletedCount=0;
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readwrite"),store=tx.objectStore(GENERATED_LIBRARY_STORE);
    const request=store.getAll();
    request.onsuccess=()=>{
      for(const file of request.result||[]){
        if(!file||file.libraryTombstone)continue;
        store.put({id:generatedLibraryTombstoneId(file.id),libraryTombstone:true,fileId:String(file.id),deletedAt:Date.now()});
        store.delete(file.id);
        deletedCount++;
      }
    };
    await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});
    if(deletedCount)notifyGeneratedLibraryChanged("cleared");
  }finally{db.close();}
}
export async function migrateChatFilesToLibrary(){
  const history=loadChatHistory();let imported=0,historyChanged=false;
  for(const conversation of history.conversations){
    const messages=conversation.messages;
    for(let index=0;index<messages.length;index++){
      const message=messages[index];
      if(message.role!=="assistant")continue;
      if(!Array.isArray(message.files)||!message.files.length){
        const previousUser=messages.slice(0,index).reverse().find(item=>item.role==="user");
        const generatedIntent=message.artifactIntent===true
          ||!!(previousUser&&isChatFileCreationRequest(previousUser.content,messages.slice(0,index)));
        if(generatedIntent&&typeof message.content==="string"){
          const recoveredFiles=extractChatCodeArtifacts(message.content);
          if(recoveredFiles.length){
            message.artifactIntent=true;
            message.files=recoveredFiles;
            message.summary=extractChatArtifactSummary(message.content)||recoveredFiles.length+" arquivo(s) recuperado(s) desta conversa.";
            message.content=message.summary;
            historyChanged=true;
          }
        }
      }
      if(Array.isArray(message.files)&&message.files.length){
        if(!Number(message.generatedAt)){
          message.generatedAt=(Number(conversation.createdAt)||1)+index+1;
          historyChanged=true;
        }
        imported+=await saveGeneratedFilesToLibrary(message.files,conversation,message.generatedAt,{}, {preserveDeleted:true});
      }
    }
  }
  if(historyChanged)saveChatHistory(history,history.activeId);
  return imported;
}
