// Controlador do Chat: cria o contexto compartilhado e instala cada recurso.
import {CHAT_IMAGE_EDIT_STRENGTH_KEY, CHAT_MODEL_REFRESH_INTERVAL_MS} from "../core/config.js";
import {$, safeGet} from "../core/dom.js";
import {getImageGenerationSettings} from "../core/settings-store.js";
import {
  createChatConversation,
  createChatId,
  getChatConversationAttachmentReferences,
  loadChatHistory,
  normalizeChatAttachmentReferences
} from "./conversations.js";
import {createChatMarkdownRenderer} from "./markdown.js";
import {installChatAttachments} from "./attachments.js";
import {installChatHistoryView} from "./history-view.js";
import {installChatThinkMode} from "./think-mode.js";
import {installChatRuntimeDock} from "./runtime-dock.js";
import {installChatModels} from "./models.js";
import {installChatCognitivePanel} from "./cognitive-panel.js";
import {installChatImages} from "./images.js";
import {installChatSpeech} from "./speech.js";
import {installChatMessageView} from "./message-view.js";
import {installChatSendMessage} from "./send-message.js";

export function setupChat(){
  // Estado e operações compartilhados entre os recursos desta página.
  const chat={};
  Object.assign(chat,{scrollChatToLatest,setNotice,updateSendState});
  const select=$("chatModelSelect"),refresh=$("chatRefreshButton"),form=$("chatForm"),input=$("chatInput"),send=$("chatSendButton"),messagesNode=$("chatMessages"),notice=$("chatNotice"),runtime=$("chatRuntimeStatus"),newButton=$("chatNewButton"),sendLabel=$("chatSendLabel"),autoSpeakToggle=$("chatAutoSpeakToggle");
  const attachmentInput=$("chatAttachmentInput"),attachmentButton=$("chatAttachmentButton"),attachmentList=$("chatAttachmentList");
  const imageModelSelect=$("chatImageModelSelect"),imageModelStatus=$("chatImageModelStatus");
  const imageEditStrengthSelect=$("chatImageEditStrengthSelect");
  const imageReferenceBar=$("chatImageReferenceBar"),imageReferenceLabel=$("chatImageReferenceLabel");
  const imageReferenceClearButton=$("chatImageReferenceClearButton");
  Object.assign(chat,{select,refresh,input,messagesNode,notice,runtime,sendLabel,autoSpeakToggle,
    attachmentInput,attachmentButton,attachmentList,imageModelSelect,imageModelStatus,
    imageEditStrengthSelect,imageReferenceBar,imageReferenceLabel,imageReferenceClearButton});
  if(!select||!form||!input||!send||!messagesNode)return;
  if(!imageModelSelect||!window.IAlocalChatImageGeneration)console.warn("IAlocal: controle de geração de imagens não foi carregado.");
  const chatHistory=loadChatHistory();
  Object.assign(chat,{chatHistory});
  chat.activeConversation=chatHistory.conversations.find(item=>item.id===chatHistory.activeId)||chatHistory.conversations[0]||createChatConversation(chatHistory.model||"");
  const state={model:chat.activeConversation.model||chatHistory.model||"",messages:chat.activeConversation.messages.slice(-40)};
  Object.assign(chat,{state});
  chat.pinnedChatImageReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(chat.activeConversation.imageEditReference)||null;
  const chatBackendLabel=item=>item?.backend==="agent-pack"?"Equipe IAlocal · 5 especialistas":item?.backend==="llama.cpp"?"llama.cpp":item?.backend==="rustingstrata"?"RustingStrata":"Ollama";
  Object.assign(chat,{chatBackendLabel});
  if(imageEditStrengthSelect){
    const savedStrength=getImageGenerationSettings().chat_edit_strength||safeGet(CHAT_IMAGE_EDIT_STRENGTH_KEY);
    imageEditStrengthSelect.value=["0.30","0.42","0.60"].includes(savedStrength)?savedStrength:"0.30";
  }
  chat.stagedAttachments=[];
  chat.generationActive=false;
  chat.followLatestDuringGeneration=true;
  installChatImages(chat);
  function scrollChatToLatest(force=false){
    if(!force&&(!chat.generationActive||!chat.followLatestDuringGeneration))return;
    const documentHeight=Math.max(document.documentElement.scrollHeight,document.body?.scrollHeight||0);
    window.scrollTo({top:documentHeight,behavior:"auto"});
    messagesNode.scrollTop=messagesNode.scrollHeight;
  }
  window.addEventListener("scroll",()=>{
    if(!chat.generationActive)return;
    const documentHeight=Math.max(document.documentElement.scrollHeight,document.body?.scrollHeight||0);
    chat.followLatestDuringGeneration=(window.scrollY+window.innerHeight)>=documentHeight-180;
  },{passive:true});
  const historyButton=$("chatHistoryButton"),historyCount=$("chatHistoryCount"),historyView=$("chatHistoryView");
  const historyList=$("chatHistoryList"),historySearch=$("chatHistorySearch"),chatPanel=$("chatPanel"),chatInfo=$("chatInfo");
  Object.assign(chat,{historyButton,historyCount,historyView,historyList,historySearch,chatPanel,chatInfo});
  installChatAttachments(chat);
  installChatHistoryView(chat);
  installChatThinkMode(chat);
  installChatRuntimeDock(chat);
  chat.availableModels=[];
  chat.ollamaOnline=false;
  chat.agentStreamingReady=false;
  chat.attachmentSupportReady=false;
  chat.binaryUploadReady=false;
  chat.artifactEditSupportReady=false;
  chat.busy=false;
  chat.modelSwitching=false;
  chat.thinkingNode=null;
  chat.chatModelsLoading=false;
  chat.lastRustingStrataReady=null;
  chat.switchingModelName="";
  installChatModels(chat);
  chat.generationController=null;
  const cancelGenerationButton=document.createElement("button");
  Object.assign(chat,{cancelGenerationButton});
  cancelGenerationButton.type="button";
  cancelGenerationButton.className="chat-cancel";
  cancelGenerationButton.textContent="Cancelar";
  cancelGenerationButton.hidden=true;
  cancelGenerationButton.addEventListener("click",()=>{if(chat.generationController)chat.generationController.abort();});
  form.appendChild(cancelGenerationButton);
  const markdownRenderer=createChatMarkdownRenderer();
  Object.assign(chat,{markdownRenderer});
  installChatCognitivePanel(chat);
  function setNotice(message){notice.textContent=message||"";}
  function updateSendState(){
    const selected=chat.availableModels.find(item=>item.name===select.value);
    const localModelSelected=selected?.backend==="llama.cpp";
    const rustingstrataSelected=selected?.backend==="rustingstrata";
    const agentPackSelected=selected?.backend==="agent-pack";
    const chatModelReady=Boolean(selected&&selected.ready&&(localModelSelected||rustingstrataSelected||(chat.ollamaOnline&&chat.agentStreamingReady)));
    const hasAttachments=chat.stagedAttachments.length>0||normalizeChatAttachmentReferences(chat.activeConversation.attachments).length>0;
    const attachmentGateBlocked=hasAttachments&&!chat.attachmentSupportReady;
    const imageRequested=chat.isImageGenerationRequest(input.value,state.messages);
    const localRuntimeRestriction=Boolean(!imageRequested&&(
      (localModelSelected&&(hasAttachments||chat.thinkEnabled))||
      (rustingstrataSelected&&hasAttachments)||
      (agentPackSelected&&hasAttachments)
    ));
    const contentReady=Boolean(input.value.trim()||hasAttachments);
    const imageAttachmentBlocked=imageRequested&&hasAttachments;
    send.disabled=chat.busy||chat.modelSwitching||attachmentGateBlocked||!contentReady||
      (imageRequested?(!(chat.imageGenerationReady||chat.imageRuntimeCanStart||chat.imageCppRuntimeCanStart)||imageAttachmentBlocked):(!chatModelReady||localRuntimeRestriction));
    input.disabled=chat.busy||chat.modelSwitching||(!chatModelReady&&!chat.imageGenerationReady&&!chat.imageRuntimeCanStart&&!chat.imageCppRuntimeCanStart);
    if(attachmentGateBlocked)setNotice("Este IAlocal Agent não anunciou suporte a anexos. Atualize o Agent pela página Configuração antes de enviar arquivos.");
    else if(localRuntimeRestriction)setNotice(selected?.backend==="agent-pack"
      ?"A equipe de desenvolvimento ainda não recebe anexos nesta versão. Remova os anexos para continuar."
      :selected?.backend==="rustingstrata"
        ?"RustingStrata ainda não recebe anexos pelo adaptador do Chat. Remova os anexos ou selecione Ollama."
        :"O adaptador llama.cpp não oferece anexos nem modo de raciocínio nesta versão. Remova os anexos e desative o modo de raciocínio para continuar.");
    else if(imageAttachmentBlocked)setNotice("A geração de imagens pelo Chat é texto-para-imagem. Remova os anexos ou use o Estúdio para outro fluxo.");
    select.disabled=chat.busy||chat.modelSwitching||chat.availableModels.length===0;
    if(imageModelSelect)imageModelSelect.disabled=chat.busy||!chat.imageGenerationReady;
    if(imageEditStrengthSelect)imageEditStrengthSelect.disabled=chat.busy||!chat.imageReferenceAvailable();
    if(chat.modelPickerButton)chat.modelPickerButton.disabled=chat.busy||chat.modelSwitching;
    if(chat.modelPickerPanel&&!chat.modelPickerPanel.hidden)chat.renderModelPicker();
    else if(chat.modelPickerCurrent){const current=chat.availableModels.find(item=>item.name===select.value);chat.modelPickerCurrent.textContent=current?.label||current?.name||(chat.availableModels.length?"Selecione um modelo":"Nenhum modelo disponível");}
  }
  installChatSpeech(chat);
  installChatMessageView(chat);
  installChatSendMessage(chat);
  if(attachmentButton&&attachmentInput){
    attachmentButton.addEventListener("click",()=>attachmentInput.click());
    attachmentInput.addEventListener("change",()=>{
      const selectedFiles=Array.from(attachmentInput.files||[]);
      attachmentInput.value="";
      if(!selectedFiles.length)return;
      const allowed=new Set([".txt",".md",".csv",".json",".docx",".xlsx",".pptx",".pdf",".png",".jpg",".jpeg",".tif",".tiff",".bmp",".py",".js",".mjs",".cjs",".ts",".tsx",".jsx",".html",".htm",".css",".scss",".sh",".bash",".rs",".toml",".yaml",".yml",".xml",".sql",".c",".h",".cc",".cpp",".hpp",".java",".go",".rb",".php",".swift",".kt",".kts"]);
      const currentCount=getChatConversationAttachmentReferences(chat.activeConversation).length+chat.stagedAttachments.length;
      if(currentCount+selectedFiles.length>10){setNotice("Cada conversa pode conter até 10 anexos.");return;}
      const accepted=[];
      for(const file of selectedFiles){
        const extension="."+file.name.split(".").pop().toLowerCase();
        if(!allowed.has(extension)){setNotice("Formato não habilitado: "+file.name);continue;}
        const maximumFileBytes=(chat.binaryUploadReady?100:8)*1024*1024;
        if(file.size<1||file.size>maximumFileBytes){setNotice("O arquivo deve ter entre 1 byte e "+(chat.binaryUploadReady?"100 MiB":"8 MiB")+" neste Agent: "+file.name);continue;}
        accepted.push({key:createChatId(),name:file.name,size:file.size,file});
      }
      const storedBytes=getChatConversationAttachmentReferences(chat.activeConversation).reduce((sum,item)=>sum+Math.max(0,Number(item.sizeBytes)||0),0);
      const stagedBytes=chat.stagedAttachments.reduce((sum,item)=>sum+item.size,0);
      const acceptedBytes=accepted.reduce((sum,item)=>sum+item.size,0);
      if(storedBytes+stagedBytes+acceptedBytes>250*1024*1024){setNotice("A conversa pode reservar até 250 MiB em anexos.");return;}
      if(!chat.binaryUploadReady){
        const encodedEstimate=chat.stagedAttachments.reduce((sum,item)=>sum+4*Math.ceil(item.size/3),0)+accepted.reduce((sum,item)=>sum+4*Math.ceil(item.size/3),0)+2048;
        if(encodedEstimate>12*1024*1024){setNotice("O Agent antigo aceita até 12 MiB por lote legado. Atualize o Agent para upload binário retomável.");return;}
      }
      chat.stagedAttachments.push(...accepted);chat.renderChatAttachments();updateSendState();
      if(accepted.length)setNotice(accepted.length+" arquivo(s) preparado(s). Eles serão enviados somente quando você enviar a mensagem.");
    });
  }
  form.addEventListener("submit",event=>{event.preventDefault();chat.sendMessage();});
  input.addEventListener("input",updateSendState);
  chat.renderChatAttachments();
  input.addEventListener("keydown",event=>{if(event.key==="Enter"&&!event.shiftKey){event.preventDefault();if(!send.disabled)chat.sendMessage();}});
  newButton.addEventListener("click",()=>{
    if(chat.busy)return;
    chat.stopSpeech();
    chat.saveChatState(state);
    chat.activeConversation=createChatConversation(select.value||state.model||"");
    chat.pinnedChatImageReference=null;
    chat.stagedAttachments=[];chat.renderChatAttachments();
    state.model=chat.activeConversation.model;
    state.messages=[];
    chat.updateChatImageReferenceBar();
    chat.renderMessages();
    chat.showConversationView();
    setNotice("Nova conversa iniciada. As conversas anteriores continuam salvas no histórico.");
    input.focus();
  });
  chat.renderChatHistory();
  chat.showConversationView();
  chat.updateChatImageReferenceBar();
  chat.renderMessages();chat.loadModels();void chat.refreshImageModels();
  window.setInterval(()=>{if(!document.hidden&&!chat.busy)void chat.loadModels({background:true});},CHAT_MODEL_REFRESH_INTERVAL_MS);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!chat.busy)void chat.loadModels({background:true});});
  window.addEventListener("focus",()=>{if(!chat.busy)void chat.loadModels({background:true});});
}
