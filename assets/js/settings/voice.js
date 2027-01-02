// Seleção, ativação e teste de voz.
import {CHAT_SPEECH_URL, VOICE_ACTIVATE_URL, VOICE_STATUS_URL} from "../core/config.js";
import {$} from "../core/dom.js";

export function installVoiceSettings(setup){
  Object.assign(setup,{refreshVoiceSettings});
  const voiceModelSelect=$("voiceModelSelect");
  const voiceActiveStatus=$("voiceActiveStatus");
  const voiceDiagnosticStatus=$("voiceDiagnosticStatus");
  const voiceTechnicalOutput=$("voiceTechnicalOutput");

  const voiceRefreshButton=$("voiceRefreshButton");
  const voiceActivateButton=$("voiceActivateButton");
  const voiceTestButton=$("voiceTestButton");
  let voiceSnapshot=null;
  let voiceBusy=false;
  function voiceErrorMessage(code){
    const messages={
      voice_runtime_port_conflict:"A porta local 47655 está ocupada por um runtime que o Agent não reconhece. Reinicie o serviço IAlocal Agent e execute o teste novamente; o IAlocal não encerra processos desconhecidos automaticamente.",
      speech_not_configured:"Nenhum modelo de voz está ativo. Selecione uma voz preparada.",
      speech_configuration_invalid:"A configuração ativa da voz está inválida ou aponta para arquivos ausentes.",
      speech_credentials_unavailable:"O token privado do runtime de voz não passou pela verificação. Atualize o Agent e consulte os detalhes técnicos.",
      voice_runtime_start_failed:"O processo local de voz não pôde ser iniciado. Consulte o log técnico do Agent.",
      voice_runtime_unavailable:"O runtime de voz não respondeu. Consulte o diagnóstico e o log técnico do Agent.",
      voice_runtime_rejected_request:"O runtime recusou a solicitação de síntese.",
      voice_model_not_ready:"Essa voz ainda não concluiu a preparação e o benchmark.",
      voice_runtime_artifact_missing:"Faltam arquivos do modelo ou do runtime. Prepare novamente pela Loja.",
      voice_runtime_artifact_unsafe:"Um caminho do runtime não passou pela validação de segurança."
    };
    return messages[code]||String(code||"Falha desconhecida");
  }
  function setVoiceStatus(message,kind=""){
    if(!voiceDiagnosticStatus)return;
    voiceDiagnosticStatus.textContent=message||"";
    voiceDiagnosticStatus.dataset.state=kind||"";
  }
  function updateVoiceControls(){
    if(!voiceModelSelect)return;
    const items=Array.isArray(voiceSnapshot?.items)?voiceSnapshot.items:[];
    const selected=items.find(item=>item.model_id===voiceModelSelect.value&&item.can_activate);
    const activeId=String(voiceSnapshot?.active_model_id||"");
    if(voiceActivateButton)voiceActivateButton.disabled=voiceBusy||!selected||selected.model_id===activeId;
    if(voiceTestButton)voiceTestButton.disabled=voiceBusy||!selected||selected.model_id!==activeId||voiceSnapshot?.voice?.configured!==true;
    if(voiceRefreshButton)voiceRefreshButton.disabled=voiceBusy;
    if(voiceModelSelect)voiceModelSelect.disabled=voiceBusy||!items.some(item=>item.can_activate);
  }
  async function refreshVoiceSettings(){
    if(!voiceModelSelect)return;
    if(voiceRefreshButton)voiceRefreshButton.disabled=true;
    setVoiceStatus("Verificando as vozes instaladas e o runtime local…");
    try{
      const response=await fetch(VOICE_STATUS_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      if(response.status===404)throw new Error("Atualize o IAlocal Agent para a versão 0.25.2 para usar o seletor e o verificador de voz.");
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      voiceSnapshot=data;
      const items=Array.isArray(data.items)?data.items:[];
      const ready=items.filter(item=>item.can_activate===true);
      const previous=voiceModelSelect.value;
      voiceModelSelect.replaceChildren();
      if(!ready.length){
        const option=document.createElement("option");
        option.value="";option.textContent="Nenhum modelo preparado";
        voiceModelSelect.appendChild(option);
      }else{
        for(const item of ready){
          const option=document.createElement("option");
          option.value=item.model_id;
          option.textContent=(item.name||item.model_id)+(item.model_id===data.active_model_id?" · ativa":"");
          voiceModelSelect.appendChild(option);
        }
        voiceModelSelect.value=ready.some(item=>item.model_id===previous)?previous:
          ready.some(item=>item.model_id===data.active_model_id)?data.active_model_id:ready[0].model_id;
      }
      const voice=data.voice||{},runtime=data.runtime||{};
      if(voiceActiveStatus){
        voiceActiveStatus.textContent=voice.configured?(voice.name||voice.model_id||"Voz ativa"):"Nenhuma voz ativa";
        voiceActiveStatus.className="status "+(voice.configured?"ok":"warn");
      }
      const runtimeLabels={
        running:"Runtime em execução e autenticado",
        ready_on_demand:"Pronto para iniciar sob demanda",
        port_conflict:"Conflito na porta 47655",
        listener_unverified:"Há um processo escutando, mas ele não foi autenticado",
        credentials_invalid:"Credencial local inválida",
        model_mismatch:"Runtime respondeu com outro modelo",
        configuration_invalid:"Configuração do runtime inválida",
        not_configured:"Nenhuma voz ativa"
      };
      const runtimeLabel=runtimeLabels[runtime.state]||runtime.state||"Estado não informado";
      let summary=voice.message||"Estado da voz consultado.";
      summary+=" "+runtimeLabel+".";
      if(runtime.message)summary+=" "+runtime.message;
      if(runtime.credential_migrated)summary+=" Um token legado foi corrigido automaticamente.";
      setVoiceStatus(summary,runtime.state==="port_conflict"||runtime.state==="credentials_invalid"||voice.status==="invalid"?"warn":voice.configured?"success":"");
      if(voiceTechnicalOutput){
        voiceTechnicalOutput.textContent=JSON.stringify({
          active_model_id:data.active_model_id||null,
          voice:voice,
          runtime:runtime,
          installed:items.map(item=>({
            model_id:item.model_id,name:item.name,status:item.status,active:item.active,
            can_activate:item.can_activate,backend:item.backend,runtime_id:item.runtime_id,
            preparation_reason:item.preparation_reason
          }))
        },null,2);
      }
      updateVoiceControls();
    }catch(error){
      voiceSnapshot=null;
      voiceModelSelect.replaceChildren();
      const option=document.createElement("option");option.value="";option.textContent="Agent indisponível";voiceModelSelect.appendChild(option);
      if(voiceActiveStatus){voiceActiveStatus.textContent="Não verificado";voiceActiveStatus.className="status warn";}
      setVoiceStatus("Não foi possível consultar o runtime de voz: "+(error.message||"falha de conexão"),"warn");
      if(voiceTechnicalOutput)voiceTechnicalOutput.textContent=String(error.stack||error);
      updateVoiceControls();
    }finally{
      if(voiceRefreshButton)voiceRefreshButton.disabled=voiceBusy;
    }
  }
  async function activateSelectedVoice(){
    const modelId=voiceModelSelect?.value||"";
    if(!modelId||voiceBusy)return;
    voiceBusy=true;updateVoiceControls();
    setVoiceStatus("Validando arquivos e ativando o modelo selecionado…");
    try{
      const response=await fetch(VOICE_ACTIVATE_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({model_id:modelId})});
      const data=await response.json();
      if(!response.ok)throw new Error(voiceErrorMessage(data.error||("HTTP "+response.status)));
      setVoiceStatus((data.name||modelId)+" está ativa. O runtime será iniciado na primeira síntese.","success");
      await refreshVoiceSettings();
    }catch(error){
      setVoiceStatus(error.message||"Não foi possível ativar a voz.","warn");
    }finally{
      voiceBusy=false;updateVoiceControls();
    }
  }
  async function playVoiceVerificationSample(){
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass)throw new Error("Este navegador não oferece suporte ao Web Audio API.");
    const context=new AudioContextClass();
    let nextTime=0,lastEnd=0,lastRate=0,chunkCount=0,peak=0;
    try{
      const resumePromise=context.resume();
      await resumePromise;
      if(context.state!=="running")throw new Error("O navegador não autorizou a saída de áudio. Clique em Testar áudio novamente.");
      const response=await fetch(CHAT_SPEECH_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({text:"Teste de voz local. Se você consegue ouvir esta frase, a síntese está funcionando.",voice_id:"pf_dora"})});
      if(!response.ok){
        let detail={};try{detail=await response.json();}catch{}
        throw new Error(voiceErrorMessage(detail.error||("HTTP "+response.status)));
      }
      if(!response.body||!response.body.getReader)throw new Error("O navegador não oferece suporte à leitura do áudio em fluxo.");
      const reader=response.body.getReader(),decoder=new TextDecoder();
      let pending="";
      function consume(line){
        if(!line.trim())return;
        const event=JSON.parse(line);
        if(event.type==="error"){
          const reason=event.error==="speech_generation_failed"&&event.detail
            ?event.error+" ("+event.detail+")":event.error;
          throw new Error(voiceErrorMessage(reason));
        }
        if(event.type!=="audio")return;
        const encoded=event.samples_f32le,rate=Number(event.sample_rate_hz||24000);
        if(typeof encoded!=="string"||!Number.isFinite(rate)||rate<8000||rate>96000)throw new Error("O runtime retornou um formato de áudio inválido.");
        const binary=atob(encoded);
        if(!binary.length||binary.length%4!==0)throw new Error("O runtime retornou uma amostra PCM incompleta.");
        const count=binary.length/4;
        const samples=new Float32Array(count),view=new DataView(new ArrayBuffer(binary.length));
        for(let i=0;i<count;i++){
          const bits=(binary.charCodeAt(i*4)&255)|((binary.charCodeAt(i*4+1)&255)<<8)|
            ((binary.charCodeAt(i*4+2)&255)<<16)|((binary.charCodeAt(i*4+3)&255)<<24);
          view.setUint32(i*4,bits>>>0,true);
        }
        for(let i=0;i<count;i++){
          const value=view.getFloat32(i*4,true);
          if(!Number.isFinite(value))throw new Error("O runtime retornou amostras inválidas.");
          samples[i]=value;peak=Math.max(peak,Math.abs(value));
        }
        const buffer=context.createBuffer(1,count,rate);
        buffer.copyToChannel(samples,0);
        const source=context.createBufferSource();source.buffer=buffer;source.connect(context.destination);
        const startAt=Math.max(nextTime,context.currentTime+0.025);
        source.start(startAt);
        nextTime=startAt+buffer.duration;
        lastEnd=nextTime;lastRate=rate;chunkCount++;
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
      if(!chunkCount||peak<0.00001)throw new Error("O runtime não produziu amostras de áudio audíveis.");
      const playbackMs=Math.max(0,(lastEnd-context.currentTime)*1000);
      await new Promise(resolve=>window.setTimeout(resolve,Math.min(12000,playbackMs+120)));
      if(context.state!=="running")throw new Error("O navegador interrompeu a saída de áudio durante o teste.");
      return {chunks:chunkCount,sampleRate:lastRate,durationSeconds:playbackMs/1000};
    }finally{
      try{await context.close();}catch{}
    }
  }
  async function testSelectedVoice(){
    const modelId=voiceModelSelect?.value||"";
    if(!modelId||modelId!==voiceSnapshot?.active_model_id||voiceBusy)return;
    voiceBusy=true;updateVoiceControls();
    setVoiceStatus("Iniciando a síntese real e validando a saída de áudio do navegador…");
    try{
      const result=await playVoiceVerificationSample();
      setVoiceStatus("Teste concluído: "+result.chunks+" bloco(s) de áudio · "+result.sampleRate+" Hz. O runtime sintetizou e o navegador reproduziu o áudio.","success");
      await refreshVoiceSettings();
    }catch(error){
      setVoiceStatus("Teste de voz falhou: "+(error.message||"erro desconhecido")+". Abra os detalhes técnicos abaixo para consultar o estado do runtime.","warn");
      await refreshVoiceSettings();
    }finally{
      voiceBusy=false;updateVoiceControls();
    }
  }
  if(voiceModelSelect)voiceModelSelect.addEventListener("change",updateVoiceControls);
  if(voiceRefreshButton)voiceRefreshButton.addEventListener("click",refreshVoiceSettings);
  if(voiceActivateButton)voiceActivateButton.addEventListener("click",activateSelectedVoice);
  if(voiceTestButton)voiceTestButton.addEventListener("click",testSelectedVoice);
}
