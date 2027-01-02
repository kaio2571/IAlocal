// Painel de prévia e execução de arquivos.
import {CHAT_EXECUTE_URL} from "../core/config.js";
import {$} from "../core/dom.js";
import {extractRuntimeEventFrames} from "./intent.js";
import {buildGeneratedPreviewDocument, buildJavaScriptPreviewDocument} from "./code-artifacts.js";

export function installChatRuntimeDock(chat){
  const {select}=chat;
  Object.assign(chat,{setRuntimeArtifact});
  const runtimeFrame=$("runtimeFrame"),runtimeEditor=$("runtimeEditor"),runtimeOutput=$("runtimeOutput"),runtimeDock=$("chatRuntimeDock");
  const runtimeFileName=$("runtimeFileName"),runtimeFileLanguage=$("runtimeFileLanguage");
  const runtimeRunButton=$("runtimeRunButton"),runtimeStatus=$("runtimeStatus");
  const runtimeInputForm=$("runtimeInputForm"),runtimeInput=$("runtimeInput"),runtimeInputSend=$("runtimeInputSend"),runtimeStopButton=$("runtimeStopButton");
  Object.assign(chat,{runtimeEditor});
  let runtimeSessionId=null;
  const runtimePlaceholder=$("runtimePlaceholder"),runtimeFooterText=$("runtimeFooterText");
  chat.selectedRuntimeArtifact=null;
  chat.selectedRuntimeFiles=[];
  function setRuntimeStatus(message,kind){
    runtimeStatus.textContent=message;
    runtimeStatus.className="runtime-status"+(kind?" is-"+kind:"");
  }
  function setRuntimeArtifact(file,files){
    chat.selectedRuntimeArtifact=file||null;
    chat.selectedRuntimeFiles=Array.isArray(files)?files:[];
    if(!file){
      runtimeFileName.textContent="Nenhum arquivo selecionado";
      runtimeFileLanguage.textContent="Gere um arquivo para começar";
      runtimePlaceholder.hidden=false;runtimeFrame.hidden=true;runtimeEditor.hidden=true;runtimeOutput.hidden=true;
      runtimeRunButton.disabled=true;runtimeRunButton.textContent="Executar";
      setRuntimeStatus("Aguardando arquivo");
      return;
    }
    const language=String(file.language||"").toLowerCase();
    const filename=String(file.filename||"arquivo");
    const extension=filename.split(".").pop().toLowerCase();
    runtimeFileName.textContent=filename;
    runtimeFileLanguage.textContent=language.toUpperCase()+" · "+file.content.length.toLocaleString("pt-BR")+" caracteres";
    runtimePlaceholder.hidden=true;
    runtimeFrame.hidden=true;runtimeEditor.hidden=true;runtimeOutput.hidden=true;
    runtimeRunButton.disabled=false;
    runtimeFrame.removeAttribute("srcdoc");
    if(["html","htm"].includes(extension)||["html","htm"].includes(language)){
      runtimeFrame.hidden=false;
      runtimeFrame.srcdoc=buildGeneratedPreviewDocument(file,chat.selectedRuntimeFiles);
      runtimeRunButton.textContent="Atualizar";
      setRuntimeStatus("HTML ativo","ready");
      runtimeFooterText.textContent="HTML/CSS/JS em iframe isolado; rede externa bloqueada.";
    }else if(["py","python"].includes(extension)||["python","python3","py"].includes(language)){
      runtimeEditor.hidden=false;runtimeOutput.hidden=false;
      runtimeEditor.value=file.content;
      runtimeOutput.textContent="Clique em Executar para iniciar o Python no ambiente isolado.";
      runtimeRunButton.textContent="Executar Python";
      setRuntimeStatus("Python pronto","ready");
      runtimeFooterText.textContent="Python via systemd-run: rede privada, limites de CPU/memória e diretório temporário.";
    }else if(["js","mjs"].includes(extension)||["javascript","js","node"].includes(language)){
      runtimeFrame.hidden=false;
      runtimeFrame.srcdoc=buildJavaScriptPreviewDocument(file.content);
      runtimeRunButton.textContent="Executar novamente";
      setRuntimeStatus("JavaScript ativo","ready");
      runtimeFooterText.textContent="JavaScript executado em iframe isolado; conexões externas bloqueadas.";
    }else{
      runtimeEditor.hidden=false;runtimeEditor.value=file.content;
      runtimeOutput.hidden=false;
      runtimeOutput.textContent="Não há runtime habilitado para "+language.toUpperCase()+" neste ambiente. O código pode ser visualizado e baixado.";
      runtimeRunButton.disabled=true;runtimeRunButton.textContent="Runtime indisponível";
      setRuntimeStatus("Sem executor","error");
      runtimeFooterText.textContent="Este tipo de arquivo ainda não possui executor integrado.";
    }
    document.querySelectorAll(".chat-generated-file").forEach(card=>card.classList.toggle("is-active",card.dataset.filename===filename));
  }
  async function runSelectedArtifact(){
    if(!chat.selectedRuntimeArtifact)return;
    const language=String(chat.selectedRuntimeArtifact.language||"").toLowerCase();
    const filename=String(chat.selectedRuntimeArtifact.filename||"").toLowerCase();
    const isPython=["python","python3","py"].includes(language)||filename.endsWith(".py");
    if(isPython){
      runtimeRunButton.disabled=true;runtimeRunButton.textContent="Executando…";
      runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;if(runtimeInput)runtimeInput.value="";
      runtimeOutput.textContent="Executando em ambiente isolado…";
      setRuntimeStatus("Executando Python");
      try{
        runtimeOutput.textContent="";
        const inspectResponse=await fetch(CHAT_EXECUTE_URL.replace("/execute","/dependencies/inspect"),{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",body:JSON.stringify({source:runtimeEditor.value})
        });
        const dependencies=await inspectResponse.json();
        if(!inspectResponse.ok)throw new Error(dependencies.error||"Falha ao analisar dependências.");
        if(dependencies.python&&dependencies.python.length){
          const packageNames=dependencies.python.join(", ");
          if(!window.confirm("Dependências Python ausentes:\n\n"+packageNames+"\n\nInstalar em ambiente virtual isolado do IAlocal?"))throw new Error("Instalação cancelada pelo usuário.");
          setRuntimeStatus("Instalando dependências…");
          runtimeOutput.textContent="Preparando ambiente virtual isolado…\n";
          const installResponse=await fetch(CHAT_EXECUTE_URL.replace("/execute","/dependencies/install"),{
            method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
            targetAddressSpace:"loopback",body:JSON.stringify({packages:dependencies.python,approved:true})
          });
          const installation=await installResponse.json();
          if(!installResponse.ok||!installation.success)throw new Error(installation.output||installation.error||"Falha na instalação de dependências.");
          runtimeOutput.textContent="Dependências instaladas: "+packageNames+"\n\n";
        }
        if(dependencies.system&&dependencies.system.length)runtimeOutput.textContent+="Dependências do sistema detectadas (instalação manual necessária):\n"+dependencies.system.map(item=>item.module+" → "+item.package+" ("+item.manager+")\n"+item.command).join("\n")+"\n\n";
        if(dependencies.unknown&&dependencies.unknown.length)runtimeOutput.textContent+="Dependências não classificadas; nenhuma instalação automática foi feita: "+dependencies.unknown.join(", ")+"\n\n";
        const response=await fetch(CHAT_EXECUTE_URL.replace("/execute","/execute/stream"),{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",
          body:JSON.stringify({language:"python",source:runtimeEditor.value,model:select.value})
        });
        if(!response.ok||!response.body){
          let failure={};try{failure=await response.json();}catch{}
          const errors={python_runtime_unavailable:"Runtime Python indisponível. Atualize o IAlocal Agent e confirme que systemd-run está instalado.",invalid_runtime_request:"Código inválido ou acima do limite permitido."};
          throw new Error(errors[failure.error]||failure.error||("HTTP "+response.status));
        }
        const reader=response.body.getReader(),decoder=new TextDecoder();
        let pending="",result=null;
        const handleEvent=event=>{
          if(event.type==="output"){
            runtimeOutput.textContent=(runtimeOutput.textContent+String(event.content||"")).slice(-24000);
            runtimeOutput.scrollTop=runtimeOutput.scrollHeight;
          }else if(event.type==="input_ready"){
            runtimeSessionId=event.session_id||null;
            if(runtimeInputForm){runtimeInputForm.hidden=!runtimeSessionId;if(runtimeSessionId){runtimeInput.disabled=false;runtimeInputSend.disabled=false;runtimeInput.focus();}}
            if(runtimeSessionId)setRuntimeStatus("Terminal interativo disponível","ready");
          }else if(event.type==="status"){
            if(event.reset_output)runtimeOutput.textContent="";
            setRuntimeStatus(event.message||"Executando Python");
          }else if(event.type==="complete"){
            result=event.result||{};
          }else if(event.type==="error"){
            throw new Error(event.error||"Falha na execução Python");
          }
        };
        while(true){
          const {value,done}=await reader.read();
          pending+=decoder.decode(value||new Uint8Array(),{stream:!done});
          const parsed=extractRuntimeEventFrames(pending,done);
          pending=parsed.remainder;
          for(const frame of parsed.frames)handleEvent(JSON.parse(frame));
          if(done)break;
        }
        if(!result)throw new Error("O agente encerrou o fluxo sem retornar o resultado final.");
        runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;
        if(result.source&&result.source!==runtimeEditor.value){
          runtimeEditor.value=result.source;
          chat.selectedRuntimeArtifact={...chat.selectedRuntimeArtifact,content:result.source};
          const fileIndex=chat.selectedRuntimeFiles.findIndex(file=>file.filename===chat.selectedRuntimeArtifact.filename);
          if(fileIndex>=0)chat.selectedRuntimeFiles[fileIndex]={...chat.selectedRuntimeFiles[fileIndex],content:result.source};
        }
        if(!runtimeOutput.textContent.trim())runtimeOutput.textContent=result.output||(result.success?"(execução concluída sem saída)":"Falha sem diagnóstico textual.");
        if(result.repair?.applied&&result.repair?.validated){
          runtimeOutput.textContent+="\n\nCorreção pontual aplicada e validada.";
        }else if(result.repair?.reason==="validation_failed"){
          runtimeOutput.textContent+="\n\nA correção candidata falhou na validação. O código original foi preservado no editor.";
        }else if(result.repair?.attempted){
          runtimeOutput.textContent+="\n\nNão foi possível aplicar uma correção pontual segura. O código original foi preservado.";
        }else if(result.repair?.reason==="execution_limit"){
          runtimeOutput.textContent+="\n\nA autocorreção foi ignorada porque a execução atingiu um limite de segurança.";
        }
        setRuntimeStatus(result.success?"Execução concluída":result.execution_limit==="cpu"?"Interrompido · limite de CPU":result.execution_limit==="output_limit"?"Interrompido · limite de saída":result.execution_limit==="wall_time"||result.timed_out?"Interrompido · tempo máximo":"Código retornou erro · saída "+String(result.exit_code??"desconhecida"),result.success?"ready":"error");
      }catch(error){
        runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;
        runtimeOutput.textContent=error.message||"Falha ao executar Python.";
        setRuntimeStatus("Falha na execução","error");
      }finally{
        runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;
        runtimeRunButton.disabled=false;runtimeRunButton.textContent="Executar novamente";
      }
      return;
    }
    if(runtimeFrame&&chat.selectedRuntimeArtifact){
      if(filename.endsWith(".html")||filename.endsWith(".htm")){
        runtimeFrame.srcdoc=buildGeneratedPreviewDocument(chat.selectedRuntimeArtifact,chat.selectedRuntimeFiles);
      }else if(filename.endsWith(".js")||language==="javascript"){
        runtimeFrame.srcdoc=buildJavaScriptPreviewDocument(chat.selectedRuntimeArtifact.content);
      }
    }
  }
  const runtimeCloseButton=$("runtimeCloseButton");
  function closeRuntimeDock(){
    if(runtimeSessionId&&runtimeStopButton)runtimeStopButton.click();
    if(runtimeFrame){runtimeFrame.srcdoc="";runtimeFrame.removeAttribute("srcdoc");}
    if(runtimeInputForm)runtimeInputForm.hidden=true;
    if(runtimeOutput){runtimeOutput.textContent="";runtimeOutput.hidden=true;}
    if(runtimeEditor){runtimeEditor.value="";runtimeEditor.hidden=true;}
    if(runtimeFrame)runtimeFrame.hidden=true;
    chat.selectedRuntimeArtifact=null;chat.selectedRuntimeFiles=[];
    document.querySelectorAll(".chat-generated-file.is-active").forEach(card=>card.classList.remove("is-active"));
    if(runtimePlaceholder)runtimePlaceholder.hidden=false;
    if(runtimeRunButton){runtimeRunButton.disabled=true;runtimeRunButton.textContent="Executar";}
    if(runtimeFileName)runtimeFileName.textContent="Nenhum arquivo selecionado";
    if(runtimeFileLanguage)runtimeFileLanguage.textContent="Selecione um arquivo para abrir";
    if(runtimeFooterText)runtimeFooterText.textContent="Selecione um arquivo gerado para iniciar a visualização.";
    setRuntimeStatus("Aguardando arquivo");
    if(runtimeDock)runtimeDock.hidden=true;
  }
  runtimeCloseButton?.addEventListener("click",closeRuntimeDock);
  window.addEventListener("ialocal:select-artifact",event=>{
    const detail=event.detail||{};
    if(!detail.file)return;
    if(runtimeDock)runtimeDock.hidden=false;
    setRuntimeArtifact(detail.file,detail.files);
  });
  window.addEventListener("message",event=>{
    if(!runtimeFrame||event.source!==runtimeFrame.contentWindow||!event.data||event.data.type!=="ialocal-runtime-console")return;
    const line=(event.data.kind==="error"?"ERRO: ":"")+String(event.data.text||"");
    runtimeOutput.hidden=false;
    runtimeOutput.textContent=(runtimeOutput.textContent+"\n"+line).trim().slice(-24000);
  });
  runtimeRunButton?.addEventListener("click",runSelectedArtifact);
  runtimeInputForm?.addEventListener("submit",async event=>{
    event.preventDefault();
    if(!runtimeSessionId||!runtimeInput)return;
    const sessionId=runtimeSessionId,value=runtimeInput.value;
    runtimeInput.disabled=true;runtimeInputSend.disabled=true;
    try{
      const response=await fetch(CHAT_EXECUTE_URL.replace("/execute","/input"),{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({session_id:sessionId,input:value})
      });
      const data=await response.json();
      if(!response.ok||!data.success)throw new Error(data.error||"A sessão não aceita mais entradas.");
      runtimeOutput.textContent+="\n"+value+"\n";runtimeOutput.scrollTop=runtimeOutput.scrollHeight;runtimeInput.value="";
    }catch(error){setRuntimeStatus(error.message||"Falha ao enviar entrada","error");}
    finally{if(runtimeSessionId===sessionId){runtimeInput.disabled=false;runtimeInputSend.disabled=false;runtimeInput.focus();}}
  });
  runtimeStopButton?.addEventListener("click",async()=>{
    if(!runtimeSessionId)return;
    const sessionId=runtimeSessionId;runtimeStopButton.disabled=true;
    try{
      const response=await fetch(CHAT_EXECUTE_URL.replace("/execute","/stop"),{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({session_id:sessionId})
      });
      const data=await response.json();
      if(!response.ok||!data.success)throw new Error(data.error||"Não foi possível encerrar a sessão.");
      setRuntimeStatus("Encerrando execução…");
    }catch(error){setRuntimeStatus(error.message||"Falha ao encerrar","error");}
    finally{runtimeStopButton.disabled=false;}
  });
}
