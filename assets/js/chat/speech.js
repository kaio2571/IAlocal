// Fala das respostas e ações do avatar.
import {lucideSvg} from "../core/icons.js";
import {CHAT_SPEECH_URL} from "../core/config.js";
import {localSettings, saveLocalPreference} from "../core/settings-store.js";
import {canAutoSpeakChatMessage, getChatSpeechText} from "./message-text.js";

export function installChatSpeech(chat){
  const {messagesNode,autoSpeakToggle}=chat;
  Object.assign(chat,{unlockAutoSpeechContext,stopSpeech,playSpeech,speakCompletedAssistantMessage,
    createAvatarConversationAction});
  let activeSpeech=null;
  chat.liveSpeechSession=null;
  let speechGeneration=0;
  let autoSpeechContext=null;
  chat.autoSpeakEnabled=Boolean(localSettings.chat_auto_speak);

  function updateAutoSpeakToggle(){
    if(!autoSpeakToggle)return;
    autoSpeakToggle.classList.toggle("is-active",chat.autoSpeakEnabled);
    autoSpeakToggle.setAttribute("aria-pressed",String(chat.autoSpeakEnabled));
    autoSpeakToggle.setAttribute("aria-label",chat.autoSpeakEnabled?"Desativar fala automática":"Ativar fala automática");
    autoSpeakToggle.title=chat.autoSpeakEnabled?"Fala automática ligada. As novas respostas serão faladas.":"Fala automática desligada.";
    const label=autoSpeakToggle.querySelector("[data-auto-speak-label]");
    if(label)label.textContent=chat.autoSpeakEnabled?"Voz ligada":"Voz desligada";
  }

  // Called synchronously from a user gesture (toggle or Send) to unlock browser audio playback.
  function unlockAutoSpeechContext(){
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass)return Promise.reject(new Error("Este navegador não oferece suporte à reprodução de áudio."));
    if(!autoSpeechContext||autoSpeechContext.state==="closed")autoSpeechContext=new AudioContextClass();
    const context=autoSpeechContext;
    return Promise.resolve(context.resume()).then(()=>context);
  }

  async function setAutoSpeakEnabled(enabled){
    if(Boolean(enabled)===chat.autoSpeakEnabled)return;
    if(!enabled){
      chat.autoSpeakEnabled=false;
      saveLocalPreference("chat_auto_speak",false);
      updateAutoSpeakToggle();
      stopSpeech();
      const context=autoSpeechContext;autoSpeechContext=null;
      if(context&&context.state!=="closed"){try{await context.close();}catch{}}
      chat.setNotice("Fala automática desligada. As próximas respostas serão apenas em texto.");
      return;
    }
    try{
      // Resume the audio context while this click still carries user activation.
      const context=await unlockAutoSpeechContext();
      if(context.state!=="running")throw new Error("O navegador não autorizou a reprodução de áudio.");
      chat.autoSpeakEnabled=true;
      saveLocalPreference("chat_auto_speak",true);
      updateAutoSpeakToggle();
      chat.setNotice("Fala automática ligada. As próximas respostas serão narradas pelo runtime de voz local.");
    }catch(error){
      chat.autoSpeakEnabled=false;
      saveLocalPreference("chat_auto_speak",false);
      updateAutoSpeakToggle();
      chat.setNotice("Não foi possível ativar a reprodução automática: "+(error.message||"áudio indisponível."));
    }
  }

  function dispatchAvatarSpeechState(type){
    try{
      window.dispatchEvent(new CustomEvent("ialocal-speech-state",{detail:{type}}));
    }catch{}
  }
  function dispatchAvatarSpeechEnvelope(samples,rate,startAt,context){
    if(!samples||!samples.length||!Number.isFinite(rate)||rate<=0||!context)return;
    const frameSamples=Math.max(1,Math.round(rate*.02)),levels=[];
    for(let offset=0;offset<samples.length&&levels.length<5000;offset+=frameSamples){
      const end=Math.min(samples.length,offset+frameSamples);let energy=0;
      for(let i=offset;i<end;i++)energy+=samples[i]*samples[i];
      const rms=Math.sqrt(energy/Math.max(1,end-offset));
      levels.push(Math.max(0,Math.min(1,(rms-.008)*5)));
    }
    if(!levels.length)return;
    const leadMs=Math.max(0,(startAt-context.currentTime)*1000);
    try{
      window.dispatchEvent(new CustomEvent("ialocal-speech-envelope",{detail:{
        scheduledAtMs:performance.now()+leadMs,
        frameDurationMs:frameSamples/rate*1000,
        levels
      }}));
    }catch{}
  }

  function stopSpeech(){
    speechGeneration++;
    const liveSession=chat.liveSpeechSession;chat.liveSpeechSession=null;
    if(liveSession)liveSession.cancel("speech_stopped");
    const current=activeSpeech;
    activeSpeech=null;
    if(!current)return;
    current.stopped=true;
    dispatchAvatarSpeechState("cancelled");
    try{current.controller.abort();}catch{}
    for(const source of current.nodes){try{source.stop();}catch{}}
    current.nodes.clear();
    if(!current.sharedContext){try{current.context.close();}catch{}}
    if(current.button){current.button.disabled=false;current.button.textContent="🔊 Ouvir novamente";current.button.setAttribute("aria-label","Ouvir resposta");}
  }

  async function playSpeech(message,button,options={}){
    if(activeSpeech&&activeSpeech.button===button){stopSpeech();return;}
    stopSpeech();
    const token=++speechGeneration;
    const speechText=window.IAlocalLiveSpeech&&typeof window.IAlocalLiveSpeech.cleanSpeechText==="function"
      ?window.IAlocalLiveSpeech.cleanSpeechText(message.content)
      :String(message.content||"").trim();
    if(!speechText){
      button.disabled=false;
      button.textContent="Sem texto para narrar";
      return;
    }
    const controller=new AbortController();
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass){button.textContent="Áudio indisponível";return;}
    let context=null,current=null;
    const automatic=options.automatic===true;
    try{
      context=automatic?await (options.contextPromise||unlockAutoSpeechContext()):new AudioContextClass();
      if(token!==speechGeneration||(automatic&&!chat.autoSpeakEnabled))return;
      if(!context||context.state==="closed")throw new Error("Contexto de áudio indisponível.");
      current={token,controller,context,nodes:new Set(),button,stopped:false,completed:false,started:false,nextTime:0,sharedContext:automatic};
      activeSpeech=current;
      dispatchAvatarSpeechState("preparing");
      button.disabled=false;button.textContent="⏳ Preparando áudio…";
      await context.resume();
      if(token!==speechGeneration||current.stopped)return;
      const response=await fetch(CHAT_SPEECH_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",signal:controller.signal,
        body:JSON.stringify({text:speechText,voice_id:"pf_dora"})
      });
      if(!response.ok){
        let detail={};try{detail=await response.json();}catch{}
        throw new Error(detail.error==="speech_not_configured"?"Nenhum runtime de voz está preparado e ativado. Instale uma voz TTS na Loja.":detail.error==="kokoro_unavailable"?"Runtime de voz local indisponível.":detail.error==="invalid_speech_text"?"A resposta não contém texto narrável após remover os emojis.":"Falha ao solicitar áudio ("+response.status+").");
      }
      if(!response.body||!response.body.getReader)throw new Error("Navegador sem suporte a áudio em fluxo.");
      const reader=response.body.getReader(),decoder=new TextDecoder();
      let pending="",receivedAudio=false;
      function consume(line){
        if(!line.trim())return;
        const event=JSON.parse(line);
        if(event.type==="error")throw new Error(event.error||"Falha na síntese de voz.");
        if(event.type!=="audio")return;
        if(token!==speechGeneration||current.stopped)return;
        const encoded=event.samples_f32le;
        const rate=Number(event.sample_rate_hz||24000);
        if(typeof encoded!=="string"||!Number.isFinite(rate)||rate<8000||rate>96000)throw new Error("Chunk de áudio inválido.");
        const binary=atob(encoded),count=Math.floor(binary.length/4);
        if(!count)return;
        const samples=new Float32Array(count),view=new DataView(new ArrayBuffer(count*4));
        for(let i=0;i<count;i++){
          const value=(binary.charCodeAt(i*4)&255)|((binary.charCodeAt(i*4+1)&255)<<8)|((binary.charCodeAt(i*4+2)&255)<<16)|((binary.charCodeAt(i*4+3)&255)<<24);
          view.setUint32(i*4,value>>>0,true);
        }
        for(let i=0;i<count;i++)samples[i]=view.getFloat32(i*4,true);
        const buffer=context.createBuffer(1,count,rate);
        buffer.copyToChannel(samples,0);
        const source=context.createBufferSource();source.buffer=buffer;source.connect(context.destination);
        current.nodes.add(source);
        source.onended=()=>{
          current.nodes.delete(source);
          if(current.completed&&!current.nodes.size){
            if(!current.sharedContext){try{context.close();}catch{}}
            if(activeSpeech===current)activeSpeech=null;
            dispatchAvatarSpeechState("complete");
          }
        };
        current.nextTime=Math.max(current.nextTime,context.currentTime+0.025);
        const scheduledAt=current.nextTime;
        source.start(scheduledAt);
        dispatchAvatarSpeechEnvelope(samples,rate,scheduledAt,context);
        if(!current.started){
          current.started=true;
          dispatchAvatarSpeechState("first_audio");
        }
        current.nextTime+=buffer.duration;
        receivedAudio=true;
        button.textContent="⏹ Parar áudio";
      }
      while(true){
        const part=await reader.read();
        if(part.done)break;
        pending+=decoder.decode(part.value,{stream:true});
        const lines=pending.split("\n");pending=lines.pop()||"";
        for(const line of lines)consume(line);
      }
      pending+=decoder.decode();
      if(pending.trim())consume(pending);
      if(!receivedAudio)throw new Error("O runtime de voz não retornou amostras de áudio.");
      current.completed=true;
      button.textContent="🔊 Reproduzir novamente";
      if(!current.nodes.size){
        if(!current.sharedContext){try{context.close();}catch{}}
        if(activeSpeech===current)activeSpeech=null;
        dispatchAvatarSpeechState("complete");
      }
    }catch(error){
      if(error.name!=="AbortError"&&token===speechGeneration){
        if(current){
          for(const source of current.nodes){try{source.stop();}catch{}}
          current.nodes.clear();
          if(!current.sharedContext){try{context.close();}catch{}}
        }else if(context&&!automatic){try{context.close();}catch{}}
        if(activeSpeech===current)activeSpeech=null;
        dispatchAvatarSpeechState("error");
        button.textContent="🔊 Tentar novamente";
        chat.setNotice("Áudio: "+(error.message||"não foi possível reproduzir a resposta."));
      }
    }
  }
  if(autoSpeakToggle){
    updateAutoSpeakToggle();
    autoSpeakToggle.addEventListener("click",()=>{void setAutoSpeakEnabled(!chat.autoSpeakEnabled);});
  }
  function speakCompletedAssistantMessage(message,contextPromise){
    if(!canAutoSpeakChatMessage(message,chat.autoSpeakEnabled))return false;
    const buttons=messagesNode.querySelectorAll(".chat-message.assistant .chat-speech-button");
    const button=buttons[buttons.length-1];
    if(!button)return false;
    void playSpeech({...message,content:getChatSpeechText(message)},button,{automatic:true,contextPromise});
    return true;
  }
  function openAvatarConversation(){
    if(window.IAlocalAvatar?.open)window.IAlocalAvatar.open();
    else window.dispatchEvent(new CustomEvent("ialocal-avatar-open"));
  }
  function createAvatarConversationAction(){
    const button=document.createElement("button");
    button.type="button";
    button.className="chat-avatar-open-button";
    button.hidden=window.IAlocalAvatar?.available!==true;
    button.disabled=button.hidden;
    button.setAttribute("aria-label","Abrir modo de conversa com avatar facial");
    button.innerHTML='<span class="chat-avatar-open-icon">'+lucideSvg("scan-face")+'</span><span>Conversar com avatar</span>';
    button.addEventListener("click",openAvatarConversation);
    return button;
  }
  function updateAvatarConversationActions(available){
    const headerButton=document.getElementById("chatAvatarOpenButton");
    if(headerButton){
      headerButton.hidden=!available;
      headerButton.disabled=!available;
      headerButton.style.display=available?"":"none";
    }
    for(const button of messagesNode.querySelectorAll(".chat-avatar-open-button")){
      button.hidden=!available;
      button.disabled=!available;
    }
  }
  document.getElementById("chatAvatarOpenButton")?.addEventListener("click",openAvatarConversation);
  window.addEventListener("ialocal-avatar-availability",event=>{
    updateAvatarConversationActions(event.detail?.available===true);
  });
  updateAvatarConversationActions(window.IAlocalAvatar?.available===true);
}
