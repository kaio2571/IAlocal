// Envio, streaming e finalização da resposta.
import {
  CHAT_FILES_STREAM_URL,
  CHAT_IMAGE_BASE_URL,
  CHAT_SPEECH_URL,
  CHAT_STREAM_URL
} from "../core/config.js";
import {getImageGenerationSettings} from "../core/settings-store.js";
import {
  CHAT_SYSTEM_PROMPT,
  buildChatArtifactEditContext,
  isChatArtifactEditRequest,
  isChatFileCreationRequest
} from "./intent.js";
import {
  createChatId,
  normalizeChatAttachmentContext,
  normalizeChatAttachmentReferences
} from "./conversations.js";
import {saveGeneratedFilesToLibrary} from "../library/generated-library.js";
import {extractChatArtifactSummary, extractChatCodeArtifacts} from "./code-artifacts.js";
import {formatArtifactReleaseGateDiagnostic} from "./message-text.js";

export function installChatSendMessage(chat){
  const {select,input,messagesNode,sendLabel,imageEditStrengthSelect,state,chatBackendLabel,
    cancelGenerationButton}=chat;
  Object.assign(chat,{sendMessage});
  async function sendMessage(){
    chat.stopSpeech();
    const content=input.value.trim();
    const pendingFiles=chat.stagedAttachments.slice();
    const existingAttachments=normalizeChatAttachmentReferences(chat.activeConversation.attachments);
    if((!content&&!pendingFiles.length&&!existingAttachments.length)||chat.busy)return;
    if((pendingFiles.length||existingAttachments.length)&&!chat.attachmentSupportReady){
      chat.setNotice("O Agent local não confirmou suporte a anexos. Atualize o IAlocal Agent na página Configuração e tente novamente.");
      return;
    }
    const effectiveContent=content||(pendingFiles.length||existingAttachments.length?"Analise os arquivos anexados a esta conversa.":"");
    const imageEditSource=chat.getImageEditSource(effectiveContent,state.messages);
    const imageRequested=chat.isImageGenerationRequest(effectiveContent,state.messages);
    const selected=chat.availableModels.find(item=>item.name===select.value);
    const selectedBackendLabel=chatBackendLabel(selected);
    if(imageRequested){
      if(pendingFiles.length||existingAttachments.length){
        chat.setNotice(imageEditSource
          ?"A edição da imagem de referência não aceita anexos adicionais nesta conversa. Remova os anexos e envie novamente."
          :"A geração texto-para-imagem pelo Chat não utiliza anexos. Remova-os ou use o Estúdio para fluxos de edição.");
        return;
      }
      if(!chat.imageGenerationReady&&!chat.imageRuntimeCanStart&&!chat.imageCppRuntimeCanStart){
        chat.setNotice("Nenhum backend visual local está pronto. Abra o Estúdio para preparar o ComfyUI ou compilar stable-diffusion.cpp com Vulkan.");
        return;
      }
    }else if(!selected||!selected.ready||(
      selected.backend!=="llama.cpp"&&selected.backend!=="rustingstrata"&&(!chat.ollamaOnline||!chat.agentStreamingReady)
    )){
      chat.setNotice("Selecione um modelo de conversa com runtime local validado.");return;
    }
    const localModelSelected=selected?.backend==="llama.cpp";
    const rustingstrataSelected=selected?.backend==="rustingstrata";
    const agentPackSelected=selected?.backend==="agent-pack";
    if(!imageRequested&&agentPackSelected&&(pendingFiles.length||existingAttachments.length)){
      chat.setNotice("A equipe de desenvolvimento ainda não recebe anexos nesta versão. Remova os anexos ou selecione um modelo Ollama individual.");
      return;
    }
    if(!imageRequested&&rustingstrataSelected&&(pendingFiles.length||existingAttachments.length)){
      chat.setNotice("RustingStrata ainda não recebe anexos pelo adaptador do Chat. Selecione Ollama para analisar arquivos.");
      return;
    }
    if(!imageRequested&&localModelSelected&&(pendingFiles.length||existingAttachments.length)){
      chat.setNotice("Este adaptador llama.cpp ainda não aceita anexos. Selecione Ollama para análise de arquivos.");return;
    }
    if(!imageRequested&&localModelSelected&&chat.thinkEnabled){
      chat.setNotice("O adaptador llama.cpp ainda não implementa modo de raciocínio. Desative essa opção ou selecione Ollama.");return;
    }
    if(!imageRequested)state.model=selected.name;
    const intentMessages=[...state.messages,{role:"user",content:effectiveContent}];
    const artifactEditIntent=!imageRequested&&isChatArtifactEditRequest(effectiveContent,intentMessages);
    const structuredFileIntent=!imageRequested&&(artifactEditIntent||isChatFileCreationRequest(effectiveContent,intentMessages));
    // Ollama owns structured artifact assembly and validation. Backends without
    // that contract still receive programming requests through normal chat and
    // return complete source code in Markdown code blocks.
    const fileRequested=structuredFileIntent&&!localModelSelected&&!rustingstrataSelected&&!agentPackSelected;
    const artifactEditRequested=fileRequested&&artifactEditIntent;
    const codeBlockRequested=structuredFileIntent&&!fileRequested;
    const artifactEditContext=artifactEditRequested
      ?buildChatArtifactEditContext(effectiveContent,state.messages,chat.selectedRuntimeArtifact,
        chat.runtimeEditor&&!chat.runtimeEditor.hidden?chat.runtimeEditor.value:null,chat.selectedRuntimeFiles)
      :null;
    if(artifactEditRequested&&!chat.artifactEditSupportReady){
      chat.setNotice("A edição cirúrgica exige o IAlocal Agent 0.29.9 ou superior. Atualize o Agent na página Configuração antes de editar o artefato.");
      return;
    }
    if(artifactEditRequested&&(!artifactEditContext||!artifactEditContext.length)){
      chat.setNotice("Não encontrei uma versão-base válida do arquivo gerado nesta conversa. Reabra a geração original e tente novamente.");
      return;
    }
    if(fileRequested&&(pendingFiles.length||existingAttachments.length)){chat.setNotice("A geração e a edição estruturada de arquivos ainda não aceitam anexos como entrada. Faça primeiro a análise em uma mensagem comum.");return;}
    // Unlock the persistent browser audio context during the Send gesture.
    const speechContextPromise=!imageRequested&&chat.autoSpeakEnabled?chat.unlockAutoSpeechContext().catch(()=>null):null;
    let liveSpeech=null,liveSpeechQueued=false,liveSpeechFailedBeforeAudio=false,completedMessage=null,textGenerationCompleted=false,fallbackSpeechStarted=false,pendingUserMessage=null,messageAttachmentReferences=[],attachmentsMovedToMessage=false;
    messagesNode.querySelectorAll(".chat-message-error").forEach(node=>node.remove());
    pendingUserMessage={id:createChatId(),role:"user",content:effectiveContent};
    state.messages.push(pendingUserMessage);
    state.messages=state.messages.slice(-40);
    chat.saveChatState(state);chat.renderMessages();input.value="";
    chat.busy=true;chat.generationActive=true;chat.followLatestDuringGeneration=true;chat.scrollChatToLatest(true);
    chat.generationController=new AbortController();cancelGenerationButton.hidden=false;
    chat.updateSendState();sendLabel.textContent="Gerando…";
    chat.beginCognitivePanel();
    chat.setThinking(true,imageRequested
      ?(imageEditSource?"Preparando a edição da imagem anterior…":"Preparando a geração visual local…")
      :artifactEditRequested?"Preparando edição cirúrgica do artefato…"
      :fileRequested?"Preparando a geração dos arquivos…"
      :codeBlockRequested?"Preparando o código para resposta direta do modelo…":"Analisando sua mensagem…");
    chat.setNotice(imageRequested
      ?(imageEditSource
        ?"Reconheci um pedido de edição visual. Vou usar a última imagem da conversa como referência."
        :"Preparando o envio do prompt ao executor visual local…")
      :artifactEditRequested
        ?"Vou editar somente os trechos necessários da versão-base, verificando âncoras e integridade antes de aceitar as mudanças."
        :fileRequested
          ?"Preparando uma geração estruturada de arquivos no Ollama local…"
          :codeBlockRequested
            ?"O pedido de programação seguirá pelo Chat normal; o modelo devolverá o código em blocos."
            :"Preparando sua solicitação para o modelo local…");
    const generationStartedAt=Date.now();
    let streamedChars=0;
    let modelActivityLabel="";
    const progressTimer=window.setInterval(()=>{
      if(streamedChars>0)return;
      const elapsed=Math.floor((Date.now()-generationStartedAt)/1000);
      const clock=String(Math.floor(elapsed/60)).padStart(2,"0")+":"+String(elapsed%60).padStart(2,"0");
      if(imageRequested){
        chat.setThinking(true,"Aguardando a imagem ficar pronta · "+clock);
        chat.setNotice("O gerador local continua trabalhando na imagem. Tempo decorrido: "+clock+".");
      }else if(modelActivityLabel){
        chat.setThinking(true,modelActivityLabel+" · "+clock);
        chat.setNotice(modelActivityLabel+". Tempo decorrido: "+clock+".");
      }else if(fileRequested){
        chat.setThinking(true,"Preparando os arquivos · "+clock);
        chat.setNotice("Estou preparando a geração dos arquivos. Modelos maiores podem levar mais tempo na primeira resposta.");
      }else if(codeBlockRequested){
        chat.setThinking(true,"O modelo está preparando o código · "+clock);
        chat.setNotice("O pedido de programação continua sendo processado pelo modelo local. Tempo decorrido: "+clock+".");
      }else{
        chat.setThinking(true,"Preparando sua resposta · "+clock);
        chat.setNotice("O modelo local está organizando o pedido antes de responder. A solicitação continua ativa.");
      }
    },1000);
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    async function readEventStream(response,onEvent,options={}){
      if(!response.ok){
        const result=await readResponse(response);
        return result;
      }
      if(!response.body||!response.body.getReader)throw new Error("Este navegador não oferece suporte ao recebimento progressivo.");
      const reader=response.body.getReader(),decoder=new TextDecoder();
      let buffer="",finalResult=null,stopAfterComplete=false;
      async function handleLine(line){
        if(!line.trim())return;
        let event;
        try{event=JSON.parse(line);}catch{throw new Error("O agente enviou um evento de geração inválido.");}
        if(event.type==="error"){
          const errors={
            rustingstrata_model_not_ready:"O modelo RustingStrata não está carregado ou não foi confirmado pelo servidor. Abra Modelos → Modelos experimentais e inicie o teste local.",
            rustingstrata_unavailable:"O servidor RustingStrata em 127.0.0.1:8087 não está respondendo. Reinicie o runtime no painel experimental.",
            rustingstrata_inference_failed:"RustingStrata recusou a inferência. Consulte os logs do runtime experimental.",
            rustingstrata_http_error:"RustingStrata retornou um erro HTTP. Consulte os logs do runtime experimental.",
            rustingstrata_empty_response:"RustingStrata encerrou a geração sem conteúdo.",
            rustingstrata_invalid_stream:"RustingStrata retornou um fluxo de eventos inválido.",
            rustingstrata_stream_incomplete:"A conexão com RustingStrata terminou antes da conclusão da resposta.",
            rustingstrata_response_too_large:"A resposta do RustingStrata ultrapassou o limite de segurança do Chat.",
            rustingstrata_file_generation_unsupported:"Geração estruturada de arquivos ainda não está habilitada no adaptador RustingStrata. Use Ollama para essa tarefa.",
            rustingstrata_attachments_unsupported:"RustingStrata ainda não oferece anexos nesta integração. Selecione Ollama para analisar arquivos.",
            llama_model_not_ready:"O modelo GGUF selecionado não está mais validado como ativo no llama.cpp. Abra Modelos, atualize o estado e valide a inferência novamente.",
            llama_model_not_validated:"O llama.cpp ainda não passou no smoke test para este GGUF. A conversa foi bloqueada.",
            llama_runtime_unavailable:"O servidor llama.cpp local não está saudável ou o serviço gerenciado deixou de responder.",
            llama_runtime_busy:"O llama.cpp está processando outra solicitação ou a fila local está cheia. Aguarde a solicitação ativa.",
            llama_chat_request_failed:"O llama.cpp não entregou uma resposta. O primeiro token pode estar demorando por leitura sob demanda; confira RAM, page faults e I/O no Zyphon.",
            llama_chat_stream_incomplete:"A conexão com o llama.cpp terminou antes da conclusão do fluxo.",
            llama_chat_empty_response:"O llama.cpp encerrou a geração sem conteúdo.",
            llama_chat_invalid_stream:"O llama.cpp retornou um fluxo de eventos inválido.",
            llama_think_unsupported:"O modo Think ainda não é implementado no adaptador llama.cpp. Desative Think para usar este backend.",
            ollama_unavailable:"O Ollama parou de responder. Inicie o runtime e tente novamente.",
            ollama_model_not_available:"O modelo não está mais disponível no Ollama. Atualize a lista de modelos.",
            invalid_chat_request:"A conversa excedeu os limites permitidos. Comece uma nova conversa.",
            invalid_file_request:"O pedido de geração de arquivos foi rejeitado pelo agente local.",
            ollama_file_generation_failed:"O Ollama não conseguiu concluir a geração estruturada. Tente novamente com um pedido menor.",
            ollama_output_token_limit:"O Ollama atingiu o orçamento de tokens de saída. O artefato ficou incompleto e não foi salvo.",
            generation_loop_detected:"O watchdog detectou repetição contínua na geração e interrompeu o processamento.",
            generation_timeout:"A geração excedeu o tempo máximo de segurança e foi interrompida.",
            generation_idle_timeout:"O Ollama ficou tempo demais sem produzir tokens. A geração foi interrompida.",
            generation_output_limit:"A geração excedeu o orçamento máximo de saída e foi interrompida.",
            ollama_invalid_file_json:"O modelo encerrou a geração com JSON incompleto. A resposta parcial não foi salva como arquivo.",
            ollama_single_file_limit_exceeded:"Você solicitou um único arquivo, mas o modelo retornou mais de um. Nenhum artefato foi salvo; tente novamente.",
            ollama_duplicate_file_name:"O modelo retornou arquivos com nomes repetidos. Nenhum artefato foi salvo; peça nomes distintos para cada arquivo.",
            ollama_invalid_artifact_edit_json:"O modelo não devolveu um plano de edição válido. O arquivo-base foi preservado.",
            artifact_edit_context_budget_exceeded:"O arquivo e o histórico excedem o orçamento seguro de contexto deste modelo. Nenhuma edição foi aplicada; selecione um trecho menor ou um modelo com mais contexto.",
            artifact_context_invalid:"A versão-base contém metadados ou conteúdo inválido. Nenhuma edição foi aplicada.",
            artifact_context_too_large:"O conjunto de arquivos excede o limite de edição segura. Nenhum arquivo foi alterado.",
            artifact_base_integrity_mismatch:"A integridade da versão-base não confere. Reabra o arquivo gerado antes de editar.",
            artifact_edit_target_not_allowed:"O modelo tentou alterar um arquivo fora do escopo autorizado. Nenhuma edição foi aplicada.",
            artifact_patch_invalid:"O plano de edição veio incompleto ou malformado. A versão-base foi preservada.",
            artifact_patch_anchor_missing:"Não foi possível localizar exatamente um dos trechos que o modelo pretendia alterar. Nenhuma edição foi aplicada.",
            artifact_patch_anchor_ambiguous:"Um trecho aparece mais de uma vez. A edição foi bloqueada para evitar alterar o local errado.",
            artifact_patch_overlap:"As alterações propostas se sobrepõem. Nenhuma edição foi aplicada.",
            artifact_patch_validation_failed:"A alteração introduziria novos erros estáticos. A versão-base foi preservada.",
            artifact_patch_too_large:"Uma operação excede o limite de edição segura. Nenhuma alteração foi aplicada.",
            artifact_edit_no_changes:"Não foi possível identificar uma alteração pontual segura. Especifique melhor o arquivo ou o trecho desejado.",
            ollama_stream_error:"O Ollama interrompeu o fluxo: "+String(event.detail||"sem diagnóstico adicional"),
            ollama_http_error:"Erro retornado pelo Ollama: "+String(event.detail||"verifique os logs locais"),
            ollama_think_unsupported:"Este modelo ou esta versão do Ollama não oferece suporte ao modo Think. Desative o Think ou selecione um modelo compatível. Detalhe: "+String(event.detail||""),
            ollama_generation_failed:"A geração foi interrompida pelo Ollama.",
            ollama_stream_incomplete:"A conexão terminou antes do Ollama confirmar a conclusão.",
            ollama_response_too_large:"A resposta excedeu o limite de segurança do IAlocal.",
            file_generation_failed:"O agente não conseguiu montar os arquivos.",
            invalid_avatar_control:"A configuração de controle facial do avatar é inválida.",
            chat_failed:"O Agent encontrou uma falha interna durante o processamento"+(event.detail?" ("+String(event.detail)+")":"")+". O texto foi mantido para nova tentativa. Consulte o log local do IAlocal Agent.",
            attachment_context_budget_exceeded:"Os anexos inteiros excedem o orçamento conservador de contexto. Nenhum conteúdo foi cortado; divida os arquivos ou envie somente os trechos necessários.",
            attachment_processing_busy:"O processamento de anexos já está ocupado por outra conversa. Tente enviar novamente em instantes.",
            attachment_not_found:"Um anexo não pertence a esta conversa ou já foi removido.",
            attachment_expired:"Um anexo expirou. Remova-o e envie o arquivo novamente.",
            attachment_integrity_mismatch:"A integridade de um anexo mudou desde o envio. O conteúdo não foi usado.",
            attachment_invalid_json:"Um arquivo JSON contém sintaxe inválida.",
            attachment_invalid_csv:"Um arquivo CSV contém estrutura inválida.",
            attachment_json_complexity_limit:"O JSON excede os limites estruturais de profundidade ou elementos do IAlocal.",
            attachment_csv_complexity_limit:"O CSV excede os limites de linhas, células ou tamanho de campo do IAlocal.",
            attachment_large_structured_file_requires_streaming_validator:"Este arquivo JSON/CSV é grande demais para a validação integral atual. O indexador não ignorou as regras estruturais; a validação em fluxo ainda está pendente.",
            attachment_index_corrupt:"O índice local do anexo está corrompido e precisa ser reconstruído.",
            attachment_index_storage_failed:"Não foi possível gravar o índice local do anexo. Verifique espaço e permissões do armazenamento.",
            attachment_index_build_failed:"O IAlocal não conseguiu concluir a indexação do anexo.",
            attachment_index_not_ready:"O índice do anexo ainda não está íntegro ou pronto para consulta.",
            attachment_index_integrity_mismatch:"A integridade do índice ou dos segmentos do anexo não confere.",
            unsafe_attachment_index:"O caminho do índice do anexo não passou na validação de segurança.",
            attachment_invalid_encoding:"O anexo contém bytes que não formam UTF-8 válido.",
            attachment_binary_content_not_supported:"Este fluxo de inspeção aceita somente arquivos textuais UTF-8.",
            attachment_processor_dependency_missing:"Este formato requer Poppler e/ou Tesseract instalados localmente. Consulte a documentação de processamento de arquivos.",
            attachment_processing_timeout:"O processamento excedeu o tempo limite de segurança. Tente um arquivo menor ou menos páginas.",
            attachment_media_parse_failed:"Não foi possível interpretar o arquivo. Verifique se ele está íntegro e não está protegido.",
            attachment_pdf_encrypted:"PDF protegido por senha não é aceito para extração.",
            attachment_pdf_page_limit:"O PDF excede o limite de páginas suportado pelo processador local.",
            attachment_pdf_no_text:"Não foi possível extrair texto deste PDF. Verifique a qualidade do scan e os idiomas OCR instalados.",
            attachment_ocr_no_text:"O OCR local não identificou texto legível nesta imagem.",
            attachment_ocr_language_missing:"Instale os dados de idioma português (por) e inglês (eng) do Tesseract para usar o OCR.",
            attachment_invalid_media_signature:"A assinatura do arquivo não corresponde à extensão informada.",
            attachment_processor_not_supported:"O formato do anexo ainda não possui um processador compatível.",
            attachments_not_supported_for_file_generation:"A geração estruturada ainda não aceita anexos como entrada."
          };
          let errorMessage=errors[event.error]||event.error||"Falha durante a geração.";
          if(event.details?.repair_attempted){
            const baseError=errors[event.error]||"A geração do arquivo não foi aprovada.";
            const initialDiagnostic=formatArtifactReleaseGateDiagnostic(event.details);
            const repairDiagnostic=event.details.repair_validation
              ?formatArtifactReleaseGateDiagnostic({validation:event.details.repair_validation}):"";
            const diagnostic=[initialDiagnostic,
              repairDiagnostic&&repairDiagnostic!==initialDiagnostic?"Falha na revalidação: "+repairDiagnostic:""
            ].filter(Boolean).join(" | ");
            errorMessage=baseError+" A tentativa controlada de reparo também falhou. "+diagnostic;
          }else if(event.error==="ollama_file_generation_failed"&&event.details){
            errorMessage="A geração não foi aprovada após a tentativa controlada de reparo. "+formatArtifactReleaseGateDiagnostic(event.details);
          }else if(event.error==="chat_artifact_release_gate_failed"||event.error==="ollama_artifact_bundle_validation_failed"||event.error==="development_pack_artifact_validation_failed"||event.error==="development_pack_artifact_repair_failed"){
            const diagnostic=formatArtifactReleaseGateDiagnostic(event.details);
            errorMessage="O artefato foi bloqueado pela validação independente. "+diagnostic;
          }else if(event.error==="chat_artifact_browser_verifier_unavailable"||event.error==="development_pack_browser_verifier_unavailable"){
            errorMessage="O verificador Chromium não está disponível para esta geração. Instale o runtime isolado do Playwright e reinicie o Agent. "+formatArtifactReleaseGateDiagnostic(event.details);
          }else if(event.error==="development_pack_specialist_failed"&&event.details){
            const details=event.details;
            const specialist=String(details.specialist||"especialista desconhecido");
            const stage=String(details.stage||"etapa não identificada");
            const model=String(details.model||"modelo não identificado");
            const cause=String(details.cause||details.cause_type||"sem diagnóstico do runtime");
            errorMessage="A equipe foi interrompida em "+stage+" ("+specialist+", "+model+"). Motivo informado pelo Ollama: "+cause;
          }else if(event.error==="development_pack_empty_specialist_response"&&event.details){
            errorMessage="O especialista "+String(event.details.specialist||"selecionado")+" encerrou a etapa sem produzir conteúdo. O pacote foi interrompido para não passar uma resposta vazia adiante.";
          }else if(event.error==="development_pack_prompt_exceeds_context"&&event.details){
            const stage=String(event.details.stage||"etapa atual");
            const context=Number(event.details.context_window_tokens)||0;
            const estimated=Number(event.details.estimated_prompt_tokens)||0;
            errorMessage="A etapa "+stage+" não cabe na janela segura de contexto do modelo ("+context.toLocaleString("pt-BR")+" tokens; estimativa do pedido: "+estimated.toLocaleString("pt-BR")+"). O pedido original foi preservado. Reduza o material solicitado ou selecione um modo Think com menor reserva de saída.";
          }
          if(event.error==="ollama_output_token_limit"&&event.details){
            const diagnostic=event.details.repair_validation||event.details;
            const limit=Number(diagnostic.output_token_limit)||0;
            const generated=Number(diagnostic.generated_tokens)||0;
            const context=Number(diagnostic.context_window_tokens)||0;
            const repairs=Number(event.details.repair_attempts)||0;
            errorMessage="A geração estruturada atingiu o limite de saída"+(limit?" ("+limit.toLocaleString("pt-BR")+" tokens)":"")+
              (generated?" após gerar "+generated.toLocaleString("pt-BR")+" tokens":"")+
              (context?" dentro de uma janela configurada de "+context.toLocaleString("pt-BR")+" tokens":"")+
              ". Isso não comprova estouro do contexto de entrada. O JSON incompleto foi descartado."+
              (repairs?" O IAlocal tentou "+repairs.toLocaleString("pt-BR")+" recuperação(ões) compacta(s), mas o limite continuou sendo atingido.":"")+
              " Reduza o escopo ou divida a entrega em etapas.";
          }
          if(event.error==="attachment_context_budget_exceeded"&&event.details){
            const estimated=Number(event.details.estimated_total_with_reserve)||0;
            const windowTokens=Number(event.details.context_window_tokens)||0;
            if(estimated>0&&windowTokens>0){
              errorMessage="O conteúdo integral dos anexos foi estimado em "+estimated.toLocaleString("pt-BR")+" tokens, mas o orçamento seguro atual é de "+windowTokens.toLocaleString("pt-BR")+" tokens. Nenhum conteúdo foi cortado. Use um modelo com maior capacidade de contexto ou envie os arquivos em partes menores.";
            }
          }
          throw new Error(errorMessage);
        }
        if(event.type==="complete")finalResult=event.result||null;
        await onEvent?.(event);
        if(event.type==="complete"&&options.stopAfterComplete===true){
          stopAfterComplete=true;
          // The avatar observer owns the cloned stream branch and continues to
          // receive the post-completion avatar_emotion event.
          void reader.cancel().catch(()=>{});
        }
      }
      try{
        while(true){
          const part=await reader.read();
          if(part.done)break;
          buffer+=decoder.decode(part.value,{stream:true});
          const lines=buffer.split("\n");buffer=lines.pop()||"";
          for(const line of lines){
            await handleLine(line);
            if(stopAfterComplete)break;
          }
          if(stopAfterComplete)break;
        }
        if(!stopAfterComplete){
          buffer+=decoder.decode();
          if(buffer.trim())await handleLine(buffer);
        }
      }catch(error){
        try{await reader.cancel();}catch{}
        throw error;
      }
      if(!finalResult)throw new Error("O agente encerrou a conexão sem confirmar a conclusão da geração.");
      return finalResult;
    }
    async function readResponse(response){
      let result={};
      try{result=await response.json();}catch{}
      if(!response.ok){
        const errors={
          rustingstrata_model_not_ready:"O modelo RustingStrata não está carregado ou não foi confirmado pelo servidor. Abra Modelos → Modelos experimentais e inicie o teste local.",
          rustingstrata_unavailable:"O servidor RustingStrata em 127.0.0.1:8087 não está respondendo. Reinicie o runtime no painel experimental.",
          rustingstrata_inference_failed:"RustingStrata recusou a inferência. Consulte os logs do runtime experimental.",
          rustingstrata_http_error:"RustingStrata retornou um erro HTTP. Consulte os logs do runtime experimental.",
          rustingstrata_empty_response:"RustingStrata encerrou a geração sem conteúdo.",
          rustingstrata_file_generation_unsupported:"Geração estruturada de arquivos ainda não está habilitada no adaptador RustingStrata. Use Ollama para essa tarefa.",
          rustingstrata_attachments_unsupported:"RustingStrata ainda não oferece anexos nesta integração. Selecione Ollama para analisar arquivos.",
          ollama_unavailable:"O Ollama parou de responder. Inicie o runtime e tente novamente.",
          ollama_model_not_available:"O modelo não está mais disponível no Ollama. Atualize a lista de modelos.",
          invalid_chat_request:"A conversa excedeu os limites permitidos. Comece uma nova conversa.",
          invalid_file_request:"O pedido de geração de arquivos foi rejeitado pelo agente local.",
          ollama_file_generation_failed:"O Ollama não conseguiu gerar os arquivos estruturados. Tente novamente ou peça um arquivo menor.",
          ollama_single_file_limit_exceeded:"Você solicitou um único arquivo, mas o modelo retornou mais de um. Nenhum artefato foi salvo; tente novamente.",
          ollama_duplicate_file_name:"O modelo retornou arquivos com nomes repetidos. Nenhum artefato foi salvo; peça nomes distintos para cada arquivo.",
          ollama_think_unsupported:"Este modelo ou esta versão do Ollama não oferece suporte ao modo Think. Desative o Think ou selecione um modelo compatível.",
          ollama_http_error:"Erro retornado pelo Ollama: "+String(result.detail||"verifique os logs locais"),
          method_not_allowed:"O IAlocal Agent precisa ser atualizado para a versão 0.9.0 para transmitir a geração em tempo real.",
          file_generation_failed:"O agente local não conseguiu montar os arquivos. Verifique os logs do IAlocal Agent.",
          python_runtime_unavailable:"Runtime Python indisponível. Atualize o IAlocal Agent 0.9.0 e verifique o systemd do usuário."
        };
        throw new Error(errors[result.error]||result.error||("HTTP "+response.status));
      }
      return result;
    }
    let flushPendingStreamRender=()=>{};
    try{
    if(imageRequested){
      const sourceBackend=imageEditSource?.backend||"";
      const runtimeSelection=imageEditSource
        ?{model_type:sourceBackend==="stable-diffusion.cpp"?"stable-diffusion.cpp":"checkpoint"}
        :chat.imageModelSelection();
      const runtimeSelectionResult=await chat.ensureImageRuntime(runtimeSelection,{
        preferComfyUi:Boolean(imageEditSource&&sourceBackend==="ComfyUI")
      });
      const selectedImage=imageEditSource
        ?window.IAlocalChatImageGeneration.resolveImageEditModelSelection(
          imageEditSource,chat.getImageEditModelHint(imageEditSource),chat.availableImageModels
        )
        :runtimeSelectionResult;
      if(!selectedImage){
        throw new Error(sourceBackend==="stable-diffusion.cpp"
          ?"O checkpoint que gerou esta imagem não está mais disponível no executor Vulkan. Reative o mesmo modelo no Estúdio antes de editar."
          :"O modelo que gerou esta imagem não está mais disponível no ComfyUI. Reative o mesmo modelo no Estúdio antes de editar.");
      }
      const imageLabel=selectedImage.label||selectedImage.name;
      const useVulkan=selectedImage.model_type==="stable-diffusion.cpp";
      const backendLabel=useVulkan?"stable-diffusion.cpp · Vulkan":"ComfyUI";
      const imagePrompt=imageEditSource
        ?"Use the supplied image as the fixed visual base. Preserve the same scene identity, spatial layout, exact placement of existing trees and objects, camera angle, framing, perspective, background, lighting, palette and recognizable details. Do not replace, rearrange, restage or redesign existing elements. Change only what is necessary for the requested edit and integrate it naturally. Keep the original scene recognizable at first glance. Requested edit: "+effectiveContent
        :effectiveContent;
      chat.setThinking(true,(imageEditSource?"Editando imagem com ":"Enviando prompt ao executor visual · ")+imageLabel);
      chat.setCognitiveStatus(imageEditSource?"Edição da imagem de referência":"Executor visual local",backendLabel+" · "+imageLabel,"active");
      chat.setNotice(imageEditSource
        ?"Enviando a imagem anterior e as alterações solicitadas ao "+backendLabel+"…"
        :"Enviando o pedido ao "+backendLabel+" usando "+imageLabel+"…");
      const imagePreferences=getImageGenerationSettings();
      const generationPayload=useVulkan?{
        backend:"stable-diffusion.cpp",
        model:selectedImage.model,
        prompt:imagePrompt,
        ...(imageEditSource?{
          source_image:imageEditSource,
          edit_strength:Number(imageEditStrengthSelect?.value||0.30)
        }:{width:512,height:512}),
        negative_prompt:imagePreferences.chat_negative_prompt,
        width:imagePreferences.chat_width,height:imagePreferences.chat_height,
        steps:imagePreferences.chat_steps,cfg:imagePreferences.chat_cfg,seed:imagePreferences.chat_seed===0?-1:imagePreferences.chat_seed
      }:{
        backend:"comfyui",
        prompt:imagePrompt,
        ...(imageEditSource?{
          source_image:imageEditSource,
          edit_strength:Number(imageEditStrengthSelect?.value||0.30)
        }:{}),
        model_type:selectedImage.model_type,
        ...(selectedImage.model_type==="diffusers"?{model:selectedImage.model}:{checkpoint:selectedImage.name}),
        negative_prompt:imagePreferences.chat_negative_prompt,
        width:imagePreferences.chat_width,height:imagePreferences.chat_height,
        steps:imagePreferences.chat_steps,cfg:imagePreferences.chat_cfg,seed:imagePreferences.chat_seed
      };
      const queued=await chat.imageJsonRequest("/generate",{
        method:"POST",signal:chat.generationController.signal,body:JSON.stringify(generationPayload)
      });
      if(typeof queued.prompt_id!=="string"||queued.status!=="queued"){
        throw new Error(backendLabel+" não confirmou o enfileiramento da geração.");
      }
      chat.setThinking(true,(imageEditSource?"Edição na fila · ":"Imagem na fila · ")+imageLabel);
      chat.setCognitiveStatus(imageEditSource?"Edição visual em execução":"Geração visual em execução","Prompt aceito por "+backendLabel+" · aguardando saída.","active");
      let completedImage=null;
      const maxAttempts=useVulkan?900:180;
      for(let attempt=0;attempt<maxAttempts;attempt+=1){
        await new Promise(resolve=>window.setTimeout(resolve,2000));
        const history=await chat.imageJsonRequest("/history/"+encodeURIComponent(queued.prompt_id),{
          method:"GET",signal:chat.generationController.signal
        });
        if(history.status==="failed"){
          throw new Error(history.error||"O backend visual marcou a geração como falha. Consulte os logs locais.");
        }
        if(history.status==="completed"&&Array.isArray(history.images)&&history.images.length){
          const reference=window.IAlocalChatImageGeneration.normalizeImageReference(history.images[0]);
          if(!reference)throw new Error("O executor retornou uma referência de imagem inválida.");
          const query=new URLSearchParams({filename:reference.filename,subfolder:reference.subfolder,type:"output"});
          const imageResponse=await fetch(CHAT_IMAGE_BASE_URL+"/view?"+query.toString(),{
            method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback",
            signal:chat.generationController.signal
          });
          if(!imageResponse.ok)throw new Error("O backend concluiu o job, mas o arquivo não pôde ser recuperado pelo Agent.");
          const blob=await imageResponse.blob();
          if(!window.IAlocalChatImageGeneration.isSupportedImageMime(blob.type)||!blob.size||blob.size>20*1024*1024){
            throw new Error("A saída do backend não passou pela validação de formato ou tamanho (limite de 20 MiB).");
          }
          const key=chat.imageReferenceKey(reference);
          const previousUrl=chat.chatImageObjectUrls.get(key);
          if(previousUrl)URL.revokeObjectURL(previousUrl);
          chat.chatImageObjectUrls.set(key,URL.createObjectURL(blob));
          completedImage=reference;
          break;
        }
        if(attempt%5===0){
          const elapsed=(attempt+1)*2;
          chat.setThinking(true,backendLabel+" gerando imagem · "+elapsed+" s");
          chat.setCognitiveStatus(imageEditSource?"Edição visual em execução":"Geração visual em execução",elapsed+" s · "+imageLabel,"active");
          chat.setNotice(backendLabel+(imageEditSource?" está editando a imagem":" está gerando a imagem")+" · "+elapsed+" s.");
        }
      }
      if(!completedImage){
        throw new Error(backendLabel+" não concluiu a geração dentro do limite de acompanhamento.");
      }
      const assistant={
        id:createChatId(),
        role:"assistant",
        content:(imageEditSource?"Imagem editada localmente com ":"Imagem gerada localmente com ")+imageLabel+" via "+backendLabel+".",
        generatedAt:Date.now(),
        model:backendLabel+" · "+imageLabel,
        image:{
          ...completedImage,model:imageLabel,seed:Number(queued.seed)||0,
          backend:useVulkan?"stable-diffusion.cpp":"ComfyUI"
        },
        activity:[...chat.cognitiveEvents,{
          label:imageEditSource?"Edição de imagem concluída":"Geração de imagem concluída",
          detail:backendLabel+" · "+imageLabel+" · "+(imageEditSource?"dimensões da referência preservadas":"512×512"),
          kind:"done"
        }].slice(-12)
      };
      state.messages.push(assistant);
      state.messages=state.messages.slice(-40);
      chat.pinnedChatImageReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(assistant.image,assistant.model)||null;
      chat.activeConversation.imageEditReference=chat.pinnedChatImageReference;
      chat.saveChatState(state);
      chat.updateChatImageReferenceBar();
      chat.renderMessages();
      chat.finishCognitivePanel(
        imageEditSource?"Imagem editada":"Imagem gerada",
        backendLabel+" · "+imageLabel+" · "+(imageEditSource?"dimensões originais preservadas":"512×512")+".",
        "done"
      );
      chat.setNotice((imageEditSource?"Imagem editada":"Imagem gerada")+" e adicionada à conversa · "+backendLabel+" · "+imageLabel+".");
    }else if(fileRequested){
        chat.setThinking(true,"Ollama está gerando os arquivos solicitados…");
        chat.setNotice("O Ollama está trabalhando na geração dos arquivos. Isso pode levar alguns minutos…");
        chat.setThinking(true,artifactEditRequested?"Ollama está analisando âncoras e preparando um patch mínimo…":"Ollama está gerando os arquivos solicitados…");
        chat.setNotice(artifactEditRequested
          ?"O Ollama está preparando alterações localizadas. Nenhum trecho será substituído sem correspondência exata."
          :"O Ollama está trabalhando na geração dos arquivos. Isso pode levar alguns minutos…");
        const requestMessages=state.messages.slice(-39).map(item=>{
          if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length){
            if(artifactEditRequested){
              return {id:item.id,role:"assistant",content:item.summary||item.content||"Artefato anterior nesta conversa."};
            }
            const fileContext=item.files.map(file=>"\n\nArquivo anterior: "+file.filename+" ("+file.language+")\n"+"\x60\x60\x60"+(file.language||"")+"\n"+file.content+"\n"+"\x60\x60\x60").join("");
            return {id:item.id,role:"assistant",content:(item.summary||item.content||"Arquivos gerados anteriormente.")+fileContext};
          }
          return {id:item.id,role:item.role,content:item.content};
        });
        const assistantMessageId=createChatId();
        const requestPayload={
          model:selected.name,messages:requestMessages,think:chat.thinkEnabled,
          conversation_id:chat.activeConversation.id,assistant_message_id:assistantMessageId
        };
        if(artifactEditRequested)requestPayload.artifact_context=artifactEditContext;
        const response=await fetch(CHAT_FILES_STREAM_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",signal:chat.generationController.signal,
          body:JSON.stringify(requestPayload)
        });
        const result=await readEventStream(response,event=>{
          if(event.type==="status"){
            if(event.phase==="model_loading"){
              modelActivityLabel="Preparando o modelo na memória";
            }else if(event.phase==="model_ready"){
              modelActivityLabel="Modelo pronto; organizando sua solicitação";
            }else if(event.phase==="planning_edit"){
              modelActivityLabel="Preparando as alterações do arquivo";
            }else{
              modelActivityLabel=event.message||"Preparando os arquivos";
            }
            chat.setThinking(true,modelActivityLabel);
            chat.setCognitiveStatus("Preparando sua solicitação",modelActivityLabel,"active");
            chat.setNotice(modelActivityLabel+".");
          }
          if(event.type==="thinking"){
            modelActivityLabel="Planejando a solução";
            chat.setThinking(true,"O modelo está planejando a solução…");
            chat.setCognitiveStatus("Planejando a solução","O modelo está analisando o pedido antes de montar os arquivos.","active");
            chat.setNotice("O modelo está trabalhando no planejamento. Os arquivos serão exibidos depois de montados e conferidos.");
          }
          if(event.type==="metrics"){
            if(event.phase==="streaming"||event.phase==="complete")chat.updateCognitiveMetrics(event);
            if(event.phase==="first_activity"){
              modelActivityLabel="Planejando a solução";
              const elapsed=Number.isFinite(event.first_activity_ms)
                ?(event.first_activity_ms/1000).toFixed(1).replace(".",",")+" s":"";
              chat.setThinking(true,"O modelo está planejando a solução…");
              chat.setCognitiveStatus("Planejamento iniciado",elapsed?"O modelo começou a trabalhar após "+elapsed+".":"O modelo começou a trabalhar.","active");
              chat.setNotice("O modelo está organizando a solução antes de montar os arquivos.");
            }else if(event.phase==="first_fragment"){
              modelActivityLabel="Montando os arquivos";
              chat.setThinking(true,"Montando os arquivos…");
              chat.setCognitiveStatus("Montando os arquivos","O modelo começou a produzir o conteúdo solicitado.","active");
              chat.setNotice("O conteúdo começou a ser produzido. Vou conferir os arquivos antes de disponibilizá-los.");
            }else if(event.phase==="complete"){
              modelActivityLabel="Conferindo os arquivos";
              chat.setThinking(true,"Conferindo os arquivos gerados…");
              chat.setCognitiveStatus("Conferindo os arquivos","A geração terminou. Estou validando a estrutura antes de liberar os arquivos.","active");
              chat.setNotice("O conteúdo foi gerado. Estou conferindo os arquivos antes de disponibilizá-los.");
            }
          }
          if(event.type==="progress"){
            modelActivityLabel="Montando os arquivos";
            streamedChars=Number(event.received_chars||0);
            chat.setThinking(true,"Montando os arquivos…");
            chat.updateCognitiveProgress("Montando os arquivos","O modelo está produzindo o conteúdo solicitado.");
            chat.setNotice(artifactEditRequested
              ?"As alterações estão sendo preparadas. Vou conferir os trechos e a integridade antes de atualizar o arquivo."
              :"Os arquivos estão sendo montados. Vou conferir o resultado antes de disponibilizá-lo.");
          }
        });
        if(!Array.isArray(result.files)||!result.files.length||result.files.length>12)throw new Error("O agente retornou uma estrutura de arquivos inválida.");
        if(artifactEditRequested){
          if(result.edit_mode!=="surgical"||!Array.isArray(result.file_edits)||!result.file_edits.length){
            throw new Error("O agente não confirmou uma edição cirúrgica válida. A versão-base foi preservada.");
          }
          if(result.files.length!==artifactEditContext.length)throw new Error("O conjunto de arquivos retornado não corresponde à versão-base.");
          const sourceByName=new Map(artifactEditContext.map(file=>[file.filename.toLowerCase(),file]));
          for(const file of result.files){
            const base=sourceByName.get(String(file?.filename||"").toLowerCase());
            if(!base||typeof file.content!=="string")throw new Error("O conjunto de arquivos retornado diverge da versão-base.");
            const edit=file.edit;
            if(edit?.mode==="surgical"){
              if(!base.editable||!/^[a-f0-9]{64}$/.test(edit.base_sha256||"")||!/^[a-f0-9]{64}$/.test(edit.result_sha256||"")||!Number.isInteger(Number(edit.operation_count))||Number(edit.operation_count)<1){
                throw new Error("Os metadados de integridade da edição não passaram na conferência.");
              }
              if(!window.crypto?.subtle)throw new Error("Este navegador não oferece SHA-256 WebCrypto para confirmar a integridade da edição.");
              const digest=async text=>{
                const data=await window.crypto.subtle.digest("SHA-256",new TextEncoder().encode(String(text)));
                return Array.from(new Uint8Array(data),byte=>byte.toString(16).padStart(2,"0")).join("");
              };
              if(await digest(base.content)!==edit.base_sha256||await digest(file.content)!==edit.result_sha256){
                throw new Error("A integridade SHA-256 da versão-base ou do resultado não confere.");
              }
            }else if(file.content!==base.content){
              throw new Error("Um arquivo foi alterado sem uma operação cirúrgica rastreável.");
            }
          }
        }
        const files=result.files.filter(file=>
          file&&typeof file.filename==="string"&&typeof file.language==="string"&&
          typeof file.content==="string"&&file.content.trim()
        );
        if(files.length!==result.files.length)throw new Error("Um dos arquivos retornados veio sem conteúdo.");
        chat.setCognitiveStatus("Validando arquivos","Conferindo a estrutura e os resultados da validação estática.","active");
        const assistant={
          id:result.conversation_message_id||assistantMessageId,
          role:"assistant",
          content:result.summary||String(files.length)+(artifactEditRequested?" arquivo(s) atualizado(s).":" arquivo(s) gerado(s)."),
          summary:result.summary||"",
          files,
          ...(artifactEditRequested?{fileEditMode:"surgical",snapshotId:result.snapshot_id||""}:{}),
          generatedAt:Date.now(),
          model:selected.name,
          eval_count:result.eval_count||0,
          prompt_eval_count:result.prompt_eval_count||0,
          context_plan:result.context_plan||null,
          performance:result.metrics||null,
          load_duration_ms:Number.isFinite(result.metrics?.load_duration_ms)?result.metrics.load_duration_ms:null,
          prompt_eval_duration_ms:Number.isFinite(result.metrics?.prompt_eval_duration_ms)?result.metrics.prompt_eval_duration_ms:null,
          generation_duration_ms:Number.isFinite(result.metrics?.generation_duration_ms)?result.metrics.generation_duration_ms:null,
          observed_output_tokens_per_second:Number.isFinite(result.metrics?.observed_output_tokens_per_second)?result.metrics.observed_output_tokens_per_second:null,
          thinking:result.thinking||"",
          validation:result.validation||null,
          repair:result.repair||{attempted:false,attempts:1},
          activity:[...chat.cognitiveEvents,{label:result.repair?.attempted?"Arquivos corrigidos e revalidados":"Arquivos conferidos",detail:files.length+" arquivo(s) pronto(s) para uso.",kind:"done"}].slice(-12)
        };
        state.messages.push(assistant);
        if(artifactEditRequested&&chat.selectedRuntimeArtifact){
          const activeRevision=files.find(file=>file.edit?.mode==="surgical"
            &&file.filename.toLowerCase()===String(chat.selectedRuntimeArtifact.filename||"").toLowerCase());
          if(activeRevision)chat.setRuntimeArtifact(activeRevision,files);
        }
        try{
          const libraryFiles=artifactEditRequested?files.filter(file=>file.edit?.mode==="surgical"):files;
          await saveGeneratedFilesToLibrary(libraryFiles,chat.activeConversation,assistant.generatedAt,
            {snapshotId:assistant.snapshotId||""});
        }
        catch(error){console.warn("IAlocal: biblioteca local indisponível.",error);}
        state.messages=state.messages.slice(-40);chat.saveChatState(state);chat.renderMessages();
        const completedMessage=state.messages[state.messages.length-1];
        chat.speakCompletedAssistantMessage(completedMessage,speechContextPromise);
        const validation=result.validation||{};
        const validationText=validation.status==="failed"?"Validação encontrou erros":validation.status==="passed_with_warnings"?"Validação encontrou pontos de atenção":"Verificações estáticas aprovadas";
        chat.finishCognitivePanel(artifactEditRequested?"Edição cirúrgica concluída":"Geração concluída",
          artifactEditRequested?(result.operation_count||0)+" operação(ões) pontual(is) em "+result.file_edits.length+" arquivo(s) · "+validationText+"."
            :files.length+" arquivo(s) · "+validationText+".","done");
        const generationSpeed=Number.isFinite(result.metrics?.observed_output_tokens_per_second)
          ?Math.round(result.metrics.observed_output_tokens_per_second):0;
        const performanceNote=generationSpeed>0
          ?" · ritmo médio "+generationSpeed.toLocaleString("pt-BR")+" tokens/s":"";
        chat.setNotice(artifactEditRequested
          ?"Arquivo atualizado · "+(result.operation_count||0)+" alteração(ões) conferidas · "+validationText+performanceNote+"."
          :"Arquivos prontos · "+files.length+" arquivo(s) · "+validationText+performanceNote+".");
      }else{
        let uploaded=[];
        if(pendingFiles.length){
          chat.setThinking(true,"Enviando anexos ao armazenamento local…");
          chat.setNotice("Enviando "+pendingFiles.length+" anexo(s) ao agente local…");
          uploaded=await chat.uploadStagedAttachments(pendingFiles.map(item=>item.file));
          if(uploaded.length!==pendingFiles.length)throw new Error("O Agent não confirmou todos os anexos enviados.");
        }
        messageAttachmentReferences=normalizeChatAttachmentReferences([...existingAttachments,...uploaded]);
        if(messageAttachmentReferences.length){
          pendingUserMessage.attachments=messageAttachmentReferences;
          chat.activeConversation.attachments=[];
          const sentFileKeys=new Set(pendingFiles.map(item=>item.key));
          chat.stagedAttachments=chat.stagedAttachments.filter(item=>!sentFileKeys.has(item.key));
          attachmentsMovedToMessage=true;
          chat.renderChatAttachments();
          chat.saveChatState(state);
          const messageIndex=state.messages.indexOf(pendingUserMessage);
          const messageNode=messagesNode.querySelectorAll(".chat-message")[messageIndex];
          if(messageNode)chat.renderChatMessageAttachments(messageNode,pendingUserMessage);
        }
        if(chat.autoSpeakEnabled&&speechContextPromise&&window.IAlocalLiveSpeech){
          try{
            liveSpeech=window.IAlocalLiveSpeech.createSession({
              url:CHAT_SPEECH_URL,
              contextPromise:speechContextPromise,
              generationSignal:chat.generationController.signal,
              maxQueuedSegments:4,
              maxAudioAheadSeconds:7,
              onStatus:event=>{
                if(event.type==="first_audio"){
                  chat.setNotice("Resposta sendo narrada enquanto o modelo continua gerando o texto.");
                }else if(event.type==="error"){
                  if(chat.liveSpeechSession===liveSpeech)chat.liveSpeechSession=null;
                  liveSpeechFailedBeforeAudio=event.metrics?.first_audio_ms===null;
                  if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
                    fallbackSpeechStarted=true;
                    chat.speakCompletedAssistantMessage(completedMessage,speechContextPromise);
                  }
                  chat.setNotice("A síntese de voz encontrou uma falha. O texto continuará disponível e poderá ser reproduzido novamente.");
                }else if(event.type==="complete"){
                  if(chat.liveSpeechSession===liveSpeech)chat.liveSpeechSession=null;
                }
              }
            });
            chat.liveSpeechSession=liveSpeech;
          }catch(_error){
            liveSpeech=null;
            chat.setNotice("A voz simultânea não pôde ser iniciada. A resposta será gerada normalmente.");
          }
        }
        let pendingSpeechText="",speechPumpRunning=false,speechFinishRequested=false,speechFinishStarted=false;
        function startLiveSpeechPump(){
          if(speechPumpRunning||!liveSpeech)return;
          if(!pendingSpeechText&&(!speechFinishRequested||speechFinishStarted))return;
          speechPumpRunning=true;
          const activeSpeech=liveSpeech;
          void (async()=>{
            try{
              while(liveSpeech===activeSpeech&&pendingSpeechText){
                const part=pendingSpeechText.slice(0,1024);
                pendingSpeechText=pendingSpeechText.slice(part.length);
                await activeSpeech.pushText(part);
                if(activeSpeech.getMetrics().segments_queued>0)liveSpeechQueued=true;
              }
              if(liveSpeech===activeSpeech&&speechFinishRequested&&!speechFinishStarted){
                speechFinishStarted=true;
                void Promise.resolve(activeSpeech.finish()).then(()=>{
                  if(activeSpeech.getMetrics().segments_queued>0)liveSpeechQueued=true;
                }).catch(()=>{
                  liveSpeechFailedBeforeAudio=activeSpeech.getMetrics().first_audio_ms===null;
                  if(chat.liveSpeechSession===activeSpeech)chat.liveSpeechSession=null;
                  if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
                    fallbackSpeechStarted=true;
                    chat.speakCompletedAssistantMessage(completedMessage,speechContextPromise);
                  }
                });
              }
            }catch(_error){
              if(liveSpeech===activeSpeech){
                liveSpeechFailedBeforeAudio=activeSpeech.getMetrics().first_audio_ms===null;
                if(chat.liveSpeechSession===activeSpeech)chat.liveSpeechSession=null;
                activeSpeech.cancel("streaming_speech_failed");
                liveSpeech=null;
                if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
                  fallbackSpeechStarted=true;
                  chat.speakCompletedAssistantMessage(completedMessage,speechContextPromise);
                }
              }
              pendingSpeechText="";
            }finally{
              speechPumpRunning=false;
              if(liveSpeech&&(pendingSpeechText||(speechFinishRequested&&!speechFinishStarted))){
                startLiveSpeechPump();
              }
            }
          })();
        }
        function queueLiveSpeechText(fragment){
          if(!liveSpeech||!fragment)return;
          pendingSpeechText+=fragment;
          liveSpeechQueued=true;
          if(pendingSpeechText.length>32768){
            const activeSpeech=liveSpeech;
            liveSpeech=null;pendingSpeechText="";
            liveSpeechFailedBeforeAudio=activeSpeech.getMetrics().first_audio_ms===null;
            activeSpeech.cancel("streaming_speech_backlog_limit");
            if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
              fallbackSpeechStarted=true;
              chat.speakCompletedAssistantMessage(completedMessage,speechContextPromise);
            }
            return;
          }
          if(pendingSpeechText.length>=128||/[.!?][\s"'”’)}\]]*$/.test(pendingSpeechText)){
            startLiveSpeechPump();
          }
        }
        function finishLiveSpeechQueue(){
          if(!liveSpeech)return;
          speechFinishRequested=true;
          startLiveSpeechPump();
        }
        chat.setThinking(true,"Preparando sua resposta…");
        chat.setCognitiveStatus("Preparando sua resposta","Seu pedido foi enviado ao modelo local.","active");
        chat.setNotice("Pedido enviado. Estou preparando sua resposta…");
        const conversationMessages=state.messages.slice(-39).map(item=>{
          if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length){
            const fence="\x60\x60\x60";
            const fileContext=item.files.map(file=>"\n\nArquivo anterior: "+file.filename+" ("+file.language+")\n"+fence+(file.language||"")+"\n"+file.content+"\n"+fence).join("");
            return {id:item.id,role:"assistant",content:String(item.content||item.summary||"Arquivos gerados anteriormente.")+fileContext};
          }
          return {id:item.id,role:item.role,content:String(item.content||"")};
        });
        const conversation=[{role:"system",content:CHAT_SYSTEM_PROMPT},...conversationMessages];
        const attachmentReferences=normalizeChatAttachmentReferences(pendingUserMessage?.attachments);
        const assistantMessageId=createChatId();
        const requestPayload={
          model:selected.name,messages:conversation,think:chat.thinkEnabled,
          conversation_id:chat.activeConversation.id,assistant_message_id:assistantMessageId
        };
        if(attachmentReferences.length){
          requestPayload.attachments=attachmentReferences.map(item=>item.id);
        }
        const response=await fetch(CHAT_STREAM_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",signal:chat.generationController.signal,
          body:JSON.stringify(requestPayload)
        });
        let liveArticle=null,liveBubble=null,liveBubbleTextNode=null;
        let liveThinkingDetails=null,liveThinkingContent=null,liveThinkingTextNode=null;
        let streamedMetrics={},streamContentStarted=false,streamThinkActivityStarted=false;
        function ensureLiveArticle(){
          if(liveArticle)return;
          liveArticle=document.createElement("article");
          liveArticle.className="chat-message assistant chat-message-streaming";
          const meta=document.createElement("div");
          meta.className="chat-message-meta";
          meta.textContent=selected.label||selected.name;
          liveArticle.appendChild(meta);
          messagesNode.appendChild(liveArticle);
        }
        function ensureLiveBubbleText(){
          ensureLiveArticle();
          if(!liveBubble){
            liveBubble=document.createElement("div");
            liveBubble.className="chat-bubble";
            liveBubbleTextNode=document.createTextNode("");
            liveBubble.appendChild(liveBubbleTextNode);
            liveArticle.appendChild(liveBubble);
          }
          return liveBubbleTextNode;
        }
        function ensureLiveThinkingText(){
          ensureLiveArticle();
          if(!liveThinkingDetails){
            liveThinkingDetails=document.createElement("details");
            liveThinkingDetails.className="chat-thinking-details";
            const summary=document.createElement("summary");
            summary.textContent="Planejamento do modelo";
            liveThinkingContent=document.createElement("div");
            liveThinkingContent.className="chat-thinking-content";
            liveThinkingTextNode=document.createTextNode("");
            liveThinkingContent.appendChild(liveThinkingTextNode);
            liveThinkingDetails.append(summary,liveThinkingContent);
            liveArticle.appendChild(liveThinkingDetails);
          }
          return liveThinkingTextNode;
        }
        if(!window.IAlocalChatStreamBuffer?.createFrameTextBuffer){
          throw new Error("O renderizador progressivo do Chat não foi carregado.");
        }
        const streamTextBuffer=window.IAlocalChatStreamBuffer.createFrameTextBuffer({
          requestFrame:callback=>window.requestAnimationFrame(callback),
          cancelFrame:handle=>window.cancelAnimationFrame(handle),
          onFlush:batch=>{
            if(batch.thinking)ensureLiveThinkingText().appendData(batch.thinking);
            if(batch.content)ensureLiveBubbleText().appendData(batch.content);
            if(batch.thinking||batch.content)chat.scrollChatToLatest();
          }
        });
        flushPendingStreamRender=()=>streamTextBuffer.flush();
        const result=await readEventStream(response,event=>{
          if(event.type==="attachment_context"){
            const context=event.context||{};
            const normalizedContext=normalizeChatAttachmentContext(context);
            if(normalizedContext&&pendingUserMessage){
              pendingUserMessage.attachmentContext=normalizedContext;
              chat.saveChatState(state);
              const messageIndex=state.messages.indexOf(pendingUserMessage);
              const messageNode=messagesNode.querySelectorAll(".chat-message")[messageIndex];
              if(messageNode)chat.renderChatMessageAttachments(messageNode,pendingUserMessage);
            }
            const sources=Array.isArray(context.sources)?context.sources:[];
            const preview=sources.map(source=>{
              const filename=String(source.filename||"arquivo");
              const processor=String(source.processor||"processador");
              const digest=String(source.sha256||"");
              const coverage=String(source.coverage||"full");
              const indexCoverage=String(source.index_coverage||"");
              const coverageLabel=coverage==="selected_segments"?"contexto parcial":"contexto integral";
              const indexLabel=indexCoverage==="full_source_indexed"?"índice integral do original":(indexCoverage?"índice "+indexCoverage:"");
              const segments=Array.isArray(source.segments)?source.segments:[];
              const locator=source.locator?.kind
                ?String(source.locator.kind)
                :(segments.length?segments.length+" segmentos · "+segments.map(segment=>{
                  const loc=segment.locator||{};
                  return "bytes "+Number(loc.start_byte||0).toLocaleString("pt-BR")+"–"+Number(loc.end_byte||0).toLocaleString("pt-BR");
                }).join(", "):coverage);
              return filename+" ("+processor+" · "+coverageLabel+(indexLabel?" · "+indexLabel:"")+" · "+locator+(digest?" · SHA-256 "+digest:"")+")";
            });
            const detail=String(context.mode||"full_context")+" · cobertura "+String(context.coverage||"unknown")+
              " · original "+Number(context.source_bytes||0).toLocaleString("pt-BR")+" bytes"+
              (context.mode==="deep_inspection"
                ?" · indexados "+Number(context.indexed_bytes||0).toLocaleString("pt-BR")+" bytes · recuperados "+
                  Number(context.retrieved_bytes||0).toLocaleString("pt-BR")+" bytes · segmentos "+Number(context.retrieved_segments||0)
                :"")+
              " · estimativa "+Number(context.estimated_total_with_reserve||0).toLocaleString("pt-BR")+
              "/"+Number(context.context_window_tokens||0)+" tokens"+
              (preview.length?" · "+preview.join("; "):"");
            chat.setCognitiveStatus("Proveniência dos anexos",detail,"done");
            chat.setNotice(context.mode==="deep_inspection"
              ?"Deep Inspection concluída: índice verificado no original; o modelo recebeu apenas segmentos selecionados. Cobertura parcial, sem truncamento."
              :"Anexos verificados · cobertura "+String(context.coverage||"unknown")+
                " · estimativa conservadora "+Number(context.estimated_total_with_reserve||0).toLocaleString("pt-BR")+" tokens.");
            return;
          }
          if(event.type==="status"){
            const eventBackend=event.backend==="llama.cpp"?"llama.cpp":selectedBackendLabel;
            if(event.backend)streamedMetrics.backend=eventBackend;
            if(event.phase==="deep_inspection"){
              modelActivityLabel="Lendo os anexos";
              const detail="Estou extraindo e organizando o conteúdo dos arquivos enviados.";
              chat.setThinking(true,modelActivityLabel);
              chat.setCognitiveStatus("Lendo os anexos",detail,"active");
              chat.updateCognitiveProgress("Lendo os anexos",detail);
              chat.setNotice(detail);
            }else if(event.phase==="structured_validation"){
              modelActivityLabel="Conferindo os anexos";
              const detail="Estou verificando a estrutura dos arquivos antes de enviá-los ao modelo.";
              chat.setThinking(true,modelActivityLabel);
              chat.setCognitiveStatus("Conferindo os anexos",detail,"active");
              chat.setNotice(detail);
            }else if(event.phase==="queued"){
              modelActivityLabel="Aguardando o modelo ficar disponível";
              const detail="Outra solicitação está sendo processada. Seu pedido permanece na fila local.";
              chat.setThinking(true,modelActivityLabel);
              chat.setCognitiveStatus("Na fila de processamento",detail,"active");
              chat.setNotice(detail);
            }else{
              const message=event.message||"Preparando sua resposta…";
              modelActivityLabel=message;
              chat.setThinking(true,message);
              chat.setCognitiveStatus("Preparando sua resposta",message,"active");
              chat.setNotice(message);
            }
            return;
          }
          if(event.type==="thinking"){
            modelActivityLabel="O modelo está elaborando a resposta";
            if(event.content)streamTextBuffer.push("thinking",event.content);
            if(!streamContentStarted&&!streamThinkActivityStarted){
              streamThinkActivityStarted=true;
              chat.setCognitiveStatus("Elaborando a resposta","O modelo está organizando as ideias antes de escrever a resposta.","active");
              chat.setThinking(true,"O modelo está elaborando a resposta…");
              chat.setNotice("O modelo está organizando a resposta. O texto aparecerá assim que essa etapa terminar.");
            }
          }
          if(event.type==="delta"){
            const fragment=String(event.content||"");
            if(fragment){
              if(!streamContentStarted){
                streamContentStarted=true;
                chat.setCognitiveStatus("Escrevendo a resposta","O texto está chegando e sendo exibido em tempo real.","active");
                chat.setThinking(false);
                modelActivityLabel="Escrevendo a resposta";
                chat.setNotice("A resposta está sendo escrita e aparecerá aqui em tempo real.");
              }
              streamedChars+=fragment.length;
              streamTextBuffer.push("content",fragment);
              queueLiveSpeechText(fragment);
            }
          }
          if(event.type==="metrics"){
            if(event.phase==="streaming"||event.phase==="complete")chat.updateCognitiveMetrics(event);
            streamedMetrics={...streamedMetrics,...event};
            if(event.phase==="first_activity"){
              modelActivityLabel="O modelo está elaborando a resposta";
              const seconds=Number.isFinite(event.first_activity_ms)
                ?(event.first_activity_ms/1000).toFixed(1).replace(".",",")+" s":"";
              const detail=seconds?"O modelo começou a trabalhar após "+seconds+".":"O modelo começou a elaborar a resposta.";
              chat.setThinking(true,"O modelo está elaborando a resposta…");
              chat.setNotice(detail);
              chat.setCognitiveStatus("Elaborando a resposta",detail,"active");
            }else if(event.phase==="first_fragment"){
              modelActivityLabel="Escrevendo a resposta";
              const seconds=Number.isFinite(event.first_fragment_ms)
                ?(event.first_fragment_ms/1000).toFixed(1).replace(".",",")+" s":"";
              const detail=seconds?"A resposta começou após "+seconds+".":"A resposta começou a ser escrita.";
              chat.setNotice(detail);
              chat.setCognitiveStatus("Resposta iniciada",detail,"done");
            }else if(event.phase==="complete"){
              const details=[];
              if(Number.isFinite(event.load_duration_ms)&&event.load_duration_ms>0){
                details.push("preparação do modelo "+(event.load_duration_ms/1000).toFixed(1).replace(".",",")+" s");
              }
              if(Number.isFinite(event.first_fragment_ms)){
                details.push("primeira resposta em "+(event.first_fragment_ms/1000).toFixed(1).replace(".",",")+" s");
              }
              if(Number.isFinite(event.generation_duration_ms)){
                details.push("escrita em "+(event.generation_duration_ms/1000).toFixed(1).replace(".",",")+" s");
              }
              if(Number.isFinite(event.observed_output_tokens_per_second)&&event.observed_output_tokens_per_second>0){
                details.push("ritmo médio "+Math.round(event.observed_output_tokens_per_second).toLocaleString("pt-BR")+" tokens/s");
              }
              const placement=event.gpu_placement;
              if(placement&&placement.available===true&&Number.isFinite(placement.gpu_offload_percent)){
                details.push("residência VRAM do modelo "+placement.gpu_offload_percent.toLocaleString("pt-BR",{maximumFractionDigits:1})+"%");
              }else if(placement&&placement.available===false){
                details.push(placement.reason==="model_not_resident"
                  ?"residência VRAM não confirmada: o modelo já não consta como residente após a resposta"
                  :"residência VRAM não confirmada: dados de posicionamento indisponíveis");
              }
              const detail=details.join(" · ")||"Sua resposta foi concluída.";
              chat.setNotice("Resposta concluída · "+detail+".");
              chat.setCognitiveStatus("Resposta concluída",detail,"done");
            }
          }
          if(event.type==="complete"){
            streamTextBuffer.flush();
          }
        }, { stopAfterComplete: true });
        streamTextBuffer.flush();
        finishLiveSpeechQueue();
        if(typeof result.content!=="string"||!result.content.trim())throw new Error("O modelo retornou uma resposta vazia.");
        const markdownArtifacts=codeBlockRequested?extractChatCodeArtifacts(result.content):[];
        const assistantMessage={
          id:result.conversation_message_id||assistantMessageId,
          role:"assistant",
          content:result.content,
          thinking:result.thinking||"",
          model:selected.name,
          eval_count:result.eval_count||streamedMetrics.eval_count||0,
          prompt_eval_count:streamedMetrics.prompt_eval_count||0,
          context_plan:result.context_plan||null,
          performance:{...streamedMetrics},
          load_duration_ms:Number.isFinite(streamedMetrics.load_duration_ms)?streamedMetrics.load_duration_ms:null,
          prompt_eval_duration_ms:Number.isFinite(streamedMetrics.prompt_eval_duration_ms)?streamedMetrics.prompt_eval_duration_ms:null,
          generation_duration_ms:Number.isFinite(streamedMetrics.generation_duration_ms)?streamedMetrics.generation_duration_ms:null,
          observed_output_tokens_per_second:Number.isFinite(streamedMetrics.observed_output_tokens_per_second)?streamedMetrics.observed_output_tokens_per_second:null,
          queue_wait_ms:Number.isFinite(streamedMetrics.queue_wait_ms)?streamedMetrics.queue_wait_ms:null,
          first_fragment_ms:Number.isFinite(streamedMetrics.first_fragment_ms)?streamedMetrics.first_fragment_ms:null,
          activity:[...chat.cognitiveEvents,{label:"Resposta concluída",detail:(result.eval_count||streamedMetrics.eval_count||0)+" tokens gerados.",kind:"done"}].slice(-12)
        };
        if(markdownArtifacts.length){
          assistantMessage.artifactIntent=true;
          assistantMessage.files=markdownArtifacts;
          assistantMessage.generatedAt=Date.now();
          assistantMessage.summary=extractChatArtifactSummary(result.content)||markdownArtifacts.length+" arquivo(s) gerado(s).";
          assistantMessage.content=assistantMessage.summary;
        }
        state.messages.push(assistantMessage);
        state.messages=state.messages.slice(-40);chat.saveChatState(state);chat.renderMessages();
        let librarySaveNotice="";
        if(markdownArtifacts.length){
          try{
            const archived=await saveGeneratedFilesToLibrary(markdownArtifacts,chat.activeConversation,assistantMessage.generatedAt);
            librarySaveNotice=archived
              ?archived+" arquivo(s) adicionado(s) à Biblioteca local"
              :"Arquivos sincronizados com a Biblioteca local";
          }catch(error){
            console.warn("IAlocal: não foi possível persistir os arquivos gerados.",error);
            librarySaveNotice="A resposta foi salva, mas a Biblioteca não foi atualizada: "+(error.message||"falha no armazenamento local");
          }
        }
        completedMessage=state.messages[state.messages.length-1];
        textGenerationCompleted=true;
        if((!liveSpeechQueued||liveSpeechFailedBeforeAudio)&&!fallbackSpeechStarted){
          fallbackSpeechStarted=true;
          chat.speakCompletedAssistantMessage(completedMessage,speechContextPromise);
        }
        chat.finishCognitivePanel("Resposta concluída","Resposta recebida e salva no histórico local.","done");
        const completionSummary=[];
        if(result.eval_count||streamedMetrics.eval_count)completionSummary.push(Number(result.eval_count||streamedMetrics.eval_count).toLocaleString("pt-BR")+" tokens gerados");
        if(Number.isFinite(streamedMetrics.first_fragment_ms))completionSummary.push("primeiro fragmento "+Math.round(streamedMetrics.first_fragment_ms)+" ms");
        if(Number.isFinite(streamedMetrics.observed_output_tokens_per_second))completionSummary.push("≈"+streamedMetrics.observed_output_tokens_per_second.toLocaleString("pt-BR")+" tok/s observados");
        if(librarySaveNotice)completionSummary.push(librarySaveNotice);
        chat.setNotice("Resposta concluída"+(completionSummary.length?" · "+completionSummary.join(" · "):"")+".");
      }
    }catch(error){
      flushPendingStreamRender();
      if(liveSpeech)liveSpeech.cancel(error.name==="AbortError"?"generation_cancelled":"generation_failed");
      chat.finishCognitivePanel(error.name==="AbortError"?"Geração cancelada":"Falha no processamento",error.message||"A solicitação foi interrompida.","error");
      chat.setThinking(false);
      const failedMessageIndex=state.messages.lastIndexOf(pendingUserMessage);
      if(failedMessageIndex>=0)state.messages.splice(failedMessageIndex,1);
      if(attachmentsMovedToMessage){
        chat.activeConversation.attachments=normalizeChatAttachmentReferences([
          ...chat.activeConversation.attachments,...messageAttachmentReferences
        ]);
        attachmentsMovedToMessage=false;
        chat.renderChatAttachments();
      }
      chat.saveChatState(state);chat.renderMessages();
      input.value=content||effectiveContent;
      const failureArticle=document.createElement("article");
      failureArticle.className="chat-message assistant chat-message-error";
      failureArticle.setAttribute("role","alert");
      const failureMeta=document.createElement("div");
      failureMeta.className="chat-message-meta";
      failureMeta.textContent="Falha no envio";
      const failureBubble=document.createElement("div");
      failureBubble.className="chat-bubble chat-error-bubble";
      failureBubble.textContent=error.name==="AbortError"
        ?"Geração cancelada. O pedido foi preservado no campo de mensagem para você tentar novamente."
        :"Não foi possível concluir a solicitação: "+(error.message||"erro de conexão")+". O pedido foi preservado no campo de mensagem.";
      failureArticle.append(failureMeta,failureBubble);
      messagesNode.appendChild(failureArticle);
      chat.scrollChatToLatest(true);
      chat.setNotice(error.name==="AbortError"?"Geração cancelada. O pedido foi preservado para nova tentativa.":"Falha no processamento. O texto foi preservado; consulte a mensagem de erro na conversa.");
    }finally{
      flushPendingStreamRender();
      window.clearInterval(progressTimer);
      chat.setThinking(false);
      chat.generationController=null;cancelGenerationButton.hidden=true;
      chat.generationActive=false;
      chat.busy=false;sendLabel.textContent="Enviar";chat.renderChatAttachments();chat.updateSendState();input.focus();
    }
  }
}
