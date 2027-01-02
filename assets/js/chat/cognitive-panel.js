// Painel de andamento da resposta.
export function installChatCognitivePanel(chat){
  const {messagesNode}=chat;
  Object.assign(chat,{beginCognitivePanel,setCognitiveStatus,updateCognitiveMetrics,updateCognitiveProgress,
    finishCognitivePanel,setThinking});
  chat.cognitiveEvents=[];
  let cognitivePanel=null,cognitiveCurrent="";
  function renderCognitivePanel(){
    if(!cognitivePanel)return;
    const list=cognitivePanel.querySelector(".chat-cognitive-steps");
    list.replaceChildren();
    chat.cognitiveEvents.slice(-12).forEach(step=>{
      const item=document.createElement("li");item.className="chat-cognitive-step is-"+step.kind;
      const label=document.createElement("strong");label.textContent=step.label;item.appendChild(label);
      if(step.detail){const detail=document.createElement("span");detail.textContent=step.detail;item.appendChild(detail);}
      list.appendChild(item);
    });
    const latest=chat.cognitiveEvents[chat.cognitiveEvents.length-1],state=cognitivePanel.querySelector(".chat-cognitive-state");
    if(state&&latest)state.textContent=latest.kind==="done"?"Concluído":latest.kind==="error"?"Interrompido":"Em andamento";
  }
  function beginCognitivePanel(){
    chat.cognitiveEvents=[];cognitiveCurrent="";
    const article=document.createElement("article");article.className="chat-cognitive-panel";
    const details=document.createElement("details");details.open=true;
    const summary=document.createElement("summary");
    const heading=document.createElement("span");heading.className="chat-cognitive-heading";heading.textContent="Atividade do modelo";
    const state=document.createElement("span");state.className="chat-cognitive-state";state.textContent="Iniciando";
    summary.append(heading,state);
    const list=document.createElement("ol");list.className="chat-cognitive-steps";
    const metrics=document.createElement("div");metrics.className="chat-generation-metrics";metrics.hidden=true;
    const rateMetric=document.createElement("div");rateMetric.className="chat-generation-metric";
    const rateLabel=document.createElement("span");rateLabel.textContent="Tokens por segundo";
    const rateValue=document.createElement("strong");rateValue.className="chat-generation-token-rate";rateValue.textContent="Calculando…";
    rateMetric.append(rateLabel,rateValue);
    metrics.append(rateMetric);
    details.append(summary,list,metrics);article.appendChild(details);messagesNode.appendChild(article);cognitivePanel=article;
    chat.scrollChatToLatest();
    setCognitiveStatus("Preparando solicitação","Validando a mensagem e selecionando o modelo local.","active");
  }
  function setCognitiveStatus(label,detail="",kind="active"){
    if(!cognitivePanel)return;
    const key=label+"|"+detail;if(key===cognitiveCurrent&&kind==="active")return;
    cognitiveCurrent=key;chat.cognitiveEvents.push({label,detail,kind});chat.cognitiveEvents=chat.cognitiveEvents.slice(-12);
    renderCognitivePanel();chat.scrollChatToLatest();
  }
  function updateCognitiveMetrics(event){
    if(!cognitivePanel||!event||typeof event!=="object")return;
    const panel=cognitivePanel.querySelector(".chat-generation-metrics");
    const rateValue=panel?.querySelector(".chat-generation-token-rate");
    if(!panel||!rateValue)return;
    const confirmedRate=Number(event.observed_output_tokens_per_second);
    const estimatedRate=Number(event.estimated_output_tokens_per_second);
    const hasConfirmedRate=event.phase==="complete"&&Number.isFinite(confirmedRate)&&confirmedRate>0;
    const hasEstimatedRate=Number.isFinite(estimatedRate)&&estimatedRate>0;
    if(hasConfirmedRate)rateValue.textContent=confirmedRate.toLocaleString("pt-BR",{maximumFractionDigits:1})+" tokens/s";
    else if(hasEstimatedRate)rateValue.textContent="~"+estimatedRate.toLocaleString("pt-BR",{maximumFractionDigits:1})+" tokens/s";
    else rateValue.textContent=event.phase==="complete"?"Não informado":"Calculando…";
    panel.dataset.state=hasConfirmedRate?"confirmed":"estimated";
    panel.hidden=false;
  }
  function updateCognitiveProgress(label,detail=""){
    if(!cognitivePanel)return;
    const last=chat.cognitiveEvents[chat.cognitiveEvents.length-1];
    if(last&&last.label===label&&last.kind==="active"){
      last.detail=detail;
      cognitiveCurrent=label+"|"+detail;
      const list=cognitivePanel.querySelector(".chat-cognitive-steps");
      const item=list&&list.lastElementChild;
      if(item){
        let detailNode=item.querySelector("span");
        if(!detailNode){detailNode=document.createElement("span");item.appendChild(detailNode);}
        detailNode.textContent=detail;
      }
      return;
    }
    setCognitiveStatus(label,detail,"active");
  }
  function finishCognitivePanel(label,detail="",kind="done"){
    setCognitiveStatus(label,detail,kind);
    if(cognitivePanel){const details=cognitivePanel.querySelector("details");if(details)details.open=false;}
  }
  function setThinking(visible,message){
    if(!visible){
      if(chat.thinkingNode)chat.thinkingNode.remove();
      chat.thinkingNode=null;
      messagesNode.setAttribute("aria-busy","false");
      return;
    }
    if(chat.thinkingNode&&chat.thinkingNode.isConnected){
      const currentMeta=chat.thinkingNode.querySelector(".chat-message-meta");
      if(currentMeta&&message)currentMeta.textContent=message;
      return;
    }
    const article=document.createElement("article");
    article.className="chat-message assistant chat-thinking";
    article.setAttribute("role","status");
    article.setAttribute("aria-label","Modelo pensando");
    article.setAttribute("aria-live","polite");
    messagesNode.setAttribute("aria-busy","true");
    const meta=document.createElement("div");
    meta.className="chat-message-meta";
    meta.textContent=message||"Preparando sua solicitação…";
    const bubble=document.createElement("div");
    bubble.className="chat-bubble chat-thinking-bubble";
    const dots=document.createElement("span");
    dots.className="chat-thinking-dots";
    dots.setAttribute("aria-hidden","true");
    for(let i=0;i<3;i++){
      const dot=document.createElement("span");
      dots.appendChild(dot);
    }
    bubble.appendChild(dots);
    article.append(meta,bubble);
    messagesNode.appendChild(article);
    chat.thinkingNode=article;
    chat.scrollChatToLatest();
  }
}
