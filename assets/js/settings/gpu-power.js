// Limite de energia da GPU.
import {GPU_POWER_URL} from "../core/config.js";
import {$} from "../core/dom.js";

export function installGpuPowerSettings(setup){
  Object.assign(setup,{refreshGpuPower});
  const gpuStatus=$("gpuPowerStatus"),gpuValue=$("gpuPowerValue"),gpuWatts=$("gpuPowerWatts");
  const gpuRange=$("gpuPowerRange"),gpuDetail=$("gpuPowerDetail"),gpuApply=$("gpuPowerApply");
  const gpuPowerPreviewStatus=$("gpuPowerPreviewStatus");
  let gpuPowerTargetPercent=null,gpuPowerCurrentPercent=null;
  let gpuPowerHasSavedPreference=false,gpuPowerRestorePending=false;
  const gpuRefresh=$("gpuPowerRefresh"),gpuPermissionCommand=$("gpuPowerPermissionCommand");
  const gpuCopyPermission=$("gpuPowerCopyPermission");
  function setGpuDetail(message){if(gpuDetail)gpuDetail.textContent=message;}
  function updateGpuRangeLabel(){
    if(!gpuRange)return;
    const selected=Number(gpuRange.value);
    if(gpuValue)gpuValue.textContent=selected+"%";
    if(!gpuPowerPreviewStatus)return;
    if(!Number.isInteger(gpuPowerTargetPercent)){
      setup.setSettingsFeedback(gpuPowerPreviewStatus,"Aguardando a leitura do limite ativo.","loading");
    }else if(selected!==gpuPowerTargetPercent){
      const driverLabel=Number.isInteger(gpuPowerCurrentPercent)
        ?" O driver informa "+gpuPowerCurrentPercent+"%."
        :" A leitura atual do driver está indisponível.";
      setup.setSettingsFeedback(gpuPowerPreviewStatus,"Alteração pendente: "+selected+"% selecionado; "+(gpuPowerHasSavedPreference?"preferência salva: ":"referência atual: ")+gpuPowerTargetPercent+"%."+driverLabel+" Clique em Aplicar limite para solicitar a mudança.","pending");
    }else if(!gpuPowerHasSavedPreference){
      setup.setSettingsFeedback(gpuPowerPreviewStatus,"Leitura atual do driver: "+gpuPowerTargetPercent+"%. Nenhuma preferência foi gravada ainda.","unknown");
    }else if(gpuPowerRestorePending||!Number.isInteger(gpuPowerCurrentPercent)||gpuPowerCurrentPercent!==gpuPowerTargetPercent){
      const driverLabel=Number.isInteger(gpuPowerCurrentPercent)
        ?" leitura atual do driver: "+gpuPowerCurrentPercent+"%."
        :" leitura atual do driver indisponível.";
      setup.setSettingsFeedback(gpuPowerPreviewStatus,"Preferência de "+gpuPowerTargetPercent+"% salva, mas ainda não confirmada pelo driver;"+driverLabel,"pending");
    }else{
      setup.setSettingsFeedback(gpuPowerPreviewStatus,"Confirmado · preferência salva e limite atual do driver em "+gpuPowerTargetPercent+"%.","saved");
    }
  }
  async function refreshGpuPower(){
    if(!gpuStatus||!gpuRange)return;
    gpuStatus.textContent="Verificando driver";gpuStatus.className="status";
    if(gpuApply)gpuApply.disabled=true;
    if(gpuRefresh)gpuRefresh.disabled=true;
    try{
      const response=await fetch(GPU_POWER_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      const savedPercent=Number.isInteger(data.saved_percent)?data.saved_percent:null;
      gpuPowerTargetPercent=savedPercent!==null?savedPercent:(Number.isInteger(data.current_percent)?data.current_percent:null);
      gpuPowerCurrentPercent=Number.isInteger(data.current_percent)?data.current_percent:null;
      gpuPowerHasSavedPreference=savedPercent!==null;
      gpuPowerRestorePending=data.restore_pending===true;
      if(!data.supported){
        gpuStatus.textContent=savedPercent!==null?"Limite salvo · driver indisponível":"Não disponível";
        gpuStatus.className="status warn";
        gpuRange.disabled=true;
        if(savedPercent!==null){
          if(gpuValue)gpuValue.textContent=savedPercent+"%";
          setGpuDetail("A preferência de "+savedPercent+"% está salva no computador, mas o Agent não encontrou o controle AMDGPU power1_cap para reaplicá-la. Ela será verificada novamente quando o driver estiver disponível.");
        }else{
          setGpuDetail("O driver não expôs um controle AMDGPU power1_cap compatível. Nenhum limite foi alterado.");
        }
        if(gpuWatts)gpuWatts.textContent="Controle de potência não detectado";
        setup.setSettingsFeedback(gpuPowerPreviewStatus,
          savedPercent!==null?"Preferência de "+savedPercent+"% salva, mas o driver não disponibiliza o controle para aplicá-la.":"Controle de potência ainda não disponível no driver.",
          savedPercent!==null?"pending":"unknown");
        return;
      }
      gpuRange.min=String(Math.max(30,Number(data.min_percent)||30));
      gpuRange.max="100";
      const desiredPercent=savedPercent!==null?savedPercent:(Number(data.current_percent)||100);
      gpuRange.value=String(Math.min(100,Math.max(Number(gpuRange.min),desiredPercent)));
      gpuRange.disabled=!data.writable;
      updateGpuRangeLabel();
      updateGpuRangeLabel();
      const actualWatts=Number(data.current_watts);
      const savedLabel=savedPercent!==null?" · Salvo: "+savedPercent+"%":"";
      if(gpuWatts)gpuWatts.textContent="Atual no driver: "+actualWatts.toFixed(1)+" W"+savedLabel+
        " · Faixa: "+Number(data.min_watts).toFixed(1)+"–"+Number(data.max_watts).toFixed(1)+" W";
      if(data.restore_pending){
        gpuStatus.textContent="Salvo · aplicação pendente";
        gpuStatus.className="status warn";
      }else if(savedPercent!==null){
        gpuStatus.textContent=data.restored?"Limite restaurado":"Configuração salva neste computador";
        gpuStatus.className="status ok";
      }else{
        gpuStatus.textContent=data.writable?"AMDGPU disponível":"Permissão necessária";
        gpuStatus.className="status "+(data.writable?"ok":"warn");
      }
      if(gpuApply)gpuApply.disabled=!data.writable;
      if(data.restore_pending){
        const pendingReason=data.restore_error==="gpu_power_cap_permission_denied"
          ?"O percentual "+savedPercent+"% está salvo em preferences.json, mas o Agent ainda não tem permissão para escrever no driver. Configure a permissão dedicada ao grupo ialocal-gpu e entre novamente na sessão; ao atualizar esta página, o Agent tentará aplicar o valor salvo."
          :"O percentual "+savedPercent+"% está salvo neste computador, mas ainda não corresponde ao limite ativo do driver. O Agent tentará reaplicá-lo quando o controle estiver disponível.";
        setGpuDetail(pendingReason);
      }else if(data.restored){
        setGpuDetail("Limite restaurado automaticamente da configuração local: "+savedPercent+"% · "+actualWatts.toFixed(1)+" W. O valor será conferido novamente quando esta página for aberta.");
      }else if(savedPercent!==null){
        setGpuDetail("Configuração local e driver estão sincronizados. O alvo de "+savedPercent+"% está salvo em preferences.json e o limite atual é "+actualWatts.toFixed(1)+" W.");
      }else if(data.writable){
        setGpuDetail("Controle ativo. Ao clicar em Aplicar, o percentual escolhido será gravado no computador e restaurado automaticamente quando esta página consultar o Agent.");
      }else{
        setGpuDetail("O driver oferece o controle, mas o agente não tem permissão de escrita. Configure a permissão dedicada para o grupo ialocal-gpu; depois será necessário sair e entrar novamente na sessão.");
      }
      if(data.writable){
        if(gpuPermissionCommand)gpuPermissionCommand.hidden=true;
        if(gpuCopyPermission)gpuCopyPermission.hidden=true;
      }else{
        if(gpuPermissionCommand){gpuPermissionCommand.textContent=data.permission_setup_command||"";gpuPermissionCommand.hidden=!data.permission_setup_command;}
        if(gpuCopyPermission)gpuCopyPermission.hidden=!data.permission_setup_command;
      }
    }catch(error){
      gpuStatus.textContent="Agente indisponível";gpuStatus.className="status warn";
      gpuRange.disabled=true;
      setGpuDetail("Não foi possível consultar a configuração local da GPU: "+(error.message||"erro de conexão"));
    }finally{if(gpuRefresh)gpuRefresh.disabled=false;}
  }
  async function applyGpuPower(){
    if(!gpuRange||!gpuApply)return;
    const percent=Number(gpuRange.value);
    gpuApply.disabled=true;gpuStatus.textContent="Salvando e aplicando…";
    setup.setSettingsFeedback(gpuPowerPreviewStatus,"Enviando "+percent+"% ao Agent e ao driver…","saving");
    try{
      const response=await fetch(GPU_POWER_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({percent})});
      const data=await response.json();
      if(!response.ok){
        const messages={invalid_gpu_power_percent:"Escolha um limite entre 30% e 100%.",
          gpu_power_settings_write_failed:"Não foi possível gravar a preferência no arquivo local do Agent.",
          gpu_power_cap_permission_denied:"O limite foi recebido, mas o sistema negou a escrita no driver.",
          amd_power_cap_unavailable:"O driver AMDGPU não disponibiliza este controle.",
          gpu_power_cap_apply_failed:"O driver recusou a alteração do limite de potência."};
        throw new Error(messages[data.error]||data.error||("HTTP "+response.status));
      }
      await refreshGpuPower();
      if(data.saved&&data.applied){
        gpuPowerTargetPercent=percent;
        gpuPowerCurrentPercent=percent;
        gpuPowerHasSavedPreference=true;
        gpuPowerRestorePending=false;
        gpuStatus.textContent="Salvo e aplicado";gpuStatus.className="status ok";
        setup.setSettingsFeedback(gpuPowerPreviewStatus,"Confirmado: "+percent+"% foi salvo e aplicado ao driver.","saved");
        setup.setNotice("Limite de potência salvo no computador e aplicado à GPU.");
      }else if(data.saved){
        gpuPowerTargetPercent=percent;
        gpuPowerHasSavedPreference=true;
        gpuPowerRestorePending=true;
        gpuStatus.textContent="Salvo · aguardando aplicação";gpuStatus.className="status warn";
        setup.setSettingsFeedback(gpuPowerPreviewStatus,"Preferência de "+percent+"% salva, mas o driver ainda não confirmou a aplicação.","pending");
        if(data.restore_error==="gpu_power_cap_permission_denied"){
          setGpuDetail("O limite de "+percent+"% foi salvo no computador, mas ainda não foi aplicado por falta de permissão no driver. Configure o acesso do grupo ialocal-gpu e atualize esta página para tentar novamente.");
        }else{
          setGpuDetail("O limite de "+percent+"% foi salvo no computador. A aplicação será repetida assim que o controle AMDGPU estiver disponível.");
        }
        setup.setNotice("Preferência da GPU salva. A aplicação física ainda está pendente.");
      }else{
        throw new Error("O Agent não confirmou a persistência da configuração.");
      }
    }catch(error){
      setGpuDetail(error.message||"Não foi possível salvar o limite.");
      setup.setSettingsFeedback(gpuPowerPreviewStatus,error.message||"Não foi possível salvar e aplicar o limite.","error");
      gpuStatus.textContent="Falha ao salvar";gpuStatus.className="status warn";
    }finally{gpuApply.disabled=gpuRange.disabled;}
  }
  if(gpuRefresh)gpuRefresh.addEventListener("click",refreshGpuPower);
  if(gpuRange)gpuRange.addEventListener("input",updateGpuRangeLabel);
  if(gpuApply)gpuApply.addEventListener("click",applyGpuPower);
  if(gpuCopyPermission&&gpuPermissionCommand)gpuCopyPermission.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(gpuPermissionCommand.textContent);gpuCopyPermission.textContent="Comando copiado";}
    catch{gpuCopyPermission.textContent="Selecione e copie o comando acima";}
  });
}
