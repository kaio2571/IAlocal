// Texto para fala e diagnóstico dos artefatos.
export function getChatSpeechText(message){
  if(!message||message.role!=="assistant"||message.image)return "";
  const isGeneratedBundle=Array.isArray(message.files)&&message.files.length>0;
  const text=isGeneratedBundle?(message.summary||message.content):message.content;
  return typeof text==="string"?text.trim():"";
}
export function canAutoSpeakChatMessage(message,enabled){
  return Boolean(enabled&&getChatSpeechText(message));
}

export function formatArtifactReleaseGateDiagnostic(details){
  const root=details&&typeof details==="object"&&!Array.isArray(details)?details:{};
  const report=root.validation&&typeof root.validation==="object"?root.validation:root;
  const runtime=report.runtime&&typeof report.runtime==="object"?report.runtime:
    root.runtime&&typeof root.runtime==="object"?root.runtime:null;
  const labels={
    artifact_placeholder_or_instruction:"O código contém placeholder ou instrução incompleta",
    html_document_incomplete:"O documento HTML está incompleto",
    javascript_syntax_error:"O JavaScript contém erro de sintaxe",
    css_syntax_or_structure_invalid:"O CSS contém erro estrutural ou de sintaxe",
    bundle_dependency_missing:"Um arquivo local referenciado não foi incluído no pacote",
    bundle_javascript_not_linked:"Um arquivo JavaScript ficou sem referência no HTML",
    bundle_stylesheet_not_linked:"Uma folha CSS ficou sem referência no HTML",
    javascript_dom_id_missing:"O JavaScript referencia um ID inexistente no HTML",
    browser_external_network_dependency:"A página tentou acessar um recurso externo bloqueado pela sandbox",
    browser_local_resource_failed:"Um recurso local do pacote não foi carregado",
    browser_page_exception:"O JavaScript lançou uma exceção ao abrir a página",
    browser_console_error:"O navegador registrou um erro no console",
    browser_document_not_complete:"O documento não concluiu o carregamento",
    browser_html5_doctype_missing:"O documento não declarou DOCTYPE HTML5",
    browser_page_has_no_visible_content:"A página não apresentou conteúdo ou controles visíveis",
    browser_probe_timeout:"A execução no Chromium excedeu o tempo limite",
    browser_probe_start_failed:"Não foi possível iniciar o processo de verificação Chromium",
    browser_probe_process_failed:"O processo de verificação Chromium terminou com erro",
    browser_websocket_guard_unavailable:"A proteção de WebSocket não está disponível nesta instalação do Playwright",
    calculator_display_missing:"O verificador não identificou o visor da calculadora",
    calculator_clear_control_missing:"O verificador não identificou o botão de limpar",
    calculator_division_by_zero_unsafe:"A calculadora não apresentou erro explícito para divisão por zero",
    browser_runtime_evidence:"A execução funcional no navegador encontrou uma falha"
  };
  const messages=[];
  const seen=new Set();
  const add=item=>{
    if(!item||typeof item!=="object"||item.severity!=="error")return;
    const code=String(item.code||"artifact_validation_failed").slice(0,100);
    const filename=String(item.filename||"").replace(/[\u0000-\u001f]/g," ").slice(0,100);
    const rawDetail=String(item.detail||"").replace(/[\u0000-\u001f]+/g," ").replace(/\s+/g," ").trim();
    const detail=code==="browser_external_network_dependency"?"":rawDetail.slice(0,160);
    const label=labels[code]||("Falha de validação: "+code.replace(/_/g," "));
    const message=[label,filename?("arquivo "+filename):"",detail].filter(Boolean).join(" — ");
    if(!seen.has(message)){seen.add(message);messages.push(message);}
  };
  if(runtime&&Array.isArray(runtime.findings))runtime.findings.forEach(add);
  if(Array.isArray(report.findings)){
    report.findings.forEach(item=>{
      if(runtime&&runtime.status==="failed"&&item?.code==="artifact_browser_verification_failed")return;
      if(runtime&&runtime.status==="unavailable"&&item?.code==="artifact_browser_verification_unavailable")return;
      add(item);
    });
  }
  if(Array.isArray(report.files)){
    for(const file of report.files){
      if(!file||typeof file!=="object"||!Array.isArray(file.findings))continue;
      file.findings.forEach(item=>add({...item,filename:item?.filename||file.filename}));
    }
  }
  let result=messages.slice(0,4).join(" | ");
  if(!result)result="O Agent não forneceu achados específicos. Consulte o log do IAlocal Agent para o relatório completo.";
  
  return result;
}
