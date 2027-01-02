// Seletor do modo de raciocínio.
import {$} from "../core/dom.js";
import {localSettings, saveLocalPreference} from "../core/settings-store.js";

export function installChatThinkMode(chat){
  const thinkToggle=$("chatThinkToggle");
  const thinkControl=$("chatThinkControl");
  const thinkPanel=$("chatThinkPanel");
  const thinkModeLabel=$("chatThinkModeLabel");
  const thinkModeOptions=thinkPanel?Array.from(thinkPanel.querySelectorAll("[data-think-mode]")):[];
  const thinkModeLabels={off:"Desligado",normal:"Normal",deep:"Deep",extended:"Extended"};
  const thinkModeNotices={
    off:"Think desligado. As próximas mensagens usarão respostas diretas.",
    normal:"Think Normal selecionado para as próximas mensagens.",
    deep:"Think Deep selecionado para as próximas mensagens.",
    extended:"Think Extended selecionado para as próximas mensagens. O Agent ajustará o orçamento aos limites de memória e contexto."
  };
  chat.thinkEnabled=Boolean(localSettings.chat_think_enabled);
  let thinkPanelOpen=false;
  function selectedThinkMode(){
    if(!chat.thinkEnabled)return "off";
    return ["normal","deep","extended"].includes(localSettings.think_mode)
      ?localSettings.think_mode
      :"normal";
  }
  function updateThinkToggle(){
    if(!thinkToggle)return;
    const mode=selectedThinkMode();
    const label=thinkModeLabels[mode]||thinkModeLabels.off;
    thinkToggle.classList.toggle("is-active",chat.thinkEnabled);
    thinkToggle.classList.toggle("is-menu-open",thinkPanelOpen);
    thinkToggle.setAttribute("aria-pressed",String(chat.thinkEnabled));
    thinkToggle.setAttribute("aria-expanded",String(thinkPanelOpen));
    thinkToggle.setAttribute("aria-label","Modo Think "+label+". Abrir opções de raciocínio.");
    thinkToggle.title="Modo Think: "+label+". Clique para escolher outro nível.";
    if(thinkModeLabel)thinkModeLabel.textContent=label;
    if(thinkPanel)thinkPanel.hidden=!thinkPanelOpen;
    for(const option of thinkModeOptions){
      const active=option.dataset.thinkMode===mode;
      option.setAttribute("aria-pressed",String(active));
    }
  }
  function closeThinkPanel({restoreFocus=false}={}){
    if(!thinkPanelOpen)return;
    thinkPanelOpen=false;
    updateThinkToggle();
    if(restoreFocus)thinkToggle?.focus();
  }
  function selectThinkMode(mode){
    if(!Object.prototype.hasOwnProperty.call(thinkModeLabels,mode))return;
    if(mode==="off"){
      chat.thinkEnabled=false;
      saveLocalPreference("chat_think_enabled",false);
    }else{
      saveLocalPreference("think_mode",mode);
      chat.thinkEnabled=true;
      saveLocalPreference("chat_think_enabled",true);
    }
    thinkPanelOpen=false;
    updateThinkToggle();
    chat.setNotice(thinkModeNotices[mode]);
  }
  if(thinkToggle){
    updateThinkToggle();
    thinkToggle.addEventListener("click",()=>{
      thinkPanelOpen=!thinkPanelOpen;
      updateThinkToggle();
    });
    thinkPanel?.addEventListener("click",event=>{
      const option=event.target instanceof Element
        ?event.target.closest("[data-think-mode]")
        :null;
      if(option&&thinkPanel.contains(option))selectThinkMode(option.dataset.thinkMode||"");
    });
    document.addEventListener("pointerdown",event=>{
      if(thinkPanelOpen&&thinkControl&&!thinkControl.contains(event.target))closeThinkPanel();
    });
    document.addEventListener("keydown",event=>{
      if(event.key==="Escape"&&thinkPanelOpen){
        event.preventDefault();
        closeThinkPanel({restoreFocus:true});
      }
    });
  }
}
