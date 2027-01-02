// Tamanho do texto e perfil de raciocínio.
import {$} from "../core/dom.js";
import {
  applyChatFontSize,
  getChatFontSize,
  localSettings,
  saveLocalPreference
} from "../core/settings-store.js";

export function installAppearanceSettings(setup){
  const chatFontSizeRange=$("chatFontSizeRange");
  const chatFontSizeValue=$("chatFontSizeValue");
  const thinkModeSelect=$("thinkModeSelect");
  const thinkModeDescription=$("thinkModeDescription");
  function updateChatFontSize(){
    if(!chatFontSizeRange)return;
    const size=applyChatFontSize(chatFontSizeRange.value);
    saveLocalPreference("chat_font_size",size);
    if(chatFontSizeValue)chatFontSizeValue.textContent=size+" px";
  }
  if(chatFontSizeRange){
    chatFontSizeRange.value=String(getChatFontSize());
    applyChatFontSize(chatFontSizeRange.value);
    if(chatFontSizeValue)chatFontSizeValue.textContent=chatFontSizeRange.value+" px";
    chatFontSizeRange.addEventListener("input",updateChatFontSize);
  }
  const thinkModeDescriptions={
    normal:"Raciocínio padrão: até 2.048 tokens de saída e limite total de 10 minutos.",
    deep:"Análise mais longa: até 4.096 tokens de saída e limite total de 15 minutos.",
    extended:"Análise estendida: até 6.144 tokens de saída e limite total de 20 minutos. O Agent reduz o orçamento se RAM, contexto ou backend não comportarem o teto."
  };
  function updateThinkModeDescription(){
    if(thinkModeDescription)thinkModeDescription.textContent=thinkModeDescriptions[thinkModeSelect?.value||"normal"]||thinkModeDescriptions.normal;
  }
  if(thinkModeSelect){
    thinkModeSelect.value=localSettings.think_mode||"normal";
    updateThinkModeDescription();
    thinkModeSelect.addEventListener("change",()=>{
      saveLocalPreference("think_mode",thinkModeSelect.value);
      updateThinkModeDescription();
    });
  }
}
