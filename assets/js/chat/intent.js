// Interpretação de pedidos de arquivo, edição e eventos do runtime.
export function extractRuntimeEventFrames(buffer,final=false){
  const frames=[];
  let start=-1,depth=0,inString=false,escaped=false,lastComplete=0;
  for(let i=0;i<buffer.length;i++){
    const ch=buffer[i];
    if(start<0){
      if(/\s/.test(ch)){lastComplete=i+1;continue;}
      if(ch!=="{")throw new Error("Fluxo do agente contém um evento inválido perto de: "+buffer.slice(i,i+80));
      start=i;depth=1;inString=false;escaped=false;continue;
    }
    if(inString){
      if(escaped){escaped=false;continue;}
      if(ch==="\\"){escaped=true;continue;}
      if(ch==='"')inString=false;
      continue;
    }
    if(ch==='"'){inString=true;continue;}
    if(ch==="{")depth++;
    else if(ch==="}"){
      depth--;
      if(depth===0){
        frames.push(buffer.slice(start,i+1));
        start=-1;lastComplete=i+1;
      }
    }
  }
  if(final&&start>=0)throw new Error("O agente encerrou um evento JSON incompleto.");
  if(final&&start<0&&buffer.slice(lastComplete).trim())throw new Error("O agente enviou dados extras fora dos eventos JSON.");
  return {frames,remainder:start>=0?buffer.slice(start):""};
}

export function isChatArtifactEditRequest(value,messages=[]){
  const text=String(value||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const previousMessages=messages.filter(item=>item&&typeof item==="object");
  const hasPreviousArtifact=previousMessages.some(item=>item.role==="assistant"&&Array.isArray(item.files)&&item.files.length>0);
  if(!hasPreviousArtifact)return false;
  const editAction=/\b(edite|editar|edicao|editando|deixe|deixa|torne|tornar|melhore|melhorar|corrija|corrigir|ajuste|ajustar|modifique|modificar|atualize|atualizar|adicione|adicionar|insira|inserir|inclua|incluir|coloque|colocar|remova|remover|retire|retirar|troque|trocar|substitua|substituir|mude|mudar|altere|alterar|otimize|otimizar|refatore|refatorar|implemente|implementar|conserte|consertar|arrume|arrumar)\b/.test(text);
  const refersToArtifact=/\b(ele|ela|eles|elas|nele|nela|neles|nelas|isso|esse|essa|esses|essas|aquele|aquela|aqueles|aquelas|arquivo|arquivos|codigo|projeto|jogo|site|aplicativo|app|documento|componente|tela|interface|html|script|fonte)\b/.test(text)
    ||/\b(responsiv[oa]|formatacao|layout|estilo|design|mobile|celular|desktop)\b/.test(text)
    ||/\b(?:nesse|nessa|neste|nesta|naquele|naquela|naqueles|naquelas|no|na|nos|nas|do|da|desse|dessa)\s+(?:arquivo|arquivos|pagina|codigo|projeto|jogo|site|aplicativo|app|documento|componente|tela|interface|html|script)\b/.test(text);
  const explicitEdit=/\b(edite|editar|edicao)\b/.test(text);
  const refinementIntent=/\b(polido|cirurgico|preciso|enxuto|legivel|limpo|refinado|refinamento)\b/.test(text);

  // Users often describe a defect instead of issuing an imperative:
  // "o passarinho está caindo muito rápido". Treat this as an edit only
  // when a generated artifact already exists and the conversation concerns a game.
  const historyContext=previousMessages.map(item=>{
    const files=Array.isArray(item.files)?item.files.map(file=>
      String(file?.filename||"")+" "+String(file?.content||"").slice(0,3000)
    ).join(" "):"";
    return String(item.content||"")+" "+String(item.summary||"")+" "+files;
  }).join(" ").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const gameContext=/\b(flappy|bird|passarinho|passaro|jogo|game|platformer)\b/.test(historyContext);
  const gameFeedbackSubject=/\b(passarinho|passaro|bird|personagem|jogador|player|sprite|bola|nave|gravidade|velocidade|movimento|pulo|colisao)\b/.test(text);
  const feedbackState=/\b(esta|ta|ficou|fica|continua|parece|cai|caindo|falling|falls)\b/.test(text);
  const feedbackProblem=/\b(rapido|rapidamente|fast|slow|lento|alto|baixo|forte|fraco|pesado|leve|bugado|travando|travado|errado|invertido|desproporcional|demais)\b/.test(text);
  const asksForExplanation=/^\s*(?:por que|porque|como|qual|o que|why|how|what)\b/.test(text);
  const gameFeedbackIntent=gameContext&&gameFeedbackSubject&&feedbackState&&feedbackProblem&&!asksForExplanation;

  const interfaceSubject=/\b(botao|menu|link|tela|layout|campo|formulario|cabecalho|rodape|imagem|icone|painel|modal|navegacao)\b/.test(text);
  const interfaceProblem=/\b(nao funciona|nao abre|nao responde|nao aparece|sumiu|quebrado|bugado|travando|desalinhado|cortado|invisivel|pequeno|grande|lento|errado)\b/.test(text);
  const interfaceFeedbackIntent=interfaceSubject&&interfaceProblem&&!asksForExplanation;

  return explicitEdit||(editAction&&(refersToArtifact||refinementIntent))||gameFeedbackIntent||interfaceFeedbackIntent;
}
export function buildChatArtifactEditContext(value,messages=[],activeArtifact=null,activeSource=null,activeFiles=null){
  const activeMessage=activeArtifact&&Array.isArray(activeFiles)
    ?[...messages].reverse().find(item=>item?.role==="assistant"&&Array.isArray(item.files)
      &&item.files.length===activeFiles.length
      &&item.files.every((file,index)=>String(file.filename||"").toLowerCase()===String(activeFiles[index]?.filename||"").toLowerCase()
        &&String(file.content||"")===String(activeFiles[index]?.content||"")))
    :null;
  const previous=activeMessage||[...messages].reverse().find(item=>item?.role==="assistant"&&Array.isArray(item.files)&&item.files.length);
  if(!previous)return null;
  const normalizeReference=reference=>String(reference||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const text=normalizeReference(value);
  const filenamePattern=/(?:^|[^\p{L}\p{N}_-])([\p{L}\p{N}_-][\p{L}\p{N}_.-]*\.(?:html?|css|js|mjs|ts|tsx|jsx|py|rs|json|md|sh|txt|svg|sql|ya?ml|toml|xml))(?![\p{L}\p{N}_-])/giu;
  const mentionedNames=[...text.matchAll(filenamePattern)].map(match=>normalizeReference(match[1]));
  const knownNames=new Set(previous.files.map(file=>normalizeReference(file.filename)));
  if(mentionedNames.some(name=>!knownNames.has(name)))return null;
  const explicitTargets=previous.files.filter(file=>mentionedNames.includes(normalizeReference(file.filename)));
  const targetNames=new Set(explicitTargets.map(file=>normalizeReference(file.filename)));
  return previous.files.map(file=>{
    const filename=String(file.filename||"");
    const isActive=activeArtifact&&String(activeArtifact.filename||"").toLowerCase()===filename.toLowerCase()
      &&String(activeArtifact.content||"")===String(file.content||"");
    const content=isActive&&typeof activeSource==="string"&&!activeSource.includes("\u0000")
      ?activeSource:String(file.content||"");
    return {
      filename,
      language:String(file.language||"text"),
      content,
      editable:explicitTargets.length?targetNames.has(normalizeReference(filename)):true,
      generated_at:Number(previous.generatedAt)||null
    };
  });
}

export function isChatFileCreationRequest(value,messages=[]){
  const text=String(value||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const action=/\b(crie|criar|gere|gerar|faca|fazer|monte|montar|desenvolva|desenvolver|escreva|escrever|construa|construir|programe|programar|produza|produzir)\b/.test(text);
  const target=/\b(arquivo|arquivos|codigo|programa|jogo|site|pagina|script|calculadora|aplicativo|app|ferramenta|projeto|html|python|javascript)\b/.test(text);
  return (action&&target)||isChatArtifactEditRequest(value,messages);
}
export const CHAT_SYSTEM_PROMPT = [
  "Você é o assistente local integrado ao IAlocal.",
  "Quando o usuário solicitar a criação de um arquivo, programa, página, script ou projeto pronto para salvar, entregue o conteúdo completo de cada arquivo em seu próprio bloco de código Markdown.",
  "Na abertura de cada bloco, informe a linguagem e o nome do arquivo usando filename, por exemplo: \`\`\`html filename=\"index.html\".",
  "Para projetos com vários arquivos, use um bloco separado por arquivo e nomes distintos; explique brevemente como os arquivos se relacionam antes ou depois dos blocos.",
  "Não misture arquivos diferentes no mesmo bloco, não substitua conteúdo por reticências ou placeholders e não coloque o código integral apenas como texto corrido.",
  "É obrigatório que cada arquivo solicitado esteja realmente presente em um bloco de código. Nunca responda apenas dizendo que o código está abaixo ou que basta salvar como um nome de arquivo.",
  "Quando o usuário pedir somente uma explicação ou um pequeno trecho, responda normalmente sem criar um arquivo desnecessário."
].join("\n");
