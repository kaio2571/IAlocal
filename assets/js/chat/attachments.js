// Anexos: seleção, upload em blocos e remoção.
import {
  CHAT_ATTACHMENTS_DELETE_URL,
  CHAT_ATTACHMENTS_INGEST_URL,
  CHAT_CONTEXT_FORGET_URL,
  CHAT_UPLOADS_URL,
  CHAT_UPLOAD_INIT_URL
} from "../core/config.js";
import {getChatConversationAttachmentReferences, normalizeChatAttachmentReferences} from "./conversations.js";

export function installChatAttachments(chat){
  const {attachmentList,state}=chat;
  Object.assign(chat,{renderChatAttachments,uploadStagedAttachments,forgetConversationContext,
    deleteConversationAttachments});
  async function fileToBase64(file){
    const bytes=new Uint8Array(await file.arrayBuffer());
    let binary="";
    for(let offset=0;offset<bytes.length;offset+=0x8000){
      binary+=String.fromCharCode(...bytes.subarray(offset,Math.min(offset+0x8000,bytes.length)));
    }
    return btoa(binary);
  }
  function renderChatAttachments(){
    if(!attachmentList)return;
    attachmentList.replaceChildren();
    const stored=normalizeChatAttachmentReferences(chat.activeConversation.attachments);
    for(const item of stored){
      const chip=document.createElement("span");
      chip.className="chat-attachment-chip is-stored";
      const name=document.createElement("span");name.className="chat-attachment-name";name.textContent=item.filename;
      const stateLabel=document.createElement("small");stateLabel.textContent="Pronto para enviar";stateLabel.title="Este arquivo já está salvo no Agent e será incluído no contexto quando você enviar a próxima mensagem.";
      const remove=document.createElement("button");remove.type="button";remove.className="chat-attachment-remove";
      remove.textContent="×";remove.setAttribute("aria-label","Remover anexo "+item.filename);remove.disabled=chat.busy;
      remove.addEventListener("click",()=>removeStoredAttachment(item.id));
      chip.append(name,stateLabel,remove);attachmentList.appendChild(chip);
    }
    for(const item of chat.stagedAttachments){
      const chip=document.createElement("span");chip.className="chat-attachment-chip";
      const name=document.createElement("span");name.className="chat-attachment-name";name.textContent=item.name;
      const size=document.createElement("small");size.textContent=(item.size/1024).toLocaleString("pt-BR",{maximumFractionDigits:0})+" KiB · aguardando envio";
      const remove=document.createElement("button");remove.type="button";remove.className="chat-attachment-remove";
      remove.textContent="×";remove.setAttribute("aria-label","Remover arquivo "+item.name);remove.disabled=chat.busy;
      remove.addEventListener("click",()=>{void cancelPendingUpload(item);chat.stagedAttachments=chat.stagedAttachments.filter(file=>file.key!==item.key);renderChatAttachments();chat.updateSendState();});
      chip.append(name,size,remove);attachmentList.appendChild(chip);
    }
    attachmentList.hidden=stored.length===0&&chat.stagedAttachments.length===0;
  }
  async function uploadStagedAttachmentsLegacy(files){
    if(!files.length)return [];
    const encoded=[];
    for(const file of files){
      encoded.push({filename:file.name,content_base64:await fileToBase64(file)});
    }
    const body=JSON.stringify({conversation_id:chat.activeConversation.id,files:encoded});
    if(new TextEncoder().encode(body).length>12*1024*1024)throw new Error("O lote legado excede 12 MiB. Atualize o Agent para habilitar upload binário retomável.");
    const response=await fetch(CHAT_ATTACHMENTS_INGEST_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",signal:chat.generationController?.signal,body
    });
    let result={};try{result=await response.json();}catch{}
    if(!response.ok){
      const errors={
        invalid_base64:"Um arquivo chegou em formato inválido.",
        invalid_text_encoding:"O arquivo precisa usar codificação UTF-8.",
        binary_content_not_supported:"O MVP aceita somente arquivos de texto.",
        invalid_office_container:"O arquivo DOCX/XLSX não contém um pacote Office ZIP válido.",
        file_type_not_allowed:"Este formato ainda não está habilitado para anexos.",
        file_too_large:"Um arquivo excede o limite legado de 8 MiB.",
        conversation_attachment_limit_reached:"Esta conversa já atingiu o limite de 10 anexos.",
        invalid_filename:"Um nome de arquivo não é permitido.",
        invalid_conversation_id:"A conversa atual tem um identificador inválido."
      };
      throw new Error(errors[result.error]||result.error||("Falha ao enviar anexos (HTTP "+response.status+")."));
    }
    if(!Array.isArray(result.attachments)||result.attachments.length!==files.length)throw new Error("O agente não confirmou todos os anexos.");
    return result.attachments.map(item=>({
      id:item.attachment_id,filename:item.original_name,sizeBytes:item.size_bytes,
      sha256:item.sha256,expiresAt:item.expires_at
    }));
  }
  function uploadSessionStorageKey(file){
    return "ialocal.chat.upload.v1:"+chat.activeConversation.id+":"+file.name+":"+file.size+":"+Number(file.lastModified||0);
  }
  async function cancelPendingUpload(file){
    if(!chat.binaryUploadReady)return;
    const storageKey=uploadSessionStorageKey(file);
    let previous=null;
    try{previous=JSON.parse(localStorage.getItem(storageKey)||"null");}catch{}
    const uploadId=String(previous?.upload_id||"");
    if(!/^[a-f0-9]{32}$/.test(uploadId))return;
    const conversationId=chat.activeConversation.id;
    try{
      const cancelled=await fetch(CHAT_UPLOADS_URL+"/"+uploadId+"/cancel",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:conversationId})
      });
      if(cancelled.status===409){
        const status=await fetch(CHAT_UPLOADS_URL+"/"+uploadId+"?conversation_id="+encodeURIComponent(conversationId),{
          method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
        });
        if(status.ok){
          const result=await status.json();
          if(result.status==="completed"&&result.attachment?.attachment_id){
            await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
              method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
              headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
              targetAddressSpace:"loopback",
              body:JSON.stringify({conversation_id:conversationId,attachment_ids:[result.attachment.attachment_id]})
            });
          }
        }
      }
    }catch{}
    try{localStorage.removeItem(storageKey);}catch{}
  }
  async function uploadChunkSha256(buffer){
    const digest=await crypto.subtle.digest("SHA-256",buffer);
    return Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,"0")).join("");
  }
  async function createBinaryUploadSession(file,conversationId,storageKey){
    const response=await fetch(CHAT_UPLOAD_INIT_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",signal:chat.generationController?.signal,
      body:JSON.stringify({conversation_id:conversationId,filename:file.name,size_bytes:file.size})
    });
    const session=await readUploadJson(response);
    try{localStorage.setItem(storageKey,JSON.stringify({upload_id:session.upload_id}));}catch{}
    return session;
  }
  async function uploadSessionMatchesFile(session,file,conversationId){
    const received=Array.isArray(session.received_chunks)?session.received_chunks:[];
    const hashes=session.received_chunk_hashes&&typeof session.received_chunk_hashes==="object"
      ?session.received_chunk_hashes:{};
    for(const chunkIndex of received){
      const expected=hashes[String(chunkIndex)];
      if(typeof expected!=="string"||!/^[a-f0-9]{64}$/.test(expected))return false;
      const start=chunkIndex*session.chunk_size;
      const end=Math.min(file.size,start+session.chunk_size);
      if(start<0||end<=start||end>file.size)return false;
      const buffer=await file.slice(start,end).arrayBuffer();
      if(await uploadChunkSha256(buffer)!==expected)return false;
    }
    return true;
  }
  async function restartMismatchedUploadSession(session,file,conversationId,storageKey){
    if(session.status==="uploading"){
      const response=await fetch(CHAT_UPLOADS_URL+"/"+session.upload_id+"/cancel",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({conversation_id:conversationId})
      });
      await readUploadJson(response);
    }else if(session.status==="finalizing"){
      const response=await fetch(CHAT_UPLOADS_URL+"/"+session.upload_id+"/complete",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({conversation_id:conversationId})
      });
      const finalized=await readUploadJson(response);
      const id=finalized.attachment?.attachment_id;
      if(id&&!chat.activeConversation.attachments.some(item=>item.id===id)){
        const deleted=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",
          body:JSON.stringify({conversation_id:conversationId,attachment_ids:[id]})
        });
        if(!deleted.ok)throw new Error("Não foi possível descartar o upload anterior divergente.");
      }
    }else if(session.status==="completed"&&session.attachment?.attachment_id){
      const id=session.attachment.attachment_id;
      if(!chat.activeConversation.attachments.some(item=>item.id===id)){
        const deleted=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",
          body:JSON.stringify({conversation_id:conversationId,attachment_ids:[id]})
        });
        if(!deleted.ok)throw new Error("Não foi possível descartar o upload anterior divergente.");
      }
    }
    try{localStorage.removeItem(storageKey);}catch{}
    return createBinaryUploadSession(file,conversationId,storageKey);
  }
  async function readUploadJson(response){
    let result={};try{result=await response.json();}catch{}
    if(!response.ok){
      const errors={
        file_too_large:"O arquivo excede o limite de 100 MiB.",
        conversation_storage_limit_reached:"A conversa atingiu o limite de armazenamento de 250 MiB.",
        conversation_attachment_limit_reached:"Esta conversa já atingiu o limite de 10 anexos.",
        insufficient_storage:"O volume de armazenamento não tem espaço livre suficiente para iniciar este upload.",
        invalid_upload_chunk_size:"O fragmento enviado tem tamanho inválido.",
        chunk_checksum_mismatch:"A integridade de um fragmento falhou. Tente enviar novamente.",
        upload_chunk_integrity_mismatch:"Um fragmento armazenado não passou na verificação de integridade.",
        invalid_text_encoding:"O arquivo precisa usar codificação UTF-8.",
        invalid_office_container:"O arquivo DOCX/XLSX não contém um pacote Office ZIP válido.",
        binary_content_not_supported:"Este caminho aceita somente arquivos textuais UTF-8 ou documentos Office suportados.",
        file_type_not_allowed:"Este formato ainda não está habilitado para anexos.",
        upload_expired:"A sessão de upload expirou. Selecione o arquivo novamente.",
        upload_not_found:"A sessão de upload não foi encontrada para esta conversa."
      };
      throw new Error(errors[result.error]||result.error||("HTTP "+response.status));
    }
    return result;
  }
  async function uploadStagedAttachments(files){
    if(!files.length)return [];
    if(!chat.binaryUploadReady)return uploadStagedAttachmentsLegacy(files);
    const uploaded=[];
    const conversationId=chat.activeConversation.id;
    for(const file of files){
      const storageKey=uploadSessionStorageKey(file);
      let session=null;
      try{
        const previous=JSON.parse(localStorage.getItem(storageKey)||"null");
        if(previous&&/^[a-f0-9]{32}$/.test(String(previous.upload_id||""))){
          const statusUrl=CHAT_UPLOADS_URL+"/"+previous.upload_id+"?conversation_id="+encodeURIComponent(conversationId);
          const previousResponse=await fetch(statusUrl,{
            method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback",
            signal:chat.generationController?.signal
          });
          if(previousResponse.ok)session=await previousResponse.json();
          else localStorage.removeItem(storageKey);
        }
      }catch(error){
        if(error.name==="AbortError")throw error;
        session=null;
      }
      if(!session)session=await createBinaryUploadSession(file,conversationId,storageKey);
      if(!session.upload_id||!Number.isInteger(session.chunk_size)||!Number.isInteger(session.total_chunks)){
        throw new Error("O Agent retornou um manifesto de upload inválido.");
      }
      if(!await uploadSessionMatchesFile(session,file,conversationId)){
        chat.setNotice("O arquivo selecionado difere do upload anterior. Reiniciando a sessão para preservar a integridade…");
        session=await restartMismatchedUploadSession(session,file,conversationId,storageKey);
        if(!session.upload_id||!Number.isInteger(session.chunk_size)||!Number.isInteger(session.total_chunks)){
          throw new Error("O Agent não conseguiu reiniciar a sessão de upload.");
        }
      }
      if(session.status==="completed"&&session.attachment){
        uploaded.push({
          id:session.attachment.attachment_id,filename:session.attachment.original_name,
          sizeBytes:session.attachment.size_bytes,sha256:session.attachment.sha256,
          expiresAt:session.attachment.expires_at
        });
        continue;
      }
      const missing=Array.isArray(session.missing_chunks)
        ?session.missing_chunks.slice()
        :Array.from({length:session.total_chunks},(_,index)=>index);
      let completedBytes=Number(session.received_bytes)||0;
      const pending=missing.slice();
      let next=0,workerFailure=null;
      async function transferWorker(){
        while(next<pending.length&&!workerFailure){
          const chunkIndex=pending[next++];
          const start=chunkIndex*session.chunk_size;
          const end=Math.min(file.size,start+session.chunk_size);
          const buffer=await file.slice(start,end).arrayBuffer();
          const checksum=await uploadChunkSha256(buffer);
          const chunkUrl=CHAT_UPLOADS_URL+"/"+session.upload_id+"/chunks/"+chunkIndex+
            "?conversation_id="+encodeURIComponent(conversationId);
          const response=await fetch(chunkUrl,{
            method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{
              "X-IAlocal-Client":"web-v1",
              "Content-Type":"application/octet-stream",
              "X-IAlocal-Chunk-SHA256":checksum
            },
            targetAddressSpace:"loopback",signal:chat.generationController?.signal,body:buffer
          });
          const result=await readUploadJson(response);
          completedBytes=Math.min(file.size,completedBytes+(end-start));
          const percent=Math.min(100,completedBytes/file.size*100);
          chat.setNotice("Enviando "+file.name+" · "+percent.toFixed(1)+"% · "+
            (completedBytes/1024/1024).toFixed(1)+" / "+(file.size/1024/1024).toFixed(1)+" MiB");
          chat.updateCognitiveProgress("Upload binário",file.name+" · "+percent.toFixed(1)+"% transferido.");
        }
      }
      const workers=Array.from({length:Math.min(2,pending.length)},async()=>{
        try{await transferWorker();}catch(error){workerFailure=workerFailure||error;}
      });
      await Promise.all(workers);
      if(workerFailure)throw workerFailure;
      chat.setNotice("Verificando integridade e finalizando "+file.name+"…");
      const completeResponse=await fetch(CHAT_UPLOADS_URL+"/"+session.upload_id+"/complete",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",signal:chat.generationController?.signal,
        body:JSON.stringify({conversation_id:conversationId})
      });
      const completed=await readUploadJson(completeResponse);
      if(!completed.attachment)throw new Error("O Agent não confirmou a publicação do anexo.");
      uploaded.push({
        id:completed.attachment.attachment_id,filename:completed.attachment.original_name,
        sizeBytes:completed.attachment.size_bytes,sha256:completed.attachment.sha256,
        expiresAt:completed.attachment.expires_at
      });
    }
    for(const file of files){
      try{localStorage.removeItem(uploadSessionStorageKey(file));}catch{}
    }
    return uploaded;
  }
  async function removeStoredAttachment(attachmentId){
    if(chat.busy)return;
    const existing=chat.activeConversation.attachments.find(item=>item.id===attachmentId);
    if(!existing)return;
    try{
      const response=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:chat.activeConversation.id,attachment_ids:[attachmentId]})
      });
      let result={};try{result=await response.json();}catch{}
      if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
      chat.activeConversation.attachments=chat.activeConversation.attachments.filter(item=>item.id!==attachmentId);
      chat.saveChatState(state);renderChatAttachments();chat.updateSendState();
      chat.setNotice("Anexo removido desta conversa e do armazenamento local.");
    }catch(error){
      chat.setNotice("Não foi possível remover o anexo: "+(error.message||"erro de conexão")+". Ele continua vinculado à conversa.");
    }
  }
  async function forgetConversationContext(conversation){
    try{
      const response=await fetch(CHAT_CONTEXT_FORGET_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:conversation.id})
      });
      const result=await response.json().catch(()=>null);
      if(!response.ok||result?.success!==true)throw new Error(result?.error||("HTTP "+response.status));
      return true;
    }catch(error){
      console.warn("IAlocal: não foi possível apagar a memória contextual desta conversa.",error);
      return false;
    }
  }
  async function deleteConversationAttachments(conversation){
    const references=getChatConversationAttachmentReferences(conversation);
    if(!references.length)return true;
    try{
      const response=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:conversation.id,attachment_ids:references.map(item=>item.id)})
      });
      const result=await response.json().catch(()=>null);
      if(!response.ok)throw new Error(result?.error||"HTTP "+response.status);
      const confirmedIds=new Set([
        ...(Array.isArray(result?.deleted_attachment_ids)?result.deleted_attachment_ids:[]),
        ...(Array.isArray(result?.already_absent_attachment_ids)?result.already_absent_attachment_ids:[])
      ]);
      if(!references.every(item=>confirmedIds.has(item.id))){
        throw new Error("Resposta do Agent não confirmou a exclusão de todos os anexos.");
      }
      return true;
    }catch(error){
      console.warn("IAlocal: não foi possível confirmar a exclusão dos anexos da conversa.",error);
      return false;
    }
  }
}
