// Provisionamento do ambiente local.
import {ENVIRONMENT_STATUS_URL} from "../core/config.js";
import {$} from "../core/dom.js";

export function installEnvironmentSettings(setup){
  Object.assign(setup,{refreshEnvironmentProvisioner});
  const environmentPanel=$("environmentProvisionerPanel");
  const environmentBadge=$("environmentProvisionerStatus");
  const environmentSummary=$("environmentProvisionerSummary");
  const environmentGroups=$("environmentProvisionerGroups");
  const environmentLanguages=$("environmentProvisionerLanguages");
  const environmentExecutors=$("environmentProvisionerExecutors");
  const environmentRecommendations=$("environmentProvisionerRecommendations");
  const environmentLimitations=$("environmentProvisionerLimitations");
  const environmentRefresh=$("environmentProvisionerRefresh");
  Object.assign(setup,{environmentRefresh});
  let environmentBusy=false;

  function environmentStateLabel(state){
    const labels={
      ready:"Disponível",validated_by_ci:"Validado pela CI",provided_by_browser:"Fornecido pelo navegador",
      not_in_project:"Não utilizado neste repositório",missing:"Ausente",
      unsupported_version:"Versão incompatível",timeout:"Tempo limite",
      error:"Falha na verificação",unknown:"Não verificado",
      partial:"Parcial",blocked:"Bloqueado",compiled:"Compilado",
      build_pending:"Build pendente",installed_offline:"Instalado · offline",
      found_needs_validation:"Encontrado · validar runtime",found_python_missing:"Python ausente",
      not_prepared:"Não preparado",needs_repair:"Reparo necessário"
    };
    return labels[state]||String(state||"Desconhecido").replaceAll("_"," ");
  }

  function environmentStateClass(state){
    if(["ready","validated_by_ci","provided_by_browser","not_in_project","compiled"].includes(state))return "ok";
    if(["missing","unsupported_version","timeout","error","blocked","needs_repair","found_python_missing","found_python_config_invalid","configuration_invalid"].includes(state))return "warn";
    return "";
  }

  function environmentNode(tag,className,text){
    const node=document.createElement(tag);
    if(className)node.className=className;
    if(text!==undefined)node.textContent=String(text);
    return node;
  }

  function environmentStatusRow(parent,item){
    const row=environmentNode("details","environment-provisioner-row");
    const summary=environmentNode("summary","environment-provisioner-row-summary");
    const indicator=environmentNode("span","environment-provisioner-indicator "+environmentStateClass(item.state));
    indicator.setAttribute("aria-hidden","true");
    const copy=environmentNode("div","environment-provisioner-row-copy");
    const title=environmentNode("strong","",item.label||item.id||"Item");
    const meta=environmentNode("small","environment-provisioner-row-meta",[
      item.version||"",
      item.required?"Obrigatório":"Opcional"
    ].filter(Boolean).join(" · "));
    const status=environmentNode("span","environment-provisioner-state "+environmentStateClass(item.state),environmentStateLabel(item.state));
    const toggle=environmentNode("span","environment-provisioner-row-toggle","Detalhes");
    copy.append(title,meta);
    summary.append(indicator,copy,status,toggle);

    const detail=environmentNode("div","environment-provisioner-row-detail");
    detail.append(environmentNode("p","",item.detail||environmentStateLabel(item.state)));
    if(item.reason)detail.append(environmentNode("small","environment-provisioner-row-reason","Nota: "+item.reason));
    row.append(summary,detail);
    parent.append(row);
  }

  function renderEnvironmentProvisioner(report){
    if(!environmentPanel)return;
    environmentBadge.textContent=report.status==="ready"?"Base obrigatória pronta":"Requisitos pendentes";
    environmentBadge.className="status "+(report.status==="ready"?"ok":"warn");
    const platform=report.platform||{};
    const summary=report.summary||{};
    const requiredReady=Number(summary.required_ready||0);
    const requiredChecks=Number(summary.required_checks||0);
    const optionalReady=Number(summary.optional_ready||0);
    const optionalChecks=Number(summary.optional_checks||0);
    environmentSummary.replaceChildren();
    const summaryMetrics=[
      {
        label:(platform.distribution||platform.system||"Linux")+" · "+(platform.machine||"arquitetura desconhecida"),
        className:"environment-provisioner-summary-chip"
      },
      {
        label:"Agent "+(report.agent_version||"versão desconhecida"),
        className:"environment-provisioner-summary-chip"
      },
      {
        label:"Manifesto "+(report.manifest_version||"desconhecido"),
        className:"environment-provisioner-summary-chip"
      },
      {
        label:"Base obrigatória: "+requiredReady+"/"+requiredChecks,
        className:"environment-provisioner-summary-chip environment-provisioner-summary-chip-metric "+(requiredReady===requiredChecks?"ok":"warn")
      },
      {
        label:"Ferramentas opcionais disponíveis: "+optionalReady+"/"+optionalChecks,
        className:"environment-provisioner-summary-chip environment-provisioner-summary-chip-metric"
      }
    ];
    for(const metric of summaryMetrics)environmentSummary.append(environmentNode("span",metric.className,metric.label));

    environmentGroups.replaceChildren();
    for(const group of report.groups||[]){
      const card=environmentNode("section","environment-provisioner-group");
      const heading=environmentNode("div","environment-provisioner-group-heading");
      const title=environmentNode("h4","",group.label||group.id);
      const count=environmentNode("span","environment-provisioner-group-count",String((group.checks||[]).length)+" itens");
      const status=environmentNode("span","environment-provisioner-state "+environmentStateClass(group.state),environmentStateLabel(group.state));
      const statusGroup=environmentNode("div","environment-provisioner-group-status");
      statusGroup.append(count,status);
      heading.append(title,statusGroup);
      card.append(heading);
      if(group.description)card.append(environmentNode("p","environment-provisioner-group-description",group.description));
      for(const check of group.checks||[])environmentStatusRow(card,check);
      environmentGroups.append(card);
    }

    environmentLanguages.replaceChildren();
    for(const language of report.languages||[])environmentStatusRow(environmentLanguages,language);
    if(!report.languages?.length)environmentLanguages.append(environmentNode("p","setup-note","Nenhuma linguagem declarada no manifesto."));

    environmentExecutors.replaceChildren();
    for(const executor of report.executors||[])environmentStatusRow(environmentExecutors,executor);
    if(!report.executors?.length)environmentExecutors.append(environmentNode("p","setup-note","Nenhum executor foi consultado."));

    environmentRecommendations.replaceChildren();
    for(const recommendation of report.install_recommendations||[]){
      const card=environmentNode("div","environment-provisioner-recommendation");
      card.append(environmentNode("strong","",recommendation.label||recommendation.group||"Pacotes recomendados"));
      card.append(environmentNode("p","",recommendation.package_manager+" · execução manual após revisão"));
      const command=environmentNode("code","environment-provisioner-command",recommendation.command);
      command.setAttribute("tabindex","0");
      const copy=environmentNode("button","environment-provisioner-copy","Copiar comando");
      copy.type="button";
      copy.addEventListener("click",async()=>{
        try{
          await navigator.clipboard.writeText(recommendation.command);
          copy.textContent="Comando copiado";
        }catch{
          copy.textContent="Selecione e copie o comando";
          command.focus();
        }
        window.setTimeout(()=>{copy.textContent="Copiar comando";},1800);
      });
      card.append(command,copy);
      environmentRecommendations.append(card);
    }
    if(!report.install_recommendations?.length)environmentRecommendations.append(environmentNode("p","setup-note","Nenhum pacote adicional foi recomendado para os grupos verificados."));

    environmentLimitations.replaceChildren();
    for(const limitation of report.limitations||[])environmentLimitations.append(environmentNode("li","",limitation));
    if(!report.limitations?.length)environmentLimitations.append(environmentNode("li","","O relatório não declarou limitações adicionais."));

    environmentPanel.dataset.state=report.status==="ready"?"ready":"incomplete";
  }

  async function refreshEnvironmentProvisioner(){
    if(!environmentPanel||environmentBusy)return;
    environmentBusy=true;
    if(environmentRefresh)environmentRefresh.disabled=true;
    environmentBadge.textContent="Verificando…";
    environmentBadge.className="status";
    environmentSummary.textContent="Consultando ferramentas locais e manifesto versionado…";
    try{
      const response=await fetch(ENVIRONMENT_STATUS_URL,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      const data=await response.json();
      if(!response.ok)throw new Error(data.reason||data.error||("HTTP "+response.status));
      renderEnvironmentProvisioner(data);
    }catch(error){
      environmentBadge.textContent="Diagnóstico indisponível";
      environmentBadge.className="status warn";
      environmentSummary.textContent="Não foi possível consultar o provisionador local. Atualize o IAlocal Agent para a versão 0.29.0 ou superior. ("+(error.message||"falha de conexão")+")";
      environmentGroups.replaceChildren();
      environmentLanguages.replaceChildren();
      environmentExecutors.replaceChildren();
      environmentRecommendations.replaceChildren();
      environmentLimitations.replaceChildren(environmentNode("li","","O provisionador requer o Agent 0.29.0 ou superior; nenhuma instalação foi iniciada."));
    }finally{
      environmentBusy=false;
      if(environmentRefresh)environmentRefresh.disabled=false;
    }
  }
}
