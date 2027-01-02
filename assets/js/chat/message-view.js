// Renderização das mensagens.
import {lucideSvg} from "../core/icons.js";
import {normalizeChatAttachmentContext, normalizeChatAttachmentReferences} from "./conversations.js";
import {renderGeneratedFiles} from "./code-artifacts.js";
import {renderChatMessageContent} from "./markdown.js";
import {getChatSpeechText} from "./message-text.js";

export function installChatMessageView(chat){
  const {messagesNode,state,markdownRenderer}=chat;
  Object.assign(chat,{renderChatMessageAttachments,renderMessages});

  function formatChatAttachmentSize(bytes){
    const size=Math.max(0,Number(bytes)||0);
    if(size<1024)return size.toLocaleString("pt-BR")+" bytes";
    if(size<1024*1024)return (size/1024).toLocaleString("pt-BR",{maximumFractionDigits:1})+" KiB";
    return (size/(1024*1024)).toLocaleString("pt-BR",{maximumFractionDigits:2})+" MiB";
  }
  function renderChatMessageAttachments(target,message){
    if(!target||!message)return;
    target.querySelector(".chat-message-attachments")?.remove();
    const attachments=normalizeChatAttachmentReferences(message.attachments);
    if(!attachments.length)return;
    const context=normalizeChatAttachmentContext(message.attachmentContext);
    const section=document.createElement("section");
    section.className="chat-message-attachments";
    section.setAttribute("aria-label","Arquivos anexados à mensagem");
    const heading=document.createElement("div");
    heading.className="chat-message-attachments-heading";
    heading.textContent=attachments.length===1?"Arquivo anexado":"Arquivos anexados";
    section.appendChild(heading);
    for(const item of attachments){
      const extension=item.filename.split(".").pop().toLowerCase();
      const codeFile=new Set(["html","htm","css","scss","js","mjs","cjs","ts","tsx","jsx","py","rs","sh","bash","sql","json","xml","yaml","yml","toml","c","h","cc","cpp","hpp","java","go","rb","php","swift","kt","kts"]).has(extension);
      const source=context?.sources.find(candidate=>
        (candidate.attachmentId&&candidate.attachmentId===item.id)||
        candidate.filename.toLowerCase()===item.filename.toLowerCase()
      )||null;
      const card=document.createElement("article");
      card.className="chat-message-attachment-card";
      const top=document.createElement("div");
      top.className="chat-message-attachment-top";
      const icon=document.createElement("span");
      icon.className="chat-message-attachment-icon";
      icon.innerHTML=lucideSvg(codeFile?"file-code":"file");
      const meta=document.createElement("div");
      meta.className="chat-message-attachment-meta";
      const name=document.createElement("strong");
      name.className="chat-message-attachment-name";
      name.textContent=item.filename;
      const fileInfo=document.createElement("span");
      fileInfo.className="chat-message-attachment-size";
      fileInfo.textContent=formatChatAttachmentSize(item.sizeBytes);
      meta.append(name,fileInfo);
      const state=document.createElement("span");
      state.className="chat-message-attachment-state";
      state.textContent="Anexado";
      top.append(icon,meta,state);
      card.appendChild(top);
      const integrity=document.createElement("div");
      integrity.className="chat-message-attachment-integrity";
      integrity.textContent="SHA-256 · "+item.sha256.slice(0,16)+"…";
      card.appendChild(integrity);
      const details=document.createElement("details");
      details.className="chat-message-attachment-provenance";
      const summary=document.createElement("summary");
      summary.textContent=source?"Ver proveniência":"Ver integridade do arquivo";
      const body=document.createElement("div");
      body.className="chat-message-attachment-provenance-body";
      const addRow=(label,value,code=false)=>{
        if(value===null||value===undefined||value==="")return;
        const row=document.createElement("div");
        row.className="chat-message-attachment-provenance-row";
        const key=document.createElement("span");key.textContent=label;
        const val=code?document.createElement("code"):document.createElement("strong");
        val.textContent=String(value);
        row.append(key,val);body.appendChild(row);
      };
      if(source){
        addRow("Cobertura",source.coverage==="selected_segments"?"Segmentos selecionados":"Arquivo integral");
        addRow("Processador",source.processor);
        addRow("Modo",context.mode==="deep_inspection"?"Deep Inspection":"Full Context");
        if(source.locator){
          const locator=source.locator;
          const range=Number.isFinite(locator.startByte)&&Number.isFinite(locator.endByte)
            ?" · bytes "+locator.startByte.toLocaleString("pt-BR")+"–"+locator.endByte.toLocaleString("pt-BR"):"";
          addRow("Localizador",(locator.kind||"origem integral")+range);
        }else if(source.segments.length){
          addRow("Localizadores",source.segments.length+" segmentos recuperados");
        }
        if(source.indexCoverage)addRow("Índice",source.indexCoverage==="full_source_indexed"?"Original indexado integralmente":source.indexCoverage);
        if(context.mode==="deep_inspection"){
          addRow("Bytes indexados",formatChatAttachmentSize(source.indexedBytes||context.indexedBytes));
          addRow("Bytes recuperados",formatChatAttachmentSize(context.retrievedBytes));
          addRow("Segmentos recuperados",context.retrievedSegments);
        }
        if(context.contextWindowTokens){
          addRow("Orçamento de contexto",context.estimatedTotalWithReserve.toLocaleString("pt-BR")+
            " / "+context.contextWindowTokens.toLocaleString("pt-BR")+" tokens");
        }
      }else addRow("Proveniência","O Agent não retornou detalhes de processamento.");
      addRow("SHA-256",item.sha256,true);
      details.append(summary,body);card.appendChild(details);section.appendChild(card);
    }
    target.appendChild(section);
  }

  function renderMessages(){
    messagesNode.replaceChildren();
    if(!state.messages.length){
      chat.setRuntimeArtifact(null,[]);
      const welcome=document.createElement("div");
      welcome.className="chat-welcome";
      welcome.innerHTML='<span class="chat-welcome-icon">'+lucideSvg("message-circle")+'</span><h2>Comece uma conversa</h2><p>Escolha um modelo local e envie sua primeira mensagem.</p>';
      messagesNode.appendChild(welcome);
      return;
    }

    const latestMessageIndex=state.messages.length-1;
    for(let messageIndex=0;messageIndex<state.messages.length;messageIndex++){
      const item=state.messages[messageIndex];
      const article=document.createElement("article");
      article.className="chat-message "+item.role;
      if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length)article.classList.add("chat-message-generated-files");
      if(item.role==="assistant"&&item.image)article.classList.add("chat-message-generated-image");

      const header=document.createElement("header");
      header.className="chat-message-header";
      const meta=document.createElement("div");
      meta.className="chat-message-meta";
      meta.textContent=item.role==="user"?"Você":(item.model||state.model||"Modelo local");
      header.appendChild(meta);

      const isLatestAssistantResponse=messageIndex===latestMessageIndex&&
        item.role==="assistant"&&!item.image&&typeof item.content==="string"&&item.content.trim().length>0;
      if(isLatestAssistantResponse)header.appendChild(chat.createAvatarConversationAction());
      article.appendChild(header);

      const bubble=document.createElement("div");
      bubble.className="chat-bubble";
      if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length){
        renderGeneratedFiles(bubble,item.files,item.summary||item.content);
      }else{
        renderChatMessageContent(bubble,item.content,markdownRenderer,item.role==="assistant");
        if(item.role==="assistant"&&item.image)chat.renderGeneratedChatImage(bubble,item.image,item.model||"");
      }
      article.appendChild(bubble);
      if(item.role==="user")renderChatMessageAttachments(article,item);

      const context=document.createElement("div");
      context.className="chat-message-context";
      if(item.role==="assistant"&&Array.isArray(item.activity)&&item.activity.length){
        const activity=document.createElement("section");
        activity.className="chat-cognitive-panel chat-cognitive-history";
        const details=document.createElement("details");
        const summary=document.createElement("summary");
        const heading=document.createElement("span");
        heading.className="chat-cognitive-heading";
        heading.textContent="Atividade do modelo";
        const activityState=document.createElement("span");
        activityState.className="chat-cognitive-state";
        activityState.textContent="Histórico";
        summary.append(heading,activityState);
        const list=document.createElement("ol");
        list.className="chat-cognitive-steps";
        item.activity.forEach(step=>{
          const li=document.createElement("li");
          li.className="chat-cognitive-step is-"+step.kind;
          const strong=document.createElement("strong");
          strong.textContent=step.label;
          li.appendChild(strong);
          if(step.detail){
            const span=document.createElement("span");
            span.textContent=step.detail;
            li.appendChild(span);
          }
          list.appendChild(li);
        });
        details.append(summary,list);
        activity.appendChild(details);
        context.appendChild(activity);
      }
      if(item.role==="assistant"&&typeof item.thinking==="string"&&item.thinking.trim()){
        const details=document.createElement("details");
        details.className="chat-thinking-details";
        const summary=document.createElement("summary");
        summary.textContent="Raciocínio do modelo";
        const reasoning=document.createElement("div");
        reasoning.className="chat-thinking-content";
        reasoning.textContent=item.thinking;
        details.append(summary,reasoning);
        context.appendChild(details);
      }
      if(context.childElementCount)article.appendChild(context);

      if(item.role==="assistant"&&item.validation){
        const validation=document.createElement("div");
        validation.className="chat-validation-note "+(item.validation.status==="failed"?"is-error":item.validation.status==="passed_with_warnings"?"is-warning":"is-ok");
        const findings=(item.validation.files||[]).flatMap(file=>(file.findings||[]).map(finding=>file.filename+": "+finding.code));
        validation.textContent=(item.validation.status==="failed"?"Validação estática: erros encontrados":item.validation.status==="passed_with_warnings"?"Validação estática: pontos de atenção":"Validação estática: verificações aprovadas")+
          (findings.length?" · "+findings.slice(0,6).join(" | "):"")+
          " · A validação estática não substitui testes funcionais.";
        article.appendChild(validation);
      }

      const footer=document.createElement("div");
      footer.className="chat-message-footer";
      let hasFooterContent=false;
      if(item.role==="assistant"&&getChatSpeechText(item)){
        const speechButton=document.createElement("button");
        speechButton.type="button";
        speechButton.className="chat-speech-button";
        speechButton.textContent="🔊 Ouvir";
        speechButton.setAttribute("aria-label","Ouvir resposta");
        speechButton.addEventListener("click",()=>chat.playSpeech({...item,content:getChatSpeechText(item)},speechButton));
        footer.appendChild(speechButton);
        hasFooterContent=true;
      }
      const metricParts=[];
      if(Number.isFinite(item.observed_output_tokens_per_second)&&item.observed_output_tokens_per_second>0){
        metricParts.push(item.observed_output_tokens_per_second.toLocaleString("pt-BR",{maximumFractionDigits:1})+" tokens/s");
      }
      const gpuPlacement=item.performance&&item.performance.gpu_placement;
      if(metricParts.length){
        const metrics=document.createElement("div");
        metrics.className="chat-message-metrics";
        metrics.textContent=metricParts.join(" · ");
        if(gpuPlacement&&gpuPlacement.available===true
          &&Number.isFinite(gpuPlacement.gpu_offload_percent)){
          const residency="Residência VRAM "+gpuPlacement.gpu_offload_percent.toLocaleString("pt-BR",{maximumFractionDigits:1})+
            "% · Memória host "+Number(gpuPlacement.host_resident_percent||0).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%";
          metrics.title=residency;
          metrics.setAttribute("aria-label",metrics.textContent+" · "+residency);
        }else if(gpuPlacement&&gpuPlacement.available===false){
          const residency=gpuPlacement.reason==="model_not_resident"
            ?"Residência VRAM não confirmada: o modelo já não consta como residente após a resposta."
            :"Residência VRAM não confirmada: o Ollama não forneceu dados de posicionamento verificáveis.";
          metrics.title=residency;
          metrics.setAttribute("aria-label",metrics.textContent+" · "+residency);
        }
        footer.appendChild(metrics);
        hasFooterContent=true;
      }
      if(hasFooterContent)article.appendChild(footer);
      messagesNode.appendChild(article);
    }
    chat.scrollChatToLatest(true);
  }
}
