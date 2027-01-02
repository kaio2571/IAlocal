// Utilitários de DOM, página atual e armazenamento seguro.
export const $ = id => document.getElementById(id);
export const page = document.body.dataset.page || "home";
export const titles = {
  home:["Início","IA local. Sob seu controle.","Descubra o potencial do seu computador, explore modelos e conecte ferramentas de execução em um ambiente pensado para manter o trabalho perto de você."],
  overview:["Visão geral","Resumo do computador","Uma visão rápida dos recursos de IA encontrados nesta máquina."],
  models:["Modelos","Modelos instalados","Consulte e gerencie os modelos reconhecidos nos armazenamentos locais."],
  agents:["Agentes","Agentes especializados","Organize perfis, ferramentas e memória isolada para fluxos especializados."],
  store:["Loja","Descubra modelos","Explore modelos disponíveis no Ollama e instale-os no runtime local."],
  model:["Loja","Detalhes do modelo","Requisitos, compatibilidade, instalação e evidências do modelo selecionado."],
  library:["Biblioteca","Arquivos gerados","Reúna, pesquise, visualize o código e baixe os arquivos criados nas conversas."],
  executors:["Executores","Ferramentas de execução","Veja quais runtimes e ferramentas estão instalados ou ativos."],
  hardware:["Hardware","Recursos do computador","Processador, memória e aceleradores gráficos detectados localmente."],
  storage:["Armazenamento","Discos e modelos","Compare a capacidade dos discos, acompanhe o espaço disponível e explore o conteúdo de cada volume."],
  software:["Software","Bibliotecas e ambiente","Bibliotecas Python e informações técnicas reconhecidas pelo agente."],
  chat:["Chat","Conversa local","Converse diretamente com os modelos servidos pelo Ollama neste computador."],
  codehub:["Codehub","Projetos e repositórios Git","Gerencie projetos, branches, worktrees, histórico e recuperação em Git real."],
  engine:["IA Engine","Centro de controle do Engine","Acompanhe modelos, runtimes, recursos, contexto e execução em um único painel operacional."],
  setup:["Configuração","Preparar ambiente local","Instale, verifique e gerencie os componentes locais do IAlocal."]
};
export function safeGet(key){try{return localStorage.getItem(key);}catch{return null;}}
export function safeSet(key,value){try{localStorage.setItem(key,value);}catch{}}
export function esc(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
export function bytes(value){
  const amount=Number(value);
  if(!Number.isFinite(amount)||amount<=0)return "—";
  let n=amount,u=["B","KiB","MiB","GiB","TiB"],i=0;
  while(n>=1024&&i<u.length-1){n/=1024;i++;}
  return n.toFixed(i===0?0:i>=3?2:1)+" "+u[i];
}
