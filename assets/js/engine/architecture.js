// Traduz o perfil técnico de um modelo em fatos, etapas e camadas que a tela consegue mostrar.
const FAMILY_LABELS={
  dense_transformer:"Transformer",moe_transformer:"Transformer com especialistas (MoE)",
  hybrid_linear_attention:"Transformer com atenção linear",hybrid_linear_attention_moe:"Atenção linear com especialistas (MoE)",
  hybrid_mamba_transformer:"Híbrido: Mamba + Transformer",hybrid_mamba_moe:"Híbrido: Mamba + especialistas (MoE)",
  state_space:"Recorrente (espaço de estados)",encoder_transformer:"Codificador",encoder_decoder_transformer:"Codificador-decodificador"
};
const FULL_ATTENTION=new Set(["attention","full_attention","self_attention","attn","full_attn"]);
const number=value=>Number.isFinite(Number(value))&&Number(value)>0?Number(value):null;
const format=value=>Number(value).toLocaleString("pt-BR");

export function formatParameters(value){
  const amount=number(value);
  if(!amount)return "";
  const [divisor,unit]=amount>=1e9?[1e9," bilhões"]:amount>=1e6?[1e6," milhões"]:[1,""];
  return (amount/divisor).toLocaleString("pt-BR",{maximumFractionDigits:1})+unit;
}
export function readProfile(...sources){
  return sources.find(profile=>profile&&typeof profile==="object"&&profile.dimensions&&typeof profile.dimensions==="object")||null;
}
function describeLayers(dimensions){
  const count=number(dimensions.block_count);
  const full=Number(dimensions.full_attention_layers),linear=Number(dimensions.linear_attention_layers);
  if(!count)return null;
  if(Array.isArray(dimensions.layer_types)&&dimensions.layer_types.length===count){
    const cells=dimensions.layer_types.map(type=>FULL_ATTENTION.has(String(type).toLowerCase())?"full":"linear");
    return {count,cells,full:cells.filter(kind=>kind==="full").length,linear:cells.filter(kind=>kind==="linear").length,ordered:true};
  }
  if(full>=0&&linear>0&&full+linear===count)return {count,full,linear,cells:null,ordered:false};
  return {count,full:count,linear:0,cells:null,ordered:false};
}

export function describeArchitecture(profile,model={}){
  const dimensions=profile?.dimensions||{},traits=profile?.traits||{},memory=profile?.memory_profile||{};
  const layers=describeLayers(dimensions),vocabulary=number(dimensions.vocabulary_size),hidden=number(dimensions.embedding_length);
  const heads=number(dimensions.attention_heads),kvHeads=number(dimensions.kv_heads),headSize=number(dimensions.attention_head_dimension);
  const ffn=number(dimensions.feed_forward_length),experts=number(dimensions.expert_count),active=number(dimensions.experts_per_token);
  const parameters=formatParameters(dimensions.parameter_count)||String(model.parameter_size||"");
  const recurrent=Boolean(traits.state_space_or_mamba),linear=Boolean(traits.linear_attention);
  const row=(label,value)=>value===null||value===undefined||value===""?null:{label,value:String(value)};
  const count=(label,value)=>value?row(label,format(value)):null;

  const steps=[
    {id:"tokenizer",title:"Tokenizador",summary:"Quebra o texto em pedaços numerados.",
      description:"O modelo não lê letras. O tokenizador troca cada palavra, ou parte dela, por um número do vocabulário.",
      facts:[count("Vocabulário",vocabulary)]},
    {id:"embedding",title:"Embedding",summary:"Transforma cada número em um vetor.",
      description:"Cada token vira uma lista de números que guarda o significado. Quanto maior a lista, mais nuance cabe nela.",
      facts:[count("Números por token",hidden)]},
    {id:"attention",block:true,title:recurrent?"Memória e atenção":linear?"Atenção híbrida":"Atenção",summary:"Decide o que do contexto importa.",
      description:recurrent?"Parte das camadas resume o passado em um estado fixo e parte compara os tokens entre si. Isso gasta menos memória em conversas longas."
        :linear?"Combina camadas de atenção completa com camadas mais baratas, que crescem menos com o tamanho da conversa."
        :"Cada token olha para os anteriores e decide quais ajudam a entender a frase.",
      facts:[count("Cabeças de atenção",heads),count("Cabeças de chave e valor",kvHeads),count("Dimensão por cabeça",headSize)]},
    {id:"feedforward",block:true,title:traits.mixture_of_experts?"Especialistas":"Rede interna",summary:traits.mixture_of_experts?"Aciona só alguns especialistas por token.":"Processa cada token separadamente.",
      description:traits.mixture_of_experts?"O modelo tem várias redes menores e usa poucas por vez. Assim ele guarda mais conhecimento sem calcular tudo a cada token."
        :"Depois da atenção, cada token passa por uma rede que aplica o conhecimento aprendido no treino.",
      facts:[count("Unidades internas",ffn),count("Especialistas",experts),count("Ativos por token",active)]},
    {id:"output",title:"Saída",summary:"Escolhe o próximo token.",
      description:"O resultado vira uma probabilidade para cada token do vocabulário. Um é sorteado, volta para a entrada e o ciclo recomeça.",
      facts:[count("Opções por passo",vocabulary)]}
  ].map(step=>({...step,facts:step.facts.filter(Boolean)}));

  return {
    known:Boolean(profile)&&Boolean(layers||hidden||heads),
    family:FAMILY_LABELS[profile?.architecture_family]||"",
    layers,steps,
    facts:[row("Parâmetros",parameters),layers&&row("Camadas",format(layers.count)),
      count("Contexto máximo",number(dimensions.context_length)),row("Quantização",model.quantization)].filter(Boolean),
    technical:[
      row("Identificador",profile?.architecture_id==="unknown"?"":profile?.architecture_id),row("Confiança da leitura",{high:"Alta",medium:"Média",low:"Baixa"}[profile?.confidence]),
      count("Dimensão oculta",hidden),count("Rede interna (FFN)",ffn),count("Cabeças de atenção",heads),count("Cabeças de chave e valor",kvHeads),
      count("Dimensão por cabeça",headSize),count("Vocabulário",vocabulary),
      layers?.linear?row("Camadas de atenção completa",layers.full):null,layers?.linear?row("Camadas lineares ou recorrentes",layers.linear):null,
      row("Estratégia de cache",memory.kv_strategy==="unknown_backend_managed"?"Definida pelo executor":memory.kv_strategy),
      row("Aceita imagens",traits.vision_input===true?"Sim":""),row("Executor",model.runtime||model.backend||model.provider)
    ].filter(Boolean)
  };
}
