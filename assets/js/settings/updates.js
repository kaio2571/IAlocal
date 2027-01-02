// Verificação e aplicação de atualizações.
import {UPDATE_APPLY_URL, UPDATE_CHECK_URL, UPDATE_STATUS_URL} from "../core/config.js";
import {$} from "../core/dom.js";

export function installUpdateSettings(setup){
  Object.assign(setup,{checkUpdates});
  const updateBadge=$("selfUpdateBadge"),updateInfo=$("selfUpdateInfo");
  const updateCheck=$("selfUpdateCheck"),updateApply=$("selfUpdateApply");
  let updateCommit="";
  function setUpdateState(label,detail,kind=""){
    if(updateBadge){updateBadge.textContent=label;updateBadge.className="status"+(kind?" "+kind:"");}
    if(updateInfo)updateInfo.textContent=detail||"";
  }
  async function checkUpdates(){
    if(!updateCheck||!updateApply)return;
    updateCheck.disabled=true;updateApply.disabled=true;setUpdateState("Consultando","Consultando a versão mais recente do IAlocal Agent…");
    try{
      const response=await fetch(UPDATE_CHECK_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const payload=await response.json().catch(()=>({}));
      const data=payload&&typeof payload==="object"?payload:{};
      if(!response.ok){
        const code=String(data.error||"");
        const serverMessage=String(data.message||"");
        const diagnostic=[code,serverMessage].filter(Boolean).join(": ");
        const failure=new Error("HTTP "+response.status+(diagnostic?": "+diagnostic:""));
        failure.httpStatus=response.status;
        failure.code=code;
        throw failure;
      }
      updateCommit=data.latest_commit||"";
      const automatic=data.automatic_updates||{};
      const automaticLabel=automatic.enabled
        ? "Atualização automática ativa: verificação a cada "+String(automatic.interval_hours||12)+" horas."
        : "Agendador automático não detectado. Execute uma vez a instalação ou atualize o Agent para habilitá-lo.";
      const lastUpdate=data.last_update||{};
      if(data.update_available && ["scheduled","running"].includes(lastUpdate.status)){
        setUpdateState("Atualizando automaticamente",automaticLabel+" Commit "+String(lastUpdate.commit||updateCommit).slice(0,12)+" em processamento.","ok");
        updateApply.disabled=true;
      }else if(data.update_available){
        setUpdateState("Atualização disponível",automaticLabel+" Versão instalada: "+String(data.installed_version||data.current_version||"desconhecida")+". Nova versão do Agent: "+String(data.latest_agent_version||"disponível")+".", "warn");
        updateApply.disabled=!/^[0-9a-f]{40}$/.test(updateCommit);
      }else{
        setUpdateState("Atualizado",automaticLabel+" Versão "+String(data.installed_version||data.current_version||"do Agent")+" instalada. Mudanças apenas no site não reinstalam o Agent.","ok");
      }
    }catch(error){
      updateCommit="";
      const detail=String(error.message||"");
      if(error.httpStatus===404 || /HTTP 404|not_found/i.test(detail)){
        setUpdateState("Endpoint de atualização ausente",
          "O Agent respondeu, mas não reconheceu GET /v1/update/check. O pacote pode ter sido instalado sem que o processo ativo carregasse a nova versão. Não execute o instalador novamente ainda; confirme o serviço local e tente verificar outra vez. Diagnóstico: "+detail,
          "warn");
      }else if(/update_check_failed/i.test(detail)){
        setUpdateState("Falha na verificação",
          "O Agent reconheceu a rota de atualização, mas a consulta interna falhou. Isso não significa que o atualizador esteja ausente; não repita a instalação por causa deste erro. Diagnóstico: "+detail,
          "warn");
      }else{
        setUpdateState("Indisponível","Não foi possível consultar o GitHub ou o agente local: "+(detail||"erro de conexão"),"warn");
      }
    }finally{updateCheck.disabled=false;}
  }
  async function applyUpdate(){
    if(!updateCommit||!updateApply)return;
    if(!window.confirm("Instalar o commit "+updateCommit.slice(0,12)+" da branch main? O IAlocal Agent será reiniciado. Os modelos e arquivos de memória não serão removidos."))return;
    updateApply.disabled=true;updateCheck.disabled=true;
    setUpdateState("Preparando","Solicitando atualização segura ao agente local…");
    try{
      const response=await fetch(UPDATE_APPLY_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({commit_sha:updateCommit})});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      setUpdateState("Instalando","Commit "+updateCommit.slice(0,12)+" recebido. O agente está criando backup, validando e instalando os arquivos…");
      for(let attempt=0;attempt<90;attempt++){
        await new Promise(resolve=>window.setTimeout(resolve,2000));
        try{
          const statusResponse=await fetch(UPDATE_STATUS_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
          if(!statusResponse.ok)continue;
          const status=await statusResponse.json();
          if(status.status==="success"){
            setUpdateState("Atualização concluída","Commit "+String(status.commit||updateCommit).slice(0,12)+" instalado. Recarregando a interface…","ok");
            window.setTimeout(()=>window.location.reload(),1200);return;
          }
          if(status.status==="failed"){
            const failure=new Error(status.error||"A instalação falhou; o backup foi restaurado quando possível.");
            failure.updateFailed=true;throw failure;
          }
        }catch(error){
          if(error.updateFailed)throw error;
          // The local agent intentionally restarts during installation; network errors are expected.
        }
      }
      throw new Error("Tempo de espera excedido. Verifique o serviço ialocal-agent e o estado da atualização.");
    }catch(error){
      setUpdateState("Falha na atualização",error.message||"Não foi possível atualizar.","warn");
      updateApply.disabled=false;
    }finally{updateCheck.disabled=false;}
  }
  if(updateCheck)updateCheck.addEventListener("click",checkUpdates);
  if(updateApply)updateApply.addEventListener("click",applyUpdate);
}
