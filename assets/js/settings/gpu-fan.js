// Curva e estado da ventoinha da GPU.
import {GPU_FAN_URL} from "../core/config.js";
import {$} from "../core/dom.js";

export function installGpuFanSettings(setup){
  Object.assign(setup,{refreshGpuFan});
  const gpuFanStatus=$("gpuFanStatus"),gpuFanEnabled=$("gpuFanEnabled"),gpuFanProfile=$("gpuFanProfile");
  const gpuFanMaxRpm=$("gpuFanMaxRpm"),gpuFanMaxRpmValue=$("gpuFanMaxRpmValue");
  const gpuFanRpmScaleMin=$("gpuFanRpmScaleMin"),gpuFanRpmScaleMax=$("gpuFanRpmScaleMax");
  const gpuFanRpm=$("gpuFanRpm"),gpuFanPwm=$("gpuFanPwm"),gpuFanControlTemp=$("gpuFanControlTemp");
  const gpuFanEdge=$("gpuFanEdge"),gpuFanJunction=$("gpuFanJunction"),gpuFanMemory=$("gpuFanMemory");
  const gpuFanApply=$("gpuFanApply"),gpuFanRefresh=$("gpuFanRefresh"),gpuFanDetail=$("gpuFanDetail");
  const gpuFanPermissionCommand=$("gpuFanPermissionCommand"),gpuFanCopyPermission=$("gpuFanCopyPermission");
  const gpuFanFeedback=$("gpuFanFeedback");
  let gpuFanSavedSettings=null;
  setup.gpuFanBusy=false;
  let gpuFanRefreshing=false;
  function setGpuFanDetail(message){if(gpuFanDetail)gpuFanDetail.textContent=message;}
  function updateGpuFanPendingFeedback(){
    if(!gpuFanFeedback)return;
    if(!gpuFanSavedSettings){
      setup.setSettingsFeedback(gpuFanFeedback,"Aguardando a leitura do perfil salvo pelo Agent.","loading");
      return;
    }
    const currentEnabled=Boolean(gpuFanEnabled?.checked);
    const currentProfile=String(gpuFanProfile?.value||"balanced");
    const currentMax=Number(gpuFanMaxRpm?.value);
    const maxChanged=gpuFanSavedSettings.maxRpm!==null&&Number.isFinite(currentMax)
      &&Math.round(currentMax)!==Math.round(gpuFanSavedSettings.maxRpm);
    const changed=currentEnabled!==gpuFanSavedSettings.enabled
      ||currentProfile!==gpuFanSavedSettings.profile
      ||maxChanged;
    if(changed){
      setup.setSettingsFeedback(gpuFanFeedback,"Alterações pendentes · aplique o perfil para atualizar o controlador em segundo plano.","pending");
    }else if(gpuFanSavedSettings.restorePending){
      setup.setSettingsFeedback(gpuFanFeedback,"Preferências salvas · ativação do controlador ainda pendente.","pending");
    }else if(gpuFanSavedSettings.supported){
      setup.setSettingsFeedback(gpuFanFeedback,gpuFanSavedSettings.enabled
        ?"Perfil salvo · controlador térmico "+(gpuFanSavedSettings.active?"ativo":"aguardando ativação")+"."
        :"Perfil salvo · controle adaptativo desligado e modo automático do driver preservado.","saved");
    }else{
      setup.setSettingsFeedback(gpuFanFeedback,"Leitura do controlador indisponível; nenhuma alteração foi presumida.","unknown");
    }
  }
  function updateGpuFanRpmLabel(){
    if(!gpuFanMaxRpmValue||!gpuFanMaxRpm)return;
    const value=Number(gpuFanMaxRpm.value);
    gpuFanMaxRpmValue.textContent=Number.isFinite(value)?value.toLocaleString("pt-BR")+" RPM":"— RPM";
  }
  function updateGpuFanApplyState(data){
    if(!gpuFanApply)return;
    const wantsEnabled=Boolean(gpuFanEnabled?.checked);
    gpuFanApply.disabled=setup.gpuFanBusy||(wantsEnabled&&(!data.supported||!data.writable||!data.service_installed||(!data.service_active&&data.mode!==2)));
  }
  async function refreshGpuFan(syncControls=true){
    if(!gpuFanStatus||gpuFanRefreshing)return;
    gpuFanRefreshing=true;
    if(gpuFanRefresh)gpuFanRefresh.disabled=true;
    try{
      const response=await fetch(GPU_FAN_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      const sensors=data.sensors||{};
      gpuFanSavedSettings={
        enabled:data.saved_enabled===true,
        profile:String(data.saved_profile||"balanced"),
        maxRpm:data.saved_max_rpm!==null&&data.saved_max_rpm!==undefined&&Number.isFinite(Number(data.saved_max_rpm))&&Number(data.saved_max_rpm)>0
          ?Number(data.saved_max_rpm):(data.fan_max_rpm!==null&&data.fan_max_rpm!==undefined&&Number.isFinite(Number(data.fan_max_rpm))&&Number(data.fan_max_rpm)>0?Number(data.fan_max_rpm):null),
        restorePending:data.restore_pending===true,
        supported:data.supported===true,
        active:data.service_active===true
      };
      if(syncControls){
        if(gpuFanEnabled)gpuFanEnabled.checked=data.saved_enabled===true;
        if(gpuFanProfile)gpuFanProfile.value=data.saved_profile||"balanced";
      }
      const driverMaxRpm=Number(data.fan_max_rpm);
      const minimumRpm=Number(data.minimum_configurable_rpm);
      if(gpuFanMaxRpm){
        const current=Number(gpuFanMaxRpm.value);
        if(Number.isFinite(driverMaxRpm)&&driverMaxRpm>0&&Number.isFinite(minimumRpm)&&minimumRpm>0&&minimumRpm<=driverMaxRpm){
          gpuFanMaxRpm.min=String(minimumRpm);
          gpuFanMaxRpm.max=String(driverMaxRpm);
          gpuFanMaxRpm.step=String(driverMaxRpm>=2500?25:10);
          if(syncControls){
            const saved=Number(data.saved_max_rpm);
            gpuFanMaxRpm.value=String(Number.isFinite(saved)?Math.max(minimumRpm,Math.min(driverMaxRpm,saved)):driverMaxRpm);
          }else if(!Number.isFinite(current)||current<minimumRpm||current>driverMaxRpm){
            gpuFanMaxRpm.value=String(driverMaxRpm);
          }
          gpuFanMaxRpm.disabled=!data.supported;
          if(gpuFanRpmScaleMin)gpuFanRpmScaleMin.textContent=minimumRpm.toLocaleString("pt-BR")+" RPM";
          if(gpuFanRpmScaleMax)gpuFanRpmScaleMax.textContent="Máximo do driver: "+driverMaxRpm.toLocaleString("pt-BR")+" RPM";
        }else{
          gpuFanMaxRpm.disabled=true;
          if(gpuFanRpmScaleMin)gpuFanRpmScaleMin.textContent="Não informado";
          if(gpuFanRpmScaleMax)gpuFanRpmScaleMax.textContent="Limite do driver indisponível";
        }
        updateGpuFanRpmLabel();
      }
      const rpm=data.fan_rpm===null||data.fan_rpm===undefined?NaN:Number(data.fan_rpm);
      const pwm=data.pwm_percent===null||data.pwm_percent===undefined?NaN:Number(data.pwm_percent);
      const temperature=data.control_temp_c===null||data.control_temp_c===undefined?NaN:Number(data.control_temp_c);
      if(gpuFanRpm)gpuFanRpm.textContent=Number.isFinite(rpm)&&rpm>=0?rpm.toLocaleString("pt-BR")+" RPM":"— RPM";
      if(gpuFanPwm)gpuFanPwm.textContent=Number.isFinite(pwm)?pwm.toFixed(1).replace(".",",")+"%":"—";
      if(gpuFanControlTemp)gpuFanControlTemp.textContent=Number.isFinite(temperature)?temperature.toFixed(1).replace(".",",")+" °C":"— °C";
      if(gpuFanEdge)gpuFanEdge.textContent=Number.isFinite(Number(sensors.edge))?Number(sensors.edge).toFixed(1).replace(".",",")+" °C":"— °C";
      if(gpuFanJunction)gpuFanJunction.textContent=Number.isFinite(Number(sensors.junction))?Number(sensors.junction).toFixed(1).replace(".",",")+" °C":"— °C";
      if(gpuFanMemory)gpuFanMemory.textContent=Number.isFinite(Number(sensors.memory))?Number(sensors.memory).toFixed(1).replace(".",",")+" °C":"— °C";
      if(!data.supported){
        gpuFanStatus.textContent="AMDGPU sem interface compatível";gpuFanStatus.className="status warn";
        setGpuFanDetail("O driver não expõe os sensores ou os controles PWM necessários. Nenhuma alteração foi feita.");
      }else if(data.service_active){
        const atLimit=Number.isFinite(temperature)&&temperature>=90;
        gpuFanStatus.textContent=atLimit?"Teto de RPM ativo · temperatura crítica":"Controle adaptativo ativo";gpuFanStatus.className=atLimit?"status warn":"status ok";
        setGpuFanDetail(atLimit?"Temperatura crítica detectada. O teto de "+(Number(data.saved_max_rpm)||"configurado")+" RPM continua sendo respeitado; o controlador não o ultrapassa.":"Perfil "+(data.saved_profile||"balanced")+" ativo em segundo plano. Teto configurado: "+(Number(data.saved_max_rpm)||"máximo do driver")+" RPM. Controle térmico: "+(data.control_sensor||"sensor mais quente")+". O serviço continua trabalhando com a página fechada.");
      }else if(data.restore_pending){
        gpuFanStatus.textContent="Aplicação pendente";gpuFanStatus.className="status warn";
        setGpuFanDetail("O controle está salvo como ativo, mas o serviço não está em execução. Verifique as permissões do grupo ialocal-gpu e o estado de ialocal-gpu-fan.service.");
      }else if(data.mode===1){
        gpuFanStatus.textContent="Controle manual externo";gpuFanStatus.className="status warn";
        setGpuFanDetail("Outro processo deixou o driver em modo PWM manual. O IAlocal não assumirá esse controle automaticamente; restaure pwm1_enable=2 antes de ativar.");
      }else if(data.mode===0){
        gpuFanStatus.textContent="PWM desabilitado pelo driver";gpuFanStatus.className="status warn";
        setGpuFanDetail("O driver informa pwm1_enable=0. O IAlocal não assumirá o controle até que o modo automático do driver esteja disponível.");
      }else if(!data.writable){
        gpuFanStatus.textContent="Permissão necessária";gpuFanStatus.className="status warn";
        setGpuFanDetail("A ventoinha é detectada, mas o Agent não pode escrever em pwm1/pwm1_enable. Execute o helper abaixo e entre novamente na sessão.");
      }else if(!data.service_installed){
        gpuFanStatus.textContent="Atualize o Agent";gpuFanStatus.className="status warn";
        setGpuFanDetail("O hardware é compatível, mas a unidade systemd do controlador não está instalada. Atualize o IAlocal Agent para 0.31.45.");
      }else{
        gpuFanStatus.textContent="Controle automático do driver";gpuFanStatus.className="status";
        setGpuFanDetail("Sensores detectados. Ative o controlador para substituir temporariamente a curva automática do driver. Ao desativar, o modo automático é restaurado.");
      }
      if(gpuFanEnabled)gpuFanEnabled.disabled=!data.supported&&data.saved_enabled!==true;
      if(gpuFanProfile)gpuFanProfile.disabled=false;
      if(gpuFanPermissionCommand){gpuFanPermissionCommand.textContent=data.permission_setup_command||"";gpuFanPermissionCommand.hidden=Boolean(data.writable)||!data.permission_setup_command;}
      if(gpuFanCopyPermission)gpuFanCopyPermission.hidden=Boolean(data.writable)||!data.permission_setup_command;
      updateGpuFanApplyState(data);
      updateGpuFanPendingFeedback();
    }catch(error){
      gpuFanStatus.textContent="Agent indisponível";gpuFanStatus.className="status warn";
      setGpuFanDetail("Não foi possível consultar os sensores da ventoinha: "+(error.message||"erro de conexão"));
      setup.setSettingsFeedback(gpuFanFeedback,"Falha ao consultar o controlador: "+(error.message||"erro de conexão"),"error");
      if(gpuFanApply)gpuFanApply.disabled=true;
    }finally{gpuFanRefreshing=false;if(gpuFanRefresh)gpuFanRefresh.disabled=false;}
  }
  async function applyGpuFan(){
    if(!gpuFanEnabled||!gpuFanProfile||!gpuFanApply||setup.gpuFanBusy)return;
    setup.gpuFanBusy=true;gpuFanApply.disabled=true;
    let failureMessage="";
    const enabled=gpuFanEnabled.checked,profile=gpuFanProfile.value;
    const fanPayload={enabled,profile};
    if(gpuFanMaxRpm&&!gpuFanMaxRpm.disabled)fanPayload.max_rpm=Number(gpuFanMaxRpm.value);
    gpuFanStatus.textContent=enabled?"Ativando controle térmico…":"Restaurando controle automático…";
    setup.setSettingsFeedback(gpuFanFeedback,"Enviando o perfil térmico ao controlador…","saving");
    try{
      const response=await fetch(GPU_FAN_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify(fanPayload)});
      const data=await response.json();
      if(!response.ok){
        const messages={
          gpu_fan_permission_denied:"Permissão PWM ausente. Execute o helper de permissões e entre novamente na sessão.",
          gpu_fan_service_not_installed:"A unidade do controlador não está instalada. Atualize o Agent para 0.31.47.",
          gpu_fan_manual_control_conflict:"Outro controlador já está no modo manual. Restaure o automático antes de assumir o controle.",
          gpu_fan_driver_control_disabled:"O driver informa pwm1_enable=0. Restaure o controle automático do driver antes de ativar o gerenciador.",
          amd_gpu_fan_unavailable:"O driver AMDGPU não disponibiliza controle de ventoinha compatível.",
          amd_gpu_fan_sensor_read_failed:"Não foi possível ler sensores térmicos válidos da GPU.",
          gpu_fan_service_start_failed:"O systemd não conseguiu iniciar o controlador. Consulte o journal da unidade ialocal-gpu-fan.service.",
          gpu_fan_service_stop_failed:"Não foi possível parar o serviço. Verifique o systemd do usuário.",
          gpu_fan_service_action_failed:"Não foi possível executar a ação do systemd. Consulte o estado e o journal da unidade ialocal-gpu-fan.service.",
          gpu_fan_systemd_unavailable:"O systemd do usuário não está disponível nesta sessão.",
          invalid_gpu_fan_profile:"Selecione um perfil térmico válido.",
          invalid_gpu_fan_max_rpm:"Escolha um teto de RPM dentro da faixa informada pelo driver.",
          gpu_fan_rpm_limit_unavailable:"O driver não forneceu os limites de rotação necessários.",
          gpu_fan_rpm_sensor_unavailable:"Não foi possível confirmar a rotação pelo tacômetro. O controle manual será encerrado para não violar o teto configurado."
        };
        throw new Error(messages[data.error]||data.error||("HTTP "+response.status));
      }
      if(gpuFanEnabled)gpuFanEnabled.checked=data.saved_enabled===true;
      if(gpuFanProfile)gpuFanProfile.value=data.saved_profile||profile;
      if(gpuFanMaxRpm&&Number.isFinite(Number(data.saved_max_rpm)))gpuFanMaxRpm.value=String(data.saved_max_rpm);
      updateGpuFanRpmLabel();
      if(enabled&&data.service_active){
        setup.setSettingsFeedback(gpuFanFeedback,"Perfil salvo e controlador adaptativo confirmado como ativo.","saved");
        setup.setNotice("Controle térmico adaptativo ativado. O serviço permanece ativo em segundo plano.");
      }else if(!enabled){
        setup.setSettingsFeedback(gpuFanFeedback,"Preferências salvas · controle automático original do driver restaurado.","saved");
        setup.setNotice("Controle automático da ventoinha restaurado.");
      }else{
        setup.setSettingsFeedback(gpuFanFeedback,"Preferências salvas, mas a ativação do controlador continua pendente.","pending");
        setup.setNotice("Preferências salvas, mas a ativação do controlador está pendente.");
      }
    }catch(error){
      failureMessage=error&&error.message?error.message:"Não foi possível aplicar o perfil térmico.";
      await refreshGpuFan(false);
      gpuFanStatus.textContent="Falha no controlador";gpuFanStatus.className="status warn";
      setGpuFanDetail(failureMessage);
      setup.setSettingsFeedback(gpuFanFeedback,failureMessage,"error");
    }finally{
      setup.gpuFanBusy=false;
      if(!failureMessage)await refreshGpuFan(false);
    }
  }
  if(gpuFanRefresh)gpuFanRefresh.addEventListener("click",()=>refreshGpuFan(true));
  if(gpuFanApply)gpuFanApply.addEventListener("click",applyGpuFan);
  if(gpuFanEnabled)gpuFanEnabled.addEventListener("change",()=>{updateGpuFanPendingFeedback();void refreshGpuFan(false);});
  if(gpuFanProfile)gpuFanProfile.addEventListener("change",()=>{updateGpuFanPendingFeedback();void refreshGpuFan(false);});
  if(gpuFanMaxRpm)gpuFanMaxRpm.addEventListener("input",()=>{updateGpuFanRpmLabel();updateGpuFanPendingFeedback();});
  if(gpuFanCopyPermission&&gpuFanPermissionCommand)gpuFanCopyPermission.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(gpuFanPermissionCommand.textContent);gpuFanCopyPermission.textContent="Comando copiado";}
    catch{gpuFanCopyPermission.textContent="Selecione e copie o comando acima";}
    window.setTimeout(()=>{gpuFanCopyPermission.textContent="Copiar comando de permissão";},1800);
  });
}
