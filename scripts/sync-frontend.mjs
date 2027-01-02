#!/usr/bin/env node
// Mantém o markup repetido das páginas a partir de uma única definição:
//   1. menu lateral (ordem, rótulos, ícones e item ativo);
//   2. lista de modulepreload, calculada a partir dos imports reais de cada página.
// Uso: node scripts/sync-frontend.mjs           atualiza os arquivos HTML
//      node scripts/sync-frontend.mjs --check   falha se algum HTML estiver desatualizado
import {existsSync, readFileSync, readdirSync, writeFileSync} from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";

const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"..");
const ENTRY="assets/app.js";
// Conteúdo do menu que pertence a uma página só (ex.: abas da IA Engine) fica entre estes marcadores e é preservado.
const PAGE_BLOCK=/<!-- menu:bloco-da-página -->[\s\S]*?<!-- \/menu:bloco-da-página -->/;

// Páginas que não usam o menu lateral nem o app.js.
const STANDALONE_PAGES=new Set(["pages/image-studio.html"]);

export const NAVIGATION=[
  {label:"Principal",items:[
    {key:"home",label:"Início",icon:"house"},
    {key:"overview",label:"Visão geral",icon:"layout-dashboard"}
  ]},
  {label:"Gerenciamento",items:[
    {key:"models",label:"Modelos",icon:"brain"},
    {key:"store",label:"Loja de modelos",icon:"shopping-bag"},
    {key:"agents",label:"Agentes",icon:"users"},
    {key:"codehub",label:"Codehub",icon:"workflow"},
    {key:"chat",label:"Chat",icon:"message-circle"},
    {key:"engine",label:"IA Engine",icon:"cpu"},
    {key:"executors",label:"Executores",icon:"cpu"}
  ]},
  {label:"Recursos",items:[
    {key:"hardware",label:"Hardware",icon:"monitor"},
    {key:"storage",label:"Armazenamento",icon:"hard-drive"},
    {key:"library",label:"Biblioteca",title:"Biblioteca de arquivos",icon:"library"},
    {key:"software",label:"Software",icon:"code"},
    {key:"setup",label:"Configuração",icon:"settings"}
  ]}
];

// Páginas sem item próprio destacam o item de onde são abertas.
const ACTIVE_ITEM={model:"store"};

const read=file=>readFileSync(path.join(ROOT,file),"utf8");

function loadIconRenderer(){
  // icons.js só depende de window para publicar o atalho usado pelos scripts clássicos.
  const source=read("assets/js/core/icons.js").replace(/^export /gm,"");
  return new Function(source+"\nreturn lucideSvg;")();
}

function renderSidebar(pageKey,isRoot,lucideSvg,pageBlock){
  const prefix=isRoot?"":"../";
  const href=key=>key==="home"?prefix+"index.html":(isRoot?"pages/":"")+key+".html";
  const link=({key,label,title=label,icon})=>{
    const active=key===(ACTIVE_ITEM[pageKey]||pageKey);
    return '<a class="nav-link'+(active?" active":"")+'" href="'+href(key)+'" data-page-link="'+key+'" title="'+title+'"'+
      (active?' aria-current="page"':"")+'><span class="nav-icon" aria-hidden="true">'+lucideSvg(icon,"lucide-icon")+
      '</span><span class="nav-text">'+label+'</span></a>';
  };
  const groups=NAVIGATION.map(group=>
    '<div class="nav-group"><p class="nav-label">'+group.label+'</p><nav class="sidebar-nav" aria-label="'+group.label+'">\n'+
    group.items.map(item=>"  "+link(item)).join("\n")+"\n</nav></div>").join("\n");
  return `<aside id="sidebar" class="sidebar" aria-label="Navegação principal">
<a class="sidebar-brand" href="${href("home")}"><span class="brand-mark"><img class="brand-logo" src="${prefix}Minimalist%20iA%20Geometric%20Logo.png" alt="Símbolo geométrico iA"></span><span class="brand-name-wrap"><span class="brand-name">IAlocal</span><span class="brand-caption">Local AI inventory</span></span></a>
${groups}${pageBlock?"\n"+pageBlock:""}
<div class="sidebar-spacer"></div>
<div class="sidebar-agent"><div class="sidebar-agent-label">Conexão local</div><div class="sidebar-agent-row"><span class="sidebar-agent-name">IAlocal Agent</span><span id="sidebarAgentStatus" class="status">Aguardando</span></div><div id="sidebarAgentVersion" class="sidebar-agent-version">Aguardando análise</div><a class="sidebar-agent-link" href="${href("setup")}">Configurar agente</a></div>
</aside>`;
}

function staticImports(file,seen=new Set()){
  if(seen.has(file))return seen;
  if(!existsSync(path.join(ROOT,file)))throw new Error("Módulo inexistente: "+file);
  seen.add(file);
  for(const match of read(file).matchAll(/^(?:import|export)\b[^"';]*?from\s*"([^"]+)";|^import\s*"([^"]+)";/gm)){
    staticImports(path.posix.join(path.posix.dirname(file),match[1]||match[2]),seen);
  }
  return seen;
}

function preloadList(pageKey){
  const files=staticImports(ENTRY);
  const loader=read(ENTRY).match(new RegExp('^\\s*'+pageKey+':\\(\\)=>import\\("([^"]+)"\\)',"m"));
  if(loader)staticImports(path.posix.join("assets",loader[1]),files);
  files.delete(ENTRY);
  return [...files].sort();
}

function replaceOnce(html,pattern,value,label,file){
  const found=html.match(new RegExp(pattern.source,pattern.flags.replace("g","")+"g"))||[];
  if(found.length!==1)throw new Error(file+": esperado exatamente um bloco de "+label+", encontrados "+found.length);
  return html.replace(pattern,()=>value);
}

export function renderPage(file,html,lucideSvg=loadIconRenderer()){
  if(STANDALONE_PAGES.has(file))return html;
  const isRoot=file==="index.html";
  const pageKey=html.match(/<body[^>]*data-page="([\w-]+)"/)?.[1];
  if(!pageKey)throw new Error(file+": data-page ausente");
  let next=replaceOnce(html,/<aside id="sidebar"[\s\S]*?<\/aside>/,renderSidebar(pageKey,isRoot,lucideSvg,html.match(PAGE_BLOCK)?.[0]),"menu lateral",file);
  const links=preloadList(pageKey).map(item=>'<link rel="modulepreload" href="'+(isRoot?"":"../")+item+'">').join("\n");
  const block="<!-- modulepreload:início (gerado por scripts/sync-frontend.mjs) -->\n"+links+"\n<!-- modulepreload:fim -->";
  const marker=/<!-- modulepreload:início[\s\S]*?<!-- modulepreload:fim -->/;
  if(marker.test(next))next=replaceOnce(next,marker,block,"modulepreload",file);
  else next=replaceOnce(next,/<\/head>/,block+"\n</head>","fechamento do head",file);
  return next;
}

export function listPages(){
  return ["index.html",...readdirSync(path.join(ROOT,"pages")).filter(name=>name.endsWith(".html")).sort().map(name=>"pages/"+name)];
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const check=process.argv.includes("--check");
  const outdated=[];
  for(const file of listPages()){
    const html=read(file),next=renderPage(file,html);
    if(next===html)continue;
    outdated.push(file);
    if(!check)writeFileSync(path.join(ROOT,file),next);
  }
  if(check&&outdated.length){
    console.error("HTML desatualizado. Rode node scripts/sync-frontend.mjs:\n  "+outdated.join("\n  "));
    process.exit(1);
  }
  console.log(check?"Menu e modulepreload em dia em todas as páginas.":outdated.length+" página(s) atualizada(s).");
}
