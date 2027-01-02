// Histórico de conversas.
import {$} from "../core/dom.js";
import {
  createChatConversation,
  deriveChatTitle,
  normalizeChatAttachmentReferences,
  saveChatHistory,
  truncateChatTitle
} from "./conversations.js";

export function installChatHistoryView(chat){
  const {select,input,notice,chatHistory,state,historyButton,historyCount,historyView,historyList,
    historySearch,chatPanel,chatInfo}=chat;
  Object.assign(chat,{saveChatState,showConversationView,renderChatHistory});
  function updateConversationHeading(){
    const heading=$("pageHeading");
    if(heading)heading.textContent=chat.activeConversation.title||"Nova conversa";
    const description=$("pageDescription");
    if(description)description.textContent="Conversa local · histórico salvo neste navegador.";
    document.title="IAlocal — "+(chat.activeConversation.title||"Nova conversa");
  }
  function saveChatState(currentState){
    const firstUser=currentState.messages.find(item=>item.role==="user");
    chat.activeConversation.model=currentState.model||"";
    chat.activeConversation.messages=currentState.messages.slice(-40);
    chat.activeConversation.attachments=normalizeChatAttachmentReferences(chat.activeConversation.attachments);
    chat.activeConversation.imageEditReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(chat.pinnedChatImageReference)||null;
    if(firstUser&&(!chat.activeConversation.title||chat.activeConversation.title==="Nova conversa"))chat.activeConversation.title=deriveChatTitle(firstUser.content);
    else if(!firstUser)chat.activeConversation.title="Nova conversa";
    chat.activeConversation.updatedAt=Date.now();
    chatHistory.model=chat.activeConversation.model;
    chatHistory.conversations=chatHistory.conversations.filter(item=>item.id!==chat.activeConversation.id);
    if(chat.activeConversation.messages.length)chatHistory.conversations.push(chat.activeConversation);
    saveChatHistory(chatHistory,chat.activeConversation.id);
    if(historyCount)historyCount.textContent=String(chatHistory.conversations.length);
    updateConversationHeading();
    if(historyView&&!historyView.hidden)renderChatHistory();
  }
  function showConversationView(){
    if(historyView)historyView.hidden=true;
    if(chatPanel)chatPanel.hidden=false;
    if(chatInfo)chatInfo.hidden=false;
    if(notice)notice.hidden=false;
    if(historyButton){historyButton.setAttribute("aria-pressed","false");historyButton.classList.remove("is-active");}
    updateConversationHeading();
  }
  function showHistoryView(){
    if(chat.busy)return;
    chat.stopSpeech();
    saveChatState(state);
    renderChatHistory();
    if(historyView)historyView.hidden=false;
    if(chatPanel)chatPanel.hidden=true;
    if(chatInfo)chatInfo.hidden=true;
    if(notice)notice.hidden=true;
    if(historyButton){historyButton.setAttribute("aria-pressed","true");historyButton.classList.add("is-active");}
    const heading=$("pageHeading");
    if(heading)heading.textContent="Histórico de conversas";
    const description=$("pageDescription");
    if(description)description.textContent="Retome uma conversa anterior ou remova registros que não precisa mais.";
    document.title="IAlocal — Histórico";
  }
  function formatHistoryDate(timestamp){
    try{return new Intl.DateTimeFormat("pt-BR",{dateStyle:"short",timeStyle:"short"}).format(new Date(timestamp));}
    catch{return new Date(timestamp).toLocaleString("pt-BR");}
  }
  function renderChatHistory(){
    if(!historyList)return;
    const query=String(historySearch?.value||"").trim().toLocaleLowerCase("pt-BR");
    const ordered=chatHistory.conversations.slice().sort((a,b)=>b.updatedAt-a.updatedAt);
    if(historyCount)historyCount.textContent=String(ordered.length);
    historyList.replaceChildren();
    const visible=ordered.filter(item=>!query||(item.title+" "+item.messages.filter(message=>message.role==="user").slice(-5).map(message=>message.content.slice(0,500)).join(" ")).toLocaleLowerCase("pt-BR").includes(query));
    if(!visible.length){
      const empty=document.createElement("div");
      empty.className="chat-history-empty";
      empty.textContent=ordered.length?"Nenhuma conversa corresponde à busca.":"Suas conversas aparecerão aqui depois da primeira mensagem.";
      historyList.appendChild(empty);
      return;
    }
    visible.forEach(conversation=>{
      const row=document.createElement("article");
      row.className="chat-history-entry"+(conversation.id===chat.activeConversation.id?" is-current":"");
      const open=document.createElement("button");
      open.type="button";
      open.className="chat-history-open";
      open.addEventListener("click",()=>openConversation(conversation.id));
      const title=document.createElement("strong");
      title.className="chat-history-title";
      title.textContent=conversation.title;
      const lastUser=conversation.messages.slice().reverse().find(message=>message.role==="user");
      const preview=document.createElement("span");
      preview.className="chat-history-preview";
      preview.textContent=lastUser?truncateChatTitle(lastUser.content.replace(/\s+/g," ").trim(),140):"Conversa sem mensagem";
      const meta=document.createElement("span");
      meta.className="chat-history-meta";
      meta.textContent=formatHistoryDate(conversation.updatedAt)+" · "+conversation.messages.length+" mensagens"+(conversation.model?" · "+conversation.model:"");
      open.append(title,preview,meta);
      const remove=document.createElement("button");
      remove.type="button";
      remove.className="chat-history-delete";
      remove.textContent="×";
      remove.setAttribute("aria-label","Excluir conversa "+conversation.title);
      remove.title="Excluir conversa";
      remove.addEventListener("click",async event=>{
        event.stopPropagation();
        if(chat.busy||remove.disabled||!window.confirm("Excluir a conversa “"+conversation.title+"”? Esta ação não pode ser desfeita."))return;
        remove.disabled=true;
        remove.textContent="…";
        remove.setAttribute("aria-label","Excluindo conversa "+conversation.title);
        remove.setAttribute("aria-busy","true");
        const contextForgotten=await chat.forgetConversationContext(conversation);
        if(!contextForgotten){
          remove.disabled=false;
          remove.textContent="×";
          remove.setAttribute("aria-label","Excluir conversa "+conversation.title);
          remove.removeAttribute("aria-busy");
          chat.setNotice("O Agent não confirmou a exclusão da memória contextual. A conversa foi mantida no histórico para evitar deixar associações órfãs.");
          if(notice)notice.hidden=false;
          return;
        }
        const attachmentsDeleted=await chat.deleteConversationAttachments(conversation);
        if(!attachmentsDeleted){
          remove.disabled=false;
          remove.textContent="×";
          remove.setAttribute("aria-label","Excluir conversa "+conversation.title);
          remove.removeAttribute("aria-busy");
          chat.setNotice("O Agent não confirmou a exclusão dos anexos. A conversa foi mantida no histórico; verifique o Agent e tente novamente.");
          if(notice)notice.hidden=false;
          return;
        }
        chatHistory.conversations=chatHistory.conversations.filter(item=>item.id!==conversation.id);
        if(chat.activeConversation.id===conversation.id){
          chat.activeConversation=createChatConversation(select.value||state.model||"");
          chat.pinnedChatImageReference=null;
          chat.stagedAttachments=[];chat.renderChatAttachments();
          state.model=chat.activeConversation.model;
          state.messages=[];
          chat.updateChatImageReferenceBar();
          chat.renderMessages();
          showConversationView();
        }
        saveChatHistory(chatHistory,chat.activeConversation.id);
        renderChatHistory();
      });
      row.append(open,remove);
      historyList.appendChild(row);
    });
  }
  function openConversation(id){
    if(chat.busy)return;
    saveChatState(state);
    const selectedConversation=chatHistory.conversations.find(item=>item.id===id);
    if(!selectedConversation)return;
    const switchingConversation=chat.activeConversation.id!==selectedConversation.id;
    chat.activeConversation=selectedConversation;
    chat.pinnedChatImageReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(chat.activeConversation.imageEditReference)||null;
    if(switchingConversation)chat.stagedAttachments=[];
    chat.renderChatAttachments();
    state.model=chat.activeConversation.model||"";
    state.messages=chat.activeConversation.messages.slice(-40);
    if(state.model&&Array.from(select.options).some(option=>option.value===state.model))select.value=state.model;
    chat.updateChatImageReferenceBar();
    chat.renderMessages();
    showConversationView();
    chat.setNotice("Conversa restaurada do histórico local.");
    input.focus();
  }
  const chatHistoryTrigger=$("chatHistoryButton");
  if(chatHistoryTrigger)chatHistoryTrigger.addEventListener("click",showHistoryView);
  if(historySearch)historySearch.addEventListener("input",renderChatHistory);
}
